#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判定每道题的答案类型：fill（可判分填空）/ mc（选择题）/ matching（配对题）。

依据题目 HTML 中的题型指令：
  * 含 "letter" / "from the box" 的指令，配合 "Questions X-Y" 范围
  * 配对题通常写作 "write the correct letter A-G next to questions 26-30"

返回 {num: {"kind": "fill"|"mc"|"matching", "gradable": bool}}
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

RANGE = re.compile(r"questions?\s*(\d+)\s*[-–—]\s*(\d+)", re.I)
LETTER_HINT = re.compile(r"(correct letter|from the box|next to questions?|A[-\u2013]\s*[A-Z])", re.I)


def question_kinds(questions_html: str, answers: list[dict]) -> dict[str, dict]:
    """按文档顺序追踪题型指令，给每个空位/题号定 kind。"""
    soup = BeautifulSoup(questions_html or "", "lxml")
    for t in soup(["script", "style"]):
        t.decompose()

    mode = "fill"
    blank_mode: dict[str, str] = {}
    START_MATCH = re.compile(r"(correct letter|from the box|next to questions?|letter,?\s*A)", re.I)
    START_FILL = re.compile(r"(complete the|write\s+(no more than|one word|the correct word)|notes below|table below|form below|flow.?chart|summary)", re.I)

    def scan(node):
        nonlocal mode
        for el in node.children:
            if not hasattr(el, "name") or el.name is None:
                continue
            if el.name in ("script", "style"):
                continue
            cls = el.get("class") or []
            if el.name == "span" and "blank" in cls:
                n = (el.get("data-n") or "").strip()
                if n:
                    blank_mode[n] = mode
                continue
            txt = el.get_text(" ", strip=True) if hasattr(el, "get_text") else ""
            if txt and len(txt) < 400:
                if START_FILL.search(txt):
                    mode = "fill"
                elif START_MATCH.search(txt):
                    mode = "matching"
            scan(el)

    scan(soup)

    out: dict[str, dict] = {}
    for a in answers:
        n = str(a["num"])
        kind = "mc" if a.get("mc") else blank_mode.get(n, "fill")
        out[n] = {"kind": kind, "gradable": bool(kind == "fill" and str(a.get("answer") or "").strip())}
    return out

if __name__ == "__main__":
    import json
    from pathlib import Path

    items = json.loads(Path("site/data.json").read_text(encoding="utf-8"))["items"]
    for it in items:
        kinds = question_kinds(it.get("questions", ""), it.get("answers") or [])
        dist = {}
        for v in kinds.values():
            dist[v["kind"]] = dist.get(v["kind"], 0) + 1
        if dist.get("matching"):
            print(it["sId"], it["code"], dist)
