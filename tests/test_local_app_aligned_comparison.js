"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const { mount, readComparison, seekTime } = require("../src/pitch_analysis/local_app/aligned-comparison.js");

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

function component() {
  const controls = Object.fromEntries(["panel", "link", "selection", "pitcher", "queryFrame", "referenceFrame",
    "seek", "step", "play", "prev", "next", "status"].map(name => [name, new Control()]));
  controls.query = new Video();
  controls.reference = new Video();
  return { ...controls, viewer: mount(controls) };
}

test("alignment requires both job-bound media and an in-range monotonic pair sequence", () => {
  const value = result(firstJob);
  assert.ok(readComparison(value, firstJob));
  assert.equal(readComparison(value, nextJob), null);
  assert.equal(readComparison({ ...value, reference: { ...value.reference, url: value.query.url } }, firstJob), null);
  assert.equal(readComparison({ ...value, frame_pairs: [[22, 40], [20, 41]] }, firstJob), null);
  assert.equal(readComparison({ ...value, frame_pairs: [[22, 40], [23, 360]] }, firstJob), null);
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
