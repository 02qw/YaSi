#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统计各机经板块的总量 / 已抓 / 待爬。

做法：用已登录会话打开每个板块的列表页，拦截列表接口
`/business/single/stu/querySingleListNew.do` 的返回，拿到全部 sId；
再和 out/*/meta.json 里已有的 sId 对比，算出待爬数量。

输出：
    屏幕表格 + out/remaining_plan.json（每个板块待爬 sId 清单）
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from playwright.sync_api import sync_playwright

BASE = "https://ielts.itongzhuo.com"
OUT = Path("out")
STATE = OUT / "auth_state.json"

# 机经题库里的板块（sSubjects, type）：来自站点菜单 jumpSingleList(a,b)
SECTIONS = [
    ("听力机经（A/G类）", 0, 20, True),
    ("阅读机经（A类）", 1, 20, True),
    ("写作机经（A类）", 4, 7, False),
    ("三科机经真题（A类）", 16, 0, False),
    ("口语题库", 3, 0, False),
]


def list_url(s_subjects: int, type_: int) -> str:
    return (
        f"{BASE}/business/ielts/student/jumpIeltsQuestionList.do"
        f"?sSubjects={s_subjects}&type={type_}&aiType=0"
    )


def done_sids() -> set[str]:
    ids = set()
    for m in OUT.glob("*/meta.json"):
        try:
            ids.add(str(json.loads(m.read_text(encoding="utf-8"))["sId"]))
        except Exception:
            continue
    return ids


def probe(page, s_subjects: int, type_: int) -> tuple[list[str], str]:
    """返回 (sId 列表, 说明)。优先用列表接口，取不到就退回数卡片。"""
    captured: list[dict] = []

    def on_resp(resp):
        if "querySingleListNew" in resp.url:
            try:
                captured.append(resp.json())
            except Exception:
                pass

    page.on("response", on_resp)
    page.goto(list_url(s_subjects, type_), wait_until="networkidle")
    page.wait_for_timeout(2500)
    page.remove_listener("response", on_resp)

    ids: list[str] = []
    note = ""
    for data in captured:
        part = ((data or {}).get("returnData") or {}).get("partList") or []
        for it in part:
            if it.get("sId"):
                ids.append(str(it["sId"]))
        if part:
            note = f"接口 {len(part)} 条"
    ids = list(dict.fromkeys(ids))

    if not ids:
        # 退回 DOM：卡片数量 + “共 N 篇”
        text = page.inner_text("body")
        m = re.search(r"共\s*(\d+)\s*篇", text)
        cards = page.locator("[class*=card], [class*=item]").count()
        note = f"DOM 兜底：共 {m.group(1) if m else '?'} 篇 / 卡片节点 {cards}"
    return ids, note


def main() -> int:
    if not STATE.exists():
        print("缺少 out/auth_state.json，先运行：python browser_login.py 手机号 密码")
        return 1

    have = done_sids()
    print(f"已抓（out/ 里已有）：{len(have)} 篇\n")

    plan = {}
    total_all = total_left = 0
    rows = []

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(
            locale="zh-CN",
            viewport={"width": 1440, "height": 900},
            storage_state=str(STATE),
            extra_http_headers={
                "Referer": BASE + "/business/ielts/student/jumpIeltsQuestionList.do"
            },
        )
        page = ctx.new_page()
        page.set_default_timeout(45000)

        for name, ss, ty, supported in SECTIONS:
            if not supported:
                print(f"{name:<22} 不同模块（不走报告页接口），暂不计入")
                continue
            ids, note = probe(page, ss, ty)
            left = [i for i in ids if i not in have]
            total_all += len(ids)
            total_left += len(left)
            rows.append((name, ss, ty, len(ids), len(ids) - len(left), len(left), note))
            plan[name] = {"sSubjects": ss, "type": ty, "sIds": left}
            print(f"{name:<22} 总数 {len(ids):>4} | 已有 {len(ids)-len(left):>4} | 待爬 {len(left):>4} | {note}")

        browser.close()

    print("\n" + "=" * 70)
    print(f"合计：可抓 {total_all} 篇，已有 {total_all - total_left} 篇，待爬 {total_left} 篇")
    print("=" * 70)

    (OUT / "remaining_plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"待爬清单已写入：{OUT / 'remaining_plan.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
