#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描 out/*/meta.json，生成 out/INDEX.md 机经目录。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

OUT = Path("out")


def main() -> int:
    rows = []
    for meta in OUT.glob("*/meta.json"):
        try:
            d = json.loads(meta.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        rows.append(d)

    rows.sort(key=lambda d: (d.get("code") or "", d.get("sId") or ""))

    lines = [
        "# 同桌英语听力机经抓取目录",
        "",
        f"共 {len(rows)} 篇。每篇目录内含：`report.html`（原始页面）、`report.md`、`report.txt`、"
        "`transcript.json`（听力原文接口数据）、`meta.json`。",
        "",
        "| # | 机经编号 | 名称 | 场景 | Section | 题号 | 原文行 | 目录 |",
        "|---|----------|------|------|---------|------|--------|------|",
    ]
    for i, d in enumerate(rows, 1):
        folder = Path(d.get("folder", "")).name
        lines.append(
            f"| {i} | {d.get('code') or '-'} | {d.get('name') or '-'} | {d.get('scene') or '-'} "
            f"| {d.get('part') or '-'} | {d.get('question_range') or '-'} "
            f"| {d.get('transcript_lines') or 0} | [{folder}](./{folder}/report.md) |"
        )

    lines += [
        "",
        "> 答案与解析属于题库 VIP 内容，当前账号无权限时页面不返回；"
        "脚本只保存账号有权看到的部分。",
    ]
    target = OUT / "INDEX.md"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"已生成 {target}（{len(rows)} 篇）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
