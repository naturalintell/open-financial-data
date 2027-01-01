/* The explorer: search, categories, filters and a panel for the chosen source. The page arrives already
   filled in; this script loads data/index.json and takes over. The address bar keeps the state. */
(async () => {
  const root = new URL(".", document.currentScript.src);
  const ex = document.querySelector("[data-explorer]");
  const $ = selector => ex.querySelector(selector);
  const list = $("[data-rows]"), panel = $("[data-panel]"), input = $(".search input"), count = $("[data-count]");
  const picks = [...ex.querySelectorAll("[data-f]")], cats = [...ex.querySelectorAll("[data-cat]")];
  const esc = text => String(text ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const int = n => n.toLocaleString("en-US");

  const LICENSE = {yes: ["ok", "Open"], conditional: ["mid", "Conditions"], unknown: ["off", "Unclear"], no: ["bad", "Private use"]};
  const STATUS = {tested: ["ok", "Tested live"], needs_setup: ["key", "Free key needed"], failed: ["bad", "Failing"], blocked: ["off", "No download"], untested: ["off", "Untested"]};
  const size = n => {
    if (!n) return "—";
    const units = ["B", "KB", "MB", "GB", "TB", "PB"];
    let i = 0;
    while (n >= 1000 && i < units.length - 1) { n /= 1000; i++; }
    return (i ? n.toFixed(1).replace(/\.0$/, "") : n) + " " + units[i];
  };
  const page = s => new URL(`sources/${s.vertical}/${s.id}/`, root).href;

  const state = {q: "", category: "", license: "", place: "", kind: "", status: "", sort: "", id: ""};
  let sources = [], byId = new Map(), found = [], shown = 0;

  const row = s => {   // the same row as pages.row() writes
    const [lk, ll] = LICENSE[s.license] || LICENSE.unknown, [sk, sl] = STATUS[s.status] || STATUS.untested;
    return `<a class="row${s.id === state.id ? " on" : ""}" href="${esc(page(s))}" data-id="${esc(s.id)}"><span class="row-f" title="${esc(s.place)}">${s.flag}</span>` +
      `<span class="row-t"><b>${esc(s.name)}</b><span>${esc(s.publisher)}</span></span><span class="row-s">${size(s.bytes)}</span>` +
      `<span class="lic ${lk}">${ll}</span><span class="st ${sk}">${sl}</span></a>`;
  };

  const more = () => {
    if (shown >= found.length) return;
    list.insertAdjacentHTML("beforeend", found.slice(shown, shown + 80).map(row).join(""));
    shown += 80;
  };

  // A word in the name or the id counts most, then the publisher, then the description; a well-known
  // source goes ahead of others that match as well. "prices" also finds "price".
  const stem = word => (/[^s]s$/.test(word) && word.length > 3 ? word.slice(0, -1) : word);
  const rank = (s, words) => {
    let score = 0, hits = 0;
    for (const word of words) {
      const got = s.key.includes(" " + word) ? (new RegExp(" " + word.replace(/[^\w]/g, "\\$&") + "(s|es)?\\b").test(s.key) ? 7 : 5)
        : s.key.includes(word) ? 3 : s.by.includes(word) ? 2 : s.about.includes(word) ? 1 : 0;
      score += got;
      if (got) hits++;
    }
    s.hits = hits;
    return hits ? score + (s.known ? 5.5 : 0) : 0;
  };

  const passes = (s, but) =>
    (!state.license || s.license === state.license) && (!state.place || s.place === state.place) &&
    (!state.kind || s.kind === state.kind) && (!state.status || s.status === state.status) &&
    (but === "category" || !state.category || s.vertical === state.category);

  function apply() {
    const words = state.q.toLowerCase().split(/\s+/).filter(Boolean).map(stem);
    let hits = sources.filter(s => passes(s, "category")), close = false;
    if (words.length) {
      hits = hits.filter(s => (s.score = rank(s, words)));
      const all = hits.filter(s => s.hits === words.length);
      close = !all.length && hits.length > 0;   // nothing has every word: show what comes closest
      hits = close ? hits.filter(s => s.hits === Math.max(...hits.map(x => x.hits))) : all;
    }
    const per = {};
    for (const s of hits) per[s.vertical] = (per[s.vertical] || 0) + 1;
    for (const cat of cats) {
      const id = cat.dataset.cat, n = id ? per[id] || 0 : hits.length;
      cat.querySelector("b").textContent = int(n);
      cat.classList.toggle("on", id === state.category);
      cat.classList.toggle("none", !n && id !== state.category);
    }
    found = state.category ? hits.filter(s => s.vertical === state.category) : hits;
    const by = {bytes: (a, b) => b.bytes - a.bytes, tokens: (a, b) => b.tokens - a.tokens, name: (a, b) => a.name.localeCompare(b.name)}[state.sort];
    if (by) found.sort(by); else if (words.length) found.sort((a, b) => b.score - a.score || a.at - b.at);

    const filtered = words.length || ["category", "license", "place", "kind", "status"].some(k => state[k]);
    count.innerHTML = `${close ? "No exact match. Closest: " : ""}${int(found.length)} ${found.length === 1 ? "source" : "sources"}${filtered ? ' <button type="button" data-clear>Clear</button>' : ""}`;
    for (const pick of picks) { pick.value = state[pick.dataset.f]; pick.parentElement.classList.toggle("set", !!pick.value && pick.dataset.f !== "sort"); }
    list.innerHTML = found.length ? "" : `<p class="empty">Nothing matches. Try fewer words, or <button type="button" data-clear>clear the filters</button>.</p>`;
    list.scrollTop = 0;
    shown = 0;
    more();
    write();
  }

  function write() {
    const query = new URLSearchParams();
    for (const key of ["q", "category", "license", "place", "kind", "status", "sort"]) if (state[key]) query.set(key, state[key]);
    const text = query.toString();
    history.replaceState(null, "", location.pathname + (text ? "?" + text : "") + (state.id ? "#" + state.id : ""));
  }

  // The panel's content is kept inside the source's own page, so the two always say the same.
  const pages = new Map();
  async function open(id) {
    const s = byId.get(id);
    if (!s) return;
    state.id = id;
    for (const el of list.querySelectorAll(".row")) el.classList.toggle("on", el.dataset.id === id);
    write();
    if (!pages.has(id)) {
      try {
        const answer = await fetch(page(s));
        if (!answer.ok) throw new Error(answer.status);
        const box = new DOMParser().parseFromString(await answer.text(), "text/html").querySelector("template[data-panel]");
        for (const link of box.content.querySelectorAll("a[href]")) link.setAttribute("href", new URL(link.getAttribute("href"), page(s)).href);
        pages.set(id, box.innerHTML);
      } catch (error) { return location.assign(page(s)); }
    }
    if (state.id !== id) return;
    panel.innerHTML = pages.get(id);
    panel.scrollTop = 0;
  }

  const wide = () => getComputedStyle(panel).display !== "none";
  const change = patch => { Object.assign(state, patch); apply(); };
  const clear = () => { input.value = ""; change({q: "", category: "", license: "", place: "", kind: "", status: ""}); };

  let timer = 0;
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => change({q: input.value.trim()}), 90); });
  for (const pick of picks) pick.addEventListener("change", () => change({[pick.dataset.f]: pick.value}));
  ex.addEventListener("click", event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button) return;
    if (event.target.closest("[data-clear]")) return clear();
    const cat = event.target.closest("[data-cat]");
    if (cat) { event.preventDefault(); return change({category: cat.dataset.cat}); }
    const hit = event.target.closest(".row[data-id]");
    if (hit && wide()) { event.preventDefault(); open(hit.dataset.id); }
  });
  list.addEventListener("scroll", () => { if (list.scrollTop + list.clientHeight > list.scrollHeight - 600) more(); }, {passive: true});
  window.addEventListener("scroll", () => { if (!wide() && window.innerHeight + window.scrollY > document.body.scrollHeight - 1200) more(); }, {passive: true});
  document.addEventListener("keydown", event => {
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName);
    if (event.key === "/" && !typing) { event.preventDefault(); input.focus(); input.select(); }
    if ((event.key === "ArrowDown" || event.key === "ArrowUp") && (!typing || document.activeElement === input) && wide() && found.length) {
      event.preventDefault();
      const at = found.findIndex(s => s.id === state.id), next = found[Math.max(0, Math.min(found.length - 1, at + (event.key === "ArrowDown" ? 1 : -1)))];
      open(next.id);
      const el = list.querySelector(`[data-id="${next.id}"]`);
      if (el) el.scrollIntoView({block: "nearest"});
    }
  });

  const query = new URLSearchParams(location.search);
  for (const key of ["q", "category", "license", "place", "kind", "status", "sort"]) state[key] = query.get(key) || "";
  const first = decodeURIComponent(location.hash.slice(1)) || "";
  input.value = state.q;

  const data = await (await fetch(new URL("data/index.json", root))).json();
  sources = data.rows.map((values, at) => {
    const s = {at};
    data.fields.forEach((field, i) => { s[field] = values[i]; });
    s.key = (" " + s.name + " " + s.id.replace(/-/g, " ")).toLowerCase();
    s.by = s.publisher.toLowerCase();
    s.about = (s.text + " " + (data.verticals[s.vertical] || "")).toLowerCase();
    return s;
  });
  byId = new Map(sources.map(s => [s.id, s]));
  state.q = input.value.trim();   // whatever was typed while the list loaded
  state.id = byId.has(first) ? first : panel.dataset.id || "";
  apply();
  const start = byId.has(first) ? first : state.q || state.category ? (found[0] || {}).id : "";
  if (start && wide()) open(start);
  else if (first && byId.has(first) && !wide()) location.replace(page(byId.get(first)));
})();
