#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用已登录的浏览器会话，抓取「已渲染」的报告页 DOM，做成可离线打开的静态快照。

产物：
    snap/<sId>.html     页面 DOM（保留站点原始结构/类名）
    snap/assets/*       本地化后的 CSS、图片、字体
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from playwright.sync_api import sync_playwright

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE = "https://ielts.itongzhuo.com"
REF = BASE + "/business/ielts/student/jumpIeltsQuestionList.do?sSubjects=0&type=20&aiType=0"
OUT = Path("out")
SNAP = Path("snap")
ASSETS = SNAP / "assets"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"

SESSION = requests.Session()
SESSION.headers["User-Agent"] = UA
CACHE: dict[str, str] = {}          # url -> 本地相对路径
BY_NAME: dict[str, str] = {}        # 文件名 -> url


def fetch(url: str) -> str | None:
    """下载到 snap/assets，返回相对路径。同名不同源时加哈希前缀。"""
    if url in CACHE:
        return CACHE[url]
    path = urlparse(url).path
    name = re.sub(r"[^\w.\-]", "_", path.rsplit("/", 1)[-1]) or hashlib.md5(url.encode()).hexdigest()[:8]
    if not re.search(r"\.[A-Za-z0-9]{2,5}$", name):
        name += ".bin"
    if name in BY_NAME and BY_NAME[name] != url:
        name = hashlib.md5(url.encode()).hexdigest()[:6] + "_" + name
    BY_NAME[name] = url
    ASSETS.mkdir(parents=True, exist_ok=True)
    target = ASSETS / name
    try:
        if not target.exists() or target.stat().st_size == 0:
            r = SESSION.get(url, timeout=40)
            if not r.ok or not r.content:
                return None
            target.write_bytes(r.content)
    except requests.RequestException:
        return None
    CACHE[url] = f"assets/{name}"
    return CACHE[url]


def localize(html: str, page_url: str) -> str:
    # 1) 样式表
    def repl_link(m: re.Match) -> str:
        tag = m.group(0)
        if "stylesheet" not in tag.lower():
            return tag
        url = urljoin(page_url, m.group(1))
        rel = fetch(url)
        return tag.replace(m.group(1), rel) if rel else ""

    html = re.sub(r'<link[^>]+href="([^"]+)"[^>]*>', repl_link, html, flags=re.I)

    # 2) 脚本全部去掉
    html = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S | re.I)

    # 3) 图片 / 字体
    def repl_src(m: re.Match) -> str:
        raw = m.group(2)
        if raw.startswith("data:"):
            return m.group(0)
        rel = fetch(urljoin(page_url, raw))
        return m.group(0).replace(raw, rel) if rel else m.group(0)

    html = re.sub(r'<(img|source)[^>]+src="([^"]+)"', repl_src, html, flags=re.I)

    # 4) 样式表里的 url(...) —— 用该 css 自身的 URL 作为基准
    for css_path, url in [(rel, u) for u, rel in CACHE.items() if rel.endswith(".css")]:
        full = SNAP / css_path
        try:
            text = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        def repl_url(m: re.Match, base: str = url) -> str:
            raw = m.group(1).strip("'\"")
            if raw.startswith(("data:", "#", "http://", "https://")):
                return m.group(0) if raw.startswith("data:") else (
                    f"url('{fetch(raw)}')" if raw.startswith("http") and fetch(raw) else m.group(0)
                )
            rel = fetch(urljoin(base, raw))
            return f"url('{rel}')" if rel else m.group(0)

        new = re.sub(r"url\(([^)]+)\)", repl_url, text)
        if new != text:
            full.write_text(new, encoding="utf-8")

    return html


def sid_list() -> list[str]:
    ids = []
    for m in sorted(OUT.glob("*/meta.json")):
        try:
            ids.append(str(json.loads(m.read_text(encoding="utf-8"))["sId"]))
        except Exception:
            continue
    return ids


def main() -> int:
    SNAP.mkdir(exist_ok=True)
    ids = sid_list()
    if len(sys.argv) > 1 and sys.argv[1] != "all":
        ids = sys.argv[1].split(",")
    print("待抓快照：", len(ids), "页")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(
            locale="zh-CN",
            viewport={"width": 1440, "height": 900},
            storage_state=str(OUT / "auth_state.json"),
            extra_http_headers={"Referer": REF},
        )
        page = ctx.new_page()
        page.set_default_timeout(45000)
        for i, sid in enumerate(ids, 1):
            url = (
                f"{BASE}/business/ielts/student/jumpSingleReport.do"
                f"?sSubjects=0&sId={sid}&type=20&reportType=1"
            )
            print(f"[{i}/{len(ids)}] {sid}", flush=True)
            page.goto(url, wait_until="networkidle")
            page.wait_for_timeout(2200)
            for label in ("答案解析", "答 案 解 析"):
                try:
                    el = page.get_by_text(label, exact=False).first
                    if el.count():
                        el.click()
                        page.wait_for_timeout(1500)
                        break
                except Exception:
                    pass
            html = page.content()
            html = localize(html, url)
            (SNAP / f"{sid}.raw.html").write_text(html, encoding="utf-8")
            print(f"    {len(html) // 1024} KB", flush=True)
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
