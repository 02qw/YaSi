# 同桌英语听力机经 · 本地题库

把 `ielts.itongzhuo.com` 的「机经真题答案解析」页面搬到本地：**页面结构 1:1 还原**，
离线可开，带听力原文（英/中）、原文推断答案、原声音频和 252 篇目录。

入口：**http://127.0.0.1:8765/**

## 轻量版（`lite` 分支）

仓库另有一个独立的 `lite` 分支，只含可运行站点（252 篇页面 + 抽背数据 + 图片，**不含离线音频**），
解压后约 52 MB / zip 约 16.5 MB：

```bash
# 只拿轻量版（务必带 --depth 1，见下方注意事项）
git clone -b lite --depth 1 https://github.com/02qw/YaSi.git
cd YaSi
# Windows 双击 一键启动.bat；macOS 双击 一键启动.command
```

⚠️ 注意事项：

- `lite` 分支不含 `assets/audio/`，播放器会显示「当前为轻量版，不含离线音频」，做题与抽背功能不受影响；
- **直接 `git clone -b lite`（不带 `--depth 1`）仍会下载整个仓库的历史对象（约 685 MB，主要是历史音频），
  想只拿轻量包务必加 `--depth 1`**；
- 完整版（含音频、抓取/构建脚本、原始快照）在 `main` 分支；
- 打包脚本 `pack_dist.py` 可重新生成 `dist/` 与 `dist_<mode>.zip`：

```bash
python pack_dist.py --mode lite                  # 轻量包
python pack_dist.py --mode full                  # 全量（需 ffmpeg）
python pack_dist.py --sample-audio 3322          # 单首试听转码
```

---

## 1. 快速开始

```bash
# 启动（Windows 也可以直接双击 启动题库.bat）
python serve.py
```

浏览器会自动打开 `http://127.0.0.1:8765/`。站点只有两层：

- **主页**：搜索（编号/名称/场景）、Part 1–4 筛选、24 张卡片；
- **详情页**：顶部一条本地导航（标题、Section、上一篇/下一篇/目录/打印），左边题纸，右边答案解析；
  原站的顶栏导航、面包屑、右侧竖排按钮都已去掉，只保留我们真正有的内容。

---

## 2. 这个站点和线上是什么关系

不是重新排版的仿站，而是**用已登录浏览器抓下来的真实页面快照**：

| 组成部分 | 来源 |
|---|---|
| 顶栏、面包屑、左侧题纸、右栏竖排按钮 | 站点原始 DOM（快照保留） |
| 版式、配色、字号、间距 | 站点原始 CSS（已下载到 `snap/assets/`） |
| 听力原文 | 站点接口 `queryMockListenList.do`（快照时已渲染进 DOM） |
| 答案速查 | 从原文 `(Q31)` 标注处推导（见第 6 节） |
| 音频 | 每篇听力原声，已下载到本地 `snap/assets/audio/` |
| 折叠 | 右栏三根标题栏都可点击折叠；默认只展开「精简解析」，另外两块收起，折叠后空间让给其他板块 |
| 定位 | 点左侧题目里的空，右侧答案行、原文句、精简解析里的红字同时高亮并滚到可视区；已折叠的板块不会自动展开 |
| 原文答案高亮 | 「听力原文」里把该题答案词用黄色标出（英文原文 + 中文译文里都标），一眼能看到答案位置 |
| 精简解析 | 本地原创：把原文改写成连贯的中文叙述，答案用红色标出并紧跟英文原词 |
| 超级精简解析 | 每篇 40–80 字一句话概括，默认折叠，几秒读懂这段录音讲什么 |
| 逐题翻译 | 左侧每道填空题末尾有「译」按钮，默认折叠；展开显示「答案已填入的整句英文 + 整句中文翻译」，答案中文红色高亮；表格/长文本题型显示整段译文（可滚动） |

原始页面是 Vue 应用的，脚本一旦缺失页面会空白。所以快照流程是：
用浏览器**把页面渲染完**（点开答案解析）→ 取 `page.content()` → 去掉脚本、本地化所有资源 →
再向页面注入一小段本地 JS，负责标签切换、音频播放、答案跳转和上一篇/下一篇导航。

---

## 3. 目录结构

```
ielts_crawler.py    爬虫：登录 → 抓报告页 HTML/原文 JSON → 存 out/
browser_login.py    用系统 Chrome 登录一次，生成 out/auth_state.json
capture_snap.py     抓「渲染后」的页面快照 → snap/<sId>.html + snap/assets/
build_site.py       解析 out/ → site/data.json（题目、原文、答案推导）
dl_audio.py         下载全部听力音频 → snap/assets/audio/
enrich_snap.py      给快照注入答案表/原文/精简解析/播放器/导航 + 生成 snap/index.html
validate_analysis.py 校验 analysis/*.json 的答案标记是否与抓取答案一一对应
build_index.py      out/ → out/INDEX.md（Markdown 目录）
count_remaining.py  统计各板块总量 / 已抓 / 待爬，输出 out/remaining_plan.json
crawl_batch.py      批量抓剩余条目（听力/阅读）：练题页建记录 → 报告页 → 渲染快照
serve.py            本地静态服务器（默认 8765，自动开浏览器）
启动题库.bat         双击启动
重建网站.bat         一键：capture → build → enrich

snap/               本地站点（serve.py 优先服务这个目录，约 900MB，含音频）
  index.html        主页：搜索 + Part 筛选 + 24 张卡片
  <sId>.html        详情页：左侧题目 + 右栏答案解析（三块折叠）
  <sId>.raw.html    原始渲染快照（enrich 的输入，不会被改写）
  assets/           CSS、图片、字体、app.css、app.js、audio/*.mp3
analysis/           精简解析数据：_in/<sId>.json 是输入，<sId>.json 是成品
gen/                逐题中文词条 + 一句话摘要：<sId>.json（terms / summary），_in3 是压缩输入
gen2/               逐题「题目+答案」英文句与中文翻译：<sId>.json（items：n/en/zh/ans_zh），_in 是抽取结果
site/               中间数据（data.json 供 enrich 使用）
out/                爬虫原始产物：report.html / report.md / transcript.json / meta.json
```

---

## 4. 为什么要这么抓（三个门槛）

| 门槛 | 现象 | 处理 |
|---|---|---|
| 必须登录 | 返回 JS 跳回登录页 | 浏览器会话 `out/auth_state.json` |
| 必须带 Referer | 地址栏直开显示“页面无法访问”（7KB 错误页） | 请求头带机经列表页 URL |
| 必须有练习记录 | 没练过的机经，报告页不存在 | 先打开练题页建立记录（`--prime`） |

---

## 5. 爬虫用法

```bash
# 登录（二选一）
python browser_login.py 手机号 密码
python ielts_crawler.py --user 手机号 --password 密码 --s-ids 3322

# 单页 / 批量 / 全部
python ielts_crawler.py
python ielts_crawler.py --s-ids 3322-3341 --prime
python ielts_crawler.py --all --prime --delay 1.2

# 目录
python build_index.py
```

> `--prime` 会先打开练题页建立练习记录，**账号里会多一条“练习中、0 分”的记录**；
> 只抓已经练过的条目则不用加。

---

## 6. 精简解析（本地原创）

右栏第三块「精简解析」不是站点内容，是我们自己做的：

- 把该篇听力原文**改写成 3~6 段连贯的中文叙述**（讲故事/科普口吻），不是逐句直译；
- 原文里每个填空的答案，在中文里用**红色标出**，紧跟一个括号标注英文原词，
  例如：`…被用在 运输（transport） 业里的腺体分泌物…`；
- 数据在 `analysis/<sId>.json`，格式：

```json
{"sId": "3322", "title": "海狸重返英国",
 "paras": ["…被用在[[运输|transport]]业里…"]}
```

`[[中文|英文]]` 由 `enrich_snap.py` 渲染成红字 + 括号。写完后跑一次：

```bash
python validate_analysis.py   # 校验每条答案都标了、没有多标/漏标
python enrich_snap.py         # 重新注入页面
```

首批 24 篇已生成并通过校验（共 195 条标记；其余 228 篇在页面上显示「待生成」，数据都已就绪）。

---

## 7. 关于答案和解析（重要）

- 页面上的「正确答案 / 我的答案 / 对错」和「解析」是**题库 VIP** 内容，服务端按会员权限下发；
  当前账号没有权限，页面里这些格子本来就是空的。**脚本不会绕过权限去取。**
- 本地站点的「答案速查」是从**你账号能看到的听力原文**里 `(Q31)` 这类标注位置推导的：
  标注前的那个词就是该题答案（例：`played a key role in transport(Q31) industries` → `transport`）。
  - 全站 **1,564 条**带定位句的答案（其中首批 24 篇 195 条）；
  - 纯选择题（37 题，如 1416 的 Q11–14）原文没有标注答案词，表里标「选择题」，只给定位句；
  - 页面顶部已注明：以官方答案表为准。
- 如果账号开通题库 VIP，重新跑 `ielts_crawler.py` 再重建快照，
  页面右栏会把线上真实答案表原样带下来。

---

## 8. 重建网站

线上内容更新后，按顺序：

```bash
python capture_snap.py all     # 需要有效会话；24 页约 10 分钟
python build_site.py
python dl_audio.py             # 可选，音频没变可跳过
python enrich_snap.py
```

或直接双击 `重建网站.bat`（音频需单独跑 `dl_audio.py`）。

---

## 9. 已知限制

1. 快照是**静态**的：不能做题、不能提交、不能看 AI 错题复盘；
2. 原站头部导航（学习中心等）保留外观，但链接已失效化，避免误跳线上；
3. 会话过期后 `capture_snap.py` 会抓到登录页，先跑 `browser_login.py`；
4. 站点改版会导致快照结构变化，重跑 capture + enrich 即可；
5. 音频约 796MB，整个 `snap/` 约 900MB。

---

## 10. 合规提示

仅用于个人备考存档。机经题目、原文、音频与解析的版权归珠海同桌教育科技有限公司所有，
不要公开转载、二次分发或商用；抓取时保持低频率。

## 笔记本与抽背模式

- 入口：主页右上「📒 笔记本」；详情页顶栏「加入笔记本」。
- 数据：全部存浏览器 `localStorage`（键 `ielts_nb_v1`），支持导出/导入备份。
- 页面：`snap/notebook.html`（列表 / 详情 / 抽背三视图）+ `assets/notebook.js`、`notebook.css`、`nb-store.js`。
- 题库：`snap/library_index.json`（252 篇元信息，搜索用）+ `snap/library/<sid>.json`（单篇骨架/答案/原文/翻译，抽背时按需加载）。
- 生成：`python build_library.py`（DOM 剪枝生成题干骨架，保留表头与含空位的整行 <tr>、选择题/配对题选项、地图图片）。
- 题型与判分：`answer_kinds.py` 区分填空题 / 选择题 / 配对题；只有填空题参与抽背判分。
  选择题在答案速查显示「暂无官方答案（题库未收录）」，配对题显示「官方字母答案未收录｜原文定位词: …」，
  若将来补入 `aiAnswer` 字段会优先展示并标 AI 徽标。
- `library_index.json` 的 `gradableCount` = 该篇可判分填空题数；默认抽背跳过 `gradableCount=0` 的篇目，
  笔记本列表右上角「允许无可判分篇目」可放开。

## AI 补全选择题 / 配对题答案（第二阶段）

- 脚本：`enrich_ai_answers.py`，读取 `AI_BASE_URL / AI_API_KEY / AI_MODEL`（默认 DeepSeek `deepseek-chat`），
  整篇一次请求，返回结构化 JSON（答案字母、evidence、reason_zh、q_zh、opts_zh、confidence）。
- 结果写入 `site/ai_enrichment.json`（按 sid 增量，断点续传；`--sids 2624,3204` 可指定重跑，`--dry-run` 只写 `out/ai_dryrun.json`）。
- 校验：字母必须在该题合法选项内、evidence 必须能在 transcript 中匹配、opts_zh 必须覆盖全部选项；失败重试 1 次，仍失败记入 `out/ai_enrich_failed.json`。
- 地图/图片题（`Label the map/plan/diagram` 或含 `<img>`）标记 `needs_vision` 跳过，纯文本模型不猜字母。
- 详情页/抽背页优先展示 `AI 答案`（带 AI 徽标、原文依据、中文理由）；AI 答案计入抽背可判分题数。
- 抽背作答：选择题点字母芯片或输入字母；配对题在空位填字母；多选忽略顺序、逗号与空格。
- 批量命令：`python enrich_ai_answers.py --all` → `python build_library.py` → `python enrich_snap.py`。
