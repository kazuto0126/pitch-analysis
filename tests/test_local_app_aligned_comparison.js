"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const { mount, readComparison, seekTime, readAngleEvidence, formatAngle } = require("../src/pitch_analysis/local_app/aligned-comparison.js");

const firstJob = "0".repeat(32);
const nextJob = "a".repeat(32);

function result(jobId) {
  return {
    pitcher_name: "Tarik Skubal", pitcher_id: "tarik_skubal", pitch_id: "reference_001",
    pitcher_distance: 0.2896, clip_distance: 0.2012,
    query: { url: `/media/${jobId}/source.mp4`, fps_fraction: "30000/1001", frame_count: 200, start_seconds: 0 },
    reference: { url: `/media/${jobId}/reference.mp4`, fps_fraction: "60000/1001", frame_count: 360, start_seconds: 0.1 },
    frame_pairs: [[22, 40], [23, 40], [25, 43]]
  };
}

class Control extends EventTarget {
  setAttribute(name, value) { this[name] = value; }
  click() { if (!this.disabled) this.dispatchEvent(new Event("click")); }
}

class Video extends EventTarget {
  readyState = 0;
  seeking = false;
  currentTime = 0;
  duration = 15;
  pause() {}
  removeAttribute(attr) { delete this[attr]; }
  load() { this.readyState = 0; this.currentTime = 0; }
  present() {
    this.readyState = 2;
    this.dispatchEvent(new Event("loadedmetadata"));
  }
}

function component(withAngles = false, extra = {}) {
  const controls = Object.fromEntries(["panel", "link", "selection", "pitcher", "queryFrame", "referenceFrame",
    "seek", "step", "play", "prev", "next", "status"].map(name => [name, new Control()]));
  Object.assign(controls, extra);
  controls.query = new Video();
  controls.reference = new Video();
  if (withAngles) {
    controls.angleStatus = new Control();
    controls.angleRows = Object.fromEntries(["throwing_elbow", "lead_knee", "trunk_tilt"].map(name => [name,
      Object.fromEntries(["query", "reference", "difference", "reason"].map(key => [key, new Control()]))]));
  }
  return { ...controls, viewer: mount(controls) };
}

function joint(query, reference, queryStatus = "calculated_from_model_xy", referenceStatus = "calculated_from_model_xy") {
  return { query_deg: query, reference_deg: reference,
    difference_deg: query === null || reference === null ? null : Math.abs(query - reference),
    query_status: queryStatus, reference_status: referenceStatus };
}

function resultWithAngles(jobId) {
  const value = result(jobId);
  value.angle_evidence = { schema_version: "aligned-model-xy-angles-v1",
    coordinate_space: "original_image_pixels_xy", pointwise_reliability: "unknown", used_in_distance: false,
    measurements: value.frame_pairs.map(([query_frame, reference_frame], index) => ({ query_frame, reference_frame,
      throwing_elbow: [joint(0, 10), joint(45.25, 40), joint(120, null, "calculated_from_model_xy", "outside_source_image")][index],
      lead_knee: [joint(100, 105), joint(null, 90, "missing_coordinates"), joint(45, 45)][index],
      trunk_tilt: [joint(9.04, -4.5), joint(-2, -2), joint(0, 3)][index] })) };
  return value;
}

test("alignment requires both job-bound media and an in-range monotonic pair sequence", () => {
  const value = result(firstJob);
  assert.ok(readComparison(value, firstJob));
  assert.equal(readComparison(value, nextJob), null);
  assert.equal(readComparison({ ...value, reference: { ...value.reference, url: value.query.url } }, firstJob), null);
  assert.equal(readComparison({ ...value, frame_pairs: [[22, 40], [20, 41]] }, firstJob), null);
  assert.equal(readComparison({ ...value, frame_pairs: [[22, 40], [23, 360]] }, firstJob), null);
});

test("a template selection accepts only its own template reference URL and labels the choice", () => {
  const value = { ...result(firstJob), selection: "template",
    reference: { ...result(firstJob).reference, url: `/media/${firstJob}/reference.mp4?template=tarik_skubal` } };
  assert.ok(readComparison(value, firstJob));
  assert.equal(readComparison({ ...value, selection: "closest" }, firstJob), null);
  assert.equal(readComparison({ ...value, pitcher_id: "other" }, firstJob), null);
  const ui = component();
  ui.viewer.connect(value, firstJob);
  assert.equal(ui.selection.textContent, "使用者選定範本 · 參考球 reference_001，單球距離 0.2012");
  ui.viewer.connect({ ...result(firstJob), selection: "closest" }, firstJob);
  assert.match(ui.selection.textContent, /^同側投手工程距離最小/);
});

test("jumpTo moves to an existing pair and refuses unknown pairs", () => {
  const ui = component();
  assert.equal(ui.viewer.jumpTo(23, 40), false);
  ui.viewer.connect(result(firstJob), firstJob);
  ui.query.present();
  ui.reference.present();
  assert.equal(ui.viewer.jumpTo(25, 43), true);
  assert.equal(ui.queryFrame.textContent, "原片第 25 格");
  assert.equal(ui.referenceFrame.textContent, "原片第 43 格");
  assert.equal(ui.viewer.jumpTo(24, 40), false);
  assert.equal(ui.queryFrame.textContent, "原片第 25 格");
});

test("onMove reports each new current pair once and null when evidence is cleared", () => {
  const moves = [];
  const ui = component(false, { onMove: pair => moves.push(pair) });
  assert.equal(ui.viewer.currentPair(), null);
  ui.viewer.connect(result(firstJob), firstJob);
  ui.query.present();
  ui.reference.present();
  assert.deepEqual(ui.viewer.currentPair(), [22, 40]);
  ui.next.click();
  assert.deepEqual(ui.viewer.currentPair(), [23, 40]);
  ui.seek.value = "2";
  ui.seek.dispatchEvent(new Event("input"));
  assert.deepEqual(ui.viewer.currentPair(), [25, 43]);
  ui.prev.click();
  ui.viewer.connect(null);
  assert.equal(ui.viewer.currentPair(), null);
  assert.deepEqual(moves, [null, [22, 40], [23, 40], [25, 43], [23, 40], null]);
});

test("adjacent pairs use independent FPS, origins and frame indices", () => {
  const value = result(firstJob);
  const ui = component();
  ui.viewer.connect(value, firstJob);
  assert.equal(ui.play.disabled, true);
  ui.query.present();
  ui.reference.present();
  assert.equal(ui.play.disabled, false);
  const [query, reference] = readComparison(value, firstJob).clips;
  assert.equal(ui.query.currentTime, seekTime(query, 22));
  assert.equal(ui.reference.currentTime, seekTime(reference, 40));
  ui.next.click();
  assert.equal(ui.query.currentTime, seekTime(query, 23));
  assert.equal(ui.reference.currentTime, seekTime(reference, 40));
  ui.seek.value = "2";
  ui.seek.dispatchEvent(new Event("input"));
  assert.equal(ui.query.currentTime, seekTime(query, 25));
  assert.equal(ui.reference.currentTime, seekTime(reference, 43));
});

test("a replacement stops old playback and clears stale media if evidence is absent", async () => {
  const ui = component();
  ui.viewer.connect(result(firstJob), firstJob);
  ui.query.present();
  ui.reference.present();
  ui.play.click();
  assert.equal(ui.play.textContent, "暫停");
  ui.viewer.connect(result(nextJob), nextJob);
  ui.query.present();
  ui.reference.present();
  await new Promise(resolve => setTimeout(resolve, 125));
  assert.equal(ui.seek.value, "0");
  assert.equal(ui.query.src, `/media/${nextJob}/source.mp4`);
  assert.equal(ui.play.textContent, "同步慢放");
  ui.viewer.connect(null);
  assert.ok(ui.panel.hidden && ui.link.hidden);
  assert.equal(ui.query.src, undefined);
  assert.equal(ui.reference.src, undefined);
});

test("slow playback holds the pair while one video is still seeking", async () => {
  const ui = component();
  ui.viewer.connect(result(firstJob), firstJob);
  ui.query.present();
  ui.reference.present();
  ui.reference.seeking = true;
  ui.play.click();
  await new Promise(resolve => setTimeout(resolve, 125));
  assert.equal(ui.seek.value, "0");
  assert.equal(ui.status.textContent, "正在定位配對影格");

  ui.reference.seeking = false;
  ui.reference.dispatchEvent(new Event("seeked"));
  await new Promise(resolve => setTimeout(resolve, 125));
  assert.notEqual(ui.seek.value, "0");
  ui.viewer.connect(null);
});

test("model angle evidence requires exact pair identity and compatible numeric semantics", () => {
  const valid = resultWithAngles(firstJob);
  assert.ok(readComparison(valid, firstJob).angles);
  assert.equal(formatAngle(0), "0.0°");
  assert.equal(formatAngle(180), "180.0°");
  for (const missing of [null, undefined, false, "12", -1, 181, NaN, Infinity]) {
    assert.equal(formatAngle(missing), "—");
  }
  const corruptions = [
    value => { value.measurements[1].query_frame++; },
    value => { value.measurements[1].reference_frame++; },
    value => { value.measurements.pop(); },
    value => { value.coordinate_space = "normalized_xy"; },
    value => { value.pointwise_reliability = "reliable"; },
    value => { value.used_in_distance = true; },
    value => { value.measurements[0].throwing_elbow.query_deg = 181; },
    value => { value.measurements[0].throwing_elbow.query_deg = false; },
    value => { value.measurements[0].throwing_elbow.query_deg = null; },
    value => { value.measurements[0].throwing_elbow.query_status = "missing_coordinates"; },
    value => { value.measurements[0].throwing_elbow.difference_deg = -10; },
    value => { value.measurements[0].throwing_elbow.difference_deg = 11; },
    value => { value.measurements[1].lead_knee.difference_deg = 0; },
    value => { value.measurements[0].trunk_tilt.query_deg = -200; },
    value => { delete value.measurements[0].trunk_tilt; }
  ];
  for (const corrupt of corruptions) {
    const value = structuredClone(valid);
    corrupt(value.angle_evidence);
    assert.equal(readAngleEvidence(value.angle_evidence, value.frame_pairs), null);
    assert.ok(readComparison(value, firstJob), "Invalid angles must not disable the saved video alignment");
    assert.equal(readComparison(value, firstJob).angles, null);
  }
});

test("angle values follow next, previous and seek targets, retaining zero and visible missing reasons", () => {
  const ui = component(true);
  ui.viewer.connect(resultWithAngles(firstJob), firstJob);
  ui.query.present();
  ui.reference.present();
  const elbow = ui.angleRows.throwing_elbow, knee = ui.angleRows.lead_knee, trunk = ui.angleRows.trunk_tilt;
  assert.equal(trunk.query.textContent, "投球手側 9.0°");
  assert.equal(trunk.reference.textContent, "手套側 4.5°");
  assert.equal(trunk.difference.textContent, "13.5°");
  assert.equal(elbow.query.textContent, "0.0°");
  assert.equal(elbow.reference.textContent, "10.0°");
  assert.equal(elbow.difference.textContent, "10.0°");
  ui.next.click();
  assert.equal(elbow.query.textContent, "45.3°");
  assert.equal(elbow.difference.textContent, "5.3°");
  assert.equal(knee.query.textContent, "—");
  assert.equal(knee.reference.textContent, "90.0°");
  assert.equal(knee.difference.textContent, "—");
  assert.match(knee.reason.textContent, /本次：缺少座標/);
  assert.equal(knee.reason.hidden, false);
  assert.equal(ui.angleStatus.textContent, "本次第 23 格 · 參考第 40 格");
  ui.prev.click();
  assert.equal(elbow.query.textContent, "0.0°");
  assert.equal(knee.reason.textContent, "");
  assert.equal(knee.reason.hidden, true);
  ui.seek.value = "2";
  ui.seek.dispatchEvent(new Event("input"));
  assert.equal(elbow.reference.textContent, "—");
  assert.equal(elbow.difference.textContent, "—");
  assert.match(elbow.reason.textContent, /參考：關節在畫面外/);
  assert.equal(knee.difference.textContent, "0.0°");
  ui.viewer.connect(null);
});

test("angle rows also advance with slow playback and clear across absent or mismatched new-job evidence", async () => {
  const ui = component(true);
  ui.viewer.connect(resultWithAngles(firstJob), firstJob);
  ui.query.present();
  ui.reference.present();
  ui.play.click();
  await new Promise(resolve => setTimeout(resolve, 125));
  assert.equal(ui.seek.value, "1");
  assert.equal(ui.angleRows.throwing_elbow.query.textContent, "45.3°");
  ui.viewer.connect(result(nextJob), nextJob);
  ui.query.present();
  ui.reference.present();
  await new Promise(resolve => setTimeout(resolve, 125));
  assert.equal(ui.seek.value, "0");
  assert.equal(ui.angleRows.throwing_elbow.query.textContent, "—");
  assert.equal(ui.angleRows.lead_knee.difference.textContent, "—");
  assert.match(ui.angleStatus.textContent, /未提供可核對的角度/);
  assert.equal(ui.play.disabled, false);
  const mismatched = resultWithAngles(nextJob);
  mismatched.angle_evidence.measurements[0].query_frame = 23;
  ui.viewer.connect(mismatched, nextJob);
  ui.query.present();
  ui.reference.present();
  ui.next.click();
  assert.equal(ui.seek.value, "1");
  assert.equal(ui.angleRows.throwing_elbow.query.textContent, "—");
  ui.viewer.connect(null);
  assert.equal(ui.angleRows.throwing_elbow.reason.textContent, "");
  assert.equal(ui.angleRows.throwing_elbow.query.textContent, "—");
});

test("degenerate model geometry is explained without replacing a missing angle by zero", () => {
  const value = resultWithAngles(firstJob);
  value.angle_evidence.measurements[0].throwing_elbow = joint(null, 90, "degenerate_geometry");
  const ui = component(true);
  ui.viewer.connect(value, firstJob);
  const elbow = ui.angleRows.throwing_elbow;
  assert.equal(elbow.query.textContent, "—");
  assert.equal(elbow.reference.textContent, "90.0°");
  assert.equal(elbow.difference.textContent, "—");
  assert.match(elbow.reason.textContent, /點位重合，無法計算/);
  ui.viewer.connect(null);
});

test("the ghost skeleton follows the current pair and clears when evidence goes away", () => {
  const shown = [];
  const view = { show: (entry, bones) => shown.push([entry?.query_frame ?? null, bones]), clear: () => shown.push(["clear"]) };
  const read = (value, pairs) => value ? { bones: [["LEFT_HIP", "RIGHT_HIP"]],
    pairs: pairs.map(([q, r]) => ({ query_frame: q, reference_frame: r, query: {}, template: null })) } : null;
  const ui = component(false, { ghost: { read, view } });
  const value = { ...result(firstJob), skeleton_overlay: { any: true } };
  ui.viewer.connect(value, firstJob);
  ui.query.present();
  ui.reference.present();
  assert.deepEqual(shown.at(-1), [22, [["LEFT_HIP", "RIGHT_HIP"]]]);
  ui.next.click();
  assert.deepEqual(shown.at(-1)[0], 23);
  ui.viewer.connect(result(nextJob), nextJob);
  assert.ok(shown.some(([kind]) => kind === "clear"));
  ui.query.present();
  ui.reference.present();
  assert.equal(shown.at(-1)[0], null);
});
