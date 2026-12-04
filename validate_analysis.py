#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 analysis/<sId>.json 与 analysis/_in/<sId>.json 的答案覆盖情况。"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

IN = Path("analysis/_in")
OUT = Path("analysis")
MARK = re.compile(r"\[\[([^\]|]+)\|([^\]]+)\]\]")


def check(sid: str) -> list[str]:
    src = IN / f"{sid}.json"
    dst = OUT / f"{sid}.json"
    if not dst.exists():
        return [f"{sid}: 缺少 analysis/{sid}.json"]
    expect = [a["answer"] for a in json.loads(src.read_text(encoding="utf-8"))["answers"] if a.get("answer")]
    try:
        data = json.loads(dst.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [f"{sid}: JSON 解析失败 {e}"]

    paras = data.get("paras") or []
    text = "".join(paras)
    marks = MARK.findall(text)
    got = [m[1] for m in marks]

    issues = []
    if not (2 <= len(paras) <= 8):
        issues.append(f"{sid}: 段落数 {len(paras)}")
    if not (200 <= len(text) <= 700):
        issues.append(f"{sid}: 总字数 {len(text)}")
    ce, cg = Counter(expect), Counter(got)
    missing = [f"{k}x{ce[k]-cg.get(k,0)}" for k in ce if cg.get(k, 0) < ce[k]]
    extra = [f"{k}x{cg[k]-ce.get(k,0)}" for k in cg if cg[k] > ce.get(k, 0)]
    if missing:
        issues.append(f"{sid}: 缺少答案 {missing}")
    if extra:
        issues.append(f"{sid}: 多余标记 {extra}")
    # 标记外的英文单词（允许专有名词/数字）
    plain = MARK.sub("", text)
    words = re.findall(r"[A-Za-z]{3,}", plain)
    if words:
        issues.append(f"{sid}: 正文夹带英文 {sorted(set(words))[:6]}")
    return issues


def main() -> int:
    ids = sorted(p.stem for p in IN.glob("*.json"))
    all_issues: list[str] = []
    done = 0
    for sid in ids:
        if not (OUT / f"{sid}.json").exists():
            continue
        done += 1
        all_issues.extend(check(sid))
    print(f"已生成 {done}/{len(ids)} 篇")
    for line in all_issues:
        print("  -", line)
    if not all_issues:
        print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
