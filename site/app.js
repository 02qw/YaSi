/* 雅思听力机经 · 本地题库 */
(() => {
  const $ = (sel) => document.querySelector(sel);
  const state = { items: [], part: "0", q: "", current: null, tab: "questions" };

  const esc = (s) =>
    String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  function stats() {
    const n = state.items.length;
    const withAns = state.items.filter((it) => it.answers.some((a) => a.answer)).length;
    const lines = state.items.reduce((s, it) => s + it.transcript.length, 0);
    $("#stats").textContent = `${n} 篇 · 听力原文 ${lines} 行 · ${withAns} 篇可从原文推导答案`;
  }

  function filtered() {
    const q = state.q.trim().toLowerCase();
    return state.items.filter((it) => {
      if (state.part !== "0" && String(it.part) !== state.part) return false;
      if (!q) return true;
      return [it.code, it.name, it.scene, it.singleCode].join(" ").toLowerCase().includes(q);
    });
  }

  function renderFilters() {
    const parts = [...new Set(state.items.map((i) => String(i.part)))].sort();
    const all = [["0", "全部"]].concat(parts.map((p) => [p, `Part ${p}`]));
    $("#filters").innerHTML = all
      .map(
        ([v, label]) =>
          `<button class="chip ${state.part === v ? "active" : ""}" data-part="${v}">${label}</button>`
      )
      .join("");
    $("#filters").onclick = (e) => {
      const b = e.target.closest(".chip");
      if (!b) return;
      state.part = b.dataset.part;
      renderFilters();
      renderList();
    };
  }

  function renderList() {
    const list = filtered();
    $("#list").innerHTML = list
      .map(
        (it) => `
        <li data-sid="${it.sId}" class="${state.current?.sId === it.sId ? "active" : ""}">
          <div class="row1"><span class="code">${esc(it.code || it.singleCode)}</span>
            <span class="name">${esc(it.name)}</span></div>
          <div class="row2"><span>Section ${esc(it.part)}</span><span>${esc(it.scene)}</span>
            ${it.hitNum ? `<span>命中 ${it.hitNum} 次</span>` : ""}</div>
        </li>`
      )
      .join("") || `<li style="color:#9ca3af;padding:14px">没有匹配的条目</li>`;
  }

  function qBadges(text, q) {
    let html = esc(text).replace(
      /\(\s*Q\s*(\d+)\s*\)/g,
      (_, n) => `<span class="qmark">Q${n}</span>`
    );
    return html;
  }

  function transcriptHtml(item) {
    return item.transcript
      .map((t, i) => {
        const hit = t.q && t.q !== "0";
        const inline = /\(\s*Q\s*\d+\s*\)/.test(t.en || "");
        const badge = hit && !inline ? `<span class="qmark">Q${esc(t.q)}</span>` : "";
        return `<div class="tline ${hit ? "hit" : ""}" data-line="${i}" id="line-${item.sId}-${i}">
          <div class="tnum">${i + 1}</div>
          <div>
            <div class="en">${qBadges(t.en, t.q)}${badge}</div>
            ${t.zh ? `<div class="zh">${esc(t.zh)}</div>` : ""}
          </div>
        </div>`;
      })
      .join("");
  }

  function answersHtml(item) {
    const rows = item.answers
      .map((a) => {
        const has = Boolean(a.answer);
        return `<tr data-line="${a.line}" data-num="${a.num}">
          <td class="num">${a.num}</td>
          <td class="ans ${has ? "" : "missing"}">${has ? esc(a.answer) : "—"}</td>
          <td class="src">${esc(a.en)}${a.zh ? `<div class="zh">${esc(a.zh)}</div>` : ""}</td>
        </tr>`;
      })
      .join("");
    return `
      <div class="answer-note">
        「正确答案 / 解析」是站点题库 VIP 内容，当前账号无权查看。下表是根据<b>听力原文里 (Qxx) 标注位置</b>
        自动提取的答案词与定位句，供你做题后校对；准确答案以官方答案表为准。
      </div>
      <table class="answers">
        <thead><tr><th>题号</th><th>答案（原文推断）</th><th>原文定位句</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="3" style="color:#9ca3af">这篇没有从原文标注中提取到答案。</td></tr>`}</tbody>
      </table>`;
  }

  function renderDetail() {
    const it = state.current;
    if (!it) return;
    const tabBtn = (key, label) =>
      `<button class="tab ${state.tab === key ? "active" : ""}" data-tab="${key}">${label}</button>`;
    const body =
      state.tab === "transcript"
        ? `<div class="transcript">${transcriptHtml(it)}</div>`
        : state.tab === "answers"
        ? answersHtml(it)
        : `<div class="questions">${it.questions || "<p>（题目为空）</p>"}</div>`;

    $("#main").innerHTML = `
      <div class="doc-head">
        <h2>${esc(it.name)} <span style="font-size:14px;color:#6b7280">${esc(it.code || "")}</span></h2>
        <div class="meta">
          <span class="part">Section ${esc(it.part)}</span>
          <span>场景：${esc(it.scene || "-")}</span>
          <span>题号：${esc(it.qrange || "-")}</span>
          <span>原文 ${it.transcript.length} 行</span>
          ${it.hitNum ? `<span>近期命中 ${it.hitNum} 次</span>` : ""}
        </div>
      </div>
      <div class="tabs">
        ${tabBtn("questions", "题目")}
        ${tabBtn("transcript", "听力原文")}
        ${tabBtn("answers", "答案速查")}
      </div>
      <div class="panel">${body}</div>`;

    $("#main").querySelector(".tabs").onclick = (e) => {
      const b = e.target.closest(".tab");
      if (!b) return;
      state.tab = b.dataset.tab;
      renderDetail();
    };
    $("#main").querySelectorAll("tr[data-line]").forEach((tr) => {
      tr.onclick = () => {
        state.tab = "transcript";
        renderDetail();
        const el = document.getElementById(`line-${it.sId}-${tr.dataset.line}`);
        if (el) {
          el.scrollIntoView({ block: "center", behavior: "smooth" });
          el.style.transition = "background .6s";
          el.style.background = "#fef3c7";
          setTimeout(() => (el.style.background = ""), 1200);
        }
      };
    });

    // 点题目里的空格 → 跳到答案速查对应行
    $("#main").querySelectorAll(".questions .blank").forEach((b) => {
      b.style.cursor = "pointer";
      b.title = `查看 Q${b.dataset.n} 的答案与定位句`;
      b.onclick = () => {
        state.tab = "answers";
        renderDetail();
        const tr = document.querySelector(`tr[data-num="${b.dataset.n}"]`);
        if (!tr) return;
        tr.scrollIntoView({ block: "center", behavior: "smooth" });
        tr.style.background = "#ecfdf5";
        setTimeout(() => (tr.style.background = ""), 1400);
      };
    });

    const player = $("#player");
    if (it.audio) {
      player.hidden = false;
      $("#audio").src = it.audio;
      $("#nowPlaying").textContent = `${it.code || it.name} · Section ${it.part}`;
    } else {
      player.hidden = true;
      $("#audio").removeAttribute("src");
    }
  }

  function select(sid) {
    const it = state.items.find((x) => x.sId === String(sid));
    if (!it) return;
    state.current = it;
    state.tab = "questions";
    localStorage.setItem("ielts-last", it.sId);
    renderList();
    renderDetail();
  }

  function bindKeys() {
    document.addEventListener("keydown", (e) => {
      if (e.key === "/" && document.activeElement !== $("#search")) {
        e.preventDefault();
        $("#search").focus();
        return;
      }
      if (e.key === "Escape") {
        $("#search").value = "";
        state.q = "";
        renderList();
        $("#search").blur();
        return;
      }
      if (["ArrowDown", "ArrowUp", "j", "k"].includes(e.key) && document.activeElement !== $("#search")) {
        const list = filtered();
        if (!list.length) return;
        e.preventDefault();
        const idx = list.findIndex((x) => state.current && x.sId === state.current.sId);
        const next = e.key === "ArrowDown" || e.key === "j" ? idx + 1 : idx - 1;
        const target = list[Math.max(0, Math.min(list.length - 1, next))];
        if (target) select(target.sId);
      }
    });
  }

  fetch("data.json")
    .then((r) => r.json())
    .then((data) => {
      state.items = data.items;
      stats();
      renderFilters();
      renderList();
      const last = localStorage.getItem("ielts-last");
      select(last && state.items.some((i) => i.sId === last) ? last : state.items[0]?.sId);
      $("#search").addEventListener("input", (e) => {
        state.q = e.target.value;
        renderList();
      });
      $("#list").addEventListener("click", (e) => {
        const li = e.target.closest("li[data-sid]");
        if (li) select(li.dataset.sid);
      });
      bindKeys();
    })
    .catch((err) => {
      $("#main").innerHTML = `<div class="empty">加载 data.json 失败：${esc(err)}</div>`;
    });
})();
