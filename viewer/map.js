/* The map: every source as a dot, grouped by category and sized by its tokens. Positions are fixed, so nothing
   jitters. Hover to see what a source connects to, click it to open its page, click a category to zoom in. */
(async () => {
  const root = new URL(".", document.currentScript.src);
  const box = document.querySelector("[data-map]"), $ = s => box.querySelector(s);
  const canvas = $("canvas"), ctx = canvas.getContext("2d"), tip = $(".map-tip");
  const esc = t => String(t ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const css = getComputedStyle(document.documentElement), color = name => css.getPropertyValue(name).trim();
  const INK = color("--ink"), INK2 = color("--ink-2"), INK3 = color("--ink-3"), LINE = color("--line"), FILL = color("--fill");
  const SCALES = {
    field: {companies: ["Companies", "#2a6fdb"], markets: ["Markets", "#e8622c"], credit: ["Banking & property", "#0f9d8a"], economy: ["Economy & government", "#d99a00"], law: ["Law & politics", "#d23f6b"], research: ["Research & climate", "#7a52cc"]},
    kind: {tabular: ["Tables", "#4d7fd6"], text: ["Text", "#cf7520"], mixed: ["Both", "#2f9e86"]},
    license: {yes: ["Open", "#1f9d5b"], conditional: ["Conditions", "#e0a020"], unknown: ["Unclear", "#a3abb9"], no: ["Private use", "#d64a3f"]},
    status: {tested: ["Tested live", "#1f9d5b"], needs_setup: ["Free key needed", "#e0a020"], failed: ["Failing", "#d64a3f"], blocked: ["No download", "#a3abb9"]},
  };
  const font = (weight, px) => `${weight} ${px}px "Public Sans", system-ui, sans-serif`;

  const g = await (await fetch(new URL("data/graph.json", root))).json();
  const label = new Map(g.taxonomy.verticals.map(v => [v.id, v.short || v.label]));
  const field = new Map(g.taxonomy.verticals.map(v => [v.id, v.group]));
  const nodes = g.nodes.filter(n => !n.ghost), byId = new Map(nodes.map(n => [n.id, n])), near = new Map(nodes.map(n => [n.id, new Set()]));
  const edges = g.edges.filter(e => byId.has(e.source) && byId.has(e.target));
  for (const e of edges) { near.get(e.source).add(e.target); near.get(e.target).add(e.source); }
  for (const n of nodes) {
    n.hay = [n.id, n.name, n.publisher, n.description].join(" ").toLowerCase();
    n.r = 2.3 + 1.45 * Math.max(0, Math.log10(Math.max(n.counted_tokens || 0, 1e5) / 1e6) + 1);   // the range spans eight orders of magnitude
  }

  // One cluster per category: a sunflower spiral with the largest dot in the middle, then rows of clusters.
  const clusters = [...label.keys()].map(id => {
    const members = nodes.filter(n => n.vertical === id).sort((a, b) => b.r - a.r || a.id.localeCompare(b.id));
    let area = 0, radius = 0;
    members.forEach((n, i) => {
      area += (n.r + 2.1) ** 2;
      const far = i ? 1.16 * Math.sqrt(area) : 0, turn = i * 2.399963;
      n.dx = far * Math.cos(turn); n.dy = far * Math.sin(turn);
      radius = Math.max(radius, far + n.r);
    });
    return {id, name: label.get(id), members, R: radius + 14};
  }).filter(c => c.members.length);
  const turn = [...new Set(g.taxonomy.verticals.map(v => v.group))].map(f => clusters.filter(c => field.get(c.id) === f));   // a field's categories sit together
  clusters.splice(0, clusters.length, ...turn.sort((a, b) => b.length - a.length).flatMap(own => own.sort((a, b) => b.R - a.R)));
  const HEAD = 62;
  function arrange(shape) {   // as wide for its height as the window is
    const cells = clusters.map(c => ({c, w: Math.max(2 * c.R + 34, 250), h: 2 * c.R + HEAD}));
    const wrap = Math.sqrt(cells.reduce((sum, cell) => sum + cell.w * cell.h, 0) * 1.45 * shape), rows = [[]];
    let width = 0;
    for (const cell of cells) {
      if (rows[rows.length - 1].length && width + cell.w > wrap) { rows.push([]); width = 0; }
      rows[rows.length - 1].push(cell);
      width += cell.w;
    }
    let top = 0;
    for (const line of rows) {
      const h = Math.max(...line.map(cell => cell.h));
      let x = -line.reduce((sum, cell) => sum + cell.w, 0) / 2;
      for (const {c, w} of line) {
        c.x = x + w / 2; c.y = top + HEAD + (h - HEAD) / 2; c.w = w;
        for (const n of c.members) { n.x = c.x + n.dx; n.y = c.y + n.dy; }
        x += w;
      }
      top += h + 22;
    }
  }

  let W = 0, H = 0, dpr = 1, cam = {x: 0, y: 0, k: 1}, hover = null, words = [], by = "field", allLinks = false, frame = 0, fitted = false, drag = null;
  const dirty = () => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; draw(); }); };
  const match = n => words.every(w => n.hay.includes(w));
  function fit(only) {
    const some = only ? [only] : clusters;
    const x0 = Math.min(...some.map(c => c.x - c.w / 2)), x1 = Math.max(...some.map(c => c.x + c.w / 2));
    const y0 = Math.min(...some.map(c => c.y - c.R - HEAD)), y1 = Math.max(...some.map(c => c.y + c.R));
    const small = W < 760, head = small ? 112 : 64, foot = small ? 74 : 30, k = Math.min((W - 40) / (x1 - x0), (H - head - foot) / (y1 - y0));
    cam = {k, x: (-(x0 + x1) / 2) * k, y: (-(y0 + y1) / 2) * k + (head - foot) / 2};
    dirty();
  }
  function resize() {
    const r = canvas.getBoundingClientRect();
    if (!r.width) return;
    dpr = window.devicePixelRatio || 1; W = r.width; H = r.height;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    if (!fitted) { fitted = true; arrange(W / H); fit(); }
    dirty();
  }
  function draw() {
    const {x, y, k} = cam;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    ctx.translate(W / 2 + x, H / 2 + y);
    ctx.scale(k, k);
    const others = hover ? near.get(hover.id) : new Set(), scale = SCALES[by];
    for (const c of clusters) {
      ctx.beginPath(); ctx.arc(c.x, c.y, c.R, 0, 7);
      ctx.fillStyle = FILL; ctx.fill();
      ctx.strokeStyle = LINE; ctx.lineWidth = 1 / k; ctx.stroke();
      const px = Math.min(16, Math.max(12, 14 * Math.sqrt(k))) / k, n = words.length ? c.members.filter(match).length : c.members.length;
      ctx.font = font(600, px);
      const room = Math.min(1, (c.w * 0.96) / ctx.measureText(c.name).width);   // a long name shrinks to its own column
      ctx.font = font(600, px * room); ctx.textAlign = "center"; ctx.globalAlpha = n ? 1 : 0.35;
      ctx.fillStyle = INK; ctx.fillText(c.name, c.x, c.y - c.R - 24 / k + 14 / k - px * 0.35);
      c.label = {x: c.x - ctx.measureText(c.name).width / 2, y: c.y - c.R - 34 / k, w: ctx.measureText(c.name).width, h: 34 / k};
      ctx.globalAlpha = 1;
    }
    const line = (a, b) => { ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); };
    if (allLinks && !hover) {
      ctx.beginPath(); ctx.strokeStyle = INK3; ctx.globalAlpha = 0.07; ctx.lineWidth = 0.7 / k;
      for (const e of edges) { const a = byId.get(e.source), b = byId.get(e.target); if (!words.length || (match(a) && match(b))) line(a, b); }
      ctx.stroke(); ctx.globalAlpha = 1;
    }
    if (hover) {
      ctx.beginPath(); ctx.strokeStyle = INK2; ctx.globalAlpha = 0.4; ctx.lineWidth = 1 / k;
      for (const id of others) line(hover, byId.get(id));
      ctx.stroke(); ctx.globalAlpha = 1;
    }
    const named = [], left = (-W / 2 - x) / k - 20, right = (W / 2 - x) / k + 20, up = (-H / 2 - y) / k - 20, down = (H / 2 - y) / k + 20;
    for (const c of clusters) c.members.forEach((n, i) => {
      if (n.x < left || n.x > right || n.y < up || n.y > down) return;
      const hit = !words.length || match(n), strong = n === hover || others.has(n.id);
      ctx.globalAlpha = strong ? 1 : (hit ? 1 : 0.1) * (hover ? 0.35 : 1);
      ctx.beginPath(); ctx.arc(n.x, n.y, n.r, 0, 7);
      const key = {field: field.get(n.vertical), kind: (n.size || {}).kind, license: (n.license || {}).redistribution, status: n.status}[by];
      ctx.fillStyle = (scale[key] || ["", "#a3abb9"])[1]; ctx.fill();
      if (n === hover) { ctx.strokeStyle = INK; ctx.lineWidth = 2 / k; ctx.beginPath(); ctx.arc(n.x, n.y, n.r + 3 / k, 0, 7); ctx.stroke(); }
      if ((strong && others.size <= 14 && n !== hover) || (hit && !hover && (k > 2.4 || (k > 1.5 && i < 7)))) named.push(n);
    });
    ctx.globalAlpha = 1; ctx.textAlign = "left"; ctx.lineJoin = "round"; ctx.font = font(400, 13 / k);
    for (const n of named.slice(0, 240)) {
      const text = n.name.length > 44 ? n.name.slice(0, 42) + "…" : n.name;
      ctx.lineWidth = 3 / k; ctx.strokeStyle = "#fff"; ctx.strokeText(text, n.x + n.r + 4 / k, n.y + 4.5 / k);
      ctx.fillStyle = INK2; ctx.fillText(text, n.x + n.r + 4 / k, n.y + 4.5 / k);
    }
  }
  const world = (px, py) => ({x: (px - W / 2 - cam.x) / cam.k, y: (py - H / 2 - cam.y) / cam.k});
  const local = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  function nodeAt(px, py) {
    const p = world(px, py);
    let best = null, close = 6 / cam.k;
    for (const n of nodes) { const d = Math.hypot(n.x - p.x, n.y - p.y) - n.r; if (d < close && (!words.length || match(n))) { close = d; best = n; } }
    return best;
  }
  const clusterAt = (px, py) => { const p = world(px, py); return clusters.find(({label: b}) => b && p.x >= b.x && p.x <= b.x + b.w && p.y >= b.y && p.y <= b.y + b.h); };
  function zoom(factor, px = W / 2, py = H / 2) {
    const k = Math.max(0.08, Math.min(12, cam.k * factor)), ratio = k / cam.k;
    cam = {k, x: px - W / 2 - (px - W / 2 - cam.x) * ratio, y: py - H / 2 - (py - H / 2 - cam.y) * ratio};
    dirty();
  }
  function legend() {
    $("[data-legend]").innerHTML = Object.values(SCALES[by]).map(([name, hue]) => `<li><i style="background:${hue}"></i>${name}</li>`).join("");
  }
  function point(e) {
    const [px, py] = local(e), n = nodeAt(px, py);
    canvas.style.cursor = n || clusterAt(px, py) ? "pointer" : "grab";
    if (n !== hover) { hover = n; dirty(); }
    tip.hidden = !n;
    if (!n) return;
    tip.innerHTML = `<b>${esc(n.name)}</b>${esc(n.publisher)}<br>${near.get(n.id).size} links to other sources`;
    tip.style.left = Math.min(px + 14, W - tip.offsetWidth - 8) + "px";
    tip.style.top = Math.min(py + 14, H - tip.offsetHeight - 8) + "px";
  }
  canvas.addEventListener("pointerdown", e => { drag = {x: e.clientX, y: e.clientY, cx: cam.x, cy: cam.y, moved: false}; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener("pointermove", e => {
    if (!drag) return point(e);
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true;
    cam.x = drag.cx + dx; cam.y = drag.cy + dy;
    tip.hidden = true;
    dirty();
  });
  canvas.addEventListener("pointerup", e => {
    const moved = drag && drag.moved;
    drag = null;
    if (moved) return;
    const [px, py] = local(e), n = nodeAt(px, py), c = !n && clusterAt(px, py);
    if (n) location.assign(new URL(`sources/${n.vertical}/${n.id}/`, root)); else if (c) fit(c);
  });
  canvas.addEventListener("pointerleave", () => { hover = null; tip.hidden = true; dirty(); });
  canvas.addEventListener("wheel", e => { e.preventDefault(); zoom(Math.exp(-e.deltaY * 0.0015), ...local(e)); }, {passive: false});
  $(".map-zoom").addEventListener("click", e => { const z = e.target.closest("button"); if (z) z.dataset.zoom === "fit" ? fit() : zoom(Number(z.dataset.zoom)); });
  $("[data-color]").addEventListener("change", e => { by = e.target.value; legend(); dirty(); });
  $("[data-links]").addEventListener("change", e => { allLinks = e.target.checked; dirty(); });
  $("input[type=search]").addEventListener("input", e => { words = e.target.value.toLowerCase().split(/\s+/).filter(Boolean); dirty(); });
  legend();
  new ResizeObserver(resize).observe(canvas);
  if (document.fonts) document.fonts.ready.then(dirty);
})();
