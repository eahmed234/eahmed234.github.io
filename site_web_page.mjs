// site_web_page.mjs — the script of the map of connections (/connections). site_web.py puts it into that page,
// after `const DATA = {n: [[title, kind, x, y, slug, english, other names], …], e: [[a, b, both], …]}`.
// kind: 0 person, 1 event, 2 anything else. `both`: each of the two entries links to the other.
(() => {
  const N = DATA.n, E = DATA.e, KIND = ["People", "Events", "Tribes, places and themes"];
  const root = document.querySelector(".nw-map"), at = (s) => root.querySelector(s);
  const canvas = at("canvas"), g = canvas.getContext("2d"), panel = at(".nw-map-panel");
  const input = at("input"), list = at(".nw-map-found");
  const near = N.map(() => []);
  E.forEach(([a, b, both]) => { near[a].push([b, both]); near[b].push([a, both]); });
  const deg = near.map((l) => l.length), radius = deg.map((d) => 2.5 + 1.05 * Math.sqrt(d));
  const byDegree = [...N.keys()].sort((a, b) => deg[b] - deg[a]);
  const off = [false, false, false];
  let sel = -1, hov = -1, k = 1, fitK = 1, ox = 0, oy = 0, W = 0, H = 0, colour, ink, paper, font;

  const el = (tag, props = {}, ...kids) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...kids);
    return node;
  };
  const px = (i) => N[i][2] * k + ox, py = (i) => N[i][3] * k + oy;
  const grow = () => Math.max(0.5, Math.min(2.2, k / 0.38));

  function theme() {
    const v = (name) => getComputedStyle(root).getPropertyValue(name).trim();
    colour = [v("--map-person"), v("--map-event"), v("--map-other")];
    ink = v("--dark"); paper = v("--light"); font = getComputedStyle(root).fontFamily;
  }
  function size() {
    const d = window.devicePixelRatio || 1, first = !W;
    W = canvas.clientWidth; H = canvas.clientHeight;
    canvas.width = W * d; canvas.height = H * d;
    g.setTransform(d, 0, 0, d, 0, 0);
    fitK = Math.min(W / 2250, H / 2150);
    if (first || sel < 0) home(); else draw();
  }
  function home() { k = fitK; ox = W / 2; oy = H / 2; draw(); }

  function draw() {
    const f = hov >= 0 ? hov : sel, z = grow(), mine = f >= 0 ? new Set(near[f].map((e) => e[0])) : null;
    g.clearRect(0, 0, W, H);
    g.lineWidth = 0.6; g.strokeStyle = ink; g.globalAlpha = f >= 0 ? 0.02 : 0.05;
    g.beginPath();
    for (const [a, b, both] of E) {
      if ((!both && f < 0) || off[N[a][1]] || off[N[b][1]]) continue;
      g.moveTo(px(a), py(a)); g.lineTo(px(b), py(b));
    }
    g.stroke();
    if (f >= 0) {
      g.lineWidth = 1;
      for (const [b, both] of near[f]) {
        if (off[N[b][1]]) continue;
        g.globalAlpha = both ? 0.6 : 0.25; g.strokeStyle = colour[N[b][1]];
        g.beginPath(); g.moveTo(px(f), py(f)); g.lineTo(px(b), py(b)); g.stroke();
      }
    }
    N.forEach((n, i) => {
      if (off[n[1]] && i !== f) return;
      g.globalAlpha = f < 0 || i === f || mine.has(i) ? 1 : 0.13;
      g.beginPath(); g.arc(px(i), py(i), radius[i] * z, 0, 7);
      g.fillStyle = colour[n[1]]; g.fill(); g.lineWidth = 1.5; g.strokeStyle = paper; g.stroke();
    });
    // names: the best connected first, and none over another
    g.globalAlpha = 1; g.textAlign = "center"; g.textBaseline = "middle"; g.lineJoin = "round";
    const taken = [], order = f >= 0 ? [f, ...near[f].map((e) => e[0]).sort((a, b) => deg[b] - deg[a])] : byDegree;
    let room = Math.round((W / 38) * Math.max(1, (k / fitK) ** 2));
    for (const i of order) {
      if (!room) break;
      if (off[N[i][1]] && i !== f) continue;
      const cx = px(i), cy = py(i) + radius[i] * z + 9;
      g.font = (i === f ? "600 14px " : "12px ") + font;
      const half = g.measureText(N[i][0]).width / 2 + 4, box = [cx - half, cy - 8, cx + half, cy + 8];
      if (box[0] < 0 || box[2] > W || box[1] < 0 || box[3] > H) continue;
      if (taken.some((o) => box[0] < o[2] && box[2] > o[0] && box[1] < o[3] && box[3] > o[1])) continue;
      taken.push(box); room--;
      g.strokeStyle = paper; g.lineWidth = 4; g.strokeText(N[i][0], cx, cy);
      g.fillStyle = ink; g.fillText(N[i][0], cx, cy);
    }
  }

  const pick = (i) => el("li", {}, el("button", { type: "button", textContent: N[i][0], onclick: () => show(i, true) }));
  function show(i, centre) {
    sel = i; hov = -1;
    if (i < 0) {
      panel.replaceChildren(
        el("h2", { textContent: `${N.length} entries, one web` }),
        el("p", { textContent: "Each dot is an entry; the larger it is, the more entries it is connected to. Choose one to see what it is connected with." }),
        el("h3", { textContent: "Most connected" }), el("ul", {}, ...byDegree.slice(0, 12).map(pick)));
      history.replaceState(null, "", location.pathname);
    } else {
      const n = N[i], parts = [el("h2", { textContent: n[0] })];
      if (n[5]) parts.push(el("p", { textContent: n[5] }));
      parts.push(el("p", {}, el("a", { href: "./" + n[4], textContent: "Read the entry" })));
      for (const kind of [1, 0, 2]) {
        const l = near[i].filter((e) => N[e[0]][1] === kind).sort((a, b) => b[1] - a[1] || deg[b[0]] - deg[a[0]]);
        if (l.length) parts.push(el("h3", { textContent: `${KIND[kind]} (${l.length})` }), el("ul", {}, ...l.map((e) => pick(e[0]))));
      }
      panel.replaceChildren(...parts);
      history.replaceState(null, "", "#" + n[4]);
      if (centre) { k = Math.max(k, fitK * 1.5); ox = W / 2 - N[i][2] * k; oy = H / 2 - N[i][3] * k; }
    }
    panel.scrollTop = 0; draw();
  }

  // ── finding an entry by any spelling ("Abu Bakr", "Battle of Badr") ──
  const fold = (s) => s.normalize("NFD").replace(/[\u0300-\u036f\u02b9-\u02bf\u2018\u2019'`]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  const keys = N.map((n) => [" " + fold(n[0]), " " + fold(n[5] + " " + n[6])]);
  let found = [], active = -1;
  function search() {
    const q = fold(input.value), words = q.split(" ").map((w) => " " + w);
    found = !q ? [] : byDegree.map((i) => {
      const [name, other] = keys[i], both = name + other;
      if (!words.every((w) => both.includes(w))) return null;
      return [name.startsWith(" " + q) ? 0 : words.every((w) => name.includes(w)) ? 1 : 2, i];
    }).filter(Boolean).sort((a, b) => a[0] - b[0]).slice(0, 8).map((p) => p[1]);
    active = found.length ? 0 : -1;
    list.replaceChildren(...found.map((i, j) => el("li", { id: "nw-found-" + j, role: "option", onpointerdown: (ev) => { ev.preventDefault(); choose(j); } },
      N[i][0], ...(N[i][5] ? [el("span", { textContent: N[i][5] })] : []))));
    if (q && !found.length) list.append(el("li", { className: "nw-map-none", textContent: "No entry by that name" }));
    list.hidden = !q; mark();
  }
  function mark() {
    [...list.children].forEach((li, j) => li.setAttribute("aria-selected", j === active));
    input.setAttribute("aria-expanded", !list.hidden);
    if (active >= 0) input.setAttribute("aria-activedescendant", "nw-found-" + active); else input.removeAttribute("aria-activedescendant");
  }
  function choose(j) { const i = found[j]; if (i === undefined) return; input.value = N[i][0]; list.hidden = true; mark(); show(i, true); }
  input.oninput = search;
  input.onfocus = () => input.select();
  input.onblur = () => { list.hidden = true; mark(); };
  input.onkeydown = (ev) => {
    if (ev.key === "Enter") { ev.preventDefault(); choose(active); }
    else if (ev.key === "Escape") { list.hidden = true; mark(); }
    else if ((ev.key === "ArrowDown" || ev.key === "ArrowUp") && found.length) {
      ev.preventDefault(); active = (active + (ev.key === "ArrowDown" ? 1 : found.length - 1)) % found.length; mark();
    }
  };

  // ── moving about ──
  const where = (ev) => { const r = canvas.getBoundingClientRect(); return [ev.clientX - r.left, ev.clientY - r.top]; };
  const hit = ([mx, my], slack) => {
    let best = -1, dist = slack;
    N.forEach((n, i) => { if (off[n[1]]) return; const d = Math.hypot(px(i) - mx, py(i) - my) - radius[i] * grow(); if (d < dist) { dist = d; best = i; } });
    return best;
  };
  const zoom = (f, mx = W / 2, my = H / 2) => {
    const next = Math.max(fitK * 0.8, Math.min(4, k * f));
    ox = mx - ((mx - ox) * next) / k; oy = my - ((my - oy) * next) / k; k = next; draw();
  };
  const down = new Map();
  let moved = false;
  canvas.onpointerdown = (ev) => { moved = down.size > 0; down.set(ev.pointerId, where(ev)); canvas.setPointerCapture(ev.pointerId); };
  canvas.onpointermove = (ev) => {
    const now = where(ev), was = down.get(ev.pointerId);
    if (!was) {
      if (ev.pointerType === "touch") return;
      const i = hit(now, 8);
      if (i !== hov) { hov = i; canvas.style.cursor = i < 0 ? "grab" : "pointer"; draw(); }
      return;
    }
    if (down.size === 1) {
      if (!moved && Math.hypot(now[0] - was[0], now[1] - was[1]) < 5) return;
      moved = true; ox += now[0] - was[0]; oy += now[1] - was[1]; down.set(ev.pointerId, now); draw();
    } else if (down.size === 2) {
      const other = [...down].find(([id]) => id !== ev.pointerId)[1];
      const f = Math.hypot(now[0] - other[0], now[1] - other[1]) / (Math.hypot(was[0] - other[0], was[1] - other[1]) || 1);
      down.set(ev.pointerId, now); zoom(f, (now[0] + other[0]) / 2, (now[1] + other[1]) / 2);
    }
  };
  canvas.onpointerup = (ev) => { const was = down.get(ev.pointerId); down.delete(ev.pointerId); if (was && !moved) show(hit(where(ev), ev.pointerType === "touch" ? 16 : 8), false); };
  canvas.onpointercancel = (ev) => down.delete(ev.pointerId);
  canvas.onpointerleave = () => { if (hov >= 0) { hov = -1; draw(); } };
  // a plain scroll moves the page; Ctrl or ⌘ with it, or a pinch on a trackpad, zooms the map
  canvas.addEventListener("wheel", (ev) => { if (!ev.ctrlKey && !ev.metaKey) return; ev.preventDefault(); zoom(Math.exp(-ev.deltaY * 0.004), ...where(ev)); }, { passive: false });
  at(".nw-map-in").onclick = () => zoom(1.4);
  at(".nw-map-out").onclick = () => zoom(1 / 1.4);
  at(".nw-map-all").onclick = () => { input.value = ""; show(-1); home(); };
  root.querySelectorAll(".nw-map-key button").forEach((b, kind) => {
    b.onclick = () => { off[kind] = !off[kind]; b.setAttribute("aria-pressed", !off[kind]); draw(); };
  });

  const fromHash = () => { const i = N.findIndex((n) => n[4] === decodeURIComponent(location.hash.slice(1))); show(i, true); };
  window.addEventListener("hashchange", fromHash);
  document.addEventListener("themechange", () => { theme(); draw(); });
  new ResizeObserver(size).observe(canvas);
  theme(); size(); fromHash();
  if (document.fonts) document.fonts.ready.then(draw);
})();
