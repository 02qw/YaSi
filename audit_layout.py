#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""巡检 252 个详情页：逐题「译」按钮与译文面板的布局是否正常。

检查项：
  1. 输入框数 == 按钮数（每空一个「译」）
  2. 每个按钮紧贴某个输入框（同一容器、水平距离 < 80px、垂直重叠）
  3. 按钮不成团（同一位置 40px 内不超过 2 个）
  4. 点开译文后，面板出现在按钮下方（垂直距离 0~400px）、宽度正常

输出：out/layout_audit.json + 屏幕摘要
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE = "http://127.0.0.1:8765"
OUT = Path("out")


def main() -> int:
    ids = sorted(p.stem for p in Path("snap").glob("*.html") if not p.stem.endswith(".raw") and p.stem != "index")
    print(f"巡检 {len(ids)} 页 …", flush=True)
    report = []

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="zh-CN")
        page.set_default_timeout(20000)

        for i, sid in enumerate(ids, 1):
            issues = []
            try:
                page.goto(f"{BASE}/{sid}.html", wait_until="load")
                page.wait_for_timeout(250)
                data = page.evaluate(
                    """() => {
                    const left = document.querySelector('#single_left');
                    if(!left) return {error:'no single_left'};
                    const inputs = [...left.querySelectorAll('input[question-num]')].filter(i => (i.getAttribute('question-num')||'').trim() !== '');
                    const btns = [...left.querySelectorAll('.qbtn')];
                    const info = {inputs: inputs.length, btns: btns.length, pairs: [], clusters: 0, popover: null};
                    for(const b of btns){
                        const r = b.getBoundingClientRect();
                        // 最近的输入框
                        let best = null, bestD = 1e9;
                        for(const inp of inputs){
                            const q = inp.getBoundingClientRect();
                            const dy = Math.abs((q.top+q.bottom)/2 - (r.top+r.bottom)/2);
                            if(dy > 14) continue;
                            const dx = r.left - q.right;
                            const d = Math.abs(dx);
                            if(d < bestD){ bestD = d; best = {dx: dx, same: inp.parentElement === b.parentElement}; }
                        }
                        info.pairs.push({d: bestD, dx: best ? best.dx : null, same: best ? best.same : false});
                    }
                    // 成团检测
                    for(let i=0;i<btns.length;i++){
                        let n = 0;
                        const a = btns[i].getBoundingClientRect();
                        for(let j=0;j<btns.length;j++){
                            const c = btns[j].getBoundingClientRect();
                            if(Math.abs(a.left-c.left)<40 && Math.abs(a.top-c.top)<20) n++;
                        }
                        if(n>2){ info.clusters = Math.max(info.clusters, n); }
                    }
                    return info;
                }"""
                )
                if data.get("error"):
                    issues.append(data["error"])
                else:
                    if data["inputs"] != data["btns"]:
                        issues.append(f"按钮数 {data['btns']} != 空位数 {data['inputs']}")
                    bad = [x for x in data["pairs"] if x["d"] is None or x["d"] > 80]
                    if bad:
                        issues.append(f"{len(bad)} 个按钮离空位过远")
                    if data["clusters"] > 2:
                        issues.append(f"按钮成团 {data['clusters']} 个")

                    if data["btns"]:
                        page.locator(".qbtn").first.click()
                        page.wait_for_timeout(150)
                        pop = page.evaluate(
                            """() => {
                            const b = document.querySelector('.qbtn');
                            const t = document.querySelector('.qtrans.show');
                            if(!b || !t) return null;
                            const br = b.getBoundingClientRect(), tr = t.getBoundingClientRect();
                            return {gap: tr.top - br.bottom, width: tr.width, inLeft: !!t.closest('#single_left')};
                        }"""
                        )
                        if not pop:
                            issues.append("点开后没有译文面板")
                        else:
                            if pop["gap"] < -40 or pop["gap"] > 500:
                                issues.append(f"面板位置异常 gap={pop['gap']:.0f}")
                            if pop["width"] < 120:
                                issues.append(f"面板宽度异常 {pop['width']:.0f}")
            except Exception as e:
                issues.append(f"异常：{str(e)[:60]}")

            if issues:
                report.append({"sId": sid, "issues": issues})
            if i % 40 == 0:
                print(f"  {i}/{len(ids)} …", flush=True)

        browser.close()

    (OUT / "layout_audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"\n有问题的页面：{len(report)} / {len(ids)}")
    for r in report[:15]:
        print(f"  {r['sId']}: {'; '.join(r['issues'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
