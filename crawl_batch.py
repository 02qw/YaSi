#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量抓取剩余机经（听力 / 阅读）

对每一个 sId：
  1. 打开练题页建练习记录（报告页依赖它）
  2. 请求解析报告页，解析题目/音频/编号
  3. 听力再拉听力原文接口
  4. 保存 out/<sId>_<名称>/（report.html / transcript.json / meta.json）
  5. 用浏览器渲染一次，保存 snap/<sId>.raw.html（供 enrich 注入）

用法：
  python crawl_batch.py --section listening --limit 3      # 试跑 3 篇
  python crawl_batch.py --section listening                # 跑完剩余听力（228）
  python crawl_batch.py --section reading --limit 5
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

import capture_snap as cs
import ielts_crawler as ic

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE = "https://ielts.itongzhuo.com"
OUT = Path("out")
SNAP = Path("snap")

SECTIONS = {
    "listening": {"ss": 0, "type": 20, "label": "听力机经"},
    "reading": {"ss": 1, "type": 20, "label": "阅读机经"},
}


def referer_for(ss: int, ty: int) -> str:
    return (
        f"{BASE}/business/ielts/student/jumpIeltsQuestionList.do"
        f"?sSubjects={ss}&type={ty}&aiType=0"
    )


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def already(sid: str) -> bool:
    return bool(list(OUT.glob(f"{sid}_*"))) and (SNAP / f"{sid}.raw.html").exists()


def prime(session: requests.Session, sid: str, ty: int, ref: str, timeout: int = 30) -> bool:
    url = (
        f"{BASE}/business/ielts/student/jumpStuMockExam.do"
        f"?sId={sid}&log=1&meId=0&type={ty}"
    )
    r = session.get(url, headers={"Referer": ref}, timeout=timeout)
    return r.ok and len(r.text) > 50000


def fetch_report(session: requests.Session, sid: str, ss: int, ty: int, ref: str, timeout: int = 30) -> str:
    url = (
        f"{BASE}/business/ielts/student/jumpSingleReport.do"
        f"?sSubjects={ss}&sId={sid}&type={ty}&reportType=1"
    )
    r = session.get(url, headers={"Referer": ref}, timeout=timeout)
    r.encoding = "utf-8"
    if len(r.text) < 20000 or "页面无法访问" in r.text[:20000]:
        raise RuntimeError(f"报告页无效（{len(r.text)}B）")
    return r.text


def run(args) -> int:
    cfg = SECTIONS[args.section]
    ss, ty = cfg["ss"], cfg["type"]
    ref = referer_for(ss, ty)

    plan_path = OUT / "remaining_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    ids = None
    for name, sec in plan.items():
        if sec["sSubjects"] == ss and sec["type"] == ty:
            ids = sec["sIds"]
            break
    if ids is None:
        log(f"remaining_plan.json 里没有该板块（{args.section}）")
        return 1
    if args.limit:
        ids = ids[: args.limit]
    todo = [s for s in ids if not already(s)]
    log(f"{cfg['label']}：待爬 {len(ids)}，已完成 {len(ids)-len(todo)}，本次处理 {len(todo)}")

    session = ic.build_session(timeout=30, retries=2)
    ic.load_state_cookies(session, OUT / "auth_state.json")
    if not ic.logged_in(session.get(f"{BASE}/business/ielts/student/stuIndex.do", timeout=30).text):
        log("会话失效：先运行 python browser_login.py 手机号 密码")
        return 2

    ok = fail = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(
            locale="zh-CN",
            viewport={"width": 1440, "height": 900},
            storage_state=str(OUT / "auth_state.json"),
            extra_http_headers={"Referer": ref},
        )
        page = ctx.new_page()
        page.set_default_timeout(45000)

        for i, sid in enumerate(todo, 1):
            log(f"[{i}/{len(todo)}] sId={sid}")
            try:
                if not prime(session, sid, ty, ref):
                    raise RuntimeError("练题页打开失败")
                time.sleep(0.6)

                html = fetch_report(session, sid, ss, ty, ref)
                meta = ic.parse_report(html)
                name = meta.get("name") or f"item{sid}"
                transcript = (
                    ic.fetch_transcript(session, meta.get("bindLId", ""), url_hint(sid, ss, ty), 30)
                    if args.section == "listening"
                    else []
                )

                folder = OUT / ic.safe_name(f"{sid}_{name}")
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "report.html").write_text(html, encoding="utf-8")
                (folder / "transcript.json").write_text(
                    json.dumps(transcript, ensure_ascii=False, indent=1), encoding="utf-8"
                )
                meta_out = {
                    "sId": sid,
                    "url": url_hint(sid, ss, ty),
                    "name": name,
                    "code": meta.get("code", ""),
                    "scene": meta.get("scene", ""),
                    "part": meta.get("part", ""),
                    "bindLId": meta.get("bindLId", ""),
                    "question_range": f"{meta.get('q_first')}-{meta.get('q_last')}",
                    "transcript_lines": len(transcript),
                    "fetched_at": datetime.now().isoformat(timespec="seconds"),
                    "section": args.section,
                }
                (folder / "meta.json").write_text(
                    json.dumps(meta_out, ensure_ascii=False, indent=2), encoding="utf-8"
                )

                # 渲染快照
                page.goto(url_hint(sid, ss, ty), wait_until="networkidle")
                page.wait_for_timeout(1200)
                rendered = page.content()
                rendered = cs.localize(rendered, url_hint(sid, ss, ty))
                (SNAP / f"{sid}.raw.html").write_text(rendered, encoding="utf-8")

                ok += 1
                log(f"  ✓ {meta.get('code','')} {name} | 原文 {len(transcript)} 行")
            except Exception as e:
                fail += 1
                log(f"  ✗ {e}")
            if i < len(todo):
                time.sleep(args.delay)

        browser.close()

    log(f"完成：成功 {ok}，失败 {fail}")
    return 0 if ok else 1


def url_hint(sid: str, ss: int, ty: int) -> str:
    return (
        f"{BASE}/business/ielts/student/jumpSingleReport.do"
        f"?sSubjects={ss}&sId={sid}&type={ty}&reportType=1"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="批量抓取剩余机经")
    ap.add_argument("--section", choices=list(SECTIONS), default="listening")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--delay", type=float, default=1.0)
    return run(ap.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
