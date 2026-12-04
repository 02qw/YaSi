#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 out/ 里已抓的机经，构建成一个本地可浏览的静态站点（site/）。

数据来源：
  out/<sId>_<名称>/report.html      题目（服务端渲染部分）
  out/<sId>_<名称>/transcript.json  听力原文（英/中）
  out/<sId>_<名称>/meta.json        元信息
  out/list_items.json               命中次数、音频地址等列表字段

输出：
  site/data.json    全部条目数据
  site/index.html   单页应用（列表 + 题目 + 原文 + 答案速查 + 音频）
  site/app.js
  site/style.css
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

OUT = Path("out")
SITE = Path("site")
SNAP = Path("snap")

KEEP_ATTRS = {
    "colspan",
    "rowspan",
    "src",
    "alt",
    "href",
    "data-n",
}
DROP_TAGS = {
    "script",
    "style",
    "noscript",
    "button",
    "audio",
    "video",
    "iframe",
    "input",
    "select",
    "option",
    "svg",
    "form",
}


def clean_question_html(html: str) -> tuple[str, str, list[int]]:
    """返回 (题目 HTML, 音频地址, 有填空框的题号列表)。"""
    soup = BeautifulSoup(html, "lxml")
    audio = ""
    found = re.findall(r"https://[^\"'\s]+\.mp3", html)
    if found:
        audio = next((u for u in found if "/exam/" in u), found[0])

    for sel in (".modal", ".sv-toggle-header", "#middle_content .st-div > .audio", "header", "nav"):
        for el in soup.select(sel):
            el.decompose()

    cont = soup.select_one(".single-content2") or soup.select_one("#single_left")
    if cont is None:
        return "", audio

    # 答题框 → 可读空格
    for inp in cont.select("input.answer-input"):
        n = inp.get("question-num") or ""
        span = soup.new_tag("span")
        span["class"] = "blank"
        span["data-n"] = n
        span.string = "________"
        inp.replace_with(span)
    for sel in cont.select("select.answer, select.answer-select"):
        n = sel.get("question-num") or ""
        span = soup.new_tag("span")
        span["class"] = "blank"
        span["data-n"] = n
        span.string = "________"
        sel.replace_with(span)

    for tag in cont.find_all(DROP_TAGS):
        tag.decompose()

    # 去掉答题框前面的重复题号（形如 <strong>31</strong>________）
    for span in cont.select("span.blank"):
        n = span.get("data-n") or ""
        prev = span.find_previous_sibling()
        if prev and prev.name in ("strong", "b", "span") and prev.get_text(strip=True) == n:
            prev.decompose()

    # 去掉移动端重复的 "Questions31 - 40"
    for tag in cont.find_all(["p", "div"]):
        txt = tag.get_text("", strip=True)
        if re.fullmatch(r"Questions\d+\s*[-–—]\s*\d+", txt):
            tag.decompose()

    for tag in cont.find_all(True):
        if tag.name in ("html", "body"):
            continue
        attrs = {}
        for k, v in tag.attrs.items():
            if k in KEEP_ATTRS:
                attrs[k] = v
            elif k == "class" and (
                "blank" in (v if isinstance(v, list) else [v])
            ):
                attrs["class"] = "blank"
        tag.attrs = attrs
        if tag.name == "a":
            tag["target"] = "_blank"
            tag["rel"] = "noreferrer"

    inner = cont.decode_contents()
    inner = re.sub(r"\n{3,}", "\n", inner).strip()
    blanks = sorted(
        {
            int(n)
            for n in re.findall(r'class="blank" data-n="(\d+)"', inner)
            if n.isdigit()
        }
    )
    return inner, audio, blanks


def derive_answers(transcript: list[dict], blanks: set[int]) -> list[dict]:
    """从听力原文 (Qn) 标注推导填空答案；选择题只给定位句，不猜字母。"""
    found: dict[int, dict] = {}
    for i, line in enumerate(transcript):
        q = (line.get("questionNumber") or "").strip()
        if not q.isdigit():
            continue
        n = int(q)
        en = (line.get("english") or "").strip()
        zh = (line.get("chinese") or "").strip()
        is_mc = n not in blanks
        answer = ""
        if not is_mc:
            m = re.search(r"\(\s*Q\s*(\d+)\s*\)", en)
            if m:
                before = en[: m.start()].rstrip()
                w = re.search(r"([A-Za-z0-9£$€][A-Za-z0-9'’\-£$€.,%]*)\s*$", before)
                if w:
                    answer = w.group(1).strip(".,")
        prev = found.get(n)
        if prev and prev.get("answer") and not answer:
            continue
        found[n] = {
            "num": n,
            "answer": answer,
            "mc": is_mc,
            "en": en,
            "zh": zh,
            "line": i,
        }
    return [found[k] for k in sorted(found)]


def load_items() -> dict[int, dict]:
    p = OUT / "list_items.json"
    if not p.exists():
        return {}
    items = json.loads(p.read_text(encoding="utf-8"))
    return {int(i["sId"]): i for i in items}


def main() -> int:
    SITE.mkdir(exist_ok=True)
    list_items = load_items()
    rows = []

    for meta_path in sorted(OUT.glob("*/meta.json")):
        folder = meta_path.parent
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        sid = int(meta.get("sId") or 0)
        info = list_items.get(sid, {})

        html_path = folder / "report.html"
        qhtml = ""
        audio = ""
        blanks: list[int] = []
        if html_path.exists():
            qhtml, audio, blanks = clean_question_html(html_path.read_text(encoding="utf-8"))
        local_audio = SNAP / "assets" / "audio" / f"{sid}.mp3"
        if local_audio.exists():
            audio = f"assets/audio/{sid}.mp3"

        plain = BeautifulSoup(qhtml, "lxml").get_text(" ", strip=True) if qhtml else ""
        rng = re.search(r"Questions?\s*(\d{1,2})\s*[-–—]\s*(\d{1,2})", plain)
        qrange = f"{rng.group(1)}-{rng.group(2)}" if rng else (meta.get("question_range") or "")

        tp = folder / "transcript.json"
        transcript = json.loads(tp.read_text(encoding="utf-8")) if tp.exists() else []
        transcript = [t for t in transcript if (t.get("english") or t.get("chinese"))]

        rows.append(
            {
                "sId": str(sid),
                "code": meta.get("code") or "",
                "name": meta.get("name") or "",
                "scene": meta.get("scene") or "",
                "part": str(meta.get("part") or ""),
                "qrange": qrange,
                "hits": info.get("hitRate") or "",
                "hitNum": info.get("hitRateNum") or 0,
                "singleCode": info.get("singleCode") or meta.get("code") or "",
                "audio": audio,
                "questions": qhtml,
                "transcript": [
                    {
                        "en": (t.get("english") or "").strip(),
                        "zh": (t.get("chinese") or "").strip(),
                        "q": (t.get("questionNumber") or "").strip(),
                    }
                    for t in transcript
                ],
                "answers": derive_answers(transcript, set(blanks)),
            }
        )

    rows.sort(key=lambda r: (int(r["part"] or 0), r["code"]))
    payload = {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "items": rows,
    }
    (SITE / "data.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )
    size = (SITE / "data.json").stat().st_size / 1024
    print(f"data.json：{len(rows)} 篇，{size:.0f} KB")
    with_answer = sum(1 for r in rows if any(a["answer"] for a in r["answers"]))
    print(f"其中可从原文推导出答案的：{with_answer} 篇")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
