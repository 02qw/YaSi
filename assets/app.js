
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
