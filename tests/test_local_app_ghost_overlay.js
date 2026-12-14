"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const ghost = require("../src/pitch_analysis/local_app/ghost-overlay.js");

const BONES = [["LEFT_HIP", "RIGHT_HIP"], ["LEFT_HIP", "LEFT_KNEE"]];

function overlay(pairs, entries) {
  return { schema_version: "skeleton-overlay-v1", used_in_distance: false, coordinate_space: "query_image_pixels_xy",
    bones: BONES, pairs: pairs.map(([q, r], i) => ({ query_frame: q, reference_frame: r, ...entries[i] })) };
}

const body = { LEFT_HIP: [10, 20], RIGHT_HIP: [30, 20], LEFT_KNEE: [10, 40] };

test("readOverlay keeps a valid overlay aligned with the saved pairs", () => {
  const pairs = [[3, 4], [5, 6]];
  const value = overlay(pairs, [{ query: body, template: body }, { query: body, template: null }]);
  const read = ghost.readOverlay(value, pairs);
  assert.deepEqual(read.bones, BONES);
  assert.equal(read.pairs.length, 2);
  assert.equal(read.pairs[1].template, null);
});

test("readOverlay rejects anything it cannot trust", () => {
  const pairs = [[3, 4]];
  const good = () => overlay(pairs, [{ query: body, template: body }]);
  const broken = [
    v => { v.schema_version = "x"; }, v => { v.used_in_distance = true; },
    v => { v.pairs[0].query_frame = 9; }, v => { v.pairs.push(v.pairs[0]); },
    v => { v.bones = [["LEFT_HIP", "NOSE"]]; }, v => { v.pairs[0].query = { LEFT_HIP: [NaN, 1] }; },
    v => { v.pairs[0].template = { LEFT_HIP: [1] }; }, v => { v.pairs[0].query = { HEAD: [1, 2] }; },
  ];
  for (const corrupt of broken) {
    const value = good();
    corrupt(value);
    assert.equal(ghost.readOverlay(value, pairs), null);
  }
  assert.equal(ghost.readOverlay(null, pairs), null);
});

test("fit letterboxes the video inside its box like object-fit: contain", () => {
  assert.deepEqual(ghost.fit(1920, 1080, 960, 540), { scale: 0.5, x: 0, y: 0 });
  assert.deepEqual(ghost.fit(1080, 1920, 960, 540), { scale: 540 / 1920, x: (960 - 1080 * 540 / 1920) / 2, y: 0 });
  assert.equal(ghost.fit(0, 1080, 960, 540), null);
});

test("segments map both skeletons to screen space and skip missing joints", () => {
  const view = { scale: 2, x: 5, y: 0 };
  const lines = ghost.segments({ query: body, template: { LEFT_HIP: [0, 0], RIGHT_HIP: [10, 0] } }, BONES, view);
  assert.deepEqual(lines.query, [[25, 40, 65, 40], [25, 40, 25, 80]]);
  assert.deepEqual(lines.template, [[5, 0, 25, 0]]);
  assert.deepEqual(ghost.segments({ query: body, template: null }, BONES, view).template, []);
});

function fakeCanvas() {
  const calls = [];
  const ctx = new Proxy({}, { get: (target, key) => key in target ? target[key]
    : (...args) => calls.push([key, ...args]), set: (target, key, value) => { target[key] = value; calls.push(["set", key, value]); return true; } });
  return { calls, canvas: { clientWidth: 960, clientHeight: 540, width: 0, height: 0, getContext: () => ctx } };
}

test("mount draws the template ghost only while the toggle is on", () => {
  const { calls, canvas } = fakeCanvas();
  const video = { videoWidth: 1920, videoHeight: 1080, addEventListener() {} };
  const listeners = {};
  const toggle = { checked: true, addEventListener: (name, fn) => { listeners[name] = fn; } };
  const view = ghost.mount({ canvas, video, toggle, devicePixelRatio: 1 });
  view.show({ query: body, template: body }, BONES);
  assert.equal(canvas.width, 960);
  const strokes = () => calls.filter(([name]) => name === "stroke").length;
  assert.equal(strokes(), 3);  // ghost, dark outline under the user, user
  calls.length = 0;
  toggle.checked = false;
  listeners.change();
  assert.equal(strokes(), 0);
  assert.ok(calls.some(([name]) => name === "clearRect"));
  calls.length = 0;
  toggle.checked = true;
  view.clear();
  assert.equal(strokes(), 0);
});
