#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""项目体积体检（只读，不修改任何文件）。"""

from __future__ import annotations

import os
import sys
from collections import defaultdict
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(".").resolve()
SKIP_DIRS = {".git"}  # 仅用于二级细分时避免重复遍历，统计仍会单独列出


def size_of(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    total = 0
    for dirpath, dirnames, filenames in os.walk(path):
        dirnames[:] = [d for d in dirnames if not Path(dirpath, d).is_symlink()]
        for f in filenames:
            p = Path(dirpath, f)
            try:
                if p.is_file():
                    total += p.stat().st_size
            except OSError:
                pass
    return total


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} GB"


def main() -> int:
    # 一级目录
    top = []
    for p in sorted(ROOT.iterdir(), key=lambda x: x.name.lower()):
        if p.name.startswith(".") and p.name not in (".git", ".venv", ".venv-win"):
            continue
        if p.is_file():
            top.append((p.name, p.stat().st_size, "file"))
        else:
            top.append((p.name + "/", size_of(p), "dir"))
    top.sort(key=lambda x: -x[1])

    print("=" * 74)
    print("一、一级目录/文件体积")
    print("=" * 74)
    total = 0
    for name, s, kind in top:
        total += s
        print(f"  {name:28s} {human(s):>12s}")
    print(f"  {'合计':28s} {human(total):>12s}")

    # 二级目录（对最大的几个目录细分）
    print()
    print("=" * 74)
    print("二、主要目录的二级细分")
    print("=" * 74)
    for name, s, kind in top:
        if kind != "dir":
            continue
        base = ROOT / name.rstrip("/")
        entries = []
        for p in base.iterdir():
            if p.is_dir():
                entries.append((p.name + "/", size_of(p)))
            else:
                entries.append((p.name, p.stat().st_size))
        entries.sort(key=lambda x: -x[1])
        if s < 20 * 1024 * 1024:  # 小于 20MB 的目录不再细分
            continue
        print(f"\n[{name}] 共 {human(s)}")
        for sub, ss in entries[:10]:
            print(f"    {sub:34s} {human(ss):>12s}")

    # 文件类型
    print()
    print("=" * 74)
    print("三、按文件类型统计")
    print("=" * 74)
    ext_stat = defaultdict(lambda: [0, 0])
    raw_html = [0, 0]
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for f in filenames:
            p = Path(dirpath, f)
            try:
                sz = p.stat().st_size
            except OSError:
                continue
            low = f.lower()
            if low.endswith(".raw.html"):
                raw_html[0] += 1
                raw_html[1] += sz
                continue
            ext = Path(low).suffix or "(无后缀)"
            ext_stat[ext][0] += 1
            ext_stat[ext][1] += sz
    rows = sorted(ext_stat.items(), key=lambda kv: -kv[1][1])[:20]
    print(f"  {'.raw.html（原始快照）':30s} {raw_html[0]:6d} 个 {human(raw_html[1]):>12s}")
    for ext, (cnt, sz) in rows:
        print(f"  {ext:30s} {cnt:6d} 个 {human(sz):>12s}")

    # Top 文件
    print()
    print("=" * 74)
    print("四、Top 10 最大文件")
    print("=" * 74)
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for f in filenames:
            p = Path(dirpath, f)
            try:
                files.append((p.stat().st_size, p.relative_to(ROOT).as_posix()))
            except OSError:
                pass
    files.sort(reverse=True)
    for sz, rel in files[:10]:
        print(f"  {human(sz):>12s}  {rel}")

    # Top 目录
    print()
    print("=" * 74)
    print("五、Top 10 最大子目录")
    print("=" * 74)
    dirs = defaultdict(int)
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for f in filenames:
            p = Path(dirpath, f)
            try:
                dirs[str(p.parent.relative_to(ROOT))] += p.stat().st_size
            except OSError:
                pass
    for d, sz in sorted(dirs.items(), key=lambda kv: -kv[1])[:10]:
        print(f"  {human(sz):>12s}  {d}/")

    # 分类估算
    print()
    print("=" * 74)
    print("六、运行必需 vs 开发/构建文件")
    print("=" * 74)

    def dir_size(rel: str) -> int:
        p = ROOT / rel
        return size_of(p) if p.exists() else 0

    snap = dir_size("snap")
    snap_audio = dir_size("snap/assets/audio")
    snap_lib = dir_size("snap/library")
    snap_assets_other = snap - snap_audio - dir_size("snap/library") - dir_size("snap/library_index.json")
    site = dir_size("site")
    out = dir_size("out")
    gen = dir_size("gen") + dir_size("gen2") + dir_size("gen3")
    analysis = dir_size("analysis")
    shots = dir_size("shots")
    git = dir_size(".git")

    print(f"  运行必需：snap/（页面+资源）      {human(snap)}")
    print(f"            ├─ 音频 mp3             {human(snap_audio)}")
    print(f"            ├─ library/ 抽背数据    {human(snap_lib)}")
    print(f"            └─ 其它页面/图片资源    {human(snap_assets_other)}")
    print(f"  仅构建/开发：site/data.json       {human(site)}")
    print(f"              out/ 抓取产物           {human(out)}")
    print(f"              gen*/ 生成中间件        {human(gen)}")
    print(f"              analysis/ 解析          {human(analysis)}")
    print(f"              shots/ 截图             {human(shots)}")
    print(f"              原始快照 .raw.html      {human(raw_html[1])}")
    print(f"              .git 仓库               {human(git)}")

    # 估算压缩音频体积（按 48kbps 单声道估算，需要时长；先用码率比近似）
    # 音频总量 / 原平均码率 * 48kbps；这里用 128kbps 立体声作为原码率假设
    est_audio_48 = snap_audio * 48 / 128 if snap_audio else 0
    full = snap_assets_other + snap_lib + est_audio_48 + 2 * 1024 * 1024
    lite = snap_assets_other + snap_lib + 2 * 1024 * 1024
    print()
    print(f"  理论瘦身（full：含 48k 单声道音频） ≈ {human(full)} + zip 余量")
    print(f"  理论瘦身（lite：无音频）            ≈ {human(lite)} + zip 余量")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
