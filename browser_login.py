#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用系统 Chrome + Playwright 登录同桌英语，保存会话；顺带抓取目标页 HTML。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from playwright.sync_api import sync_playwright

BASE = "https://ielts.itongzhuo.com"
LOGIN_PAGE = BASE + "/ielts_test/student/model/loginModel2.jsp?loginType=1"
TARGET = (
    BASE
    + "/business/ielts/student/jumpSingleReport.do"
    "?sSubjects=0&sId=3322&type=20&reportType=1"
)
USER = sys.argv[1] if len(sys.argv) > 1 else ""
PASS = sys.argv[2] if len(sys.argv) > 2 else ""
OUT = Path("out")


def main() -> int:
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        page.set_default_timeout(30000)

        print("打开登录页 …")
        page.goto(LOGIN_PAGE, wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        print("当前 URL:", page.url)

        has_form = page.evaluate("() => !!document.querySelector('#loginName')")
        print("登录表单存在:", has_form)
        if not has_form:
            page.screenshot(path=str(OUT / "debug_login.png"), full_page=False)
            print(page.inner_text("body")[:600])
            browser.close()
            return 3

        page.evaluate(
            """([u, pw]) => {
                const n = document.querySelector('#loginName');
                const k = document.querySelector('#loginPass');
                n.value = u; k.value = pw;
                n.dispatchEvent(new Event('input', {bubbles: true}));
                k.dispatchEvent(new Event('input', {bubbles: true}));
            }""",
            [USER, PASS],
        )
        ret = page.evaluate("() => { try { userValidaTions(); return 'called'; } catch(e) { return 'ERR: ' + e; } }")
        print("调用 userValidaTions():", ret)
        page.wait_for_timeout(7000)

        err = ""
        try:
            err = page.inner_text("#login_error")
        except Exception:
            pass
        print("login_error:", repr(err))
        print("当前 URL:", page.url)

        cookies = ctx.cookies()
        print("cookies:", [c["name"] for c in cookies])

        state = {"cookies": cookies, "origins": ctx.storage_state().get("origins", [])}
        (OUT / "auth_state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        print("已保存 out/auth_state.json")

        logged = page.evaluate("() => { try { return String(loginUserId || '') } catch(e) { return '' } }")
        print("loginUserId:", repr(logged))

        if not logged:
            page.screenshot(path=str(OUT / "debug_login.png"), full_page=False)
            print("登录未成功，页面片段：")
            print(page.inner_text("body")[:900])
            browser.close()
            return 4

        print("登录成功，抓取目标页 …")
        page.goto(TARGET, wait_until="networkidle")
        page.wait_for_timeout(3000)
        html = page.content()
        (OUT / "report_3322.html").write_text(html, encoding="utf-8")
        print("页面标题:", page.title())
        print("HTML 长度:", len(html))
        (OUT / "report_3322.txt").write_text(page.inner_text("body"), encoding="utf-8")
        page.screenshot(path=str(OUT / "report_3322.png"), full_page=True)
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
