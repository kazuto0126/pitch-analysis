"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const advice = require("../src/pitch_analysis/local_app/moment-suggestions.js");

const FORBIDDEN = /錯誤|應該|必須|修正/;

function joint(query, low, high, extra = {}) {
  return { query_deg: query, query_status: "calculated_from_model_xy", low_deg: low, high_deg: high,
    ball_count: 3, ...extra };
}

function elbow(query, low, high, extra = {}) {
  return joint(query, low, high, { query_arm_toward_camera: false, toward_camera_ball_count: 0, ...extra });
}

function ranges(frames) {
  return { schema_version: "template-angle-ranges-v2", used_in_distance: false, pointwise_reliability: "unknown",
    minimum_balls: 2, frames };
}

function allText(model) {
  return [model.title, ...model.rows.flatMap(row =>
    [row.label, row.queryText, row.rangeText, row.comparison, row.practice])].filter(Boolean).join("\n");
}

test("threshold is a fixed 10 degrees and strictly greater", () => {
  assert.equal(advice.ADVICE_EXCESS_DEG, 10);
  assert.deepEqual(advice.judge(joint(110, 80, 100)), { state: "inside" });
  assert.deepEqual(advice.judge(joint(70, 80, 100)), { state: "inside" });
  assert.deepEqual(advice.judge(joint(90, 80, 100)), { state: "inside" });
  const above = advice.judge(joint(110.5, 80, 100));
  assert.equal(above.state, "outside");
  assert.equal(above.direction, "above");
  assert.ok(Math.abs(above.excess - 10.5) < 1e-9);
  assert.equal(advice.judge(joint(65, 80, 100)).direction, "below");
});

test("unavailable reasons", () => {
  assert.deepEqual(advice.judge(joint(90, null, null, { ball_count: 1 })),
    { state: "unavailable", reason: "template_insufficient" });
  assert.deepEqual(advice.judge(joint(null, 80, 100, { query_status: "missing_coordinates" })),
    { state: "unavailable", reason: "query_missing" });
  assert.deepEqual(advice.judge(joint(null, 80, 100, { query_status: "outside_source_image" })),
    { state: "unavailable", reason: "query_outside" });
  assert.deepEqual(advice.judge(undefined), { state: "unavailable", reason: "template_insufficient" });
});

test("knee directions use the exact spec wording with a rounded integer", () => {
  const cases = [
    ["lead_knee", "above", "你的前腳膝蓋比範本更直約 11°。", "可以試試看：這個時刻前腳膝蓋保留多一點彎曲，對照範本畫面練習。"],
    ["lead_knee", "below", "你的前腳膝蓋比範本彎得更多約 11°。", "可以試試看：這個時刻前腳撐得更穩、更直一點，對照範本畫面練習。"],
  ];
  for (const [kind, direction, comparison, practice] of cases) {
    assert.deepEqual(advice.describe(kind, { state: "outside", direction, excess: 10.6 }), { comparison, practice });
  }
  assert.deepEqual(advice.describe("lead_knee", { state: "inside" }),
    { comparison: "在範本的正常範圍內。", practice: null });
  assert.deepEqual(advice.describe("lead_knee", { state: "unavailable", reason: "template_insufficient" }),
    { comparison: "範本這一刻資料不足（少於 2 顆球），無法比較。", practice: null });
  assert.equal(advice.describe("lead_knee", { state: "unavailable", reason: "query_missing" }).comparison,
    "本次這一刻缺少座標，無法比較。");
  assert.equal(advice.describe("lead_knee", { state: "unavailable", reason: "query_outside" }).comparison,
    "本次這一刻關節在畫面外，無法比較。");
});

test("elbow and trunk directions use the exact wording with a rounded integer", () => {
  const cases = [
    ["throwing_elbow", "above", "你的手肘比範本伸得更直約 11°。", "可以試試看：這個時刻手肘保留多一點彎曲，對照範本畫面練習。"],
    ["throwing_elbow", "below", "你的手肘比範本彎得更多約 11°。", "可以試試看：這個時刻手臂再往外伸展一點，對照範本畫面練習。"],
    ["trunk_tilt", "above", "你的上半身比範本更往投球手那側倒約 11°。", "可以試試看：這個時刻上半身少往投球手那側倒一點，對照範本畫面練習。"],
    ["trunk_tilt", "below", "你的上半身比範本更往手套那側倒約 11°。", "可以試試看：這個時刻上半身少往手套那側倒一點，對照範本畫面練習。"],
  ];
  for (const [kind, direction, comparison, practice] of cases) {
    assert.deepEqual(advice.describe(kind, { state: "outside", direction, excess: 10.6 }), { comparison, practice });
  }
  assert.equal("ELBOW_NOTE" in advice, false);
});

test("an arm pointing at the camera asks for a nearby pair instead of judging", () => {
  assert.deepEqual(advice.judge(elbow(40, 120, 130, { query_arm_toward_camera: true }), "throwing_elbow"),
    { state: "unavailable", reason: "query_arm_camera" });
  assert.deepEqual(advice.judge(elbow(40, null, null, { ball_count: 1, toward_camera_ball_count: 2 }), "throwing_elbow"),
    { state: "unavailable", reason: "template_arm_camera" });
  assert.equal(advice.judge(elbow(40, 120, 130), "throwing_elbow").direction, "below");
  assert.equal(advice.describe("throwing_elbow", { state: "unavailable", reason: "query_arm_camera" }).comparison,
    "這一刻你的手臂朝向鏡頭，畫面量不到肘角；拖到前後幾組再按一次。");
  assert.equal(advice.describe("throwing_elbow", { state: "unavailable", reason: "template_arm_camera" }).comparison,
    "範本這一刻手臂朝向鏡頭，畫面量不到肘角；拖到前後幾組再按一次。");
});

test("trunk tilt is shown by side, never as a negative number", () => {
  const value = ranges({ "5": { throwing_elbow: elbow(90, 80, 100), lead_knee: joint(150, 140, 160),
    trunk_tilt: joint(9.04, -4.2, 2.4) } });
  const trunk = advice.cardModel(value, [5, 6]).rows[2];
  assert.equal(trunk.label, "軀幹側傾");
  assert.equal(trunk.queryText, "你 投球手側 9.0°");
  assert.equal(trunk.rangeText, "範本 3 球在這一刻：手套側 4° 到 投球手側 2°");
  assert.equal(trunk.comparison, "在範本的正常範圍內。");
  assert.equal(advice.judge(joint(-20, -4.2, 2.4)).direction, "below");
});

test("card model for a picked pair", () => {
  const value = ranges({ "124": { throwing_elbow: elbow(104.8, 61.2, 67.9), lead_knee: joint(166.4, 160, 175),
    trunk_tilt: joint(1, -2, 3) } });
  const model = advice.cardModel(value, [124, 58]);
  assert.equal(model.title, "這一刻的比較（本次第 124 格 · 範本第 58 格）");
  assert.equal(model.rows.length, 3);
  const [elbowRow, knee] = model.rows;
  assert.equal(elbowRow.label, "投球側肘角");
  assert.equal(elbowRow.queryText, "你 104.8°");
  assert.equal(elbowRow.rangeText, "範本 3 球在這一刻：61–68°");
  assert.equal(elbowRow.comparison, "你的手肘比範本伸得更直約 37°。");
  assert.match(elbowRow.practice, /^可以試試看：/);
  assert.equal(knee.label, "前導膝角");
  assert.equal(knee.comparison, "在範本的正常範圍內。");
  // Disclaimers live in the page's bottom section, not inside the card (11/27).
  assert.equal("caveat" in model, false);
  assert.doesNotMatch(allText(model), FORBIDDEN);
});

test("card model for a frame without data", () => {
  const model = advice.cardModel(ranges({}), [3, 4]);
  assert.equal(model.rows.length, 3);
  assert.equal(model.rows[1].comparison, "範本這一刻資料不足（少於 2 顆球），無法比較。");
  assert.equal(model.rows[0].queryText, "你 —");
  assert.equal(model.rows[0].rangeText, "範本這一刻：—");
});

test("no displayed string uses judging words", () => {
  for (const kind of ["throwing_elbow", "lead_knee", "trunk_tilt"]) {
    for (const direction of ["above", "below"]) {
      const { comparison, practice } = advice.describe(kind, { state: "outside", direction, excess: 30 });
      assert.doesNotMatch(comparison + practice, FORBIDDEN);
    }
  }
  assert.doesNotMatch(advice.PROMPT + advice.NO_RANGES, FORBIDDEN);
  assert.doesNotMatch(Object.values(advice.UNAVAILABLE).join(""), /僅供參考/);
});

test("readAngleRanges validates the contract", () => {
  const good = ranges({ "1": { throwing_elbow: elbow(90, 80, 100), lead_knee: joint(150, 140, 160),
    trunk_tilt: joint(-3, -10, 5) } });
  assert.equal(advice.readAngleRanges(good), good);
  assert.equal(advice.readAngleRanges(null), null);
  assert.equal(advice.readAngleRanges({ ...good, schema_version: "x" }), null);
  assert.equal(advice.readAngleRanges({ ...good, used_in_distance: true }), null);
  const row = (changes = {}) => ranges({ "1": { throwing_elbow: elbow(90, 80, 100), lead_knee: joint(1, 1, 2),
    trunk_tilt: joint(-3, -10, 5), ...changes } });
  assert.equal(advice.readAngleRanges(row({ throwing_elbow: elbow(NaN, 80, 100) })), null);
  assert.equal(advice.readAngleRanges(row({ throwing_elbow: elbow(90, 100, 80) })), null);
  assert.equal(advice.readAngleRanges(row({ throwing_elbow: elbow(90, 80, 100, { query_arm_toward_camera: "yes" }) })), null);
  assert.equal(advice.readAngleRanges(row({ throwing_elbow: elbow(90, 80, 100, { toward_camera_ball_count: -1 }) })), null);
  assert.equal(advice.readAngleRanges(row({ trunk_tilt: undefined })), null);
  assert.equal(advice.readAngleRanges(row({ trunk_tilt: joint(-200, -10, 5) })), null);
  assert.equal(advice.readAngleRanges(row({ lead_knee: joint(-1, 1, 2) })), null);
  assert.equal(advice.readAngleRanges(ranges({ "x": row().frames["1"] })), null);
});
