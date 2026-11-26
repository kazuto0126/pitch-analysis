"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const advice = require("../src/pitch_analysis/local_app/moment-suggestions.js");

const FORBIDDEN = /錯誤|應該|必須|修正/;

function joint(query, low, high, extra = {}) {
  return { query_deg: query, query_status: "calculated_from_model_xy", low_deg: low, high_deg: high,
    ball_count: 3, ...extra };
}

function ranges(frames) {
  return { schema_version: "template-angle-ranges-v1", used_in_distance: false, pointwise_reliability: "unknown",
    minimum_balls: 2, frames };
}

function allText(model) {
  return [model.title, model.caveat, ...model.rows.flatMap(row =>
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

test("the throwing elbow is shown for reference only, never with a practice direction", () => {
  assert.equal(advice.ELBOW_NOTE, "從後方拍攝時，肘角容易因手臂朝向鏡頭而失真，僅供參考。");
  for (const verdict of [{ state: "outside", direction: "above", excess: 120 }, { state: "outside", direction: "below", excess: 30 },
    { state: "inside" }, { state: "unavailable", reason: "template_insufficient" }]) {
    assert.deepEqual(advice.describe("throwing_elbow", verdict), { comparison: advice.ELBOW_NOTE, practice: null });
  }
});

test("card model for a picked pair", () => {
  const value = ranges({ "124": { throwing_elbow: joint(104.8, 61.2, 67.9), lead_knee: joint(166.4, 160, 175) } });
  const model = advice.cardModel(value, [124, 58]);
  assert.equal(model.title, "這一刻的比較（本次第 124 格 · 範本第 58 格）");
  assert.equal(model.rows.length, 2);
  const [elbow, knee] = model.rows;
  assert.equal(elbow.label, "投球側肘角");
  assert.equal(elbow.queryText, "你 104.8°");
  assert.equal(elbow.rangeText, "範本 3 球在這一刻：61–68°");
  assert.equal(elbow.comparison, advice.ELBOW_NOTE);
  assert.equal(elbow.practice, null);
  assert.equal(knee.label, "前導膝角");
  assert.equal(knee.comparison, "在範本的正常範圍內。");
  assert.equal(model.caveat, advice.CAVEAT);
  assert.equal(advice.CAVEAT, "這是和你選的範本比較，不是唯一正確的動作。二維畫面角度會受鏡頭角度影響；逐點可靠性未驗證。");
  assert.doesNotMatch(allText(model), FORBIDDEN);
});

test("card model for a frame without data", () => {
  const model = advice.cardModel(ranges({}), [3, 4]);
  assert.equal(model.rows.length, 2);
  assert.equal(model.rows[1].comparison, "範本這一刻資料不足（少於 2 顆球），無法比較。");
  assert.equal(model.rows[0].queryText, "你 —");
  assert.equal(model.rows[0].rangeText, "範本這一刻：—");
});

test("no displayed string uses judging words", () => {
  for (const kind of ["lead_knee"]) {
    for (const direction of ["above", "below"]) {
      const { comparison, practice } = advice.describe(kind, { state: "outside", direction, excess: 30 });
      assert.doesNotMatch(comparison + practice, FORBIDDEN);
    }
  }
  assert.doesNotMatch(advice.CAVEAT + advice.PROMPT + advice.NO_RANGES + advice.ELBOW_NOTE, FORBIDDEN);
});

test("readAngleRanges validates the contract", () => {
  const good = ranges({ "1": { throwing_elbow: joint(90, 80, 100), lead_knee: joint(150, 140, 160) } });
  assert.equal(advice.readAngleRanges(good), good);
  assert.equal(advice.readAngleRanges(null), null);
  assert.equal(advice.readAngleRanges({ ...good, schema_version: "x" }), null);
  assert.equal(advice.readAngleRanges({ ...good, used_in_distance: true }), null);
  assert.equal(advice.readAngleRanges(ranges({ "1": { throwing_elbow: joint(NaN, 80, 100), lead_knee: joint(1, 1, 2) } })), null);
  assert.equal(advice.readAngleRanges(ranges({ "1": { throwing_elbow: joint(90, 100, 80), lead_knee: joint(1, 1, 2) } })), null);
  assert.equal(advice.readAngleRanges(ranges({ "x": { throwing_elbow: joint(90, 80, 100), lead_knee: joint(1, 1, 2) } })), null);
});
