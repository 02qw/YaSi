#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在本地启动机经题库站点：http://127.0.0.1:8765

用法：
    python serve.py            # 启动并自动打开浏览器
    python serve.py --port 9000
    python serve.py --no-open  # 不自动开浏览器
"""

from __future__ import annotations

import argparse
import functools
import http.server
import os
import re
import socketserver
import sys
import threading
import webbrowser
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent
# 优先用「原页结构」快照站点 snap/，没有时退回自建站点 site/
SITE = ROOT / "snap" if (ROOT / "snap" / "index.html").exists() else ROOT / "site"


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt: str, *args) -> None:  # 静默访问日志
        pass

    def send_media(self) -> None:
        """给 mp3 之类的大文件补上 Range 支持，保证进度条可拖动。"""
        path = self.translate_path(self.path)
        if not os.path.isfile(path):
            self.send_error(404)
            return
        size = os.path.getsize(path)
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), size - 1)
        if start > end:
            self.send_error(416)
            return
        length = end - start + 1
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                chunk = f.read(min(65536, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    break
                left -= len(chunk)

    def do_GET(self) -> None:
        path = self.translate_path(self.path)
        if path.lower().endswith((".mp3", ".m4a", ".mp4")) or "Range" in self.headers:
            self.send_media()
            return
        super().do_GET()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> int:
    ap = argparse.ArgumentParser(description="本地机经题库静态服务器")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()

    if not (SITE / "index.html").exists():
        print("缺少站点文件，请先运行：python capture_snap.py all && python build_site.py && python enrich_snap.py")
        return 1

    handler = functools.partial(Handler, directory=str(SITE))
    url = f"http://127.0.0.1:{args.port}/"
    with Server(("127.0.0.1", args.port), handler) as httpd:
        print(f"机经题库已启动：{url}")
        print(f"站点目录：{SITE}")
        print("按 Ctrl+C 停止。")
        if not args.no_open:
            threading.Timer(0.8, lambda: webbrowser.open(url)).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n已停止。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
