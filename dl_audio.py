#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把每篇机经的听力音频下载到 snap/assets/audio/<sId>.mp3（离线播放用）。"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SNAP = Path("snap")
AUDIO = SNAP / "assets" / "audio"
DATA = Path("site/data.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"


def download(item: dict) -> tuple[str, str]:
    sid, url = item["sId"], item.get("audio") or ""
    if not url:
        return sid, "no-url"
    target = AUDIO / f"{sid}.mp3"
    if target.exists() and target.stat().st_size > 100_000:
        return sid, f"skip {target.stat().st_size // 1024}KB"
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=120, stream=True)
        if not r.ok:
            return sid, f"HTTP {r.status_code}"
        tmp = target.with_suffix(".part")
        size = 0
        with tmp.open("wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)
                size += len(chunk)
        tmp.rename(target)
        return sid, f"{size // 1024}KB"
    except requests.RequestException as e:
        return sid, f"ERR {e}"


def main() -> int:
    AUDIO.mkdir(parents=True, exist_ok=True)
    items = json.loads(DATA.read_text(encoding="utf-8"))["items"]
    print(f"下载 {len(items)} 个音频 …")
    with ThreadPoolExecutor(max_workers=4) as ex:
        for sid, msg in ex.map(download, items):
            print(f"  {sid}: {msg}", flush=True)
    total = sum(f.stat().st_size for f in AUDIO.glob("*.mp3"))
    print(f"完成，共 {total / 1024 / 1024:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
