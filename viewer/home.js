/* The picture on the front page: names the dot under the pointer, opens it, and lights up what a search finds. */
(() => {
  const root = new URL(".", document.currentScript.src), sky = document.querySelector("[data-sky]");
  const svg = sky.querySelector("svg"), tip = sky.querySelector(".map-tip"), field = document.querySelector("[data-sky-search]");
  const said = document.querySelector("[data-sky-said]"), tries = said.innerHTML;
  const esc = t => String(t ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const dots = [];
  for (const g of svg.querySelectorAll("g[data-rows]")) {
    const rows = g.dataset.rows.split(",");
    [...g.children].forEach((el, i) => dots.push({el, row: +rows[i], x: +el.getAttribute("cx"), y: +el.getAttribute("cy"), r: +el.getAttribute("r")}));
  }
  const size = n => { let i = 0; while (n >= 1000 && i < 5) { n /= 1000; i++; } return n ? `${n >= 100 || Number.isInteger(n) ? Math.round(n) : n.toFixed(1)} ${["B", "KB", "MB", "GB", "TB", "PB"][i]}` : ""; };

  let loading = null, at = null;
  const load = () => loading ||= fetch(new URL("data/index.json", root)).then(a => a.json()).then(({fields, verticals, rows}) => {
    const col = Object.fromEntries(fields.map((name, i) => [name, i]));
    for (const d of dots) {
      const row = rows[d.row], get = name => row[col[name]];
      Object.assign(d, {id: get("id"), name: get("name"), publisher: get("publisher"), vertical: get("vertical"), bytes: get("bytes"),
        kind: verticals[get("vertical")], hay: [get("id"), get("name"), get("publisher"), get("text")].join(" ").toLowerCase()});
    }
    sky.classList.add("live");
  });

  function nearest(event) {
    const box = svg.getBoundingClientRect(), k = svg.viewBox.baseVal.width / box.width;
    const x = (event.clientX - box.left) * k, y = (event.clientY - box.top) * k;
    let best = null, close = 5;
    for (const d of dots) { const far = Math.hypot(d.x - x, d.y - y) - d.r; if (far < close) { close = far; best = d; } }
    return best;
  }
  function show(d) {
    if (at) at.el.classList.remove("at");
    at = d;
    tip.hidden = !d || !d.name;
    if (tip.hidden) return;
    d.el.classList.add("at");
    tip.innerHTML = `<b>${esc(d.name)}</b>${esc(d.publisher)}<br>${esc(d.kind)}${d.bytes ? ", " + size(d.bytes) : ""}`;
    const box = svg.getBoundingClientRect(), k = box.width / svg.viewBox.baseVal.width, x = d.x * k, y = d.y * k;
    tip.style.left = Math.max(0, Math.min(x + 14, box.width - tip.offsetWidth)) + "px";
    tip.style.top = (y > box.height - 110 ? y - tip.offsetHeight - 14 : y + 14) + "px";
  }
  svg.addEventListener("pointerenter", load);
  svg.addEventListener("pointermove", async event => { await load(); show(nearest(event)); });
  svg.addEventListener("pointerleave", () => show(null));
  svg.addEventListener("click", async event => {
    if (event.target.closest("a")) return;   // a field's name
    await load();
    const d = nearest(event);
    if (!d) return;
    if (event.pointerType === "touch" && tip.dataset.id !== d.id) { tip.dataset.id = d.id; return show(d); }   // the first tap names it
    location.assign(new URL(`sources/${d.vertical}/${d.id}/`, root));
  });

  field.addEventListener("focus", load);
  field.addEventListener("input", async () => {
    await load();
    const words = field.value.toLowerCase().split(/\s+/).filter(Boolean);
    sky.classList.toggle("dim", words.length > 0);
    if (!words.length) { said.innerHTML = tries; return; }
    let n = 0;
    for (const d of dots) { const hit = words.every(w => d.hay.includes(w)); d.el.classList.toggle("hit", hit); n += hit; }
    said.textContent = n === 1 ? "1 source" : `${n.toLocaleString("en-US")} sources`;
  });
})();
