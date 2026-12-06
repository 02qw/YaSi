#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成笔记本/抽背模式所需的数据：

  snap/library_index.json     全量元信息（列表、搜索用）
  snap/library/<sid>.json     单篇完整数据（骨架 HTML、答案、原文、翻译、摘要、音频）

题干骨架用「DOM 树剪枝」生成：
  * 含空位的整块保留（不按 td 截断）
  * 表格保留表头 + 含空位的整行 <tr>
  * 保留题型指令（Write ONE WORD ONLY…）和分组小标题
  * 丢弃不含空位的纯背景描述句
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString

from answer_kinds import question_kinds

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

DATA = Path("site/data.json")
SNAP = Path("snap")
LIB = SNAP / "library"

INSTR = re.compile(
    r"(write\s+(no more than|one word|the correct)|complete the (notes|table|form|sentences|flow|summary)"
    r"|choose the (correct|letter)|answer the questions|label the|match the)",
    re.I,
)


def make_input(tag: NavigableString | None = None, n: str = "") -> str:
    return f'<input class="recall-input" data-n="{n}" type="text" autocomplete="off" spellcheck="false">'


def prepare(html: str) -> str:
    """把 span.blank 换成输入框；把 A/B/C 选项整理成独立行。"""
    soup = BeautifulSoup(html, "lxml")
    for span in soup.select("span.blank"):
        n = span.get("data-n") or ""
        new = soup.new_tag(
            "input",
            attrs={
                "class": "recall-input",
                "data-n": n,
                "type": "text",
                "autocomplete": "off",
                "spellcheck": "false",
            },
        )
        span.replace_with(new)

    for st in soup.find_all(["strong", "b"]):
        t = st.get_text(" ", strip=True)
        if not re.fullmatch(r"[A-H]", t):
            continue
        sib = st.find_next_sibling(["div", "span"])
        if sib is None:
            continue
        txt = sib.get_text(" ", strip=True)
        if not txt or len(txt) > 120:
            continue
        wrap = soup.new_tag("div")
        wrap["class"] = "stem-opt"
        lab = soup.new_tag("span")
        lab["class"] = "ol"
        lab.string = t
        body = soup.new_tag("span")
        body.string = txt
        wrap.append(lab)
        wrap.append(body)
        st.decompose()
        sib.replace_with(wrap)

    # 远程图片改成本地快照资源
    for img in soup.find_all("img"):
        src = img.get("src") or ""
        if src.startswith("http"):
            name = src.rsplit("/", 1)[-1]
            if (SNAP / "assets" / name).exists():
                img["src"] = f"assets/{name}"

    # 选项行之间多余的 <br> 去掉
    for opt in soup.select(".stem-opt"):
        parent = opt.parent
        if parent is not None:
            for br in parent.find_all("br", recursive=False):
                br.decompose()

    return str(soup)


def prune_table(table) -> str:
    soup = BeautifulSoup("<table></table>", "lxml")
    new = soup.table
    new["class"] = "stem-table"

    rows = table.find_all("tr")
    header_rows = []
    thead = table.find("thead")
    if thead is not None:
        header_rows = thead.find_all("tr")
    elif rows:
        header_rows = [rows[0]]

    seen = set()
    for tr in header_rows:
        key = str(tr)
        if key in seen:
            continue
        seen.add(key)
        new.append(BeautifulSoup(str(tr), "lxml").tr)

    for tr in rows:
        if tr in header_rows:
            continue
        if tr.select_one("span.blank") is None:
            continue
        new.append(BeautifulSoup(str(tr), "lxml").tr)
    return str(new)


def prune(cont) -> list[str]:
    blocks: list[str] = []

    def walk(parent):
        for el in parent.children:
            if isinstance(el, NavigableString):
                continue
            if el.name in ("script", "style"):
                continue
            if el.name == "table":
                blocks.append(prune_table(el))
                continue
            if el.select_one("span.blank") is not None:
                # 含空位：整块保留；超大容器才继续下钻
                txt_len = len(el.get_text(" ", strip=True))
                if txt_len <= 600 or el.find(["p", "li", "div", "table"]) is None:
                    blocks.append(str(el))
                    continue
                walk(el)
                continue
            # 图片块（地图/流程图）整体保留
            if el.name == "img" or el.find("img") is not None:
                blocks.append(str(el))
                continue
            # 选择题/配对题选项组整体保留（不丢选项）
            marks = [x.get_text(" ", strip=True) for x in el.find_all(["strong", "b", "span"])]
            if sum(1 for m in marks if re.fullmatch(r"[A-H]", m)) >= 2:
                blocks.append(str(el))
                continue
            # 有子块则下钻，否则按文字判断
            if el.find(["p", "li", "div", "table"]) is not None:
                walk(el)
                continue
            text = el.get_text(" ", strip=True)
            if not text:
                continue
            if INSTR.search(text):
                blocks.append(str(el))
                continue
            # 句子被拆成两块时，保留前半句
            nxt = el.find_next_sibling()
            if nxt is not None and nxt.select_one("span.blank") is not None:
                nxt_text = nxt.get_text(" ", strip=True)
                if (not re.search(r"[.!?:]$", text)) or re.match(r"^[a-z]", nxt_text):
                    blocks.append(str(el))
                    continue
            # 选择题选项（A/B/C…）、箭头、纯数字：丢弃
            if re.match(r"^[A-H][\.\s、]", text) and len(text) < 80:
                continue
            if text in ("↓", "→", "←", "↑", "-", "—"):
                continue
            # 分组小标题：短、无句号、不是整句
            if len(text) <= 48 and not re.search(r"[.!?]$", text) and len(text.split()) <= 8:
                blocks.append(str(el))
                continue

    walk(cont)
    return blocks


def main() -> int:
    items = json.loads(DATA.read_text(encoding="utf-8"))["items"]
    LIB.mkdir(parents=True, exist_ok=True)
    index = []
    n_stems = 0
    no_blank = []

    for it in items:
        sid = str(it["sId"])
        soup = BeautifulSoup(it.get("questions") or "", "lxml")
        cont = soup.select_one(".single-content2") or soup.body or soup
        blocks = prune(cont) if cont is not None else []

        stems = []
        for b in blocks:
            html = prepare(b)
            stems.append(html)
        has_blanks = any('class="recall-input"' in s for s in stems)
        if not has_blanks:
            no_blank.append(sid)

        ai_map = {}
        for cand in (Path("site/ai_enrichment.json"), Path("out/ai_dryrun.json")):
            if cand.exists():
                try:
                    all_ai = json.loads(cand.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    continue
                ai_map = (all_ai.get(sid) or {}).get("items") or {}
                if ai_map:
                    break

        kinds = question_kinds(it.get("questions", ""), it.get("answers") or [])
        enriched_answers = []
        for a in it.get("answers") or []:
            b = dict(a)
            k = kinds.get(str(a["num"]), {"kind": "fill", "gradable": False})
            b["kind"] = k["kind"]
            b["gradable"] = k["gradable"]
            ai = ai_map.get(str(a["num"])) or {}
            if ai.get("status") == "ok" and ai.get("answer"):
                b["aiAnswer"] = ai["answer"]
                b["aiReason"] = ai.get("reason_zh", "")
                b["aiEvidence"] = ai.get("evidence", "")
                b["aiConfidence"] = ai.get("confidence", "")
                b["aiQzh"] = ai.get("q_zh", "")
                b["aiOpts"] = ai.get("opts_zh", {})
                b["gradable"] = True  # AI 推演答案可判分
            enriched_answers.append(b)
        gradable_count = sum(1 for a in enriched_answers if a.get("gradable"))
        payload = {
            "sid": sid,
            "code": it.get("code", ""),
            "name": it.get("name", ""),
            "part": it.get("part", ""),
            "scene": it.get("scene", ""),
            "qrange": it.get("qrange", ""),
            "audio": it.get("audio", ""),
            "answers": enriched_answers,
            "transcript": it.get("transcript", []),
            "qtrans": it.get("qtrans", {}),
            "summary": it.get("summary", ""),
            "stems": stems,
            "hasBlanks": has_blanks,
        }
        (LIB / f"{sid}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        n_stems += len(stems)

        index.append(
            {
                "sid": sid,
                "code": it.get("code", ""),
                "name": it.get("name", ""),
                "part": it.get("part", ""),
                "scene": it.get("scene", ""),
                "qrange": it.get("qrange", ""),
                "hasBlanks": has_blanks,
                "gradableCount": gradable_count,
            }
        )

    (SNAP / "library_index.json").write_text(
        json.dumps(index, ensure_ascii=False), encoding="utf-8"
    )
    kb = (SNAP / "library_index.json").stat().st_size / 1024
    print(f"索引 {len(index)} 篇（{kb:.0f} KB）｜骨架块 {n_stems} 个｜无空位 {len(no_blank)} 篇")
    if no_blank:
        print("  纯选择题篇目（抽背时跳过）：", "、".join(no_blank[:10]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
