#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""选择题 / 配对题 / 地图题 全链路排查（只诊断，不改数据）。

追踪 4 层：
  1. snap/<sid>.raw.html        原始渲染快照
  2. site/data.json             questions / answers
  3. snap/library/<sid>.json    骨架（build_library.py 输出）
  4. 页面渲染（由 1+2 之外的前端逻辑决定，本脚本只做静态核对）

输出 out/mcq_audit.json + 控制台摘要
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

DATA = Path("site/data.json")
SNAP = Path("snap")
OUT = Path("out")

LETTER = re.compile(r"^[A-H]$")
OPTION_TEXT = re.compile(r"(?m)^\s*[A-H][\s.、)]")


def content_of(html: str):
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["script", "style"]):
        t.decompose()
    return soup.select_one("#single_left") or soup.select_one(".single-content2") or soup.body or soup


def letters_in(soup) -> list[str]:
    """A-H 选项字母（strong/b 中的单独字母）。"""
    out = []
    for el in soup.find_all(["strong", "b", "span"]):
        t = el.get_text(" ", strip=True)
        if LETTER.match(t):
            out.append(t)
    return out


def img_count(soup) -> int:
    return len(soup.find_all("img"))


def option_lines(soup) -> int:
    """类似 'A 具体选项文字' 的行数。"""
    n = 0
    for el in soup.find_all(["div", "p", "li", "span", "td"]):
        t = el.get_text(" ", strip=True)
        if OPTION_TEXT.match(t):
            n += 1
    return n


def main() -> int:
    items = json.loads(DATA.read_text(encoding="utf-8"))["items"]
    rows = []
    for it in items:
        sid = str(it["sId"])
        q = it.get("questions") or ""
        d_soup = BeautifulSoup(q, "lxml")
        d_letters = letters_in(d_soup)
        d_imgs = img_count(d_soup)
        d_opts = option_lines(d_soup)

        raw_path = SNAP / f"{sid}.raw.html"
        r_letters = r_imgs = r_opts = r_blanks = 0
        if raw_path.exists():
            r_cont = content_of(raw_path.read_text(encoding="utf-8"))
            r_letters = letters_in(r_cont)
            r_imgs = img_count(r_cont)
            r_opts = option_lines(r_cont)
            r_blanks = len(r_cont.select("input[question-num]"))

        lib_path = SNAP / "library" / f"{sid}.json"
        l_stems = l_imgs = l_opts = 0
        if lib_path.exists():
            lib = json.loads(lib_path.read_text(encoding="utf-8"))
            stems = lib.get("stems") or []
            st = BeautifulSoup("".join(stems), "lxml")
            l_stems = len(stems)
            l_imgs = img_count(st)
            l_opts = option_lines(st)

        answers = it.get("answers") or []
        mc = [a for a in answers if a.get("mc")]
        letter_ans = [a for a in answers if LETTER.match(str(a.get("answer", "")).strip().upper())]
        word_ans = [a for a in answers if a.get("answer") and not LETTER.match(str(a.get("answer", "")).strip().upper())]
        blanks = q.count('class="blank"')

        # 判定：是否存在 A-H 选项组（配对/多选/地图题常见）
        looks_matching = len(d_letters) >= 4

        flags = []
        if mc:
            flags.append("MC")
        if looks_matching:
            flags.append("MATCH")
        if d_imgs:
            flags.append("IMG_DATA")
        if not q.strip():
            flags.append("NO_QUESTIONS")

        # D 类：答案形态异常
        if mc and len(letter_ans) == 0:
            flags.append("D_mc_no_letter_answers")
        if looks_matching and len(word_ans) > 0 and len(letter_ans) == 0:
            flags.append("D_matching_word_answers")

        # C 类：骨架剪枝丢失选项/图片
        if looks_matching and l_opts == 0 and d_opts > 0:
            flags.append("C_stems_loss_options")
        if d_imgs > 0 and l_imgs == 0:
            flags.append("C_stems_loss_images")

        # B 类：清洗层丢失（相对原始快照）
        if r_imgs > 0 and d_imgs == 0:
            flags.append("B_data_loss_images")
        if r_opts > d_opts + 2 and d_opts == 0:
            flags.append("B_data_loss_options")

        # A 类：原始快照里也没有选项（有答案字母但无选项组）
        if letter_ans and len(d_letters) == 0 and r_opts == 0:
            flags.append("A_source_missing_options")

        rows.append(
            {
                "sid": sid,
                "code": it.get("code", ""),
                "name": it.get("name", ""),
                "part": it.get("part", ""),
                "blanks": blanks,
                "answers": len(answers),
                "mc": len(mc),
                "letter_ans": len(letter_ans),
                "raw": {"letters": len(r_letters), "opts": r_opts, "imgs": r_imgs, "blanks": r_blanks},
                "data": {"letters": len(d_letters), "opts": d_opts, "imgs": d_imgs, "blanks": blanks},
                "library": {"stems": l_stems, "opts": l_opts, "imgs": l_imgs},
                "flags": flags,
            }
        )

    OUT.mkdir(exist_ok=True)
    (OUT / "mcq_audit.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    cnt = Counter()
    for r in rows:
        for f in r["flags"]:
            cnt[f] += 1

    total = len(rows)
    print(f"扫描 {total} 篇\n")
    for k, v in cnt.most_common():
        print(f"  {k:32s} {v:3d} 篇")

    # 组合：同时存在多类问题
    combos = Counter(tuple(sorted(r["flags"])) for r in rows if r["flags"])
    print("\n典型组合（前 8）：")
    for combo, n in combos.most_common(8):
        print(f"  {n:3d}  {', '.join(combo)}")

    print("\n样本：")
    for r in rows[:0]:
        pass
    interesting = [r for r in rows if "D_matching_word_answers" in r["flags"]][:3]
    interesting += [r for r in rows if "C_stems_loss_options" in r["flags"]][:3]
    interesting += [r for r in rows if "B_data_loss_images" in r["flags"]][:3]
    for r in interesting:
        print(f"  {r['sid']} {r['code']} {r['name']} | {r['flags']} | data opts {r['data']['opts']} imgs {r['data']['imgs']} | stems opts {r['library']['opts']} imgs {r['library']['imgs']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
