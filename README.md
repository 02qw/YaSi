# 雅思听力机经 · 轻量版（lite）

这是「轻量传输版」独立分支，**不含离线音频**，体积约 52 MB（解压后）/ 16.5 MB（zip）。

完整版（含音频、抓取脚本、原始快照）在 `main` 分支。

## 如何获取（建议浅克隆）

```bash
git clone -b lite --depth 1 https://github.com/02qw/YaSi.git
```

⚠️ 注意：直接 `git clone -b lite`（不带 `--depth 1`）会连同整个仓库历史一起下载
（约 685 MB，主要是历史音频对象）；只要轻量包请务必加 `--depth 1`（约 50 MB）。

## 启动

- Windows：双击 `一键启动.bat`
- macOS：双击 `一键启动.command`
- 或命令行：`python serve.py`

启动后会自动选择空闲端口（从 8765 开始）并打开浏览器。

## 包含内容

- 252 篇听力机经详情页（题目、答案速查、AI 答案与理由、听力原文、译文）
- 笔记本 + 抽背模式（支持选择题字母作答、配对题填字母、AI 答案判分）
- `library/` 抽背数据、`library_index.json` 索引
- 地图/题目图片（已保清晰压缩）
- 轻量版音频降级：播放器显示「当前为轻量版，不含离线音频」，不影响做题与抽背

## 不包含

- `assets/audio/` 离线音频（约 796 MB）
- 原始快照 `*.raw.html`、`site/`、`out/`、`gen*/`、截图与构建脚本
- Noto Sans 字体（改用系统无衬线字体）

## 生成方式

完整版仓库 `main` 分支下：

```bash
python pack_dist.py --mode lite     # 生成 dist/ 与 dist_lite.zip
```

本分支内容即 `dist/` 的内容。
