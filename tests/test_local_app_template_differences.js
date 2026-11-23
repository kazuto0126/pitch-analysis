"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const view = require("../src/pitch_analysis/local_app/template-differences.js");

const FORBIDDEN = /應該|錯誤|修正/;

function segment(measure, direction, extra = {}) {
  return { measure, direction, start_query_frame: 80, end_query_frame: 90, representative_query_frame: 87,
    representative_reference_frame: 92, query_deg: -13.2, reference_min_deg: 5.4, reference_max_deg: 12.4,
    excess_deg: 18.4, ...extra };
}

function ready(segments = [segment("elbow_height", "below")]) {
  return { schema_version: "template-differences-v1", status: "ready", pitcher_id: "yoshinobu_yamamoto",
    pitcher_name: "山本由伸", display_pitch_id: "y01", reference_ball_count: 4,
    thresholds_deg: { shoulder_tilt: 5, elbow_height: 10 }, minimum_balls: 2, judged_frame_count: 140,
    segments, coordinate_space: "original_image_pixels_xy", pointwise_reliability: "unknown", used_in_distance: false };
}

class Element extends EventTarget {
  constructor(tag) { super(); this.tag = tag; this.children = []; this.textContent = ""; this.hidden = false; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  click() { if (!this.disabled) this.dispatchEvent(new Event("click")); }
}

function texts(node) {
  return [node.textContent, ...node.children.flatMap(texts)].filter(Boolean);
}

function ui(options = {}) {
  const parts = Object.fromEntries(["panel", "picker", "prompt", "header", "note", "list"]
    .map(name => [name, new Element(name)]));
  const calls = { select: [], jump: [] };
  const mounted = view.mount(parts, { onSelect: id => calls.select.push(id),
    onJump: (q, r) => calls.jump.push([q, r]), createElement: tag => new Element(tag), ...options });
  return { parts, calls, mounted };
}

test("picker-only mode names the chosen template and never renders difference cards", () => {
  const { parts, mounted } = ui({ showDifferences: false });
  mounted.render(null);
  assert.equal(parts.prompt.textContent, "請選擇範本選手，下方「同步動作對照」會改用這位投手並排比較。");
  mounted.render(ready([segment("elbow_height", "below")]));
  assert.equal(parts.prompt.textContent, "已選範本：山本由伸。請在下方「同步動作對照」並排比較。");
  assert.deepEqual([parts.header.textContent, parts.note.textContent, parts.list.children.length], ["", "", 0]);
  mounted.render({ schema_version: "template-differences-v1", status: "unavailable", pitcher_id: "a",
    reason: "insufficient_aligned_balls" });
  assert.equal(parts.prompt.textContent, "範本有效球少於 2 球，無法判定。");
  assert.equal(parts.list.children.length, 0);
});

test("segment descriptions are fixed, signed and free of prescriptive words", () => {
  assert.equal(view.describeSegment(segment("shoulder_tilt", "above")), "你的投球側肩膀比範本低約 18°");
  assert.equal(view.describeSegment(segment("shoulder_tilt", "below")), "你的投球側肩膀比範本高約 18°");
  assert.equal(view.describeSegment(segment("elbow_height", "above")), "你的手肘比範本高約 18°");
  assert.equal(view.describeSegment(segment("elbow_height", "below")), "你的手肘比範本低約 18°");
  assert.equal(view.rangeText(segment("elbow_height", "below")), "（範本此時為 +5° 至 +12°，你為 −13°）");
  const all = [view.headerText(ready()), view.noteText(ready()), view.emptyText(ready()), view.promptText(),
    ...["insufficient_aligned_balls", "pitcher_not_compared", "unknown_or_other_side_pitcher", "evidence_mismatch"]
      .map(view.reasonText)];
  assert.equal(view.headerText(ready()), "與 山本由伸 的主要差異（範本 4 球，樣本少，僅供參考）");
  assert.equal(view.noteText(ready()), "只適用於站在投手正後方拍攝的影片；斜後方拍攝時，差異可能來自鏡位而非動作。" +
    "二維模型投影，逐點可靠性未知；範本範圍來自 4 球。不是投球好壞或傷害判斷。");
  assert.equal(view.emptyText(ready()), "在可判定的 140 格中，兩個部位都落在範本各球的範圍內。");
  assert.equal(view.reasonText("insufficient_aligned_balls"), "範本有效球少於 2 球，無法判定。");
  assert.ok(all.every(text => typeof text === "string" && text && !FORBIDDEN.test(text)));
});

test("evidence must be display-only and bounded", () => {
  assert.ok(view.readTemplateDifferences(ready()));
  assert.equal(view.readTemplateDifferences({ ...ready(), used_in_distance: true }), null);
  assert.equal(view.readTemplateDifferences({ ...ready(), pointwise_reliability: "high" }), null);
  assert.equal(view.readTemplateDifferences(ready(Array(4).fill(segment("elbow_height", "above")))), null);
  assert.equal(view.readTemplateDifferences(ready([segment("knee", "above")])), null);
  assert.equal(view.readTemplateDifferences(ready([segment("elbow_height", "sideways")])), null);
  assert.ok(view.readTemplateDifferences({ schema_version: "template-differences-v1", status: "unavailable",
    pitcher_id: "x", reason: "insufficient_aligned_balls" }));
  assert.equal(view.readTemplateDifferences({ schema_version: "template-differences-v1", status: "unavailable",
    pitcher_id: "x", reason: "made_up" }), null);
});

test("options list same-side pitchers, disable incomplete ones and report the choice", () => {
  const { parts, calls, mounted } = ui();
  mounted.setOptions([
    { pitcher_id: "a", display_name: "A", throwing_side: "RIGHT", status: "compared" },
    { pitcher_id: "b", display_name: "B", throwing_side: "RIGHT", status: "insufficient_reference_pitches" },
    { pitcher_id: "c", display_name: "C", throwing_side: "LEFT", status: "compared" }], "RIGHT", null);
  const options = parts.picker.children;
  assert.deepEqual(options.map(o => o.value), ["", "a", "b"]);
  assert.equal(options[2].disabled, true);
  assert.equal(options[2].textContent, "B（無完整比較結果）");
  parts.picker.value = "a";
  parts.picker.dispatchEvent(new Event("change"));
  parts.picker.value = "";
  parts.picker.dispatchEvent(new Event("change"));
  assert.deepEqual(calls.select, ["a", null]);
});

test("cards describe each segment and jump to its representative pair", () => {
  const { parts, calls, mounted } = ui();
  mounted.render(ready([segment("elbow_height", "below"), segment("shoulder_tilt", "above",
    { start_query_frame: 38, end_query_frame: 41, representative_query_frame: 40,
      representative_reference_frame: 44 })]));
  assert.equal(parts.header.textContent, "與 山本由伸 的主要差異（範本 4 球，樣本少，僅供參考）");
  assert.equal(parts.list.children.length, 2);
  const shown = texts(parts.list);
  assert.ok(shown.includes("1. 你的手肘比範本低約 18°"));
  assert.ok(shown.includes("2. 你的投球側肩膀比範本低約 18°"));
  assert.ok(shown.includes("你 第 87 格 · 範本 第 92 格"));
  assert.ok(shown.every(text => !FORBIDDEN.test(text)));
  const button = parts.list.children[1].children.find(child => child.tag === "button");
  assert.equal(button.textContent, "跳到這一刻");
  button.click();
  assert.deepEqual(calls.jump, [[40, 44]]);
});

test("no selection, no difference and unusable templates each explain themselves", () => {
  const { parts, mounted } = ui();
  mounted.render(null);
  assert.equal(parts.prompt.textContent, "請選擇範本選手以查看差異。");
  assert.equal(parts.prompt.hidden, false);
  assert.equal(parts.list.children.length, 0);
  mounted.render(ready([]));
  assert.equal(parts.prompt.textContent, "在可判定的 140 格中，兩個部位都落在範本各球的範圍內。");
  mounted.render({ schema_version: "template-differences-v1", status: "unavailable", pitcher_id: "a",
    reason: "insufficient_aligned_balls" });
  assert.equal(parts.prompt.textContent, "範本有效球少於 2 球，無法判定。");
  assert.equal(parts.header.textContent, "");
  assert.equal(parts.list.children.length, 0);
});

test("no judgeable frame is explained, never rendered as no difference", () => {
  assert.equal(view.reasonText("no_judgeable_frames"), "可判定的影格不足（骨架點缺漏或在畫面外），無法判定。");
  const { parts, mounted } = ui();
  mounted.render({ schema_version: "template-differences-v1", status: "unavailable", pitcher_id: "a",
    reason: "no_judgeable_frames" });
  assert.equal(parts.prompt.textContent, "可判定的影格不足（骨架點缺漏或在畫面外），無法判定。");
  mounted.render({ ...ready([]), judged_frame_count: 0 });
  assert.equal(parts.prompt.textContent, "可判定的影格不足（骨架點缺漏或在畫面外），無法判定。");
  assert.equal(parts.header.textContent, "");
  assert.ok(!FORBIDDEN.test(view.reasonText("no_judgeable_frames")));
});

test("only the latest template request may render", () => {
  const gate = view.createRequestGate();
  const first = gate.next();
  const second = gate.next();
  assert.equal(gate.current(first), false);
  assert.equal(gate.current(second), true);
  gate.next();
  assert.equal(gate.current(second), false);
});
