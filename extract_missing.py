#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抽取「还没有题目译文」的填空句（答案未知的空位保留为 ______）。

输出 gen3/_in/<sId>.json：
    {"sId":"3745","name":"...","items":[{"n":1,"en":"Preferred location: ______"}]}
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
OUT = Path("gen3/_in")
DATA = Path("site/data.json")


def clean(text: str) -> str:
    text = text.replace("•", " ").replace("–", " ").replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip(" -")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    data = {it["sId"]: it for it in json.loads(DATA.read_text(encoding="utf-8"))["items"]}
    qtrans: dict[str, set[str]] = {}
    for p in Path("gen2").glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            qtrans[p.stem] = {str(i["n"]) for i in d.get("items", []) if i.get("zh")}
        except json.JSONDecodeError:
            continue

    made = 0
    total = 0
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
        have = qtrans.get(sid, set())

        todo = []
        for inp in cont.select("input[question-num]"):
            n = (inp.get("question-num") or "").strip()
            if n.isdigit() and n not in have:
                todo.append(n)
        if not todo:
            continue

        # 统一打标记：已知答案填答案，未知留 ______
        marks = {}
        for inp in cont.select("input[question-num]"):
            n = (inp.get("question-num") or "").strip()
            if not n.isdigit():
                continue
            marks[n] = answers.get(n, "______")
            inp.replace_with(f" ⟦{n}⟧ ")

        text = re.sub(r"\s+", " ", cont.get_text(" ", strip=True)).replace("•", "\n•")
        segs = [s.strip() for s in text.split("\n") if s.strip()]

        rows = []
        for n in sorted(set(todo), key=int):
            seg = next((s for s in segs if f"⟦{n}⟧" in s), "")
            for m2, a2 in marks.items():
                seg = seg.replace(f"⟦{m2}⟧", a2)
            seg = re.sub(r"⟦\d+⟧", "______", seg)
            sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", seg) if x.strip()]
            idx = next((i for i, x in enumerate(sents) if "______" in x), 0)
            sentence = sents[idx] if sents else seg
            if sentence and len(sentence) < 25 and idx + 1 < len(sents):
                sentence = sentence + " " + sents[idx + 1]
            sentence = clean(sentence)
            sentence = re.sub(r"\s+([.,;:!?])", r"\1", sentence)
            if len(sentence) < 8:
                continue
            rows.append({"n": int(n), "en": sentence})

        if not rows:
            continue
        (OUT / f"{sid}.json").write_text(
            json.dumps({"sId": sid, "name": it.get("name", ""), "items": rows}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        made += 1
        total += len(rows)

    print(f"抽取 {made} 篇 / {total} 条待翻译")
    if made:
        sample = next(OUT.glob("*.json"))
        d = json.loads(sample.read_text(encoding="utf-8"))
        for r in d["items"][:3]:
            print(" ", d["sId"], r["n"], "|", r["en"][:110])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
