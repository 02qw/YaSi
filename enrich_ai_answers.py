#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离线补全 MC / 配对题的 AI 字母答案与中文译文。

设计要点
  * 不修改 site/data.json，结果写入 site/ai_enrichment.json（按 sid 增量）
  * 只处理 answer_kinds.py 标记为 mc / matching 且没有官方字母答案的题
  * 地图/图片题（<img> 或 "Label the map/plan/diagram"）标记 needs_vision 跳过，
    纯文本模型绝不盲猜字母
  * 返回 JSON 校验：字母必须在合法选项集合内；evidence 必须能在 transcript 中匹配
  * 校验失败重试 1 次，仍失败写入 out/ai_enrich_failed.json，不落错误答案

用法
  python enrich_ai_answers.py --sids 2624,3204,1584,3736 --dry-run
  python enrich_ai_answers.py --all
  python enrich_ai_answers.py --sids 2624 --force

环境变量
  AI_BASE_URL   默认 https://api.deepseek.com
  AI_API_KEY    默认读取环境变量 DEEPSEEK_API_KEY
  AI_MODEL      默认 deepseek-chat
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from answer_kinds import question_kinds

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE = Path(".")
DATA = BASE / "site/data.json"
TARGET = BASE / "site/ai_enrichment.json"
FAILED = BASE / "out/ai_enrich_failed.json"
DRYRUN = BASE / "out/ai_dryrun.json"

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"

LETTERS = re.compile(r"^[A-H]$")
MAP_HINT = re.compile(r"label the (map|plan|diagram)", re.I)
RANGE = re.compile(r"questions?\s*(\d+)\s*[-–—]\s*(\d+)", re.I)


def load_env_key() -> str:
    key = os.environ.get("AI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or ""
    if key:
        return key
    # 兜底：DSH 凭据文件
    p = Path.home() / ".dsh" / ".credentials.yaml"
    if p.exists():
        try:
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                m = re.match(r"\s*DEEPSEEK_API_KEY:\s*(\S+)", line)
                if m:
                    return m.group(1).strip().strip('"').strip("'")
        except OSError:
            pass
    return ""


def text_blocks(questions_html: str) -> list[str]:
    soup = BeautifulSoup(questions_html or "", "lxml")
    out = []
    for el in soup.find_all(["div", "p", "li", "td", "tr"]):
        if el.find(["div", "p", "li", "td", "tr"]) is not None:
            continue
        t = el.get_text(" ", strip=True)
        if t:
            out.append(t)
    return out


def question_digest(questions_html: str) -> str:
    soup = BeautifulSoup(questions_html or "", "lxml")
    for t in soup(["script", "style"]):
        t.decompose()
    for span in soup.select("span.blank"):
        n = span.get("data-n") or ""
        span.replace_with(f"[{n}]")

    raw = [x.strip() for x in soup.get_text("\n", strip=True).split("\n") if x.strip()]
    lines: list[str] = []
    i = 0
    while i < len(raw):
        line = raw[i]
        if re.fullmatch(r"[A-H]", line) and i + 1 < len(raw):
            lines.append(f"{line}. {raw[i + 1]}")
            i += 2
            continue
        lines.append(line)
        i += 1
    return "\n".join(lines)

def option_letters(questions_html: str) -> list[str]:
    soup = BeautifulSoup(questions_html or "", "lxml")
    letters = []
    for el in soup.find_all(["strong", "b", "span"]):
        t = el.get_text(" ", strip=True).strip()
        t2 = t.rstrip(".)").strip()
        if LETTERS.match(t2):
            letters.append(t2)

    # 选项池常见写法：A. xxx / A xxx（独占一行或行首）
    lines = [x.strip() for x in soup.get_text("\n", strip=True).split("\n") if x.strip()]
    for i, line in enumerate(lines):
        m = re.match(r"^([A-H])[.)]?\s+(\S.*)$", line)
        if m and len(m.group(2)) >= 2:
            letters.append(m.group(1))
            continue
        if re.fullmatch(r"[A-H]\.?", line) and i + 1 < len(lines) and len(lines[i + 1]) >= 2:
            letters.append(line[0])

    out = []
    for x in letters:
        if x not in out:
            out.append(x)
    return out


def question_letter_sets(questions_html: str, nums: list[int]) -> dict[int, list[str]]:
    """尽量给每道 MC 题推导它自己的选项字母集合；配对应为整个选项池。"""
    soup = BeautifulSoup(questions_html or "", "lxml")
    result: dict[int, list[str]] = {}
    for n in nums:
        found = None
        for el in soup.find_all(["div", "p", "li", "td"]):
            t = el.get_text(" ", strip=True)
            if not t.startswith(str(n)):
                continue
            letters = []
            for x in el.find_all(["strong", "b", "span"]):
                v = x.get_text(" ", strip=True)
                if LETTERS.match(v) and v not in letters:
                    letters.append(v)
            if len(letters) >= 2:
                found = letters
                break
        result[n] = found or []
    return result


def vision_ranges(questions_html: str) -> list[tuple[int, int]]:
    if "<img" not in (questions_html or ""):
        if not MAP_HINT.search(BeautifulSoup(questions_html or "", "lxml").get_text(" ", strip=True)):
            return []
    soup = BeautifulSoup(questions_html or "", "lxml")
    ranges = []
    for el in soup.find_all(["div", "p", "li", "span", "td"]):
        t = el.get_text(" ", strip=True)
        if not t or len(t) > 400:
            continue
        if MAP_HINT.search(t):
            m = RANGE.search(t)
            if m:
                ranges.append((int(m.group(1)), int(m.group(2))))
    if not ranges and "<img" in (questions_html or ""):
        # 有图但读不到范围：整篇标视觉
        ranges = [(0, 999)]
    return ranges


def normalize(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[\u2018\u2019]", "'", s)
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def evidence_ok(evidence: str, transcript: str) -> bool:
    ev = normalize(evidence)
    tr = normalize(transcript)
    if not ev:
        return False
    if ev in tr:
        return True
    # 宽松：与原文某个窗口的相似度 ≥ 0.82，或共同子串 ≥ 30 字符
    best = 0.0
    start = 0
    while True:
        i = tr.find(ev[:20], start)
        if i < 0:
            break
        window = tr[i : i + len(ev) + 40]
        best = max(best, difflib.SequenceMatcher(None, ev, window).ratio())
        start = i + 1
    if best >= 0.82:
        return True
    matcher = difflib.SequenceMatcher(None, ev, tr, autojunk=False)
    match = matcher.find_longest_match(0, len(ev), 0, len(tr))
    return match.size >= 30


def transcript_text(item: dict) -> str:
    return "\n".join((t.get("en") or "") for t in item.get("transcript") or [])


def build_prompt(item: dict, targets: list[dict], allowed: dict[int, list[str]]) -> list[dict]:
    lines = transcript_text(item)
    qtext = question_digest(item.get("questions", ""))
    target_desc = []
    for t in targets:
        legal = allowed.get(t["n"]) or []
        target_desc.append(
            f'- 第 {t["n"]} 题：type={t["kind"]}；合法选项={"/".join(legal) if legal else "见题目"}'
        )
    system = (
        "你是资深雅思听力教师。只能依据给定的听力原文（transcript）推理答案，不得编造。"
        "输出必须是单个 JSON 对象，不要 markdown 代码块。"
    )
    user = f"""题目：{item.get('code','')} {item.get('name','')}（Section {item.get('part','')}）

【题目文本】
{qtext}

【听力原文】
{lines}

【需要你补全的题】
{chr(10).join(target_desc)}

要求：
1. 逐题给出答案字母（单选题一个字母；配对题按题号各给一个字母；多选可用 "B, D"）。
2. evidence 必须逐字摘自上面的听力原文（一句即可），不得改写。
3. reason_zh 用一句中文说明理由（同义替换/排除干扰）。
4. q_zh 是该题题干的中文翻译（配对题翻译题干项即可）。
5. opts_zh 必须逐字母翻译【题目文本】里出现的该题选项（配对题用 A-G 选项池），键要覆盖全部合法字母，不得翻译原文里的其他内容。
6. confidence 只能是 high / medium / low。
7. 若证据不足，confidence 用 low，不要瞎猜。

返回 JSON 结构：
{{"items":[{{"n":21,"answer":"B","evidence":"...","reason_zh":"...","q_zh":"...","opts_zh":{{"A":"...","B":"...","C":"..."}},"confidence":"high"}}]}}"""
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def call_api(base_url: str, key: str, model: str, messages: list[dict], timeout: int = 120) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": 4096,
        "response_format": {"type": "json_object"},
    }
    resp = requests.post(
        url,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json=payload,
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    return json.loads(text)


def validate(items: list[dict], targets: list[dict], allowed: dict[int, list[str]], transcript: str) -> list[str]:
    errors = []
    by_n = {str(i.get("n")): i for i in items if isinstance(i, dict)}
    for t in targets:
        n = t["n"]
        it = by_n.get(str(n))
        if not it:
            errors.append(f"{n}: 缺少结果")
            continue
        ans = str(it.get("answer") or "").upper().replace(" ", "")
        parts = [p for p in re.split(r"[,，/]", ans) if p]
        legal = allowed.get(n) or []
        if not parts:
            errors.append(f"{n}: answer 为空")
            continue
        for p in parts:
            if not LETTERS.match(p):
                errors.append(f"{n}: 答案不是字母 {ans}")
                break
            if legal and p not in legal:
                errors.append(f"{n}: 答案 {p} 不在合法选项 {''.join(legal)}")
                break
        if t["kind"] == "mc" and len(parts) > 1:
            errors.append(f"{n}: 单选题出现多个字母 {ans}")
        ev = str(it.get("evidence") or "")
        if not evidence_ok(ev, transcript):
            errors.append(f"{n}: evidence 无法在原文匹配")
        if not str(it.get("q_zh") or "").strip():
            errors.append(f"{n}: 缺少 q_zh")
        opts_zh = it.get("opts_zh")
        if not isinstance(opts_zh, dict) or not opts_zh:
            errors.append(f"{n}: 缺少 opts_zh")
        elif legal:
            missing = [x for x in legal if x not in {str(k).upper() for k in opts_zh}]
            if missing:
                errors.append(f"{n}: opts_zh 缺少选项 {'/'.join(missing)}")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sids", default="")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    base_url = os.environ.get("AI_BASE_URL") or DEFAULT_BASE_URL
    model = os.environ.get("AI_MODEL") or DEFAULT_MODEL
    key = load_env_key()
    if not key:
        print("缺少 API Key：请设置 AI_API_KEY / DEEPSEEK_API_KEY")
        return 2

    items = json.loads(DATA.read_text(encoding="utf-8"))["items"]
    by_sid = {str(it["sId"]): it for it in items}

    done = {}
    target_path = DRYRUN if args.dry_run else TARGET
    if target_path.exists() and not args.dry_run:
        try:
            done = json.loads(target_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            done = {}

    if args.sids:
        sids = [s.strip() for s in args.sids.split(",") if s.strip()]
    else:
        sids = list(by_sid.keys())

    failed = []
    if FAILED.exists():
        try:
            failed = json.loads(FAILED.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            failed = []

    processed = 0
    for sid in sids:
        item = by_sid.get(sid)
        if not item:
            print(f"[skip] {sid} 不在 data.json")
            continue
        if not args.force and not args.dry_run and sid in done and done[sid].get("items"):
            print(f"[skip] {sid} 已生成")
            continue

        kinds = question_kinds(item.get("questions", ""), item.get("answers") or [])
        answers = {str(a["num"]): a for a in item.get("answers") or []}

        targets = []
        for n, k in kinds.items():
            if k["kind"] not in ("mc", "matching"):
                continue
            a = answers.get(n) or {}
            if LETTERS.match(str(a.get("answer") or "").strip().upper()):
                continue  # 已有官方字母
            targets.append({"n": int(n), "kind": k["kind"]})

        if not targets:
            print(f"[skip] {sid} 无 MC/配对题")
            continue

        vr = vision_ranges(item.get("questions", ""))
        vision_nums = set()
        for a, b in vr:
            for t in targets:
                if a <= t["n"] <= b:
                    vision_nums.add(t["n"])

        entry = {
            "sid": sid,
            "code": item.get("code", ""),
            "name": item.get("name", ""),
            "model": model,
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "items": {},
        }

        text_targets = [t for t in targets if t["n"] not in vision_nums]
        for t in targets:
            if t["n"] in vision_nums:
                entry["items"][str(t["n"])] = {
                    "status": "needs_vision",
                    "reason": "地图/图片题，纯文本模式不猜字母",
                }

        if text_targets:
            nums = [t["n"] for t in text_targets]
            allowed = question_letter_sets(item.get("questions", ""), nums)
            item_letters = option_letters(item.get("questions", ""))
            for t in text_targets:
                cur = allowed.get(t["n"]) or []
                if t["kind"] == "matching" and len(item_letters) >= 4:
                    allowed[t["n"]] = item_letters
                elif len(cur) < 3:
                    allowed[t["n"]] = item_letters

            transcript = transcript_text(item)
            messages = build_prompt(item, text_targets, allowed)
            try:
                raw = call_api(base_url, key, model, messages)
                parsed = parse_json(raw)
                rows = parsed.get("items") or []
            except Exception as e:  # noqa: BLE001
                failed.append({"sid": sid, "error": f"API/JSON: {str(e)[:200]}"})
                print(f"[fail] {sid} API/JSON 失败：{str(e)[:120]}")
                continue

            errors = validate(rows, text_targets, allowed, transcript)
            if errors:
                # 重试一次，把错误反馈给模型
                retry_user = messages[-1]["content"] + "\n\n上次输出有以下问题，请修正并只返回修正后的 JSON：\n- " + "\n- ".join(errors[:10])
                try:
                    raw2 = call_api(base_url, key, model, messages[:1] + [{"role": "user", "content": retry_user}])
                    parsed2 = parse_json(raw2)
                    rows2 = parsed2.get("items") or []
                    errors2 = validate(rows2, text_targets, allowed, transcript)
                    if not errors2:
                        rows = rows2
                        errors = []
                except Exception as e:  # noqa: BLE001
                    errors.append(f"重试失败：{str(e)[:120]}")

            if errors:
                failed.append({"sid": sid, "errors": errors[:20]})
                print(f"[fail] {sid} 校验失败：{errors[:3]}")
                continue

            for r in rows:
                entry["items"][str(r["n"])] = {
                    "status": "ok",
                    "answer": str(r["answer"]).upper().strip(),
                    "evidence": r.get("evidence", ""),
                    "reason_zh": r.get("reason_zh", ""),
                    "q_zh": r.get("q_zh", ""),
                    "opts_zh": r.get("opts_zh", {}),
                    "confidence": r.get("confidence", "medium"),
                    "source": "ai",
                }

        if args.dry_run:
            allrows = {}
            if DRYRUN.exists():
                try:
                    allrows = json.loads(DRYRUN.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    allrows = {}
            allrows[sid] = entry
            DRYRUN.write_text(json.dumps(allrows, ensure_ascii=False, indent=1), encoding="utf-8")
        else:
            done[sid] = entry
            TARGET.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")

        processed += 1
        ok = sum(1 for v in entry["items"].values() if v.get("status") == "ok")
        print(f"[ok] {sid} 目标 {len(targets)} 题，成功 {ok}，视觉跳过 {len(vision_nums)}")

    FAILED.parent.mkdir(parents=True, exist_ok=True)
    FAILED.write_text(json.dumps(failed, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n完成 {processed} 篇；失败记录 {len(failed)} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
