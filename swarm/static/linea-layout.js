// Pure layout for the one-line floor: no DOM, so node --test can check it.
// Everything sits on one snake-shaped line; "s" is the distance along it.
(function (root) {
  const STEPS = [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200, 300, 500, 1000];

  function dims(H) {
    return {
      H,
      pitch: Math.max(86, Math.round(H * 2.15)),
      fig: Math.round(H * 0.8),
      door: Math.round(H * 1.55),
      empty: Math.round(H * 1.2),
      gap: Math.round(H * 2.6),
      end: Math.round(H * 1.1),
      top: Math.round(H * 1.2 + 40),
    };
  }

  function figuresFor(n, N) {
    return n > 0 ? Math.max(1, Math.round(n / N)) : 0;
  }

  function rowGeom(box, d) {
    const r = d.pitch / 2;
    const x0 = box.x + r, x1 = box.x + box.w - r;
    const rows = Math.max(1, Math.floor((box.h - d.top - 34) / d.pitch) + 1);
    return { x0, x1, len: Math.max(40, x1 - x0), rows, y0: box.y + d.top, turn: Math.PI * r, r };
  }

  // Doors open each loop; figures follow; an empty group still gets a short stretch.
  function wrap(groups, N, d, g, endGap) {
    const items = [];
    let row = 0, u = 0;
    const add = (it, w) => {
      if (u > 0 && u + w > g.len) { row++; u = 0; }
      it.row = row; it.u = u; it.w = w; it.s = row * (g.len + g.turn) + u;
      items.push(it);
      u += w;
    };
    groups.forEach((gr, gi) => {
      add({ kind: "door", g: gi }, d.door);
      const k = figuresFor(gr.n, N);
      for (let i = 0; i < k; i++) add({ kind: "fig", g: gi, i }, d.fig);
      if (!k) add({ kind: "empty", g: gi }, d.empty);
    });
    if (endGap) add({ kind: "gap" }, d.gap);
    add({ kind: "end" }, d.end);
    return { items, rowsUsed: row + 1 };
  }

  // Smallest people-per-figure first, then the tallest figure that still fits.
  function pickScale(groups, box, opts) {
    opts = opts || {};
    const minH = opts.minH || 40, maxH = Math.max(minH, opts.maxH || 56);
    for (const N of STEPS) {
      for (let H = maxH; H >= minH; H -= 2) {
        const d = dims(H), g = rowGeom(box, d);
        const w = wrap(groups, N, d, g, !!opts.endGap);
        if (w.rowsUsed <= g.rows) return { N, H, d, g, items: w.items, fits: true };
      }
    }
    const N = STEPS[STEPS.length - 1], d = dims(minH), g = rowGeom(box, d);
    return { N, H: minH, d, g, items: wrap(groups, N, d, g, !!opts.endGap).items, fits: false };
  }

  function at(g, d, s) {
    const per = g.len + g.turn;
    const row = Math.max(0, Math.floor(s / per));
    const w = s - row * per;
    const y = g.y0 + row * d.pitch;
    const dir = row % 2 === 0 ? 1 : -1;
    if (w <= g.len) return { x: dir > 0 ? g.x0 + w : g.x1 - w, y, dir, row, turn: false };
    const a = ((w - g.len) / g.turn) * Math.PI;
    const cy = y + g.r;
    const x = dir > 0 ? g.x1 + Math.sin(a) * g.r : g.x0 - Math.sin(a) * g.r;
    return { x, y: cy - Math.cos(a) * g.r, dir, row, turn: true };
  }

  const TONE_BY_ID = { leaving: "leave", not_me: "shrug", hell_no: "stop", love_it: "cheer", yes_leave_it: "cheer", pay_it: "cheer" };
  function toneOf(campId, moveCamps) {
    if (!campId) return null;
    if (TONE_BY_ID[campId]) return TONE_BY_ID[campId];
    const i = (moveCamps || []).indexOf(campId);
    if (i === 0) return "cheer";
    if (i === 1) return "meh";
    if (i === 2) return "stop";
    return "shrug";
  }
  const ARMS = { cheer: "cheer", meh: "crossed", stop: "palm", shrug: "shrug", leave: "swing" };
  const TONE_COLOR = { cheer: "#16a34a", meh: "#eab308", stop: "#e0372b", shrug: "#1f5fe0", leave: "#7c3aed" };
  const STAGE_COLOR = { trying: "#eab308", in: "#16a34a", pissed: "#e0372b", gone: "#7c3aed" };
  const CYCLE = ["#1f5fe0", "#16a34a", "#eab308", "#e0372b", "#7c3aed", "#f97316", "#0d9488", "#db2777"];

  function groupColors(ids, opts) {
    opts = opts || {};
    const out = {};
    ids.forEach((id, i) => {
      if (opts.mode === "move") out[id] = TONE_COLOR[toneOf(id, opts.moveCamps || ids)] || CYCLE[i % CYCLE.length];
      else if (opts.groupBy === "stage" && STAGE_COLOR[id]) out[id] = STAGE_COLOR[id];
      else out[id] = CYCLE[i % CYCLE.length];
    });
    return out;
  }

  // The loop people fall off the end of: leaving on a move, gone on today's view.
  function exitGroup(ids, opts) {
    opts = opts || {};
    if (opts.mode === "move" && ids.includes("leaving")) return "leaving";
    if (opts.groupBy === "stage" && ids.includes("gone")) return "gone";
    return null;
  }

  function inkOn(hex) {
    const n = parseInt(String(hex).slice(1), 16);
    const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
    return 0.299 * r + 0.587 * g + 0.114 * b > 165 ? "#15151a" : "#ffffff";
  }

  const api = { STEPS, dims, figuresFor, rowGeom, wrap, pickScale, at, toneOf, ARMS, TONE_COLOR, STAGE_COLOR, groupColors, exitGroup, inkOn };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.LineLayout = api;
})(typeof window !== "undefined" ? window : globalThis);
