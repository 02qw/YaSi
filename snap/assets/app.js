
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
    '<a href="index.html">目录</a><a href="javascript:window.print()">打印</a>';
  document.body.insertBefore(bar, document.body.firstChild);

  /* ---------- 右栏 ---------- */
  var right = document.querySelector('.single_right_in');
  if(!right) return;
  var origin = right.querySelector('#stDiv1') || right.firstElementChild;
  if(origin) origin.style.display='none';

  var ans = data.answers||[];
  var lines = data.transcript||[];
  var panel = document.createElement('div');
  panel.className='local-panel';
  panel.innerHTML =
    '<div class="local-head"><span class="t">答案解析</span>'+
      '<span class="tag">本地整理版</span></div>'+
    (data.audio? '<div class="local-audio"><audio controls preload="metadata" src="'+data.audio+'"></audio></div>':'')+
    '<div class="local-sec ans collapsed"><div class="local-sec-h">'+
      '<span>答案速查</span><span class="n">'+ans.length+' 题</span><span class="sp"></span><span class="chev">▾</span></div>'+
      '<div class="local-body" id="body-answers"></div></div>'+
    '<div class="local-sec tr collapsed"><div class="local-sec-h">'+
      '<span>听力原文</span><span class="n">'+lines.length+' 句</span><span class="sp"></span>'+
      '<button id="toggle-cn">隐藏译文</button><span class="chev">▾</span></div>'+
      '<div class="local-body" id="body-transcript"></div></div>'+
    '<div class="local-sec ana"><div class="local-sec-h">'+
      '<span>精简解析</span><span class="n">'+(data.analysis? (data.analysis.title||'') : '待生成')+'</span>'+
      '<span class="sp"></span><span class="chev">▾</span></div>'+
      '<div class="local-body" id="body-analysis"></div></div>';
  right.insertBefore(panel, right.firstChild);

  /* 折叠 / 展开 */
  Array.prototype.forEach.call(panel.querySelectorAll('.local-sec-h'), function(h){
    h.addEventListener('click', function(e){
      if(e.target.closest('button')) return;
      var sec = h.parentElement;
      sec.classList.toggle('collapsed');
    });
  });

  /* 答案表 */
  panel.querySelector('#body-answers').innerHTML =
    '<div class="local-note">官方「正确答案 / 解析」是题库 VIP 内容，当前账号不返回。'+
    '下表是从听力原文 (Qxx) 标注处推导的答案与定位句，供校对。</div>'+
    '<table class="local-ans"><thead><tr><th>题号</th><th>答案</th><th>原文定位句</th></tr></thead><tbody>'+
    ans.map(function(a){
      var cell = a.answer ? '<span style="color:#0f766e;font-weight:650">'+esc(a.answer)+'</span>'
                          : (a.mc ? '<span style="color:#9ca3af">选择题</span>'
                                  : '<span style="color:#9ca3af">—</span>');
      return '<tr data-line="'+a.line+'" data-num="'+a.num+'"><td class="n">'+a.num+'</td><td class="a">'+cell+'</td>'+
        '<td class="s">'+esc(a.en)+(a.zh?'<br><span style="color:#9ca3af">'+esc(a.zh)+'</span>':'')+'</td></tr>';
    }).join('')+'</tbody></table>';

  /* 原文 */
  panel.querySelector('#body-transcript').innerHTML =
    '<div class="lt-wrap cn" id="lt-wrap">'+ lines.map(function(t,i){
      var hit = t.q && t.q!=='0';
      var inline = /\(\s*Q\s*\d+\s*\)/.test(t.en||'');
      var badge = hit && !inline ? '<span class="qtag">Q'+esc(t.q)+'</span>' : '';
      return '<div class="lt-line '+(hit?'hit':'')+'" data-line="'+i+'" data-q="'+esc(t.q||'')+'"><div class="no">'+(i+1)+'</div><div>'+
        '<div class="en">'+esc(t.en).replace(/\(\s*Q\s*(\d+)\s*\)/g,'<span class="qtag">Q$1</span>')+badge+'</div>'+
        (t.zh?'<div class="zh">'+esc(t.zh)+'</div>':'')+'</div></div>';
    }).join('')+'</div>';

  /* 精简解析 */
  (function(){
    var box = panel.querySelector('#body-analysis');
    var an = data.analysis;
    if(!an || !an.paras || !an.paras.length){
      box.innerHTML = '<div style="color:#9ca3af;font-size:12.5px;padding:8px 2px">这一篇的精简解析还没生成。</div>';
      return;
    }
    box.innerHTML = '<div class="ana-wrap">' + an.paras.map(function(p){
      var html = esc(p).replace(/\[\[([^\]|]+)\|([^\]]+)\]\]/g, function(_, zh, en){
        return '<span class="ans" data-en="'+esc(en)+'">'+zh+'</span>\u2060<span class="en">（'+en+'）</span>';
      });
      return '<p>'+html+'</p>';
    }).join('') + '</div>';
  })();

  panel.querySelector('#toggle-cn').onclick = function(){
    CN=!CN; this.textContent = CN? '隐藏译文':'显示译文';
    panel.querySelector('#lt-wrap').classList.toggle('cn', CN);
  };

  function flash(el){
    el.classList.add('flash');
    setTimeout(function(){el.classList.remove('flash');},1600);
  }

  /* 答案行 → 定位到原文 */
  panel.querySelector('#body-answers').addEventListener('click',function(e){
    var tr=e.target.closest('tr[data-line]'); if(!tr) return;
    var el=panel.querySelector('.lt-line[data-line="'+tr.dataset.line+'"]');
    if(el){ el.scrollIntoView({block:'center',behavior:'smooth'}); flash(el); }
  });

  /* 点题目里的空 → 右侧高亮对应 */
  function expand(sec){ if(sec) sec.classList.remove('collapsed'); }
  function scrollIn(box, el){
    if(!box || !el) return;
    var cr = box.getBoundingClientRect(), er = el.getBoundingClientRect();
    box.scrollTop += (er.top - cr.top) - box.clientHeight/2 + er.height/2;
  }
  function clearActive(){
    Array.prototype.forEach.call(panel.querySelectorAll('.active'), function(el){ el.classList.remove('active'); });
  }
  function focusQuestion(n){
    n = String(n);
    clearActive();
    var ansSec = panel.querySelector('.local-sec.ans');
    var ansOpen = ansSec && !ansSec.classList.contains('collapsed');

    var row = panel.querySelector('#body-answers tr[data-num="'+n+'"]');
    if(row) row.classList.add('active');

    var answer = '';
    for(var i=0;i<ans.length;i++){ if(String(ans[i].num)===n){ answer = ans[i].answer || ''; break; } }

    var trSec = panel.querySelector('.local-sec.tr');
    var trOpen = trSec && !trSec.classList.contains('collapsed');
    var first = null;
    Array.prototype.forEach.call(panel.querySelectorAll('.lt-line'), function(l){
      if(l.getAttribute('data-q') === n){ l.classList.add('active'); if(!first) first = l; }
    });


    var firstMark2 = null;
    if(answer){
      var firstMark = null;
      Array.prototype.forEach.call(panel.querySelectorAll('.ana-wrap .ans[data-en]'), function(m){
        if(m.getAttribute('data-en') === answer){ m.classList.add('active'); if(!firstMark){ firstMark = m; firstMark2 = m; } }
      });
      var anaSec = panel.querySelector('.local-sec.ana');
      var anaOpen = anaSec && !anaSec.classList.contains('collapsed');
    }

    // 等折叠/展开完成后再滚动，保证高亮落在可视区中间
    setTimeout(function(){
      if(row && ansOpen) scrollIn(panel.querySelector('#body-answers'), row);
      if(first && trOpen) scrollIn(panel.querySelector('#body-transcript'), first);
      if(firstMark2 && anaOpen) scrollIn(panel.querySelector('#body-analysis'), firstMark2);
    }, 50);
  }

  Array.prototype.forEach.call(document.querySelectorAll('input[question-num]'), function(inp){
    var n = inp.getAttribute('question-num');
    if(!n) return;
    inp.style.cursor = 'pointer';
    inp.title = '定位 Q'+n;
    inp.addEventListener('click', function(e){ e.preventDefault(); focusQuestion(n); });
  });

  /* 竖排按钮 */
  var rail=document.querySelector('.sl-a');
  if(rail){
    Array.prototype.forEach.call(rail.children,function(el){
      var txt=(el.innerText||'').replace(/\s/g,'');
      el.style.cursor='pointer';
      el.addEventListener('click',function(){
        if(txt.indexOf('答案')>=0){
          var a=panel.querySelector('.local-sec.ans'); a.classList.remove('collapsed');
          a.scrollIntoView({behavior:'smooth'});
        }
        else if(txt.indexOf('答题卡')>=0){ document.getElementById('single_left').scrollIntoView({behavior:'smooth'}); }
        else if(txt.indexOf('错题')>=0){
          var g=panel.querySelector('.local-sec.ana'); g.classList.remove('collapsed');
          g.scrollIntoView({behavior:'smooth'});
        }
        else if(txt.indexOf('重新测试')>=0||txt.indexOf('返回测试')>=0){
          if(confirm('离线版本不支持重做，返回目录？')) location.href='index.html';
        }
      });
    });
  }
})();
