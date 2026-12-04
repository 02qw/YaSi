#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抽取每道填空题「题目+答案」的完整英文句子。

优先级：
  1) 表格行（<tr>）：整行作为一个句子；
  2) 文本行（按 • 或换行切分）：取包含该空的那一行；
  3) 句子级再切分：一行里有多句时，取包含答案的那句。

输出 gen2/_in/<sId>.json：
    {"sId":"3322","name":"...",
     "items":[{"n":31,"en":"...transport...","answer":"transport","ans_zh":"运输"}]}
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SNAP = Path("snap")
OUT = Path("gen2/_in")
DATA = Path("site/data.json")


def clean(text: str) -> str:
    text = text.replace("•", " ").replace("–", " ").replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text.strip(" -")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    data = {it["sId"]: it for it in json.loads(DATA.read_text(encoding="utf-8"))["items"]}
    terms = {}
    for p in Path("gen").glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            terms[d.get("sId", p.stem)] = d.get("terms") or {}
        except json.JSONDecodeError:
            continue

    made = 0
    for raw in sorted(SNAP.glob("*.raw.html")):
        sid = raw.stem.replace(".raw", "")
        it = data.get(sid)
        if not it:
            continue
        soup = BeautifulSoup(raw.read_text(encoding="utf-8"), "lxml")
        for t in soup(["script", "style"]):
            t.decompose()
        cont = soup.select_one(".single-content2") or soup.select_one("#single_left")
        if cont is None:
            continue

        answers = {str(a["num"]): a["answer"] for a in it.get("answers", []) if a.get("answer")}
        term_map = terms.get(sid, {})
        if not answers:
            continue

        # 去掉空位前的题号（<strong>31</strong>）
        for inp in cont.select("input[question-num]"):
            n = (inp.get("question-num") or "").strip()
            prev = inp.find_previous_sibling()
            if prev and prev.name in ("strong", "b", "span") and prev.get_text(strip=True) == n:
                prev.extract()

        pairs = {}
        for inp in cont.select("input[question-num]"):
            n = (inp.get("question-num") or "").strip()
            if n in answers:
                pairs[n] = answers[n]

        # 1) 表格行
        row_text: dict[str, str] = {}
        for tr in cont.find_all("tr"):
            ns = [
                (i.get("question-num") or "").strip()
                for i in tr.select("input[question-num]")
                if (i.get("question-num") or "").strip().isdigit()
                and (i.get("question-num") or "").strip() in answers
            ]
            if not ns:
                continue
            for i in tr.select("input[question-num]"):
                n = (i.get("question-num") or "").strip()
                if n in answers:
                    i.replace_with(f" {answers[n]} ")
            text = clean(tr.get_text(" ", strip=True))
            for n in ns:
                row_text[n] = text

        # 2) 非表格空位打标记
        for inp in cont.select("input[question-num]"):
            n = (inp.get("question-num") or "").strip()
            if n in answers and n not in row_text:
                inp.replace_with(f" ⟦{n}⟧ ")

        text = re.sub(r"\s+", " ", cont.get_text(" ", strip=True)).replace("•", "\n•")
        segs = [s.strip() for s in text.split("\n") if s.strip()]

        rows = []
        for n, ans in pairs.items():
            if n in row_text:
                sentence = row_text[n]
            else:
                seg = next((s for s in segs if f"⟦{n}⟧" in s), "")
                for m2, a2 in pairs.items():
                    seg = seg.replace(f"⟦{m2}⟧", a2)
                seg = re.sub(r"⟦\d+⟧", "", seg)
                sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", seg) if x.strip()]
                idx = next((i for i, x in enumerate(sents) if ans in x), 0)
                sentence = sents[idx] if sents else seg
                if sentence and len(sentence) < 25 and idx + 1 < len(sents):
                    sentence = sentence + " " + sents[idx + 1]
            sentence = clean(sentence)
            sentence = re.sub(rf"\b{n}\s+{re.escape(ans)}", ans, sentence)  # 去掉残留题号
            sentence = clean(sentence)
            sentence = re.sub(r"\s+([.,;:!?])", r"\1", sentence)
            if len(sentence) < 8:
                continue
            rows.append(
                {"n": int(n), "en": sentence, "answer": ans, "ans_zh": term_map.get(ans, "")}
            )

        if not rows:
            continue
        rows.sort(key=lambda r: r["n"])
        (OUT / f"{sid}.json").write_text(
            json.dumps({"sId": sid, "name": it.get("name", ""), "items": rows}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        made += 1

    print(f"抽取 {made} 篇")
    sample = OUT / "3322.json"
    if sample.exists():
        for r in json.loads(sample.read_text(encoding="utf-8"))["items"][:4]:
            print(" ", r["n"], "|", r["en"][:120], "|", r["ans_zh"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
