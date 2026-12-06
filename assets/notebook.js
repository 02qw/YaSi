/* 笔记本 + 抽背模式 */
(function () {
  var app = document.getElementById('app');
  var titleEl = document.getElementById('page-title');
  var subEl = document.getElementById('page-sub');
  var actionsEl = document.getElementById('hd-actions');
  var toastEl = document.getElementById('toast');
  var importFile = document.getElementById('import-file');

  var SETTINGS_KEY = 'ielts_nb_settings';
  function settings(){ try { return JSON.parse(localStorage.getItem(SETTINGS_KEY) || '{}'); } catch(e){ return {}; } }
  function saveSettings(v){ try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(v)); } catch(e){} }
  function allowUngradable(){ return !!settings().allowUngradable; }

  var INDEX = null;          // library_index.json
  var byId = {};             // sid -> 索引项
  var current = null;        // 当前抽背：{nbId, sid, data, graded}
  var lastSid = null;        // 避免连续抽同一篇

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }
  function toast(msg) {
    toastEl.textContent = msg;
    toastEl.hidden = false;
    clearTimeout(toastEl._t);
    toastEl._t = setTimeout(function () { toastEl.hidden = true; }, 1800);
  }
  function go(hash) { location.hash = hash; }
  function nbById(id) { return NBStore.list().filter(function (n) { return n.id === id; })[0]; }

  /* ---------- 判分 ---------- */
  function norm(s) {
    return String(s == null ? '' : s)
      .toLowerCase()
      .replace(/[’‘]/g, "'").replace(/[“”]/g, '"')
      .replace(/\s+/g, ' ')
      .replace(/[.。]$/, '')
      .trim();
  }
  function variants(ans) {
    var a = norm(ans), out = {};
    out[a] = 1;
    out[a.replace(/,/g, '')] = 1;
    out[a.replace(/[.,]/g, '')] = 1;
    out[a.replace(/[–—-]/g, ' ')] = 1;
    var m = a.match(/^(.*)\(([^)]+)\)(.*)$/);
    if (m) { out[norm(m[1] + m[3])] = 1; out[norm(m[1] + m[2] + m[3])] = 1; }
    return Object.keys(out);
  }
  function letterSet(s) {
    var m = String(s || '').toUpperCase().match(/[A-H]/g) || [];
    m.sort();
    return m.join('');
  }
  function isCorrect(val, ans) {
    if (!ans) return false;
    // 纯字母答案：忽略顺序、逗号、空格（B,D / bd / D B 都算对）
    if (/^[A-H](\s*[,，/ ]\s*[A-H])*$/i.test(String(ans).trim())) {
      return letterSet(val) === letterSet(ans);
    }
    var v = variants(ans), x = norm(val);
    return v.indexOf(x) >= 0;
  }

  /* ---------- 数据加载 ---------- */
  function loadIndex() {
    if (INDEX) return Promise.resolve(INDEX);
    return fetch('library_index.json').then(function (r) { return r.json(); }).then(function (list) {
      INDEX = list;
      list.forEach(function (it) { byId[it.sid] = it; });
      return list;
    });
  }
  function loadItem(sid) {
    return fetch('library/' + sid + '.json').then(function (r) { return r.json(); });
  }

  /* ---------- 首页：笔记本列表 ---------- */
  function viewList() {
    titleEl.textContent = '笔记本';
    subEl.textContent = '把做过的篇目收进本子，随时抽背';
    actionsEl.innerHTML =
      '<label class="switch"><input type="checkbox" id="allow-ungradable"' + (allowUngradable() ? ' checked' : '') + '> 允许无可判分篇目</label>' +
      '<button id="new-nb" class="primary">＋ 新建笔记本</button>' +
      '<button id="export-nb">导出备份</button>' +
      '<button id="import-nb">导入恢复</button>';

    var nbs = NBStore.list();
    var html = '';
    if (!nbs.length) {
      html = '<div class="nb-empty">还没有笔记本<br><span class="muted">点右上角「新建笔记本」，或在任意详情页点「加入笔记本」</span></div>';
    } else {
      html = '<div class="grid">' + nbs.map(function (nb) {
        var weak = nb.items.filter(function (it) { return it.weight === 3; }).length;
        var withBlank = nb.items.filter(function (it) { return byId[it.sid] && byId[it.sid].hasBlanks; }).length;
        return '<div class="nb" data-id="' + nb.id + '">' +
          '<h3>' + esc(nb.name) + '</h3>' +
          '<div class="meta"><span>' + nb.items.length + ' 篇</span>' +
          (weak ? '<span>薄弱 ' + weak + ' 篇</span>' : '') +
          '<span>可抽背 ' + withBlank + ' 篇</span></div>' +
          '<div class="acts">' +
          '<a href="#/nb/' + nb.id + '"><button>打开</button></a>' +
          '<button class="rename" data-id="' + nb.id + '">重命名</button>' +
          '<button class="danger del" data-id="' + nb.id + '">删除</button>' +
          '</div></div>';
      }).join('') + '</div>';
    }
    app.innerHTML = html;

    var allowCb = document.getElementById('allow-ungradable');
    allowCb.onchange = function () {
      var v = settings(); v.allowUngradable = allowCb.checked; saveSettings(v);
      toast(allowCb.checked ? '已允许抽到无可判分篇目' : '抽背将跳过无可判分篇目');
    };
    document.getElementById('new-nb').onclick = function () {
      var name = prompt('笔记本名称', '新笔记本');
      if (name === null) return;
      var nb = NBStore.create(name);
      toast('已创建「' + nb.name + '」');
      render();
    };
    document.getElementById('export-nb').onclick = function () {
      var blob = new Blob([NBStore.exportText()], { type: 'application/json' });
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'ielts-notebooks-' + new Date().toISOString().slice(0, 10) + '.json';
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
      toast('已导出备份');
    };
    document.getElementById('import-nb').onclick = function () { importFile.click(); };
    importFile.onchange = function () {
      var f = importFile.files[0];
      if (!f) return;
      var reader = new FileReader();
      reader.onload = function () {
        try {
          var n = NBStore.importText(reader.result);
          toast('已导入 ' + n + ' 个笔记本');
          render();
        } catch (e) { toast('导入失败：' + e.message); }
      };
      reader.readAsText(f, 'utf-8');
      importFile.value = '';
    };

    Array.prototype.forEach.call(app.querySelectorAll('.rename'), function (b) {
      b.onclick = function () {
        var nb = nbById(b.dataset.id); if (!nb) return;
        var name = prompt('重命名笔记本', nb.name);
        if (name === null) return;
        NBStore.rename(nb.id, name);
        render();
      };
    });
    Array.prototype.forEach.call(app.querySelectorAll('.del'), function (b) {
      b.onclick = function () {
        var nb = nbById(b.dataset.id); if (!nb) return;
        if (!confirm('删除笔记本「' + nb.name + '」？\n本子里的篇目不会被删除，只删除这个分类。')) return;
        NBStore.remove(nb.id);
        toast('已删除');
        render();
      };
    });
  }

  /* ---------- 详情页 ---------- */
  function viewNotebook(id) {
    var nb = nbById(id);
    if (!nb) { go('#/'); return; }
    titleEl.textContent = nb.name;
    subEl.textContent = '笔记本 · ' + nb.items.length + ' 篇';
    actionsEl.innerHTML = '<a href="#/"><button>← 返回列表</button></a>';

    var items = nb.items.map(function (it) {
      return { meta: byId[it.sid] || null, item: it };
    }).filter(function (x) { return x.meta; });

    var canRecall = items.some(function (x) {
      return x.meta.hasBlanks && (x.meta.gradableCount > 0 || allowUngradable());
    });
    var html =
      '<div class="detail-head">' +
      '<h2>' + esc(nb.name) + '</h2>' +
      '<span class="muted">' + items.length + ' 篇</span>' +
      '<span class="sp"></span>' +
      '<button id="add-items">＋ 添加题目</button>' +
      '<button id="start-recall" class="primary"' + (canRecall ? '' : ' disabled') + '>开始抽背</button>' +
      '</div>';

    if (!items.length) {
      html += '<div class="empty">这个笔记本还是空的<br><span class="muted">点「添加题目」从 252 篇题库里挑几篇，或在详情页点「加入笔记本」</span></div>';
    } else if (!canRecall) {
      html += '<div class="empty">本子里都是纯选择题篇目，暂不支持抽背<br><span class="muted">添加含填空题的篇目后再试</span></div>';
    }

    html += items.map(function (x) {
      var m = x.meta, weak = x.item.weight === 3;
      var g = m.gradableCount || 0;
      return '<div class="item" data-sid="' + m.sid + '">' +
        '<span class="code">' + esc(m.code) + '</span>' +
        '<a class="name" href="' + m.sid + '.html">' + esc(m.name) + '</a>' +
        '<span class="meta">Section ' + esc(m.part) + ' · ' + esc(m.scene) + '</span>' +
        (g > 0 ? '<span class="meta">可判分 ' + g + ' 空</span>' : '<span class="meta">无可判分空</span>') +
        (weak ? '<span class="weak">薄弱</span>' : '') +
        '<span class="sp"></span>' +
        '<div class="acts">' +
        (m.hasBlanks ? '<button class="recall-one" data-sid="' + m.sid + '"' + ((g > 0 || allowUngradable()) ? '' : ' disabled title="本篇没有可判分的填空题"') + '>抽背</button>' : '') +
        '<button class="toggle-weak" data-sid="' + m.sid + '">' + (weak ? '取消薄弱' : '标为薄弱') + '</button>' +
        '<button class="danger rm" data-sid="' + m.sid + '">移除</button>' +
        '</div></div>';
    }).join('');
    app.innerHTML = html;

    document.getElementById('add-items').onclick = function () { openAddModal(nb.id); };
    var startBtn = document.getElementById('start-recall');
    if (startBtn) startBtn.onclick = function () {
      if (!canRecall) return;
      var target = pickWeighted(nb, null);
      if (target) go('#/recall/' + nb.id + '/' + target);
    };

    Array.prototype.forEach.call(app.querySelectorAll('.recall-one'), function (b) {
      b.onclick = function () { go('#/recall/' + nb.id + '/' + b.dataset.sid); };
    });
    Array.prototype.forEach.call(app.querySelectorAll('.toggle-weak'), function (b) {
      b.onclick = function () {
        var w = NBStore.toggleWeak(nb.id, b.dataset.sid);
        toast(w === 3 ? '已标为薄弱（抽中权重 ×3）' : '已取消薄弱');
        render();
      };
    });
    Array.prototype.forEach.call(app.querySelectorAll('.rm'), function (b) {
      b.onclick = function () {
        if (!confirm('从「' + nb.name + '」移出这一篇？')) return;
        NBStore.removeItem(nb.id, b.dataset.sid);
        render();
      };
    });
  }

  /* ---------- 添加题目弹层 ---------- */
  function openAddModal(nbId) {
    var nb = nbById(nbId);
    var sel = {};
    nb.items.forEach(function (it) { sel[it.sid] = true; });

    var mask = document.createElement('div');
    mask.className = 'mask';
    mask.innerHTML =
      '<div class="modal">' +
      '<div class="mh"><h3>添加题目到「' + esc(nb.name) + '」</h3><button class="x">×</button></div>' +
      '<div class="mb">' +
      '<input class="search" id="pick-q" placeholder="搜索编号 / 名称 / 场景，例如 10T1P1、河狸、环境">' +
      '<div style="display:flex;gap:10px;align-items:center;margin:10px 0;">' +
      '<button id="pick-all-cur">全选当前列表</button>' +
      '<button id="pick-all">全选全部题库</button>' +
      '<span class="muted" id="pick-count"></span>' +
      '</div>' +
      '<div id="pick-list"></div>' +
      '</div>' +
      '<div class="mf"><span class="muted" id="pick-sel"></span><span style="flex:1"></span>' +
      '<button class="cancel">取消</button><button class="primary ok">加入</button></div>' +
      '</div>';
    document.body.appendChild(mask);

    var q = mask.querySelector('#pick-q');
    var listEl = mask.querySelector('#pick-list');

    function visible() {
      var kw = q.value.trim().toLowerCase();
      return (INDEX || []).filter(function (it) {
        if (!kw) return true;
        return (it.code + ' ' + it.name + ' ' + it.scene).toLowerCase().indexOf(kw) >= 0;
      });
    }
    function paint() {
      listEl.innerHTML = visible().map(function (it) {
        return '<label class="pick"><input type="checkbox" data-sid="' + it.sid + '"' +
          (sel[it.sid] ? ' checked' : '') + '>' +
          '<span class="c">' + esc(it.code) + '</span>' +
          '<span>' + esc(it.name) + '</span>' +
          '<span class="s">Section ' + esc(it.part) + ' · ' + esc(it.scene) + '</span>' +
          '<span class="sp"></span>' +
          (it.hasBlanks ? '' : '<span class="s">无填空</span>') +
          '</label>';
      }).join('') || '<div class="muted" style="padding:20px">没有匹配的题目</div>';
      var n = Object.keys(sel).filter(function (k) { return sel[k]; }).length;
      mask.querySelector('#pick-sel').textContent = '已选 ' + n + ' 篇';
      mask.querySelector('#pick-count').textContent = '当前列表 ' + visible().length + ' 篇';
    }

    listEl.addEventListener('change', function (e) {
      var cb = e.target.closest('input[type=checkbox]');
      if (!cb) return;
      sel[cb.dataset.sid] = cb.checked;
      paint();
    });
    q.addEventListener('input', paint);
    mask.querySelector('#pick-all-cur').onclick = function () {
      visible().forEach(function (it) { sel[it.sid] = true; });
      paint();
    };
    mask.querySelector('#pick-all').onclick = function () {
      (INDEX || []).forEach(function (it) { sel[it.sid] = true; });
      paint();
    };
    function close() { mask.remove(); }
    mask.querySelector('.x').onclick = close;
    mask.querySelector('.cancel').onclick = close;
    mask.querySelector('.ok').onclick = function () {
      var ids = Object.keys(sel).filter(function (k) { return sel[k]; });
      var added = NBStore.addItems(nbId, ids);
      close();
      toast(added ? '已加入 ' + added + ' 篇' : '都在本子里了');
      render();
    };
    paint();
  }

  /* ---------- 加权随机 ---------- */
  function pickWeighted(nb, avoidSid) {
    var allow = allowUngradable();
    var pool = nb.items.filter(function (it) {
      var m = byId[it.sid];
      return m && m.hasBlanks && (m.gradableCount > 0 || allow);
    });
    if (!pool.length) return null;
    if (pool.length === 1) return pool[0].sid;
    var cand = pool.filter(function (it) { return it.sid !== avoidSid; });
    if (!cand.length) cand = pool;
    var total = cand.reduce(function (s, it) { return s + (it.weight === 3 ? 3 : 1); }, 0);
    var r = Math.random() * total;
    for (var i = 0; i < cand.length; i++) {
      r -= (cand[i].weight === 3 ? 3 : 1);
      if (r <= 0) return cand[i].sid;
    }
    return cand[cand.length - 1].sid;
  }

  /* ---------- 抽背页 ---------- */
  function viewRecall(nbId, sid) {
    var nb = nbById(nbId);
    if (!nb) { go('#/'); return; }
    titleEl.textContent = '抽背模式';
    subEl.textContent = nb.name;
    actionsEl.innerHTML = '<a href="#/nb/' + nb.id + '"><button>退出抽背</button></a>';
    app.innerHTML = '<div class="muted" style="padding:40px;text-align:center">加载中…</div>';

    loadItem(sid).then(function (data) {
      current = { nbId: nbId, sid: sid, data: data, graded: false };
      renderRecall();
    }).catch(function () {
      app.innerHTML = '<div class="empty">这一篇的数据加载失败，请返回重试</div>';
    });
  }

  function renderRecall() {
    var d = current.data, nb = nbById(current.nbId);
    var answersByN = {};
    (d.answers || []).forEach(function (a) { if (a.answer) answersByN[String(a.num)] = a.answer; });

    var stemsHtml = d.stems.join('\n')
      .replace(/<input class="recall-input" data-n="(\d+)"[^>]*>/g, function (_, n) {
        return '<input class="recall-input" data-n="' + n + '" type="text" autocomplete="off" spellcheck="false">';
      });

    app.innerHTML =
      '<div class="recall-top">' +
      '<h2>' + esc(d.code) + ' ' + esc(d.name) + '</h2>' +
      '<span class="muted">Section ' + esc(d.part) + ' · ' + esc(d.qrange) + '</span>' +
      '<span class="sp"></span>' +
      '<button id="toggle-panel">展开完整解析</button>' +
      '</div>' +
      '<div class="stems" id="stems">' + stemsHtml + '</div>' +
      '<div style="max-width:820px;margin:16px auto;display:flex;gap:10px;align-items:center;flex-wrap:wrap">' +
      '<button id="submit" class="primary">交卷</button>' +
      '<span class="muted" id="hint">Tab / Enter 跳到下一个空；交卷后自动判分</span>' +
      '<span style="flex:1"></span>' +
      '<button id="toggle-weak">' + (itemWeight() === 3 ? '取消本篇薄弱' : '本篇薄弱') + '</button>' +
      '<button id="next">下一篇随机抽测 →</button>' +
      '</div>' +
      '<div id="judge"></div>';
    buildDrawer(d);

    var stems = document.getElementById('stems');
    // 给每个空位加上题号标签（匹配题放行首；填空题贴着空位）
    var kindByNum = {};
    (d.answers || []).forEach(function (a) { kindByNum[String(a.num)] = a.kind || 'fill'; });
    Array.prototype.forEach.call(stems.querySelectorAll('.recall-input'), function (inp) {
      var n = inp.getAttribute('data-n');
      if (!n) return;
      var tok = new RegExp('(^|[^0-9])' + n + '([^0-9]|$)');
      var kind = kindByNum[n] || 'fill';

      if (kind === 'matching') {
        var host = inp.parentElement;
        while (host && host !== stems && !(host.textContent || '').trim()) {
          host = host.parentElement;
        }
        if (!host) host = inp.parentElement;
        if (tok.test(host.textContent || '')) return;
        var above = host.parentElement;
        if (above && above !== stems && tok.test(above.textContent || '')) return;
        if (host.tagName === 'TD') {
          var tr = host.closest('tr');
          if (tr && tok.test(tr.textContent || '')) return;
        }
        var qs = document.createElement('span');
        qs.className = 'qnum';
        qs.textContent = n;
        host.insertBefore(qs, host.firstChild);
        return;
      }

      // 填空题：题号缺失时贴在空位前
      var before = '';
      try {
        var rg = document.createRange();
        rg.selectNodeContents(inp.parentElement);
        rg.setEndBefore(inp);
        before = rg.toString();
      } catch (e) { before = ''; }
      if (tok.test(before)) return;
      var tag = document.createElement('span');
      tag.className = 'qn';
      tag.textContent = n;
      inp.parentNode.insertBefore(tag, inp);
    });

    // 选择题：AI 有答案的，注入字母作答区
    var ansByNum = {};
    (d.answers || []).forEach(function (a) { ansByNum[String(a.num)] = a; });
    Array.prototype.forEach.call(stems.querySelectorAll(':scope > *'), function (block) {
      var txt = (block.textContent || '').replace(/\s+/g, ' ').trim();
      var m = txt.match(/^(\d+)(?!\d)/);
      if (!m) return;
      var a = ansByNum[m[1]];
      if (!a || a.kind !== 'mc' || !a.aiAnswer) return;
      var letters = Object.keys(a.aiOpts || {}).sort();
      if (!letters.length) return;
      var wrapEl = document.createElement('div');
      wrapEl.className = 'mc-answer';
      wrapEl.setAttribute('data-n', m[1]);
      var multi = /[,，/]/.test(String(a.aiAnswer));
      wrapEl.innerHTML = '<span class="mc-tip">作答（字母）：</span>';
      var inp = document.createElement('input');
      inp.className = 'recall-input mc-input';
      inp.setAttribute('data-n', m[1]);
      inp.setAttribute('placeholder', multi ? '如 B,D' : '输入字母');
      inp.setAttribute('autocomplete', 'off');
      wrapEl.appendChild(inp);
      letters.forEach(function (L) {
        var chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'mc-chip';
        chip.textContent = L;
        chip.onclick = function () {
          if (multi) {
            var cur = letterSet(inp.value).split('');
            var idx = cur.indexOf(L);
            if (idx >= 0) cur.splice(idx, 1); else cur.push(L);
            inp.value = cur.sort().join(',');
          } else {
            inp.value = L;
          }
        };
        wrapEl.appendChild(chip);
      });
      block.appendChild(wrapEl);
    });

    var inputs = Array.prototype.slice.call(stems.querySelectorAll('.recall-input'));
    inputs.forEach(function (inp, i) {
      inp.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === 'Tab') {
          e.preventDefault();
          var next = inputs[i + 1];
          if (next) next.focus();
        }
      });
    });
    if (inputs[0]) inputs[0].focus({preventScroll:true});

    document.getElementById('submit').onclick = submitRecall;
    document.getElementById('toggle-weak').onclick = function () {
      var w = NBStore.toggleWeak(current.nbId, current.sid);
      this.textContent = w === 3 ? '取消本篇薄弱' : '本篇薄弱';
      toast(w === 3 ? '已标为薄弱（抽中权重 ×3）' : '已取消薄弱');
    };
    document.getElementById('next').onclick = function () {
      var target = pickWeighted(nb, current.sid);
      if (!target) { toast('本子里没有可抽背的篇目'); return; }
      if (target === current.sid) { toast('本子只有一篇，重新默写这一篇'); }
      go('#/recall/' + current.nbId + '/' + target);
      render();
    };
    document.getElementById('toggle-panel').onclick = function () {
      var dr = document.getElementById('drawer');
      dr.classList.toggle('open');
      this.textContent = dr.classList.contains('open') ? '收起完整解析' : '展开完整解析';
    };

    setTimeout(function () {
      Array.prototype.forEach.call(document.querySelectorAll('.per-q'), function (w) {
        var btn = w.querySelector('button');
        if (btn) btn.onclick = function () { w.classList.toggle('open'); };
      });
    }, 0);
  }

  function itemWeight() {
    var nb = nbById(current.nbId);
    var it = nb && nb.items.filter(function (x) { return x.sid === current.sid; })[0];
    return it ? it.weight : 1;
  }

  function submitRecall() {
    if (current.graded) return;
    var d = current.data;
    var byNum = {};
    (d.answers || []).forEach(function (a) { byNum[String(a.num)] = a; });
    var inputs = Array.prototype.slice.call(document.querySelectorAll('.recall-input'));
    var right = 0, wrong = 0, blank = 0, gradableN = 0, ungraded = 0;

    inputs.forEach(function (inp) {
      var n = inp.getAttribute('data-n');
      var a = byNum[n] || null;
      var ans = a ? (a.aiAnswer || a.answer || '') : '';
      var grad = !!(a && a.gradable && ans);
      var val = inp.value.trim();
      inp.readOnly = true;

      if (!grad) {
        inp.classList.add('nograde');
        ungraded++;
        var tip0 = document.createElement('span');
        tip0.className = 'ans-tip nograde-tip';
        tip0.textContent = '无官方答案';
        inp.parentNode.insertBefore(tip0, inp.nextSibling);
        return;
      }

      gradableN++;
      if (a && a.aiAnswer) inp.classList.add('ai-graded');
      if (!val) { blank++; inp.classList.add('bad'); }
      else if (isCorrect(val, ans)) { right++; inp.classList.add('ok'); }
      else { wrong++; inp.classList.add('bad'); }

      if (!isCorrect(val, ans)) {
        var tip = document.createElement('span');
        tip.className = 'ans-tip';
        tip.textContent = '→ ' + ans;
        inp.parentNode.insertBefore(tip, inp.nextSibling);
      }
    });

    (d.answers || []).forEach(function (a) {
      if (!a.aiAnswer) return;
      var n = String(a.num);
      var host = document.querySelector('.mc-answer[data-n="' + n + '"]') ||
                 document.querySelector('.recall-input[data-n="' + n + '"]');
      if (!host) return;
      var note = document.createElement('div');
      note.className = 'ai-note';
      note.innerHTML = '<span class="ai-badge">AI</span> 推演答案：<b>' + esc(a.aiAnswer) + '</b>' +
        (a.aiReason ? ' · ' + esc(a.aiReason) : '') +
        (a.aiEvidence ? '<div class="muted" style="font-size:11.5px">原文：' + esc(a.aiEvidence) + '</div>' : '');
      host.parentNode.insertBefore(note, host.nextSibling);
    });

    var jd = document.getElementById('judge');
    jd.innerHTML = '<div class="judge"><span>可判分 ' + gradableN + ' 空：</span>' +
      '<span class="ok">对 ' + right + '</span>' +
      '<span class="bad">错 ' + wrong + '</span>' +
      '<span class="bad">未填 ' + blank + '</span>' +
      (ungraded ? '<span class="muted">· 另有 ' + ungraded + ' 空为选择题/配对题，无官方答案，不计分</span>' : '') +
      (gradableN ? '<span class="muted">· 错题已标红并显示正确答案</span>' : '') +
      (document.querySelector('.ai-graded') ? '<span class="muted">· 部分答案为 AI 推演，已标注</span>' : '') + '</div>';

    // 每题原句上下文
    Array.prototype.forEach.call(document.querySelectorAll('#stems > *'), function (block) {
      var ins = block.querySelectorAll('.recall-input');
      if (!ins.length) return;
      var nums = Array.prototype.slice.call(ins).map(function (i) { return i.getAttribute('data-n'); });
      var ctx = nums.map(function (n) {
        var q = (d.qtrans || {})[n];
        if (!q || !q.zh) return '';
        return '<div><b>Q' + n + '</b> ' + esc(q.en) + '<br><span class="zh">' + esc(q.zh) + '</span></div>';
      }).filter(Boolean).join('');
      if (!ctx) return;
      var wrap = document.createElement('div');
      wrap.className = 'per-q';
      wrap.innerHTML = '<button>查看本题原句 / 译文</button><div class="ctx">' + ctx + '</div>';
      block.appendChild(wrap);
    });

    document.getElementById('submit').disabled = true;
    document.getElementById('hint').textContent = '已交卷，可展开右侧完整解析或点每题下方查看原句';
    current.graded = true;
  }

  /* ---------- 解析抽屉 ---------- */
  function buildDrawer(d) {
    var answers = d.answers || [];
    var transcript = d.transcript || [];
    var ansByQ = {};
    answers.forEach(function (a) { if (a.answer) ansByQ[a.num] = a.answer; });

    function hl(text, answer) {
      if (!answer) return esc(text);
      var re = new RegExp('(?<![A-Za-z])' + esc(answer).replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?:s|es)?(?![A-Za-z])', 'gi');
      return esc(text).replace(re, function (m) { return '<span class="ans-hl">' + m + '</span>'; });
    }

    var drawer = document.createElement('div');
    drawer.className = 'drawer';
    drawer.id = 'drawer';
    drawer.innerHTML =
      '<div class="dh"><h3>' + esc(d.code) + ' ' + esc(d.name) + '</h3><button class="x">×</button></div>' +
      '<div class="db">' +
      (d.audio ? '<div class="card"><h4>音频</h4><audio controls preload="metadata" style="width:100%" src="' + esc(d.audio) + '"></audio></div>' : '') +
      '<div class="card"><h4>答案速查</h4><table class="ans"><thead><tr><th>题号</th><th>答案</th></tr></thead><tbody>' +
      answers.map(function (a) {
        var cell;
        if (a.aiAnswer) cell = '<b style="color:#0f766e">' + esc(a.aiAnswer) + '</b> <span class="ai-badge">AI</span>' +
          (a.aiReason ? '<div class="muted" style="font-size:11.5px">' + esc(a.aiReason) + '</div>' : '');
        else if (a.kind === 'mc' || a.kind === 'matching') cell = '<span class="muted">无官方答案</span>';
        else cell = esc(a.answer || '—');
        return '<tr><td>' + a.num + '</td><td>' + cell + '</td></tr>';
      }).join('') + '</tbody></table></div>' +
      (d.summary ? '<div class="card"><h4>超级精简解析</h4><div>' + esc(d.summary) + '</div></div>' : '') +
      '<div class="card"><h4>听力原文</h4><div class="lt">' +
      transcript.map(function (t, i) {
        var hit = t.q && t.q !== '0';
        return '<div class="line"><div class="no">' + (i + 1) + '</div><div>' +
          '<div>' + hl(t.en || '', ansByQ[t.q] || '') + (hit ? '<span class="qtag">Q' + esc(t.q) + '</span>' : '') + '</div>' +
          (t.zh ? '<div class="zh">' + esc(t.zh) + '</div>' : '') + '</div></div>';
      }).join('') + '</div></div>' +
      '</div>';
    document.body.appendChild(drawer);
    drawer.querySelector('.x').onclick = function () {
      drawer.classList.remove('open');
      document.getElementById('toggle-panel').textContent = '展开完整解析';
    };
  }

  /* ---------- 路由 ---------- */
  function render() {
    var h = location.hash || '#/';
    var m;
    if ((m = h.match(/^#\/recall\/([^/]+)\/([^/]+)/))) { viewRecall(m[1], m[2]); return; }
    if ((m = h.match(/^#\/nb\/([^/]+)/))) { viewNotebook(m[1]); return; }
    viewList();
  }

  window.addEventListener('hashchange', function () {
    var old = document.getElementById('drawer');
    if (old) old.remove();
    render();
  });

  loadIndex().then(function () { render(); }).catch(function () {
    app.innerHTML = '<div class="empty">library_index.json 加载失败</div>';
  });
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
