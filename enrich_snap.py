#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 capture_snap.py 抓到的页面快照，改造成可离线浏览的本地题库：

* 保留站点原始 DOM / 样式（同样的结构、同样的排版）；
* 去掉付费墙按钮、客服浮窗、外部跳转；
* 注入：
    - 可用音频播放器（原声音频）
    - 答案速查表（从听力原文 (Qxx) 标注推导）
    - 听力原文面板（英/中可切换）
    - 顶部「返回目录 / 上一篇 / 下一篇」导航
* 生成 snap/index.html 目录页。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

from answer_kinds import question_kinds

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SNAP = Path("snap")
ASSETS = SNAP / "assets"
DATA = Path("site/data.json")

import hashlib
import re as _re
from urllib.parse import urlparse

import requests

_HTTP = requests.Session()
_HTTP.headers["User-Agent"] = "Mozilla/5.0 Chrome/131.0"


def localize_external(html: str) -> str:
    """把 HTML 里残留的外链图片（含 style 里的 url(&quot;...&quot;)）下载到本地。"""
    urls = set(_re.findall(r"https://ai-oss3[^\"'&)\s]+", html))
    for u in sorted(urls):
        if u.endswith((".mp3", ".m4a")) or "favicon" in u:
            continue
        try:
            name = _re.sub(r"[^\w.\-]", "_", urlparse(u).path.rsplit("/", 1)[-1])
            if not name:
                continue
            target = ASSETS / name
            if not target.exists():
                r = _HTTP.get(u, timeout=30)
                if not r.ok or not r.content:
                    continue
                target.write_bytes(r.content)
            html = html.replace(u, f"assets/{name}")
        except requests.RequestException:
            continue
    return html

APP_CSS = r"""
:root{--ink:#1f2328;--muted:#6b7280;--line:#e9ebef;--brand:#ff4d4f;--ok:#0f766e}
body{background:#f5f7fa}
a{text-decoration:none}
/* 加入笔记本弹层 */
.nb-mask{position:fixed;inset:0;background:rgba(17,24,39,.42);z-index:10001;display:flex;align-items:flex-start;justify-content:center;padding:90px 16px}
.nb-modal{background:#fff;border-radius:12px;width:min(420px,100%);box-shadow:0 20px 60px rgba(0,0,0,.25);overflow:hidden}
.nb-mh{display:flex;align-items:center;padding:13px 16px;border-bottom:1px solid var(--line);font-size:15px}
.nb-mh .nb-x{margin-left:auto;border:none;background:none;font-size:20px;color:#9ca3af;cursor:pointer}
.nb-mb{padding:10px 16px;max-height:320px;overflow:auto}
.nb-row{display:flex;align-items:center;gap:9px;padding:7px 2px;border-bottom:1px solid #f3f4f6;font-size:14px;cursor:pointer}
.nb-row em{margin-left:auto;color:#9ca3af;font-style:normal;font-size:12px}
.nb-empty{color:#9ca3af;font-size:13px;padding:10px 2px}
.nb-new{display:flex;gap:8px;padding:10px 0 4px}
.nb-new input{flex:1;padding:7px 10px;border:1px solid var(--line);border-radius:7px;font-size:13px;outline:none}
.nb-new button{border:1px solid var(--line);background:#fff;border-radius:7px;padding:6px 12px;font-size:13px;cursor:pointer}
.nb-mf{display:flex;justify-content:flex-end;gap:8px;padding:11px 16px;border-top:1px solid var(--line)}
.nb-mf button{border:1px solid var(--line);background:#fff;border-radius:7px;padding:6px 14px;font-size:13px;cursor:pointer}
.nb-mf .primary{background:#2563eb;border-color:#2563eb;color:#fff}
.nb-toast{position:fixed;left:50%;bottom:34px;transform:translateX(-50%);background:#111827;color:#fff;
  padding:9px 16px;border-radius:999px;font-size:13px;z-index:10002}
/* 顶部本地导航 */
#local-bar{display:flex;align-items:center;gap:14px;padding:8px 22px;background:#fff;
  border-bottom:1px solid var(--line);font-size:13px;color:var(--muted);position:sticky;top:0;z-index:9999}
#local-bar b{color:var(--ink);font-size:14px}
#local-bar a{color:var(--muted);padding:3px 8px;border-radius:6px}
#local-bar a:hover{background:#f1f3f5;color:var(--ink)}
#local-bar .sp{flex:1}
#local-bar .pill{border:1px solid var(--line);border-radius:999px;padding:2px 10px;color:#6b7280}
/* 右栏面板：答案 → 原文 → 音频，纵向排布，与线上一致 */
.local-panel{background:#fff;border-radius:6px;box-shadow:0 4px 20px 0 rgba(0,0,0,.05);
  display:flex;flex-direction:column;height:100%;overflow:hidden}
.local-head{display:flex;align-items:center;gap:8px;padding:10px 12px;border-bottom:1px solid var(--line)}
.local-head .t{font-size:15px;font-weight:600;color:var(--ink)}
.local-head .tag{margin-left:auto;font-size:11px;color:#b45309;background:#fffbeb;
  border:1px solid #fde68a;border-radius:999px;padding:1px 8px}
.local-audio{display:flex;align-items:center;gap:10px;padding:8px 12px;background:#fafbfc;border-bottom:1px solid var(--line)}
.local-audio audio{flex:1;height:34px}
.local-sec{display:flex;flex-direction:column;min-height:0;border-bottom:1px solid var(--line)}
.local-sec.ans{max-height:40%}
.local-sec.tr{flex:1}
.local-sec.ana{flex:1;border-bottom:none}
.local-sec-h{display:flex;align-items:center;gap:8px;padding:7px 12px;font-size:12.5px;
  font-weight:600;color:#374151;background:#fafbfc;border-bottom:1px solid #f1f3f5;
  cursor:pointer;user-select:none}
.local-sec-h:hover{background:#f3f4f6}
.local-sec-h .n{color:#9ca3af;font-weight:400}
.local-sec-h .sp{flex:1}
.local-sec-h .chev{color:#6b7280;font-size:12px;line-height:1;transition:transform .15s;
  width:18px;height:18px;display:grid;place-items:center;border-radius:5px}
.local-sec-h:hover .chev{background:#e5e7eb}
.local-sec.collapsed .chev{transform:rotate(-90deg)}
.local-sec.collapsed{flex:0 0 auto;max-height:none}
.local-sec.collapsed .local-body{display:none}
.local-sec-h button{border:1px solid var(--line);background:#fff;border-radius:6px;
  padding:2px 10px;font-size:12px;cursor:pointer;color:#4b5563}
.local-sec-h button:hover{border-color:#d1d5db}
.local-body{overflow:auto;padding:6px 12px 10px;flex:1;min-height:0}
/* 答案表 */
table.local-ans{width:100%;border-collapse:collapse;font-size:13px}
table.local-ans th{position:sticky;top:0;background:#f3f4f6;color:#6b7280;font-weight:600;
  font-size:11.5px;padding:6px;text-align:left;border-bottom:1px solid var(--line);z-index:2;white-space:nowrap}
table.local-ans th:first-child{width:42px}
table.local-ans td{padding:6px;border-bottom:1px solid #f3f4f6;vertical-align:top}
table.local-ans td.n{color:#9ca3af;width:42px}
table.local-ans td.a{width:104px}
table.local-ans td.s{color:#4b5563;font-size:12px;line-height:1.5}
table.local-ans tr{cursor:pointer}
table.local-ans tr:hover{background:#fafafa}
table.local-ans tr.flash{background:#ecfdf5}
table.local-ans tr.active{background:#fff8e1;box-shadow:inset 3px 0 0 #f59e0b}
table.local-ans tr.active td{border-bottom-color:#fde68a}
.lt-line.active{background:#fff8e1!important;border-radius:6px;box-shadow:inset 3px 0 0 #f59e0b}
.ana-wrap .ans.active{background:#fde68a;color:#b91c1c;outline:2px solid #f59e0b;outline-offset:1px}
.local-note{margin:6px 0 8px;padding:7px 9px;background:#fffbeb;border:1px solid #fde68a;
  color:#b45309;border-radius:6px;font-size:11.5px;line-height:1.6}
/* 原文 */
.lt-wrap{font-size:13px;line-height:1.7}
.lt-line{display:grid;grid-template-columns:34px 1fr;gap:8px;padding:5px 2px;border-bottom:1px dashed #f0f2f5}
.lt-line .no{color:#c4c9d1;font-size:11px;text-align:right;padding-top:3px}
.lt-line .en{color:#111827}
.lt-line .zh{color:#6b7280;font-size:12px;display:none}
.lt-wrap.cn .lt-line .zh{display:block}
.lt-line.hit{background:#fffbeb;border-radius:6px}
.lt-line.flash{background:#ecfdf5!important}
.lt-line.hit .en{font-weight:550}
.ana-wrap p{margin:.45em 0;line-height:1.9;font-size:13.5px;color:#1f2937}
.summary{margin:2px 0;font-size:13.5px;line-height:1.9;color:#1f2937}
/* 左侧逐题翻译 */
.qbtn{margin-left:3px;border:1px solid #bfdbfe;background:#eff6ff;color:#2563eb;border-radius:4px;
  font-size:10px;line-height:1.4;padding:0 4px;cursor:pointer;vertical-align:middle;font-family:inherit;white-space:nowrap}
.qbtn:hover{background:#dbeafe}
.qbtn.on{background:#2563eb;color:#fff;border-color:#2563eb}
.qtrans{display:none;margin:4px 0 8px;padding:7px 11px;background:#f8fafc;
  border-left:3px solid #93c5fd;border-radius:4px;font-size:13px}
.qtrans.show{display:block}
.qtrans .qt{color:#374151;line-height:1.75}
.qtrans .qt.en{color:#9ca3af;font-size:12px;margin-bottom:3px}
.qtrans .qopts{margin:6px 0 2px;padding:6px 10px;background:#f8fafc;border-radius:5px;font-size:12.5px;line-height:1.8}
.qtrans .qopt b{color:#2563eb;margin-right:6px}
.qtrans .qev{color:#6b7280;font-size:12px;margin-top:4px}
.qtrans .qwhy{color:#374151;font-size:12.5px;margin-top:2px}
.qtrans .qt.long{max-height:220px;overflow:auto;background:#fff;border:1px dashed #e5e7eb;padding:6px 8px;border-radius:4px}
.qtrans .qa{margin-top:4px;color:#6b7280;font-size:12.5px}
.qtrans .ans{color:#e11d48;font-weight:650;background:#fff1f2;border-radius:3px;padding:0 2px}
.qtrans .en{color:#9ca3af}

.ana-wrap .ans{color:#e11d48;font-weight:650;background:#fff1f2;border-radius:3px;padding:0 1px}
.ana-wrap .en{color:#6b7280;font-size:12px}
.ans-hl{background:#fde68a;color:#92400e;font-weight:650;border-radius:3px;padding:0 1px}
.zh .ans-hl{background:#fef3c7;color:#b45309}
.lt-legend{color:#9ca3af;font-size:11.5px;font-weight:400;margin-left:6px}
.lt-legend i{display:inline-block;width:10px;height:10px;background:#fde68a;border-radius:2px;margin:0 3px -1px 0}
.ans-muted{color:#9ca3af;font-size:12.5px}
.ans-loc{color:#6b7280;font-size:12px}
.ai-badge{display:inline-block;margin-left:6px;background:#eff6ff;color:#2563eb;border:1px solid #bfdbfe;border-radius:4px;font-size:10.5px;padding:0 4px;font-weight:700}
.qtag{display:inline-block;background:#ecfdf5;color:var(--ok);border:1px solid #a7f3d0;
  border-radius:4px;padding:0 4px;font-size:11px;font-weight:600;margin-left:2px}
@media print{
  #local-bar,.sl-a,.local-sec-h button{display:none!important}
  #middle_content{display:block!important}
  #single_left,#single_right{max-width:none!important;width:100%!important}
  .local-panel{box-shadow:none}
  .local-sec.ans{max-height:none}
}
"""

APP_JS = r"""
(function(){
  var data = JSON.parse(document.getElementById('local-data').textContent);
  document.body.classList.add('local');
  var CN = true;

  function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,function(c){
    return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]; }); }

  /* ---------- 顶部导航 ---------- */
  var bar = document.createElement('div');
  bar.id='local-bar';
  bar.innerHTML = '<b>'+esc(data.code||'')+' '+esc(data.name||'')+'</b>'+
    '<span class="pill">Section '+esc(data.part||'-')+'</span>'+
    '<span class="pill">'+esc(data.qrange||'')+'</span>'+
    '<span class="sp"></span>'+
    (data.prev?'<a href="'+data.prev+'.html">← 上一篇</a>':'')+
    (data.next?'<a href="'+data.next+'.html">下一篇 →</a>':'')+
    '<a href="notebook.html">笔记本</a>'+
    '<a href="javascript:void(0)" id="nb-add">加入笔记本</a>'+
    '<a href="index.html">目录</a><a href="javascript:window.print()">打印</a>';
  document.body.insertBefore(bar, document.body.firstChild);

  /* ---------- 加入笔记本弹层 ---------- */
  var addBtn = document.getElementById('nb-add');
  if(addBtn) addBtn.addEventListener('click', function(){ openNbModal(data.sid); });

  function openNbModal(sid){
    if(!window.NBStore){ alert('笔记本组件未加载'); return; }
    var nbs = NBStore.list();
    var mine = NBStore.notebooksOf(sid);
    var mask = document.createElement('div');
    mask.className='nb-mask';
    mask.innerHTML =
      '<div class="nb-modal">'+
      '<div class="nb-mh"><b>加入笔记本</b><button class="nb-x">×</button></div>'+
      '<div class="nb-mb">'+
        (nbs.length? nbs.map(function(nb){
          return '<label class="nb-row"><input type="checkbox" value="'+nb.id+'"'+(mine.indexOf(nb.id)>=0?' checked':'')+'>'+
            '<span>'+esc(nb.name)+'</span><em>'+nb.items.length+' 篇</em></label>';
        }).join('') : '<div class="nb-empty">还没有笔记本</div>')+
        '<div class="nb-new"><input id="nb-new-name" placeholder="新建笔记本名称"><button id="nb-create">新建</button></div>'+
      '</div>'+
      '<div class="nb-mf"><button class="nb-cancel">取消</button><button class="nb-ok primary">保存</button></div>'+
      '</div>';
    document.body.appendChild(mask);

    function close(){ mask.remove(); }
    mask.querySelector('.nb-x').onclick=close;
    mask.querySelector('.nb-cancel').onclick=close;
    mask.querySelector('.nb-ok').onclick=function(){
      var ids = Array.prototype.slice.call(mask.querySelectorAll('input[type=checkbox]:checked')).map(function(c){return c.value;});
      NBStore.setMembership(sid, ids);
      close();
      var tip=document.createElement('div');
      tip.className='nb-toast'; tip.textContent='已保存到 '+ids.length+' 个笔记本';
      document.body.appendChild(tip);
      setTimeout(function(){ tip.remove(); }, 1600);
    };
    var create=function(){
      var input=mask.querySelector('#nb-new-name');
      var name=(input.value||'').trim();
      if(!name) return;
      var nb=NBStore.create(name);
      var label=document.createElement('label');
      label.className='nb-row';
      label.innerHTML='<input type="checkbox" value="'+nb.id+'" checked><span>'+esc(nb.name)+'</span><em>0 篇</em>';
      var empty=mask.querySelector('.nb-empty'); if(empty) empty.remove();
      mask.querySelector('.nb-new').before(label);
      input.value='';
    };
    mask.querySelector('#nb-create').onclick=create;
    mask.querySelector('#nb-new-name').addEventListener('keydown',function(e){ if(e.key==='Enter'){e.preventDefault();create();} });
  }

  /* ---------- 右栏面板 ---------- */
  var right = document.querySelector('.single_right_in');
  if(!right) return;
  var origin = right.querySelector('#stDiv1') || right.firstElementChild;
  if(origin) origin.style.display='none';

  var ans = data.answers||[];
  var lines = data.transcript||[];
  var terms = data.terms||{};
  var hasAna = !!(data.analysis && data.analysis.paras && data.analysis.paras.length);

  var panel = document.createElement('div');
  panel.className='local-panel';
  panel.innerHTML =
    '<div class="local-head"><span class="t">答案解析</span>'+
      '<span class="tag">本地整理版</span></div>'+
    (data.audio? '<div class="local-audio"><audio controls preload="metadata" src="'+data.audio+'"></audio></div>':'')+
    '<div class="local-sec sum collapsed"><div class="local-sec-h">'+
      '<span>超级精简解析</span><span class="n">'+(data.summary?'速览':'待生成')+'</span>'+
      '<span class="sp"></span><span class="chev">▾</span></div>'+
      '<div class="local-body" id="body-summary"></div></div>'+
    '<div class="local-sec ans'+(hasAna?' collapsed':'')+'"><div class="local-sec-h">'+
      '<span>答案速查</span><span class="n">'+ans.length+' 题</span><span class="sp"></span>'+
      '<span class="chev">▾</span></div>'+
      '<div class="local-body" id="body-answers"></div></div>'+
    '<div class="local-sec tr collapsed"><div class="local-sec-h">'+
      '<span>听力原文</span><span class="n">'+lines.length+' 句</span><span class="sp"></span>'+
      '<button id="toggle-cn">隐藏译文</button><span class="chev">▾</span></div>'+
      '<div class="local-body" id="body-transcript"></div></div>'+
    '<div class="local-sec ana'+(hasAna?'':' collapsed')+'"><div class="local-sec-h">'+
      '<span>精简解析</span><span class="n">'+(hasAna?(data.analysis.title||''):'待生成')+'</span>'+
      '<span class="sp"></span><span class="chev">▾</span></div>'+
      '<div class="local-body" id="body-analysis"></div></div>';
  right.insertBefore(panel, right.firstChild);

  /* 折叠 / 展开 */
  Array.prototype.forEach.call(panel.querySelectorAll('.local-sec-h'), function(h){
    h.addEventListener('click', function(e){
      if(e.target.closest('button')) return;
      h.parentElement.classList.toggle('collapsed');
    });
  });

  /* 答案表 */
  panel.querySelector('#body-answers').innerHTML =
    '<div class="local-note">官方「正确答案 / 解析」属于题库 VIP 内容。填空题答案由听力原文 (Qxx) 标注推导；选择题与配对题的字母答案未收录，仅展示原文定位。</div>'+
    '<table class="local-ans"><thead><tr><th>题号</th><th>答案</th><th>原文定位句</th></tr></thead><tbody>'+
    ans.map(function(a){
      var cell;
      var ai = a.aiAnswer || '';
      if(ai){
        cell = '<span style="color:#0f766e;font-weight:650">'+esc(ai)+'</span><span class="ai-badge">AI</span>';
      } else if(a.kind === 'mc'){
        cell = '<span class="ans-muted">暂无官方答案（题库未收录）</span>';
      } else if(a.kind === 'matching'){
        cell = '<span class="ans-muted">官方字母答案未收录</span>' +
               (a.answer ? '<br><span class="ans-loc">原文定位词：'+esc(a.answer)+'</span>' : '');
      } else if(ai){
        cell = '<span style="color:#0f766e;font-weight:650">'+esc(ai)+'</span><span class="ai-badge">AI</span>';
      } else if(a.answer){
        cell = '<span style="color:#0f766e;font-weight:650">'+esc(a.answer)+'</span>';
      } else {
        cell = '<span class="ans-muted">—</span>';
      }
      return '<tr data-line="'+a.line+'" data-num="'+a.num+'" data-kind="'+(a.kind||'fill')+'"><td class="n">'+a.num+'</td><td class="a">'+cell+'</td>'+
        '<td class="s">'+esc(a.en)+(a.zh?'<br><span style="color:#9ca3af">'+esc(a.zh)+'</span>':'')+
          (a.aiReason?'<br><span style="color:#9ca3af;font-size:11.5px">AI：'+esc(a.aiReason)+'</span>':'')+'</td></tr>';
    }).join('')+'</tbody></table>';

  /* 听力原文 */
  var ansByQ = {};
  (data.answers||[]).forEach(function(a){ if(a.answer) ansByQ[a.num] = a.answer; });
  function escRe(x){ return String(x).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
  function hlEn(html, answer){
    if(!answer) return html;
    var re = new RegExp('(?<![A-Za-z])' + escRe(esc(answer)) + '(?:s|es)?(?![A-Za-z])', 'gi');
    return html.replace(re, function(m){ return '<span class="ans-hl">'+m+'</span>'; });
  }
  function hlZh(html, term){
    if(!term) return html;
    var t = esc(term);
    return html.split(t).join('<span class="ans-hl">'+t+'</span>');
  }
  panel.querySelector('#body-transcript').innerHTML =
    '<div class="lt-legend"><i></i>黄色高亮 = 该题答案词</div>'+
    '<div class="lt-wrap cn" id="lt-wrap">'+ lines.map(function(t,i){
      var hit = t.q && t.q!=='0';
      var inline = /\(\s*Q\s*\d+\s*\)/.test(t.en||'');
      var badge = hit && !inline ? '<span class="qtag">Q'+esc(t.q)+'</span>' : '';
      var answer = hit ? (ansByQ[t.q]||'') : '';
      var enHtml = hlEn(esc(t.en), answer);
      enHtml = enHtml.replace(/\(\s*Q\s*(\d+)\s*\)/g,'<span class="qtag">Q$1</span>');
      var zhHtml = t.zh ? hlZh(esc(t.zh), terms[answer]||'') : '';
      return '<div class="lt-line '+(hit?'hit':'')+'" data-line="'+i+'" data-q="'+esc(t.q||'')+'"><div class="no">'+(i+1)+'</div><div>'+
        '<div class="en">'+enHtml+badge+'</div>'+
        (t.zh?'<div class="zh">'+zhHtml+'</div>':'')+'</div></div>';
    }).join('')+'</div>';

  panel.querySelector('#toggle-cn').onclick = function(e){
    e.stopPropagation();
    CN=!CN; this.textContent = CN? '隐藏译文':'显示译文';
    panel.querySelector('#lt-wrap').classList.toggle('cn', CN);
  };

  /* 超级精简解析 */
  (function(){
    var box = panel.querySelector('#body-summary');
    if(data.summary){ box.innerHTML = '<p class="summary">'+esc(data.summary)+'</p>'; }
    else { box.innerHTML = '<div style="color:#9ca3af;font-size:12.5px;padding:4px 2px">这篇的超级精简解析待生成。</div>'; }
  })();

  /* 精简解析 */
  (function(){
    var box = panel.querySelector('#body-analysis');
    var an = data.analysis;
    if(!an || !an.paras || !an.paras.length){
      box.innerHTML = '<div style="color:#9ca3af;font-size:12.5px;padding:8px 2px">这篇的精简解析待生成（题目、答案、原文、音频已就绪）。</div>';
      return;
    }
    box.innerHTML = '<div class="ana-wrap">' + an.paras.map(function(p){
      var html = esc(p).replace(/\[\[([^\]|]+)\|([^\]]+)\]\]/g, function(_, zh, en){
        return '<span class="ans" data-en="'+esc(en)+'">'+zh+'</span>\u2060<span class="en">（'+en+'）</span>';
      });
      return '<p>'+html+'</p>';
    }).join('') + '</div>';
  })();

  /* 左侧逐题：默认折叠的「译」按钮 */
  (function(){
    var left = document.querySelector('#single_left');
    if(!left) return;
    var ansByNum = {}, kindByNum = {}, ansByIdx = {};
    (data.answers||[]).forEach(function(a){ ansByNum[a.num] = a.answer||''; kindByNum[a.num] = a.kind||'fill'; ansByIdx[a.num] = a; });

    Array.prototype.forEach.call(left.querySelectorAll('input[question-num]'), function(inp){
      var n = inp.getAttribute('question-num');
      if(!n) return;

      var btn = document.createElement('button');
      btn.type='button'; btn.className='qbtn'; btn.textContent='译'; btn.title='查看该题译文与答案';
      inp.parentNode.insertBefore(btn, inp.nextSibling);

      var answer = ansByNum[n] || '';
      var term = terms[answer] || '';
      var kind = kindByNum[n] || 'fill';
      var aobj = ansByIdx[n] || {};
      var q = (data.qtrans||{})[n] || null;
      var hasAi = !!(aobj.aiQzh || aobj.aiAnswer);
      if(kind !== 'fill' && !hasAi) return;

      var box = document.createElement('div');
      box.className='qtrans'; box.id='qtrans-'+n;
      var longQ = !!(q && q.en && q.en.length > 200);
      if(kind !== 'fill' && hasAi){
        var opts = aobj.aiOpts || {};
        var optHtml = Object.keys(opts).sort().map(function(k){
          return '<div class="qopt"><b>'+esc(k)+'</b> '+esc(opts[k])+'</div>';
        }).join('');
        box.innerHTML =
          (aobj.aiQzh ? '<div class="qt zh">'+esc(aobj.aiQzh)+'</div>' : '') +
          (optHtml ? '<div class="qopts">'+optHtml+'</div>' : '') +
          (aobj.aiAnswer ? '<div class="qa">AI 答案：<span class="ans">'+esc(aobj.aiAnswer)+'</span><span class="ai-badge">AI</span></div>' : '') +
          (aobj.aiEvidence ? '<div class="qev">原文：'+esc(aobj.aiEvidence)+'</div>' : '') +
          (aobj.aiReason ? '<div class="qwhy">'+esc(aobj.aiReason)+'</div>' : '');
      } else if(q && q.zh){
        var zhHtml = esc(q.zh);
        var key = esc(q.ans_zh || term || '');
        if(key) zhHtml = zhHtml.split(key).join('<span class="ans">'+key+'</span>');
        box.innerHTML =
          (q.en ? '<div class="qt en">'+esc(q.en)+'</div>' : '') +
          '<div class="qt zh'+(longQ?' long':'')+'">'+zhHtml+'</div>' +
          (answer ? '<div class="qa">'+(kind==='matching'?'原文定位词：':'答案：')+(term?'<span class="ans">'+esc(term)+'</span>':'')+
                    '<span class="en">（'+esc(answer)+'）</span></div>' : '');
      } else {
        box.innerHTML =
          '<div class="qt" style="color:#9ca3af">暂无题目译文</div>' +
          (answer ? '<div class="qa">'+(kind==='matching'?'原文定位词：':'答案：')+(term?'<span class="ans">'+esc(term)+'</span>':'')+
                    '<span class="en">（'+esc(answer)+'）</span></div>' : '');
      }
      inp.parentNode.appendChild(box);

      btn.addEventListener('click', function(e){
        e.preventDefault(); e.stopPropagation();
        box.classList.toggle('show');
        btn.classList.toggle('on');
      });
    });

    // 选择题：用 AI 译文补「译」按钮
    function aiPanel(a){
      var opts = a.aiOpts || {};
      var optHtml = Object.keys(opts).sort().map(function(k){
        return '<div class="qopt"><b>'+esc(k)+'</b> '+esc(opts[k])+'</div>';
      }).join('');
      return (a.aiQzh ? '<div class="qt zh">'+esc(a.aiQzh)+'</div>' : '') +
        (optHtml ? '<div class="qopts">'+optHtml+'</div>' : '') +
        (a.aiAnswer ? '<div class="qa">AI 答案：<span class="ans">'+esc(a.aiAnswer)+'</span><span class="ai-badge">AI</span></div>' : '') +
        (a.aiEvidence ? '<div class="qev">原文：'+esc(a.aiEvidence)+'</div>' : '') +
        (a.aiReason ? '<div class="qwhy">'+esc(a.aiReason)+'</div>' : '');
    }
    (data.answers||[]).forEach(function(a){
      if(a.kind !== 'mc' || !a.aiQzh) return;
      var n = String(a.num);
      var el = null;
      var all = left.querySelectorAll('div,p,li,td');
      for(var i=0;i<all.length;i++){
        var t = (all[i].textContent||'').replace(/\s+/g,' ').trim();
        if(t.length < 320 && new RegExp('^0*'+n+'(?!\\d)').test(t)){ el = all[i]; break; }
      }
      if(!el) return;
      var btn = document.createElement('button');
      btn.type='button'; btn.className='qbtn'; btn.textContent='译'; btn.title='查看该题译文';
      var box = document.createElement('div');
      box.className='qtrans';
      box.innerHTML = aiPanel(a);
      el.appendChild(btn);
      el.parentNode.insertBefore(box, el.nextSibling);
      btn.addEventListener('click', function(e){
        e.preventDefault(); e.stopPropagation();
        box.classList.toggle('show');
        btn.classList.toggle('on');
      });
    });
  })();

  /* 点空 → 右侧高亮 */
  function scrollIn(box, el){
    if(!box || !el) return;
    var cr = box.getBoundingClientRect(), er = el.getBoundingClientRect();
    box.scrollTop += (er.top - cr.top) - box.clientHeight/2 + er.height/2;
  }
  function clearActive(){
    Array.prototype.forEach.call(panel.querySelectorAll('.active'), function(el){ el.classList.remove('active'); });
  }
  function focusQuestion(n){
    n = String(n); clearActive();
    var ansSec = panel.querySelector('.local-sec.ans');
    var ansOpen = ansSec && !ansSec.classList.contains('collapsed');
    var row = panel.querySelector('#body-answers tr[data-num="'+n+'"]');
    if(row) row.classList.add('active');

    var answer = '', term = '';
    for(var i=0;i<ans.length;i++){ if(String(ans[i].num)===n){ answer = ans[i].answer||''; break; } }
    term = terms[answer] || '';

    var trSec = panel.querySelector('.local-sec.tr');
    var trOpen = trSec && !trSec.classList.contains('collapsed');
    var first = null;
    Array.prototype.forEach.call(panel.querySelectorAll('.lt-line'), function(l){
      if(l.getAttribute('data-q') === n){ l.classList.add('active'); if(!first) first = l; }
    });

    var anaSec = panel.querySelector('.local-sec.ana');
    var anaOpen = anaSec && !anaSec.classList.contains('collapsed');
    var firstMark = null;
    if(answer){
      Array.prototype.forEach.call(panel.querySelectorAll('.ana-wrap .ans[data-en]'), function(m){
        if(m.getAttribute('data-en') === answer){ m.classList.add('active'); if(!firstMark) firstMark = m; }
      });
    }

    setTimeout(function(){
      if(row && ansOpen) scrollIn(panel.querySelector('#body-answers'), row);
      if(first && trOpen) scrollIn(panel.querySelector('#body-transcript'), first);
      if(firstMark && anaOpen) scrollIn(panel.querySelector('#body-analysis'), firstMark);
    }, 50);
  }
  Array.prototype.forEach.call(document.querySelectorAll('input[question-num]'), function(inp){
    var n = inp.getAttribute('question-num'); if(!n) return;
    inp.style.cursor = 'pointer'; inp.title = '定位 Q'+n;
    inp.addEventListener('click', function(e){ e.preventDefault(); focusQuestion(n); });
  });

  /* 答案行 → 原文 */
  panel.querySelector('#body-answers').addEventListener('click', function(e){
    var tr = e.target.closest('tr[data-line]'); if(!tr) return;
    var el = panel.querySelector('.lt-line[data-line="'+tr.dataset.line+'"]');
    if(el){ el.scrollIntoView({block:'center',behavior:'smooth'}); el.classList.add('active'); }
  });

  /* 竖排按钮 */
  var rail = document.querySelector('.sl-a');
  if(rail){
    Array.prototype.forEach.call(rail.children, function(el){
      var txt = (el.innerText||'').replace(/\s/g,'');
      el.style.cursor='pointer';
      el.addEventListener('click', function(){
        if(txt.indexOf('答案')>=0){ var a=panel.querySelector('.local-sec.ans'); a.classList.remove('collapsed'); a.scrollIntoView({behavior:'smooth'}); }
        else if(txt.indexOf('答题卡')>=0){ document.getElementById('single_left').scrollIntoView({behavior:'smooth'}); }
        else if(txt.indexOf('错题')>=0){ var g=panel.querySelector('.local-sec.ana'); g.classList.remove('collapsed'); g.scrollIntoView({behavior:'smooth'}); }
        else if(txt.indexOf('重新测试')>=0||txt.indexOf('返回测试')>=0){
          if(confirm('离线版本不支持重做，返回目录？')) location.href='index.html';
        }
      });
    });
  }
})();
"""


def strip_previous(soup: BeautifulSoup) -> None:
    """去掉上一次注入的本地元素，保证可以重复运行。"""
    for sel in ("#local-bar", ".local-panel", "link[href='assets/app.css']"):
        for el in soup.select(sel):
            el.decompose()
    for sc in soup.find_all("script"):
        if sc.get("id") == "local-data" or (sc.get("src") or "").endswith("assets/app.js"):
            sc.decompose()


def clean(soup: BeautifulSoup) -> None:
    """去掉付费墙、客服浮窗、外链、无用弹层。"""
    for el in soup.find_all("link", rel="icon"):
        el.decompose()
    # 站点顶栏 / 面包屑 / 右侧竖排按钮（本地版都不需要）
    for sel in ("div.t_a", ".course-a", ".sl-a"):
        for el in soup.select(sel):
            el.decompose()

    # 底部/顶部广告条
    for sel in ("#ielts_bottom_banner_vue", "#ielts_top_banner_vue", "[id*='banner_vue']", ".close_font"):
        for el in soup.select(sel):
            el.decompose()
    # 地区活动入口 / 客服悬浮窗
    for sel in (
        "#rgaTopEntry",
        "#chatBtn",
        ".qimo_chatpup",
        "#qimo_showNewMsg",
        "#maskChat",
        "#qimo_badge",
    ):
        for el in soup.select(sel):
            el.decompose()
    # 付费墙按钮
    for el in soup.find_all(string=re.compile(r"解锁机经真题答案解析")):
        target = el.find_parent(["a", "div", "button", "span"])
        if target:
            target.decompose()
    # 客服浮窗
    for sel in (".consult", ".kefu", "#kefu", ".service-btn", ".customer-service"):
        for el in soup.select(sel):
            el.decompose()
    for el in soup.find_all(string=re.compile(r"咨询客服")):
        p = el.find_parent(["div", "a", "button"])
        if p and ("position: fixed" in (p.get("style") or "") or "fixed" in " ".join(p.get("class", []))):
            p.decompose()
    # iframe / 广告位
    for el in soup.find_all(["iframe"]):
        el.decompose()
    # 外链全部失效化
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith(("http://", "https://", "//")) or href.startswith("/"):
            a["href"] = "javascript:void(0)"
            a["class"] = (a.get("class") or []) + ["dead-link"]


INDEX_TMPL = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>雅思听力机经 · 本地题库</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f5f6f8;color:#1f2328;
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei","PingFang SC",sans-serif}
header{background:#fff;border-bottom:1px solid #e9ebef;position:sticky;top:0;z-index:20}
.hd{max-width:1180px;margin:0 auto;padding:16px 20px;display:flex;align-items:center;gap:14px}
.logo{width:38px;height:38px;border-radius:10px;display:grid;place-items:center;color:#fff;
  font-weight:700;font-size:14px;background:linear-gradient(135deg,#2563eb,#7c3aed)}
h1{margin:0;font-size:17px;font-weight:650}
.sub{color:#6b7280;font-size:12.5px;margin-top:2px}
.navlink{margin-left:auto;padding:8px 14px;border:1px solid #e5e7eb;border-radius:999px;font-size:13px;color:#374151;background:#fff}
.navlink:hover{border-color:#bfdbfe;color:#2563eb;background:#eff6ff}
.search{margin-left:12px;position:relative}
.search input{width:300px;padding:9px 14px 9px 34px;border:1px solid #e5e7eb;border-radius:999px;
  font-size:13.5px;outline:none;background:#fafbfc}
.search input:focus{border-color:#2563eb;box-shadow:0 0 0 3px #eff6ff;background:#fff}
.search svg{position:absolute;left:12px;top:50%;transform:translateY(-50%);color:#9ca3af}
.wrap{max-width:1180px;margin:18px auto 60px;padding:0 20px}
.bar{display:flex;align-items:center;gap:8px;margin-bottom:14px;flex-wrap:wrap}
.chip{border:1px solid #e5e7eb;background:#fff;color:#6b7280;border-radius:999px;
  padding:5px 12px;font-size:12.5px;cursor:pointer}
.chip.on{background:#2563eb;border-color:#2563eb;color:#fff}
.count{margin-left:auto;color:#9ca3af;font-size:12.5px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:14px}
.card{display:block;background:#fff;border:1px solid #e9ebef;border-radius:10px;padding:15px 16px;
  text-decoration:none;color:inherit;transition:.15s}
.card:hover{border-color:#bfdbfe;box-shadow:0 6px 20px rgba(37,99,235,.08);transform:translateY(-1px)}
.c1{display:flex;align-items:center;gap:8px;margin-bottom:6px}
.code{font-size:12px;color:#2563eb;font-weight:600}
.sec{font-size:11px;color:#6b7280;border:1px solid #e9ebef;border-radius:999px;padding:1px 8px}
.name{font-size:16px;font-weight:600;margin-bottom:6px;line-height:1.4}
.c2{font-size:12px;color:#6b7280;display:flex;gap:12px;flex-wrap:wrap}
.c3{font-size:11.5px;color:#9ca3af;margin-top:6px}
.empty{display:none;padding:60px 0;text-align:center;color:#9ca3af;font-size:14px}
@media (max-width:640px){.search input{width:150px}.hd{flex-wrap:wrap}}
</style></head>
<body>
<header><div class="hd">
  <div class="logo">机经</div>
  <div><h1>雅思听力机经 · 本地题库</h1><div class="sub">__SUB__</div></div>
  <a class="navlink" href="notebook.html">📒 笔记本</a>
  <div class="search">
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
    <input id="q" type="search" placeholder="搜索编号 / 名称 / 场景" autocomplete="off"/>
  </div>
</div></header>
<div class="wrap">
  <div class="bar">
    <button class="chip on" data-part="0">全部</button>
    <button class="chip" data-part="1">Part 1</button>
    <button class="chip" data-part="2">Part 2</button>
    <button class="chip" data-part="3">Part 3</button>
    <button class="chip" data-part="4">Part 4</button>
    <span class="count" id="count"></span>
  </div>
  <div class="grid" id="grid">
__CARDS__
  </div>
  <div class="empty" id="empty">没有匹配的机经</div>
</div>
<script>
(function(){
  var q=document.getElementById('q'), grid=document.getElementById('grid'),
      cards=[].slice.call(document.querySelectorAll('.card')),
      chips=[].slice.call(document.querySelectorAll('.chip')),
      count=document.getElementById('count'), empty=document.getElementById('empty'),
      part='0';
  function apply(){
    var kw=(q.value||'').trim().toLowerCase(), n=0;
    cards.forEach(function(c){
      var okPart = part==='0' || c.dataset.part===part;
      var okKw = !kw || c.dataset.k.toLowerCase().indexOf(kw)>=0;
      var show = okPart && okKw;
      c.style.display = show ? '' : 'none';
      if(show) n++;
    });
    count.textContent = '共 ' + n + ' 篇';
    empty.style.display = n ? 'none' : 'block';
  }
  chips.forEach(function(b){ b.addEventListener('click', function(){
    chips.forEach(function(x){ x.classList.remove('on'); });
    b.classList.add('on'); part=b.dataset.part; apply();
  });});
  q.addEventListener('input', apply);
  apply();
})();
</script>
</body></html>"""


def build_index(items: list[dict]) -> None:
    def card(it: dict) -> str:
        k = " ".join([it.get("code", ""), it.get("name", ""), it.get("scene", "")])
        return (
            f'<a class="card" href="{it["sid"]}.html" data-part="{it.get("part", "")}" '
            f'data-k="{k.replace(chr(34), "&quot;")}">'
            f'<div class="c1"><span class="code">{it.get("code", "")}</span>'
            f'<span class="sec">Section {it.get("part", "-")}</span></div>'
            f'<div class="name">{it.get("name", "")}</div>'
            f'<div class="c2"><span>{it.get("scene", "")}</span>'
            f'{"<span>命中 " + str(it["hitNum"]) + " 次</span>" if it.get("hitNum") else ""}</div>'
            f'<div class="c3">题号 {it.get("qrange", "-")} · 原文 {it.get("lines", 0)} 句 · '
            f'答案 {it.get("ans", 0)} 条</div></a>'
        )

    total_lines = sum(it.get("lines", 0) for it in items)
    total_ans = sum(it.get("ans", 0) for it in items)
    sub = f"{len(items)} 篇 · 听力原文 {total_lines} 句 · 原文推断答案 {total_ans} 条 · 全部离线"
    html = (
        INDEX_TMPL.replace("__CARDS__", "\n".join(card(it) for it in items))
        .replace("__SUB__", sub)
    )
    (SNAP / "index.html").write_text(html, encoding="utf-8")


def main() -> int:
    data = json.loads(DATA.read_text(encoding="utf-8"))["items"]
    by_sid = {it["sId"]: it for it in data}
    order = [it["sId"] for it in data]

    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / "app.css").write_text(APP_CSS, encoding="utf-8")
    (ASSETS / "app.js").write_text(APP_JS, encoding="utf-8")

    done = 0
    for idx, sid in enumerate(order):
        p = SNAP / f"{sid}.html"
        raw_p = SNAP / f"{sid}.raw.html"
        if not raw_p.exists() and not p.exists():
            print(f"跳过（无快照）：{sid}")
            continue
        raw0 = (raw_p if raw_p.exists() else p).read_text(encoding="utf-8")
        it = by_sid[sid]
        raw = localize_external(raw0)
        soup = BeautifulSoup(raw, "lxml")
        strip_previous(soup)
        clean(soup)

        # 注入样式与脚本
        head = soup.head or soup.new_tag("head")
        css = soup.new_tag("link", rel="stylesheet", href="assets/app.css")
        head.append(css)

        qp = Path("gen2") / f"{sid}.json"
        qtrans = {}
        if qp.exists():
            try:
                for row in json.loads(qp.read_text(encoding="utf-8")).get("items", []):
                    qtrans[str(row.get("n"))] = row
            except json.JSONDecodeError:
                qtrans = {}

        gen_path = Path("gen") / f"{sid}.json"
        gen = {}
        if gen_path.exists():
            try:
                gen = json.loads(gen_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                gen = {}

        ana_path = Path("analysis") / f"{sid}.json"
        analysis = None
        if ana_path.exists():
            try:
                analysis = json.loads(ana_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                analysis = None

        terms = dict(gen.get("terms") or {})
        if not terms and analysis:
            for para in analysis.get("paras") or []:
                for zh, en in re.findall(r"\[\[([^\]|]+)\|([^\]]+)\]\]", para):
                    terms.setdefault(en, zh)

        ai_map = {}
        for cand in (Path("site/ai_enrichment.json"), Path("out/ai_dryrun.json")):
            if cand.exists():
                try:
                    all_ai = json.loads(cand.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    continue
                ent = all_ai.get(sid) or {}
                ai_map = ent.get("items") or {}
                if ai_map:
                    break

        kinds = question_kinds(it.get("questions", ""), it.get("answers") or [])
        enriched_answers = []
        for a in it.get("answers") or []:
            b = dict(a)
            k = kinds.get(str(a["num"]), {"kind": "fill", "gradable": False})
            b["kind"] = k["kind"]
            b["gradable"] = k["gradable"]
            ai = ai_map.get(str(a["num"])) or {}
            if ai.get("status") == "ok" and ai.get("answer"):
                b["aiAnswer"] = ai["answer"]
                b["aiReason"] = ai.get("reason_zh", "")
                b["aiEvidence"] = ai.get("evidence", "")
                b["aiConfidence"] = ai.get("confidence", "")
                b["aiQzh"] = ai.get("q_zh", "")
                b["aiOpts"] = ai.get("opts_zh", {})
            enriched_answers.append(b)

        payload = {
            "sid": sid,
            "code": it.get("code", ""),
            "name": it.get("name", ""),
            "part": it.get("part", ""),
            "scene": it.get("scene", ""),
            "qrange": it.get("qrange", ""),
            "audio": it.get("audio", ""),
            "prev": order[idx - 1] if idx > 0 else "",
            "next": order[idx + 1] if idx < len(order) - 1 else "",
            "transcript": it.get("transcript", []),
            "answers": enriched_answers,
            "analysis": analysis,
            "terms": terms,
            "summary": gen.get("summary") or "",
            "qtrans": qtrans,
        }
        data_tag = soup.new_tag("script", id="local-data", type="application/json")
        data_tag.string = json.dumps(payload, ensure_ascii=False)
        soup.body.append(data_tag)
        nb = soup.new_tag("script", src="assets/nb-store.js")
        soup.body.append(nb)
        js = soup.new_tag("script", src="assets/app.js")
        soup.body.append(js)

        p.write_text(str(soup), encoding="utf-8")
        done += 1

    build_index(
        [
            {
                "sid": it["sId"],
                "code": it.get("code", ""),
                "name": it.get("name", ""),
                "part": it.get("part", ""),
                "scene": it.get("scene", ""),
                "qrange": it.get("qrange", ""),
                "hitNum": it.get("hitNum", 0),
                "lines": len(it.get("transcript", [])),
                "ans": sum(1 for a in it.get("answers", []) if a.get("answer")),
            }
            for it in data
        ]
    )
    print(f"已增强 {done} 个页面，索引：{SNAP/'index.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
