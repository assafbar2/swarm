import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const L = require("../../swarm/static/linea-layout.js");
const LL = require("../../swarm/static/lalinea.js");

const BOX = { x: 14, y: 150, w: 1080, h: 690 };
const reaction = [
  { id: "yes_leave_it", n: 144 },
  { id: "yes_but_manual", n: 229 },
  { id: "hell_no", n: 547 },
  { id: "not_me", n: 1005 },
  { id: "leaving", n: 75 },
];

test("2,000 people fit on one screen with figures at least 40px tall", () => {
  const lay = L.pickScale(reaction, BOX, { minH: 40, maxH: 58, endGap: true });
  assert.equal(lay.fits, true);
  assert.ok(lay.H >= 40, `H=${lay.H}`);
  assert.ok(lay.N <= 20, `N=${lay.N}`);
  const rows = Math.max(...lay.items.map((it) => it.row)) + 1;
  assert.ok(rows <= lay.g.rows, `${rows} rows > ${lay.g.rows}`);
});

test("a small audience is drawn close to one figure per person", () => {
  const small = [{ id: "trying", n: 30 }, { id: "in", n: 120 }, { id: "pissed", n: 30 }, { id: "gone", n: 20 }];
  const lay = L.pickScale(small, BOX, { minH: 40, maxH: 58, endGap: true });
  assert.ok(lay.N <= 2, `N=${lay.N}`);
  assert.ok(lay.H >= 40);
});

test("each loop's figure count, and so its band, tracks headcount", () => {
  const lay = L.pickScale(reaction, BOX, { minH: 40, maxH: 58, endGap: true });
  const figs = reaction.map((_, gi) => lay.items.filter((it) => it.kind === "fig" && it.g === gi).length);
  reaction.forEach((g, gi) => {
    assert.ok(Math.abs(figs[gi] - g.n / lay.N) <= 1, `${g.id}: ${figs[gi]} figures for ${g.n} at N=${lay.N}`);
  });
  assert.ok(figs[3] > figs[2] && figs[2] > figs[1] && figs[1] > figs[0]);
});

test("every loop opens with a door, and the exit gap comes after the last loop", () => {
  const lay = L.pickScale(reaction, BOX, { minH: 40, maxH: 58, endGap: true });
  const kinds = lay.items.map((it) => it.kind);
  reaction.forEach((_, gi) => {
    const door = lay.items.findIndex((it) => it.kind === "door" && it.g === gi);
    const firstFig = lay.items.findIndex((it) => it.kind === "fig" && it.g === gi);
    assert.ok(door >= 0 && door < firstFig);
  });
  assert.deepEqual(kinds.slice(-2), ["gap", "end"]);
  const s = lay.items.map((it) => it.s);
  assert.deepEqual(s, s.slice().sort((a, b) => a - b));
});

test("an empty group still gets a door and a short stretch", () => {
  const lay = L.pickScale([{ id: "a", n: 50 }, { id: "b", n: 0 }], BOX, {});
  assert.ok(lay.items.some((it) => it.kind === "door" && it.g === 1));
  assert.ok(lay.items.some((it) => it.kind === "empty" && it.g === 1));
});

test("the line snakes: rows alternate direction and turns connect them", () => {
  const d = L.dims(44), g = L.rowGeom(BOX, d);
  const endRow0 = L.at(g, d, g.len);
  const startRow1 = L.at(g, d, g.len + g.turn);
  assert.equal(L.at(g, d, 0).dir, 1);
  assert.equal(startRow1.dir, -1);
  assert.ok(Math.abs(endRow0.x - startRow1.x) < 1e-6);
  assert.ok(Math.abs(startRow1.y - endRow0.y - d.pitch) < 1e-6);
  const mid = L.at(g, d, g.len + g.turn / 2);
  assert.equal(mid.turn, true);
  assert.ok(mid.x > endRow0.x);
});

test("arms follow the reaction, posture follows the stage", () => {
  const camps = ["love_it", "try_it", "later", "not_me", "leaving"];
  assert.equal(L.toneOf("love_it", camps), "cheer");
  assert.equal(L.toneOf("try_it", camps), "meh");
  assert.equal(L.toneOf("later", camps), "stop");
  assert.equal(L.toneOf("not_me", camps), "shrug");
  assert.equal(L.toneOf("leaving", camps), "leave");
  assert.equal(L.toneOf(null, camps), null);
  assert.equal(L.ARMS.stop, "palm");
});

test("the exit loop is leaving on a move and gone on today's view", () => {
  assert.equal(L.exitGroup(reaction.map((g) => g.id), { mode: "move" }), "leaving");
  assert.equal(L.exitGroup(["trying", "in", "pissed", "gone"], { mode: "life", groupBy: "stage" }), "gone");
  assert.equal(L.exitGroup(["developer", "team"], { mode: "life", groupBy: "plan" }), null);
});

test("stage loops keep their colours and signs pick readable ink", () => {
  const c = L.groupColors(["trying", "in", "pissed", "gone"], { groupBy: "stage" });
  assert.equal(c.pissed, L.STAGE_COLOR.pissed);
  assert.equal(L.inkOn("#eab308"), "#15151a");
  assert.equal(L.inkOn("#1f5fe0"), "#ffffff");
});

test("every pose starts and ends on the line", () => {
  const poses = Object.values(LL.POSE).concat([
    { legs: "stand", arms: "cheer" }, { legs: "stand", arms: "palm" }, { legs: "stand", arms: "shrug" }, { legs: "stand", arms: "crossed" },
  ]);
  for (const pose of poses) {
    const pts = LL.figure(pose);
    assert.equal(pts[0][1], 0);
    assert.equal(pts[pts.length - 1][1], 0);
    assert.ok(LL.width(pts) > 0.4);
    assert.ok(Math.max(...pts.map((p) => p[1])) >= 1);
  }
});
