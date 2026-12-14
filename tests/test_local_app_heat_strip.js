"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const heat = require("../src/pitch_analysis/local_app/heat-strip.js");
const advice = require("../src/pitch_analysis/local_app/moment-suggestions.js");

function joint(query, low, high, extra = {}) {
  return { query_deg: query, query_status: "calculated_from_model_xy", low_deg: low, high_deg: high, ball_count: 3, ...extra };
}

// Pair i uses query frame 100 + i. Knee excess grows to a peak, trunk peaks elsewhere.
function fixture(count, knee = {}, trunk = {}, elbow = {}) {
  const pairs = Array.from({ length: count }, (_, i) => [100 + i, 200 + i]);
  const frames = {};
  pairs.forEach(([q], i) => {
    frames[String(q)] = {
      throwing_elbow: joint(90 + (elbow[i] || 0), 80, 90, { query_arm_toward_camera: false, toward_camera_ball_count: 0 }),
      lead_knee: joint(150 + (knee[i] || 0), 140, 150),
      trunk_tilt: joint(0 + (trunk[i] || 0), -5, 0),
    };
  });
  return { pairs, ranges: { schema_version: "template-angle-ranges-v2", used_in_distance: false,
    pointwise_reliability: "unknown", minimum_balls: 2, frames } };
}

test("rows give the excess beyond 10 degrees per measure and pair, null when not judged", () => {
  const { pairs, ranges } = fixture(3, { 1: 25 }, { 2: 12 });
  ranges.frames["100"].throwing_elbow.query_arm_toward_camera = true;
  const rows = heat.rows(ranges, pairs, advice.judge);
  assert.deepEqual(rows.map(row => row.kind), ["throwing_elbow", "lead_knee", "trunk_tilt"]);
  assert.deepEqual(rows[0].cells, [null, 0, 0]);
  assert.deepEqual(rows[1].cells, [0, 25, 0]);
  assert.deepEqual(rows[2].cells, [0, 0, 12]);
});

test("shade is 0 inside the range and saturates 30 degrees past the threshold", () => {
  assert.equal(heat.shade(0), 0);
  assert.equal(heat.shade(10), 0);
  assert.ok(Math.abs(heat.shade(25) - 0.5) < 1e-9);
  assert.equal(heat.shade(40), 1);
  assert.equal(heat.shade(90), 1);
});

test("top moments give each body part its own biggest gap, in strip order", () => {
  const { pairs, ranges } = fixture(60, { 10: 30, 12: 40, 30: 15 }, { 50: 22, 13: 5 }, { 20: 90, 21: 95 });
  const top = heat.topMoments(ranges, pairs, advice.judge);
  assert.deepEqual(top.map(m => [m.kind, m.index]), [["throwing_elbow", 21], ["lead_knee", 12], ["trunk_tilt", 50]]);
  assert.equal(top[1].label, "第 13 組 · 前腳膝蓋 40°");
  assert.equal(top[2].label, "第 51 組 · 上半身側傾 22°");
  const onlyKnee = fixture(20, { 4: 15 });
  assert.deepEqual(heat.topMoments(onlyKnee.ranges, onlyKnee.pairs, advice.judge).map(m => m.kind), ["lead_knee"]);
  assert.equal(heat.topMoments(fixture(5).ranges, fixture(5).pairs, advice.judge).length, 0);
});

test("mount draws three rows, lists the moments and reports picks", () => {
  const calls = [];
  const ctx = new Proxy({}, { get: (t, k) => k in t ? t[k] : (...a) => calls.push([k, ...a]),
    set: (t, k, v) => { t[k] = v; return true; } });
  const listeners = {};
  const canvas = { clientWidth: 600, clientHeight: 60, width: 0, height: 0, getContext: () => ctx,
    addEventListener: (name, fn) => { listeners[name] = fn; }, getBoundingClientRect: () => ({ left: 0, width: 600 }) };
  const made = [];
  const list = { children: [], replaceChildren(...nodes) { this.children = nodes; } };
  const panel = { hidden: true };
  const picks = [];
  const view = heat.mount({ panel, canvas, list, judge: advice.judge, devicePixelRatio: 1, onPick: i => picks.push(i),
    createElement: tag => { const node = { tag, listeners: {}, addEventListener(n, f) { this.listeners[n] = f; } };
      made.push(node); return node; } });
  const { pairs, ranges } = fixture(60, { 12: 40 });
  view.update(ranges, pairs);
  assert.equal(panel.hidden, false);
  assert.equal(canvas.width, 600);
  assert.ok(calls.filter(([name]) => name === "fillRect").length >= 3 * 60);
  assert.equal(list.children.length, 1);
  assert.equal(list.children[0].textContent, "第 13 組 · 前腳膝蓋 40°");
  list.children[0].listeners.click();
  listeners.click({ clientX: 301 });
  assert.deepEqual(picks, [12, 30]);
  view.update(null, null);
  assert.equal(panel.hidden, true);
  assert.equal(list.children.length, 0);
});
