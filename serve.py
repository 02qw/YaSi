#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dist 版静态服务器：自动选端口并打开浏览器。"""
import http.server
import socketserver
import webbrowser
import os
import socket

os.chdir(os.path.dirname(os.path.abspath(__file__)))
PORT = 8765
for p in range(8765, 8796):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", p)) != 0:
            PORT = p
            break

Handler = http.server.SimpleHTTPRequestHandler
with socketserver.TCPServer(("127.0.0.1", PORT), Handler) as httpd:
    url = f"http://127.0.0.1:{PORT}/"
    print("本地题库已启动：", url)
    print("关闭本窗口即可停止服务。")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    httpd.serve_forever()
