/* 笔记本本地存储（localStorage: ielts_nb_v1）—— 详情页与笔记本页共用 */
(function (global) {
  var KEY = 'ielts_nb_v1';

  function now() { return Date.now(); }
  function uid() { return 'nb_' + now().toString(36) + '_' + Math.random().toString(36).slice(2, 6); }

  function blank() { return { version: 1, notebooks: [] }; }

  function load() {
    try {
      var raw = localStorage.getItem(KEY);
      if (!raw) return blank();
      var db = JSON.parse(raw);
      if (!db || !Array.isArray(db.notebooks)) return blank();
      db.version = db.version || 1;
      db.notebooks.forEach(function (nb) {
        nb.id = nb.id || uid();
        nb.name = nb.name || '未命名笔记本';
        nb.items = Array.isArray(nb.items) ? nb.items : [];
        nb.createdAt = nb.createdAt || now();
        nb.items.forEach(function (it) {
          it.weight = it.weight === 3 ? 3 : 1;
        });
      });
      return db;
    } catch (e) {
      return blank();
    }
  }

  function save(db) {
    try { localStorage.setItem(KEY, JSON.stringify(db)); return true; }
    catch (e) { return false; }
  }

  function list() { return load().notebooks; }

  function create(name) {
    var db = load();
    var nb = { id: uid(), name: (name || '新笔记本').trim() || '新笔记本', createdAt: now(), items: [] };
    db.notebooks.push(nb);
    save(db);
    return nb;
  }

  function rename(id, name) {
    var db = load();
    var nb = db.notebooks.filter(function (x) { return x.id === id; })[0];
    if (!nb) return false;
    nb.name = (name || '').trim() || nb.name;
    return save(db);
  }

  function remove(id) {
    var db = load();
    var before = db.notebooks.length;
    db.notebooks = db.notebooks.filter(function (x) { return x.id !== id; });
    save(db);
    return db.notebooks.length < before;
  }

  function addItems(id, sids) {
    var db = load();
    var nb = db.notebooks.filter(function (x) { return x.id === id; })[0];
    if (!nb) return 0;
    var have = {};
    nb.items.forEach(function (it) { have[it.sid] = true; });
    var added = 0;
    (sids || []).forEach(function (sid) {
      sid = String(sid);
      if (!sid || have[sid]) return;
      have[sid] = true;
      nb.items.push({ sid: sid, weight: 1, addedAt: now() });
      added++;
    });
    save(db);
    return added;
  }

  function removeItem(id, sid) {
    var db = load();
    var nb = db.notebooks.filter(function (x) { return x.id === id; })[0];
    if (!nb) return false;
    var before = nb.items.length;
    nb.items = nb.items.filter(function (it) { return it.sid !== String(sid); });
    save(db);
    return nb.items.length < before;
  }

  function toggleWeak(id, sid) {
    var db = load();
    var nb = db.notebooks.filter(function (x) { return x.id === id; })[0];
    if (!nb) return 1;
    var item = nb.items.filter(function (x) { return x.sid === String(sid); })[0];
    if (!item) return 1;
    item.weight = item.weight === 3 ? 1 : 3;
    save(db);
    return item.weight;
  }

  function notebooksOf(sid) {
    sid = String(sid);
    return load().notebooks
      .filter(function (nb) {
        return nb.items.some(function (it) { return it.sid === sid; });
      })
      .map(function (nb) { return nb.id; });
  }

  function setMembership(sid, nbIds) {
    var db = load();
    var want = {};
    (nbIds || []).forEach(function (id) { want[id] = true; });
    db.notebooks.forEach(function (nb) {
      var has = nb.items.some(function (it) { return it.sid === String(sid); });
      if (want[nb.id] && !has) nb.items.push({ sid: String(sid), weight: 1, addedAt: now() });
      if (!want[nb.id] && has) nb.items = nb.items.filter(function (it) { return it.sid !== String(sid); });
    });
    return save(db);
  }

  function exportText() { return JSON.stringify(load(), null, 2); }

  function importText(text) {
    var db = JSON.parse(text);
    if (!db || !Array.isArray(db.notebooks)) throw new Error('格式不正确');
    var cur = load();
    var byName = {};
    cur.notebooks.forEach(function (nb) { byName[nb.name] = nb; });
    db.notebooks.forEach(function (nb) {
      nb.id = nb.id || uid();
      nb.items = Array.isArray(nb.items) ? nb.items : [];
      if (byName[nb.name]) {
        var target = byName[nb.name];
        var have = {};
        target.items.forEach(function (it) { have[it.sid] = true; });
        nb.items.forEach(function (it) {
          if (!have[it.sid]) target.items.push(it);
        });
      } else {
        cur.notebooks.push(nb);
        byName[nb.name] = nb;
      }
    });
    save(cur);
    return db.notebooks.length;
  }

  global.NBStore = {
    KEY: KEY, load: load, save: save, list: list,
    create: create, rename: rename, remove: remove,
    addItems: addItems, removeItem: removeItem, toggleWeak: toggleWeak,
    notebooksOf: notebooksOf, setMembership: setMembership,
    exportText: exportText, importText: importText
  };
})(window);
