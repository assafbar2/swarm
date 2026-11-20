// La Linea figures: every figure is an excursion of one continuous line.
// Unit coords: x right, y up, figure height = 1. A figure runs from (x0,0) to (xEnd,0).
(function (root) {
  function figure(o) {
    const P = [];
    const push = (x, y) => P.push([x, y]);
    const legs = o.legs || "stand", arms = o.arms || "none";
    if (legs === "stride") { push(-0.10, 0); push(-0.07, 0.02); push(0.02, 0.30); }
    else if (legs === "lift") { push(0.00, 0); push(0.04, 0.02); push(0.05, 0.30); }
    else { push(0.00, 0); push(0.05, 0.02); push(0.06, 0.30); }
    push(0.04, 0.42); push(0.05, 0.60);
    if (arms === "cheer") { push(0.08, 0.72); push(0.03, 0.90); push(-0.02, 1.10); push(0.01, 1.14); push(0.07, 0.92); push(0.11, 0.77); }
    else push(0.09, 0.74);
    push(0.10, 0.80); push(0.08, 0.88); push(0.13, 0.97); push(0.22, 1.00); push(0.30, 0.97);
    push(0.33, 0.91); push(0.45, 0.89); push(0.58, 0.81); push(0.52, 0.775); push(0.40, 0.79); push(0.36, 0.745); push(0.33, 0.70);
    if (arms === "hips") { push(0.34, 0.65); push(0.47, 0.56); push(0.37, 0.47); push(0.35, 0.51); push(0.42, 0.56); push(0.33, 0.60); }
    else if (arms === "swing") { push(0.34, 0.65); push(0.46, 0.47); push(0.49, 0.44); push(0.45, 0.43); push(0.33, 0.58); }
    else if (arms === "fists" || arms === "cheer") { push(0.34, 0.66); push(0.44, 0.88); push(0.47, 1.06); push(0.52, 1.10); push(0.51, 1.03); push(0.44, 0.88); push(0.33, 0.61); }
    else if (arms === "palm") { push(0.34, 0.62); push(0.60, 0.52); push(0.61, 0.66); push(0.66, 0.67); push(0.66, 0.48); push(0.34, 0.55); }
    else if (arms === "shrug") { push(0.34, 0.65); push(0.45, 0.55); push(0.57, 0.66); push(0.61, 0.66); push(0.45, 0.50); push(0.33, 0.58); }
    else if (arms === "crossed") { push(0.34, 0.63); push(0.41, 0.58); push(0.34, 0.53); }
    push(0.34 + (o.proud ? 0.05 : 0), 0.50); push(0.34, 0.40);
    if (legs === "stride") { push(0.38, 0.26); push(0.46, 0.05); push(0.50, 0.01); push(0.58, 0); push(0.40, 0); push(0.22, 0.26); push(0.06, 0); push(0.62, 0); }
    else if (legs === "lift") { push(0.46, 0.30); push(0.47, 0.16); push(0.56, 0.14); push(0.56, 0.10); push(0.42, 0.10); push(0.39, 0.25); push(0.26, 0.28); push(0.20, 0.02); push(0.18, 0); push(0.62, 0); }
    else { push(0.31, 0.30); push(0.30, 0.05); push(0.33, 0.01); push(0.44, 0.01); push(0.47, 0); }
    const lean = o.lean || 0;
    return P.map(([x, y]) => [x + lean * Math.max(0, y - 0.3), y]);
  }

  // Catmull-Rom through [x, y, unitY]; segments that lie on the ground stay straight.
  function smooth(ctx, pts, moveFirst) {
    if (moveFirst) ctx.moveTo(pts[0][0], pts[0][1]); else ctx.lineTo(pts[0][0], pts[0][1]);
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
      if (p1[2] === 0 && p2[2] === 0) { ctx.lineTo(p2[0], p2[1]); continue; }
      const base = Math.max(p1[1], p2[1]);
      let c1y = p1[1] + (p2[1] - p0[1]) / 6, c2y = p2[1] - (p3[1] - p1[1]) / 6;
      if (p1[2] === 0 || p2[2] === 0) { c1y = Math.min(c1y, base); c2y = Math.min(c2y, base); }
      ctx.bezierCurveTo(p1[0] + (p2[0] - p0[0]) / 6, c1y, p2[0] - (p3[0] - p1[0]) / 6, c2y, p2[0], p2[1]);
    }
  }

  // Place unit points at ground (x, y), height h, facing d (1 right, -1 left).
  function place(pts, x, y, h, d) {
    const sx = pts[0][0];
    return pts.map(([px, py]) => [x + d * (px - sx) * h, y - py * h, py]);
  }

  function width(pts) { return pts[pts.length - 1][0] - pts[0][0]; }

  function scribble(ctx, x, y, s, rnd) {
    ctx.moveTo(x - s * .5, y);
    for (let i = 0; i < 9; i++) ctx.lineTo(x + (i % 2 ? .5 : -.5) * s + (rnd() - .5) * s * .3, y - s * .25 - rnd() * s * .5);
  }

  // Cavandoli's hand with a pencil; the pencil tip sits at (x, y).
  function hand(ctx, x, y, s, bg, ang, mirror, sleeve) {
    const sl = sleeve == null ? 320 : sleeve;
    ctx.save(); ctx.translate(x, y); if (mirror) ctx.scale(-1, 1); ctx.rotate(ang ?? -0.5); ctx.scale(s, s);
    ctx.lineJoin = "round"; ctx.lineCap = "round"; ctx.fillStyle = bg;
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(-6, -16); ctx.lineTo(-6, -118); ctx.lineTo(6, -118); ctx.lineTo(6, -16); ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(-6, -16); ctx.lineTo(6, -16); ctx.stroke();
    const H = [[-4, -44], [-14, -50], [-16, -62], [-8, -68], [-20, -74], [-24, -86], [-17, -94], [-25, -101], [-22, -114], [-10, -120], [4, -134], [26, -140], [44, -128], [50, -104], [40, -80], [26, -70], [14, -56], [4, -46]];
    ctx.beginPath(); smooth(ctx, H.concat([H[0], H[1]]).map(([a, b]) => [a, b, 1]), true); ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(-8, -68); ctx.quadraticCurveTo(0, -70, 6, -64); ctx.moveTo(-17, -94); ctx.quadraticCurveTo(-6, -96, 2, -90); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(8, -132); ctx.lineTo(52, -112); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(4, -136); ctx.lineTo(4 + 18 * (sl - 136) / 184, -sl); ctx.moveTo(56, -118); ctx.lineTo(56 + 64 * (sl - 118) / 192, -sl + 10); ctx.stroke();
    ctx.restore();
  }

  function bubble(ctx, x, y, w, h, tx, ty, fill) {
    const a = Math.min(x + w - 34, Math.max(x + 18, tx - 8));
    ctx.beginPath();
    ctx.moveTo(x + 14, y); ctx.lineTo(x + w - 14, y); ctx.quadraticCurveTo(x + w, y, x + w, y + 14);
    ctx.lineTo(x + w, y + h - 14); ctx.quadraticCurveTo(x + w, y + h, x + w - 14, y + h);
    ctx.lineTo(a + 16, y + h); ctx.lineTo(tx, ty); ctx.lineTo(a, y + h);
    ctx.lineTo(x + 14, y + h); ctx.quadraticCurveTo(x, y + h, x, y + h - 14); ctx.lineTo(x, y + 14); ctx.quadraticCurveTo(x, y, x + 14, y);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    ctx.stroke();
  }

  // Pre-drawn poses. A sprite is filled with the band colour so the ground line
  // under the body disappears and the figure reads as rising out of the line.
  const sprites = new Map();
  function sprite(pose, h, d, fill, opts) {
    opts = opts || {};
    const dpr = Math.min(3, (typeof devicePixelRatio === "number" && devicePixelRatio) || 1);
    const key = [pose.legs, pose.arms, pose.lean || 0, pose.proud ? 1 : 0, h, d, fill, opts.ghost ? 1 : 0, opts.lw || 0, dpr].join("|");
    let s = sprites.get(key);
    if (s) return s;
    const pts = figure(pose);
    const pad = Math.ceil(h * 0.18) + 4;
    const minX = Math.min(...pts.map((p) => p[0])), maxX = Math.max(...pts.map((p) => p[0]));
    const sx = pts[0][0];
    const leftU = d > 0 ? sx - minX : maxX - sx;
    const cw = Math.ceil((maxX - minX) * h) + pad * 2;
    const ch = Math.ceil(1.3 * h) + pad * 2;
    const c = document.createElement("canvas");
    c.width = Math.ceil(cw * dpr); c.height = Math.ceil(ch * dpr);
    const g = c.getContext("2d");
    g.scale(dpr, dpr);
    g.lineJoin = "round"; g.lineCap = "round";
    const ax = pad + leftU * h, ay = ch - pad;
    const placed = place(pts, ax, ay, h, d);
    if (!opts.ghost && fill) {
      g.beginPath(); smooth(g, placed, true);
      const last = placed[placed.length - 1];
      g.lineTo(last[0], ay + 2.5); g.lineTo(placed[0][0], ay + 2.5); g.closePath();
      g.fillStyle = fill; g.fill();
    }
    g.strokeStyle = "#fff";
    g.lineWidth = opts.lw || Math.max(2, h / 19);
    if (opts.ghost) { g.globalAlpha = 0.45; g.setLineDash([3, 5]); g.lineWidth = Math.max(1.6, h / 26); }
    g.beginPath(); smooth(g, placed, true); g.stroke();
    s = { canvas: c, ax, ay, w: cw, h: ch, span: width(pts) * h };
    sprites.set(key, s);
    return s;
  }

  const POSE = {
    trying: { legs: "stride", arms: "swing", lean: 0.10 },
    in: { legs: "stand", arms: "hips", proud: true, lean: -0.04 },
    pissed: { legs: "lift", arms: "fists", lean: 0.08 },
    gone: { legs: "stride", arms: "swing", lean: 0.18 },
  };

  const api = { figure, smooth, place, width, scribble, hand, bubble, sprite, POSE };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.LL = api;
})(typeof window !== "undefined" ? window : globalThis);
