#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把站点打包成可独立运行的轻量传输包。

用法：
  python pack_dist.py --mode lite
  python pack_dist.py --mode full                 # 需要 ffmpeg，音频转 32k 单声道
  python pack_dist.py --mode full --bitrate 48k
  python pack_dist.py --mode full --no-transcode  # 原样拷贝音频
  python pack_dist.py --sample-audio 3322         # 只转一首试听，输出到 .audio_cache/

输出：
  dist/                可运行目录
  dist_<mode>.zip      压缩包
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(".").resolve()
SNAP = ROOT / "snap"
DIST = ROOT / "dist"
CACHE = ROOT / ".audio_cache"

ASSET_RE = re.compile(r'(?:src|href)="(assets/[^"]+)"')
CSS_URL_RE = re.compile(r'url\(\s*[\'"]?([^\'")]+)')
JS_ASSET_RE = re.compile(r'[\'"](assets/[\w./\-]+)[\'"]')
QIMG_RE = re.compile(r"assets/([0-9a-f]{32}\.png)")

LITE_JS = r"""
/* ===== 轻量版：无离线音频时的优雅降级 ===== */
(function () {
  if (window.__LITE_AUDIO__) return;
  window.__LITE_AUDIO__ = true;
  function tip(a) {
    var box = a.closest ? (a.closest('.local-audio') || a.closest('.card') || a.parentElement) : a.parentElement;
    if (!box || box.querySelector('.lite-audio-tip')) return;
    var d = document.createElement('div');
    d.className = 'lite-audio-tip';
    d.textContent = '当前为轻量版，不含离线音频';
    box.innerHTML = '';
    box.appendChild(d);
  }
  document.addEventListener('error', function (e) {
    var t = e.target;
    if (t && t.tagName === 'AUDIO') tip(t);
  }, true);
  document.addEventListener('DOMContentLoaded', function () {
    Array.prototype.forEach.call(document.querySelectorAll('audio'), function (a) {
      a.addEventListener('error', function () { tip(a); }, true);
      try { a.load(); } catch (err) {}
    });
  });
})();
"""


def human(n: float) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.1f} {u}" if u != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} GB"


def collect_assets() -> tuple[set[str], set[str]]:
    """返回（需要拷贝的资源相对路径集合, 题目图片文件名集合）。"""
    refs: set[str] = set()

    def add(ref: str, base: str = "") -> None:
        ref = ref.split("?")[0].split("#")[0].strip()
        if not ref or ref.startswith(("http:", "https:", "data:", "javascript:", "about:")):
            return
        if base:
            ref = os.path.normpath(os.path.join(base, ref)).replace("\\", "/")
        if ref.startswith("assets/assets/"):
            ref = "assets/" + ref[len("assets/assets/"):]
        if ref.startswith("assets/") and ".." not in ref:
            refs.add(ref)

    for html in list(SNAP.glob("*.html")):
        try:
            text = html.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in ASSET_RE.finditer(text):
            add(m.group(1))
        for m in JS_ASSET_RE.finditer(text):
            add(m.group(1))

    for css in (SNAP / "assets").glob("*.css"):
        try:
            text = css.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in CSS_URL_RE.finditer(text):
            add(m.group(1), "assets")

    for js in (SNAP / "assets").glob("*.js"):
        try:
            text = js.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in JS_ASSET_RE.finditer(text):
            add(m.group(1))

    question_images: set[str] = set()
    for lib in (SNAP / "library").glob("*.json"):
        try:
            text = lib.read_text(encoding="utf-8")
        except OSError:
            continue
        for m in QIMG_RE.finditer(text):
            question_images.add(m.group(1))
            refs.add("assets/" + m.group(1))

    # 必带的前端文件
    for name in (
        "app.css", "app.js", "notebook.css", "notebook.js", "nb-store.js",
    ):
        refs.add("assets/" + name)

    refs = {r for r in refs if not r.endswith(".mp3")}
    refs = {r for r in refs if "NotoSansHans-Regular.otf" not in r}
    return refs, question_images


def copy_assets(refs: set[str]) -> tuple[int, list[str]]:
    copied = 0
    missing = []
    for rel in sorted(refs):
        src = SNAP / rel
        if not src.exists():
            missing.append(rel)
            continue
        dst = DIST / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1
    return copied, missing


def strip_fonts() -> None:
    """去掉引用 NotoSansHans 的 @font-face，避免缺字体时报 404。"""
    pattern = re.compile(r"@font-face\s*\{[^}]*NotoSansHans[^}]*\}", re.I | re.S)
    for css in (DIST / "assets").glob("*.css"):
        try:
            text = css.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        new = pattern.sub("", text)
        if new != text:
            css.write_text(new, encoding="utf-8")


def compress_images(names: set[str]) -> tuple[int, int]:
    """压缩 dist 里的图片（题目图保持清晰；UI 图适度量化）。"""
    import io
    from PIL import Image

    before = after = 0
    targets = [DIST / "assets" / n for n in names]
    targets += [p for p in (DIST / "assets").glob("*.png") if p not in targets]
    targets += list((DIST / "assets").glob("*.jpg"))

    for p in sorted(set(targets)):
        if not p.exists() or p.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            continue
        before += p.stat().st_size
        try:
            im = Image.open(p)
            im.load()
        except Exception:
            after += p.stat().st_size
            continue
        best = p.read_bytes()
        fmt = "JPEG" if p.suffix.lower() in (".jpg", ".jpeg") else "PNG"
        if fmt == "JPEG":
            try:
                buf = io.BytesIO()
                im.convert("RGB").save(buf, format="JPEG", quality=82, optimize=True)
                if buf.tell() < len(best):
                    best = buf.getvalue()
            except Exception:
                pass
        else:
            try:
                buf = io.BytesIO()
                im.save(buf, format="PNG", optimize=True)
                if buf.tell() < len(best):
                    best = buf.getvalue()
            except Exception:
                pass
            try:
                if im.mode in ("RGBA", "LA"):
                    q = im.convert("RGBA").quantize(colors=256, method=Image.Quantize.FASTOCTREE)
                else:
                    q = im.convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
                buf = io.BytesIO()
                q.save(buf, format="PNG", optimize=True)
                if buf.tell() < len(best):
                    best = buf.getvalue()
            except Exception:
                pass
        p.write_bytes(best)
        after += p.stat().st_size
    return before, after


def ffmpeg_missing_message() -> str:
    return (
        "未检测到 ffmpeg。\n"
        "  Windows: winget install Gyan.FFmpeg\n"
        "  macOS  : brew install ffmpeg\n"
        "安装后重试；若只想原样拷贝音频，可加 --no-transcode。"
    )


def transcode_audio(bitrate: str, no_transcode: bool) -> tuple[int, int]:
    src_dir = SNAP / "assets" / "audio"
    out_dir = DIST / "assets" / "audio"
    if not src_dir.exists():
        return 0, 0
    out_dir.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    total_in = total_out = 0
    files = sorted(src_dir.glob("*.mp3"))
    for i, src in enumerate(files, 1):
        total_in += src.stat().st_size
        dst = out_dir / src.name
        if no_transcode:
            shutil.copy2(src, dst)
            total_out += dst.stat().st_size
            continue
        cache = CACHE / f"{src.stem}-{bitrate}.mp3"
        if not cache.exists() or cache.stat().st_mtime < src.stat().st_mtime:
            cmd = [
                "ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
                "-ac", "1", "-ar", "24000", "-b:a", bitrate, str(cache),
            ]
            subprocess.run(cmd, check=True)
        shutil.copy2(cache, dst)
        total_out += dst.stat().st_size
        if i % 20 == 0:
            print(f"  音频 {i}/{len(files)} …")
    return total_in, total_out


def write_lite_js() -> None:
    for name in ("app.js", "notebook.js"):
        p = DIST / "assets" / name
        if p.exists():
            p.write_text(p.read_text(encoding="utf-8") + "\n" + LITE_JS, encoding="utf-8")


def write_serve() -> None:
    code = '''#!/usr/bin/env python3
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
'''
    (DIST / "serve.py").write_text(code, encoding="utf-8")


def write_launchers() -> None:
    bat = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "cd /d \"%~dp0\"\r\n"
        "where python >nul 2>nul\r\n"
        "if errorlevel 1 (\r\n"
        "  echo 未找到 Python，请先安装 Python 3 并勾选 Add to PATH。\r\n"
        "  pause\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
        "python serve.py\r\n"
        "pause\r\n"
    )
    (DIST / "一键启动.bat").write_bytes(bat.encode("utf-8"))

    sh = (
        "#!/bin/bash\n"
        "cd \"$(dirname \"$0\")\"\n"
        "if command -v python3 >/dev/null 2>&1; then\n"
        "  python3 serve.py\n"
        "else\n"
        "  python serve.py\n"
        "fi\n"
    )
    cmd = DIST / "一键启动.command"
    cmd.write_text(sh, encoding="utf-8")
    try:
        os.chmod(cmd, 0o755)
    except OSError:
        pass


def make_zip(mode: str) -> Path:
    zpath = ROOT / f"dist_{mode}.zip"
    if zpath.exists():
        zpath.unlink()
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(DIST.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(DIST).as_posix()
            info = zipfile.ZipInfo(rel)
            info.external_attr = (0o755 if p.suffix in (".command", ".bat", ".py") else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, p.read_bytes())
    return zpath


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["lite", "full"], default="lite")
    ap.add_argument("--bitrate", default="32k")
    ap.add_argument("--no-transcode", action="store_true")
    ap.add_argument("--sample-audio", default="")
    args = ap.parse_args()

    if args.sample_audio:
        src = SNAP / "assets" / "audio" / f"{args.sample_audio}.mp3"
        if not src.exists():
            print("找不到音频：", src)
            return 1
        if not shutil.which("ffmpeg"):
            print(ffmpeg_missing_message())
            return 1
        CACHE.mkdir(exist_ok=True)
        out = CACHE / f"{src.stem}-{args.bitrate}.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
             "-ac", "1", "-ar", "24000", "-b:a", args.bitrate, str(out)],
            check=True,
        )
        print(f"试听样本：{out}\n原文件 {human(src.stat().st_size)} → 转码 {human(out.stat().st_size)}")
        return 0

    if args.mode == "full" and not args.no_transcode and not shutil.which("ffmpeg"):
        print(ffmpeg_missing_message())
        return 1

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)

    # 1) 页面与数据
    for p in sorted(SNAP.glob("*.html")):
        if p.name.endswith(".raw.html"):
            continue
        shutil.copy2(p, DIST / p.name)
    shutil.copy2(SNAP / "library_index.json", DIST / "library_index.json")
    (DIST / "library").mkdir()
    for p in (SNAP / "library").glob("*.json"):
        shutil.copy2(p, DIST / "library" / p.name)

    # 2) 静态资源
    refs, qimgs = collect_assets()
    copied, missing = copy_assets(refs)
    strip_fonts()

    # 3) 图片压缩
    img_before, img_after = compress_images(qimgs)

    # 4) 音频
    if args.mode == "full":
        a_in, a_out = transcode_audio(args.bitrate, args.no_transcode)
    else:
        a_in = a_out = 0
        write_lite_js()

    # 5) 运行入口
    write_serve()
    write_launchers()

    # 6) 统计
    dist_size = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file())
    zpath = make_zip(args.mode)
    zip_size = zpath.stat().st_size

    print("\n" + "=" * 60)
    print(f"打包完成：mode={args.mode}  bitrate={args.bitrate}")
    print(f"  dist 目录      {human(dist_size)}  ({sum(1 for p in DIST.rglob('*') if p.is_file())} 文件)")
    if args.mode == "full":
        print(f"  音频           {human(a_in)} → {human(a_out)}")
    print(f"  图片压缩       {human(img_before)} → {human(img_after)}")
    print(f"  参考资源       {copied} 个" + (f"，缺失 {len(missing)} 个" if missing else ""))
    print(f"  zip            {human(zip_size)}  {zpath.name}")
    print("=" * 60)
    if missing:
        print("缺失资源：", ", ".join(missing[:10]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
