"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const { mount, readTimeline, seekTime, currentFrame } = require("../src/pitch_analysis/local_app/sync-playback.js");

const timeline = {fps_fraction: "60000/1001", frame_count: 285,
  source_start_seconds: 1001 / 60000, overlay_start_seconds: 0};

class Control extends EventTarget {
  setAttribute(name, value) { this[name] = value; }
  click() { if (!this.disabled) this.dispatchEvent(new Event("click")); }
}

class Video extends EventTarget {
  readyState = 1;
  controls = true;
  currentTime = 0;
  duration = 5;
  paused = true;
  muted = false;
  pause() { this.paused = true; }
  play() { this.paused = false; return Promise.resolve(); }
}

function fixture() {
  const controls = Object.fromEntries(["controls", "play", "prev", "next", "seek", "frame", "status", "independent"]
    .map(name => [name, new Control()]));
  const source = new Video(), overlay = new Video();
  return {...controls, source, overlay, sync: mount({...controls, source, overlay})};
}

test("fractional frame rate uses a separate media origin for each player", () => {
  const parsed = readTimeline(timeline, true);
  for (const frame of [0, 1, 104, 284]) {
    assert.equal(currentFrame(parsed, seekTime(parsed, frame, 0), 0, true), frame);
    assert.equal(currentFrame(parsed, seekTime(parsed, frame, 1), 1, true), frame);
    assert.equal(currentFrame(parsed, (frame + 1) * 1001 / 60000, 0, false), frame);
  }
  for (const invalid of [null, {...timeline, fps_fraction: "0/1"}, {...timeline, frame_count: 0},
    {...timeline, overlay_start_seconds: null}, {...timeline, source_start_seconds: Infinity}]) {
    assert.equal(readTimeline(invalid, true), null);
  }
  assert.ok(readTimeline({...timeline, overlay_start_seconds: null}, false));
});

test("shared controls seek, step, play and pause both players and restore native controls", () => {
  const ui = fixture();
  ui.sync.connect(timeline, true, true);
  assert.equal(ui.controls.hidden, false);
  assert.equal(ui.source.controls, false);
  assert.equal(ui.overlay.muted, true);
  assert.equal(ui.prev.disabled, true);
  ui.next.click();
  assert.match(ui.frame.textContent, /第 1 格/);
  ui.seek.value = "140";
  ui.seek.dispatchEvent(new Event("input"));
  assert.equal(currentFrame(readTimeline(timeline, true), ui.source.currentTime, 0, true), 140);
  assert.equal(currentFrame(readTimeline(timeline, true), ui.overlay.currentTime, 1, true), 140);
  ui.play.click();
  assert.equal(ui.source.paused || ui.overlay.paused, false);
  ui.play.click();
  assert.equal(ui.source.paused && ui.overlay.paused, true);
  ui.independent.click();
  assert.equal(ui.source.controls && ui.overlay.controls, true);
  assert.equal(ui.overlay.muted, false);
  ui.independent.click();
  assert.equal(ui.source.controls || ui.overlay.controls, false);
  ui.sync.connect(null);
  assert.equal(ui.controls.hidden && ui.status.hidden, true);
  assert.equal(ui.source.controls && ui.overlay.controls, true);
});

test("source-only work has no shared playback claim and no-timeline work uses native controls", () => {
  const ui = fixture();
  ui.sync.connect({...timeline, overlay_start_seconds: null}, true, false);
  assert.equal(ui.controls.hidden, false);
  assert.equal(ui.independent.hidden, true);
  assert.equal(ui.play.textContent, "播放");
  ui.play.click();
  assert.equal(ui.source.paused, false);
  assert.equal(ui.overlay.paused, true);
  ui.sync.connect(timeline, false, false);
  assert.equal(ui.controls.hidden, true);
  assert.equal(ui.source.controls, true);
});

test("unavailable paired media restores independent playback", () => {
  const ui = fixture();
  ui.overlay.duration = 1;
  ui.sync.connect(timeline, true, true);
  assert.equal(ui.play.disabled, true);
  assert.equal(ui.source.controls && ui.overlay.controls, true);
  assert.match(ui.status.textContent, /影片長度/);
});
