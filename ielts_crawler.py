#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
同桌英语（ielts.itongzhuo.com）机经答案解析页抓取器
=====================================================

目标页面
--------
https://ielts.itongzhuo.com/business/ielts/student/jumpSingleReport.do
    ?sSubjects=0&sId=3322&type=20&reportType=1

三个关键点（缺一不可）
----------------------
1. 必须登录：未登录时服务端返回 JS 跳转到登录页。
2. 必须带 Referer：直接从地址栏打开会返回“页面无法访问”的错误页，
   带上机经列表页的 Referer 才能正常返回内容。
3. 必须已有练习记录：还没练过的机经，解析报告页不存在（同样是错误页）。
   批量抓取时加 --prime：先请求一次练题页建立记录，再抓报告页
   （代价：账号里会多出一条“练习中、0 分”的记录）。

页面正文由两部分组成
--------------------
* 服务端渲染：题干、SECTION、机经编号、场景等；
* 接口拉取：听力原文（英/中对照）来自
  /business/listen/stu/queryMockListenList.do?lId=<bindLId>

注意：题库 VIP 的“正确答案 / 答案解析”由会员权限控制，
本脚本只抓取当前账号有权看到的内容（页面 HTML 原样保存，便于日后对照）。

用法
----
# 1) 浏览器登录一次（可选，生成 out/auth_state.json）
python browser_login.py 手机号 密码

# 2) 抓单页
python ielts_crawler.py --url "https://ielts.itongzhuo.com/business/ielts/student/jumpSingleReport.do?sSubjects=0&sId=3322&type=20&reportType=1"

# 3) 批量（同 type 下一段 sId）
python ielts_crawler.py --s-ids 3322-3341 --type 20 --prime

# 4) 抓整个听力机经列表（252 篇）
python ielts_crawler.py --all --prime --delay 1.2

# 5) 直接账号密码登录（接口登录，失败时回退到 auth_state.json）
python ielts_crawler.py --user 手机号 --password 密码 --s-ids 3322-3331

输出
----
out/<sId>_<名称>/report.html    原始页面（可复查）
out/<sId>_<名称>/report.md      Markdown（题目 + 听力原文对照）
out/<sId>_<名称>/report.txt     纯文本
out/<sId>_<名称>/transcript.json 听力原文接口原始数据
out/<sId>_<名称>/meta.json      元信息
out/index.json                  批量结果索引
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import html2text
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE = "https://ielts.itongzhuo.com"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
LIST_REFERER = BASE + "/business/ielts/student/jumpIeltsQuestionList.do?sSubjects=0&type=20&aiType=0"
DEFAULT_URL = (
    BASE + "/business/ielts/student/jumpSingleReport.do"
    "?sSubjects=0&sId=3322&type=20&reportType=1"
)
OUT = Path("out")


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


# ---------------------------------------------------------------- 会话
def build_session(timeout: int = 30, retries: int = 3) -> requests.Session:
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": LIST_REFERER,
        }
    )
    retry = Retry(
        total=retries,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET", "POST"}),
    )
    ad = HTTPAdapter(max_retries=retry)
    s.mount("https://", ad)
    s.mount("http://", ad)
    s.timeout = timeout  # type: ignore[attr-defined]
    return s


def load_state_cookies(session: requests.Session, path: Path) -> bool:
    """把 Playwright 的 auth_state.json 里的 Cookie 注入 requests 会话。"""
    if not path.exists():
        return False
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    cookies = state.get("cookies") or []
    for c in cookies:
        session.cookies.set(
            c["name"], c["value"], domain=c.get("domain", ""), path=c.get("path", "/")
        )
    return bool(cookies)


def logged_in(html: str) -> bool:
    m = re.search(r'var\s+loginUserId\s*=\s*["\']([^"\']*)["\']', html)
    if m:
        return bool(m.group(1).strip())
    head = html[:1500]
    return not ("ielts_index.jsp" in head and "window.top.location" in head)


def api_login(session: requests.Session, user: str, password: str) -> bool:
    r = session.post(
        BASE + "/business/stu/checkRoleLogin.do",
        data={
            "loginName": user,
            "loginPass": password,
            "remFlag3": "0",
            "loginType": "1",
            "preUrl": "/business/ielts/student/stuIndex.do",
            "unionid": "",
        },
        timeout=getattr(session, "timeout", 30),
    )
    code = r.text.strip()
    log(f"接口登录返回：{code}")
    if code in {"1", "2", "3", "4", "5"}:
        probe = session.get(BASE + "/business/ielts/student/stuIndex.do", timeout=30)
        return logged_in(probe.text)
    return False


def ensure_auth(session: requests.Session, args) -> bool:
    r = session.get(BASE + "/business/ielts/student/stuIndex.do", timeout=args.timeout)
    if logged_in(r.text):
        log("会话有效。")
        return True
    if args.user and args.password:
        if api_login(session, args.user, args.password):
            log("接口登录成功。")
            return True
        log("接口登录失败，尝试使用 out/auth_state.json 的浏览器会话。")
        session.cookies.clear()
        if load_state_cookies(session, OUT / "auth_state.json"):
            r = session.get(BASE + "/business/ielts/student/stuIndex.do", timeout=args.timeout)
            if logged_in(r.text):
                log("已使用浏览器会话登录。")
                return True
    elif load_state_cookies(session, OUT / "auth_state.json"):
        r = session.get(BASE + "/business/ielts/student/stuIndex.do", timeout=args.timeout)
        if logged_in(r.text):
            log("已使用 out/auth_state.json 的会话登录。")
            return True
    log("未获得有效登录。先运行：python browser_login.py 手机号 密码")
    return False


# ---------------------------------------------------------------- 抓取
def report_url(sid: str, args) -> str:
    return (
        f"{BASE}/business/ielts/student/jumpSingleReport.do"
        f"?sSubjects={args.s_subjects}&sId={sid}&type={args.type}&reportType=1"
    )


def fetch_report(session: requests.Session, sid: str, args) -> str:
    url = report_url(sid, args)
    r = session.get(url, headers={"Referer": args.referer}, timeout=args.timeout)
    r.encoding = "utf-8"
    html = r.text
    if not logged_in(html):
        raise RuntimeError("会话失效（被跳回登录页）")
    if len(html) < 20000 or "页面无法访问" in html[:20000]:
        raise RuntimeError(
            "服务端返回错误页。通常是 Referer 不对或 sId 不存在；"
            f"当前 Referer={args.referer}"
        )
    return html


def questions_markdown(cont) -> str:
    """把题干容器转成可读 Markdown：答题框→[n]____，去掉重复题号与按钮。"""
    for inp in cont.select("input.answer-input"):
        num = inp.get("question-num") or ""
        prev = inp.find_previous_sibling()
        if prev and prev.name in ("strong", "b", "span") and prev.get_text(strip=True) == num:
            prev.decompose()
        inp.replace_with(f" [{num}]__________ ")
    for sel in cont.select("select.answer, select.answer-select"):
        num = sel.get("question-num") or ""
        sel.replace_with(f" [{num}]__________ ")
    for el in cont.select("button, audio, .sv-toggle-header"):
        el.decompose()

    h = html2text.HTML2Text()
    h.body_width = 0
    h.ignore_links = True
    h.ignore_images = True
    md = h.handle(str(cont))
    md = md.replace("**•**", "•").replace("**·**", "·")
    md = re.sub(r"\*{4,}", "**", md)                      # 嵌套 <b><b> 产生的 ******
    md = re.sub(r"^Questions(\d+\s*[-–—]\s*\d+)\s*$\n?", "", md, flags=re.M)  # 移动端重复行
    md = re.sub(r"^Questions(\d)", r"Questions \1", md, flags=re.M)
    md = re.sub(r"\*\*([A-C])\*\*\n\n", r"\1. ", md)      # 选项 A/B/C 与内容并排
    md = re.sub(r"[ \t]+([.,;:!?])", r"\1", md)
    md = re.sub(r"\n[ \t]+\n", "\n\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    md = "\n".join(ln.rstrip() for ln in md.splitlines()).strip()
    return md


def strip_markdown(md: str) -> str:
    # 先保护 [31]__________ 这类填空占位符，避免被下面的 __加粗__ 规则吃掉
    md = re.sub(r"_{3,}", "\x00", md)
    txt = re.sub(r"\*\*(.+?)\*\*", r"\1", md)
    txt = re.sub(r"__(.+?)__", r"\1", txt)
    txt = txt.replace("\x00", "__________")
    txt = re.sub(r"^[#>]+\s*", "", txt, flags=re.M)
    return txt.strip()


def parse_report(html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    for m in soup.select(".modal"):
        m.decompose()

    hidden = {}
    root = soup.select_one("#single_test_vue")
    if root:
        for i in root.select("input[type=hidden]"):
            if i.get("id"):
                hidden[i["id"]] = (i.get("value") or "").strip()

    single_name = soup.select_one("#singleName")
    header = " ".join(single_name.get_text(" ", strip=True).split()) if single_name else ""
    code_m = re.search(r"[（(](机经[\w\-]+)[)）]", header)
    name_m = re.match(r"^(.*?)\s*[（(]", header)

    cont = soup.select_one(".single-content2") or soup.select_one("#single_left") or soup
    body_md = questions_markdown(cont)
    nums = [int(n) for n in re.findall(r"\[(\d{1,2})\]", body_md)]
    rng = re.search(r"Questions\s*(\d{1,2})\s*[-–—]\s*(\d{1,2})", body_md)

    return {
        "name": (name_m.group(1).strip() if name_m else hidden.get("sName", "")).strip(),
        "code": code_m.group(1) if code_m else "",
        "header": header,
        "scene": hidden.get("sceneLabel", ""),
        "part": hidden.get("sPart", ""),
        "sId": hidden.get("sId", ""),
        "bindLId": hidden.get("bindLId", ""),
        "subject": hidden.get("sSubjects", ""),
        "type": hidden.get("type", ""),
        "questions": body_md,
        "questions_text": strip_markdown(body_md),
        "q_first": int(rng.group(1)) if rng else (min(nums) if nums else None),
        "q_last": int(rng.group(2)) if rng else (max(nums) if nums else None),
    }


def fetch_transcript(session: requests.Session, lid: str, referer: str, timeout: int) -> list[dict]:
    if not lid:
        return []
    url = f"{BASE}/business/listen/stu/queryMockListenList.do?lId={lid}"
    r = session.get(url, headers={"Referer": referer, "X-Requested-With": "XMLHttpRequest"}, timeout=timeout)
    try:
        data = r.json()
    except ValueError:
        return []
    return (data.get("returnData") or {}).get("mockListenList") or []


def render(meta: dict, transcript: list[dict], url: str) -> tuple[str, str]:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    title = meta["name"] + (f"（{meta['code']}）" if meta["code"] else "")
    qrange = ""
    if meta["q_first"] and meta["q_last"]:
        qrange = f"{meta['q_first']}-{meta['q_last']}"

    md = [f"# {title}", ""]
    md.append(f"- 场景：{meta['scene'] or '-'}")
    md.append(f"- 题型：听力 SECTION {meta['part'] or '-'}")
    if qrange:
        md.append(f"- 题号：{qrange}")
    md.append(f"- 来源：{url}")
    md.append(f"- 抓取时间：{ts}")
    md += ["", "## 题目", "", meta["questions"], "", "## 听力原文（中英对照）", ""]
    if transcript:
        for i, line in enumerate(transcript, 1):
            en = (line.get("english") or "").strip()
            zh = (line.get("chinese") or "").strip()
            qn = (line.get("questionNumber") or "").strip()
            if not en and not zh:
                continue
            tag = f"（Q{qn}）" if qn else ""
            md.append(f"{i}. {en}{tag}")
            if zh:
                md.append(f"   {zh}")
        md.append("")
    else:
        md += ["（该题没有听力原文接口数据）", ""]
    md_text = "\n".join(md)

    txt = [
        title,
        "=" * len(title),
        f"场景：{meta['scene'] or '-'}    题型：听力 SECTION {meta['part'] or '-'}    题号：{qrange}",
        f"来源：{url}",
        f"抓取时间：{ts}",
        "",
        "【题目】",
        meta["questions_text"],
        "",
        "【听力原文（中英对照）】",
    ]
    for i, line in enumerate(transcript, 1):
        en = (line.get("english") or "").strip()
        zh = (line.get("chinese") or "").strip()
        if not en and not zh:
            continue
        qn = (line.get("questionNumber") or "").strip()
        txt.append(f"{i}. {en}" + (f"（Q{qn}）" if qn else ""))
        if zh:
            txt.append(f"   {zh}")
    txt_text = "\n".join(txt) + "\n"
    return md_text, txt_text


def safe_name(s: str, default: str = "report") -> str:
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", s).strip(" .")
    return (s or default)[:60]


def prime_practice(session: requests.Session, sid: str, args) -> None:
    """先打开一次练题页：服务端会为这条机经建立练习记录，之后解析报告页才存在。

    注意：这会在账号里留下一条“练习中”的记录（未作答、0 分）。
    """
    url = (
        f"{BASE}/business/ielts/student/jumpStuMockExam.do"
        f"?sId={sid}&log=1&meId=0&type={args.type}"
    )
    r = session.get(url, headers={"Referer": args.referer}, timeout=args.timeout)
    if not logged_in(r.text):
        raise RuntimeError("打开练题页时会话失效")
    time.sleep(0.8)


def scrape_one(session: requests.Session, sid: str, args) -> dict:
    url = report_url(sid, args)
    if getattr(args, "prime", False):
        prime_practice(session, sid, args)
    html = fetch_report(session, sid, args)
    meta = parse_report(html)
    transcript = fetch_transcript(session, meta["bindLId"], url, args.timeout)
    md, txt = render(meta, transcript, url)

    folder = OUT / safe_name(f"{sid}_{meta['name'] or 'report'}")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.html").write_text(html, encoding="utf-8")
    (folder / "report.md").write_text(md, encoding="utf-8")
    (folder / "report.txt").write_text(txt, encoding="utf-8")
    (folder / "transcript.json").write_text(
        json.dumps(transcript, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    meta_out = {
        "sId": sid,
        "url": url,
        "name": meta["name"],
        "code": meta["code"],
        "scene": meta["scene"],
        "part": meta["part"],
        "bindLId": meta["bindLId"],
        "question_range": f"{meta['q_first']}-{meta['q_last']}",
        "transcript_lines": len(transcript),
        "text_chars": len(txt),
        "fetched_at": datetime.now().isoformat(timespec="seconds"),
        "folder": str(folder),
    }
    (folder / "meta.json").write_text(
        json.dumps(meta_out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log(
        f"  ✓ {meta['code'] or '?'} {meta['name']} | 题 {meta['q_first']}-{meta['q_last']}"
        f" | 原文 {len(transcript)} 行 | {len(txt)} 字 → {folder}"
    )
    return meta_out


def parse_ids(spec: str) -> list[str]:
    ids: list[str] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            ids.extend(str(i) for i in range(int(a), int(b) + 1))
        else:
            ids.append(part)
    return ids


def fetch_list(session: requests.Session, args) -> list[dict]:
    """机经列表接口：返回当前科目下的全部条目（含 sId/名称/bindLId）。"""
    r = session.post(
        BASE + "/business/single/stu/querySingleListNew.do",
        data={
            "sSubjects": args.s_subjects,
            "meType": args.me_type,
            "searchSingleCode": "",
            "searchTopic": 0,
            "searchScene": 0,
            "searchSort": 3,
            "singleRecommend": 0,
            "no_cache": int(time.time() * 1000),
        },
        headers={"Referer": args.referer, "X-Requested-With": "XMLHttpRequest"},
        timeout=args.timeout,
    )
    try:
        data = r.json()
    except ValueError:
        raise RuntimeError(f"列表接口返回非 JSON（HTTP {r.status_code}）")
    return (data.get("returnData") or {}).get("partList") or []


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    ap = argparse.ArgumentParser(
        description="同桌英语机经答案解析页抓取器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument("--url", default=DEFAULT_URL, help="单页 URL")
    ap.add_argument("--s-ids", help='批量 sId：如 "3322-3341" 或 "3322,3325"')
    ap.add_argument("--all", action="store_true", help="抓取整个机经列表（接口返回的全部 sId）")
    ap.add_argument("--limit", type=int, default=0, help="配合 --all 只抓前 N 个")
    ap.add_argument(
        "--prime",
        action="store_true",
        help="先打开练题页建立练习记录（解析报告页依赖它；会在账号留下“练习中”记录）",
    )
    ap.add_argument("--me-type", default="2", help="列表接口 meType（默认 2）")
    ap.add_argument("--type", default="20", help="机经类型（默认 20，听力机经真题）")
    ap.add_argument("--s-subjects", default="0", help="科目（0=听力，1=阅读，4=写作，3=口语）")
    ap.add_argument("--referer", default=LIST_REFERER, help="必须的 Referer（默认机经列表页）")
    ap.add_argument("--out", default="out", help="输出目录")
    ap.add_argument("--user", help="登录账号（可选，也可用 out/auth_state.json）")
    ap.add_argument("--password", help="登录密码")
    ap.add_argument("--delay", type=float, default=1.5, help="请求间隔秒")
    ap.add_argument("--timeout", type=int, default=30, help="超时秒")
    ap.add_argument("--retries", type=int, default=3, help="重试次数")
    args = ap.parse_args(argv)

    global OUT
    OUT = Path(args.out)
    OUT.mkdir(parents=True, exist_ok=True)

    session = build_session(args.timeout, args.retries)
    load_state_cookies(session, OUT / "auth_state.json")
    if not ensure_auth(session, args):
        return 2

    if args.all:
        items = fetch_list(session, args)
        log(f"列表接口返回 {len(items)} 个机经（sSubjects={args.s_subjects}）")
        targets = [str(it["sId"]) for it in items]
        if args.s_ids:
            keep = set(parse_ids(args.s_ids))
            targets = [t for t in targets if t in keep]
        if args.limit:
            targets = targets[: args.limit]
    elif args.s_ids:
        targets = parse_ids(args.s_ids)
    else:
        m = re.search(r"[?&]sId=(\d+)", args.url)
        targets = [m.group(1)] if m else []
    if not targets:
        log("没有可抓取的 sId。")
        return 1

    log(f"开始抓取 {len(targets)} 个页面：{targets[0]} … {targets[-1]}")
    results = []
    for i, sid in enumerate(targets, 1):
        log(f"[{i}/{len(targets)}] sId={sid}")
        try:
            results.append(scrape_one(session, sid, args))
        except Exception as e:
            log(f"  ✗ {e}")
            results.append({"sId": sid, "error": str(e)})
        if i < len(targets):
            time.sleep(args.delay)

    (OUT / "index.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    ok = sum(1 for r in results if "error" not in r)
    log(f"完成：成功 {ok}/{len(results)}，输出目录 {OUT.resolve()}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
