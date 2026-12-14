"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ui = require("../src/pitch_analysis/local_app/app.js");

const roster = [
  { id: "right_a", display_name: "Right A", throws: "RIGHT" },
  { id: "left_b", display_name: "Left B", throws: "LEFT" },
  { id: "right_c", display_name: "Right C", throws: "RIGHT" }
];
const pitchers = [
  { pitcher_id: "right_c", distance: .1, valid_reference_count: 3, reference_count: 5 },
  { pitcher_id: "left_b", distance: .001, valid_reference_count: 5, reference_count: 5 },
  { pitcher_id: "right_a", distance: .8, valid_reference_count: 4, reference_count: 5 }
];

test("reference display follows the fixed roster, independent of distance and response order", () => {
  const rows = ui.referenceRows(roster, pitchers, "RIGHT");
  assert.deepEqual(rows.map(row => row.id), ["right_a", "left_b", "right_c"]);
  assert.deepEqual(rows.map(row => row.distance), ["0.8000", "—", "0.1000"]);
  assert.equal(rows[0].valid, 4);
  assert.equal(rows[0].total, 5);
});

test("other-side evidence is not exposed even when a response supplies a small distance", () => {
  const other = ui.referenceRows(roster, pitchers, "RIGHT")[1];
  assert.equal(other.applicability, "不適用");
  assert.equal(other.distance, "—");
  assert.equal(other.valid, null);
  assert.equal(other.total, null);
  assert.deepEqual(other.groups, {});
});

test("unknown throwing side does not infer a side or invent usable distances", () => {
  for (const side of [null, undefined, "R", "unknown", true]) {
    const rows = ui.referenceRows(roster, pitchers, side);
    assert.ok(rows.every(row => !row.applicable && row.distance === "—" && row.valid === null));
  }
});

test("missing or invalid measurements stay missing while a genuine zero stays numeric", () => {
  for (const value of [null, undefined, NaN, Infinity, -Infinity, -.1, "0.2", false]) {
    assert.equal(ui.formatDistance(value), "—");
  }
  assert.equal(ui.formatDistance(0), "0.0000");
  assert.equal(ui.formatDistance(.23), "0.2300");
  assert.ok(!ui.formatDistance(.23).includes("%"));
  const row = ui.referenceRows(roster, [{ pitcher_id: "right_a", distance: null }], "RIGHT")[0];
  assert.equal(row.distance, "—");
  assert.equal(row.valid, null);
  assert.equal(row.total, null);
});

test("media evidence accepts only the scoped source or overlay resource", () => {
  for (const file of ["source", "overlay"]) {
    const url = `/media/job_012-abc/${file}.mp4`;
    assert.equal(ui.evidenceUrl(url), url);
  }
  for (const value of [null, "https://example.org/source.mp4", "//example.org/source.mp4",
    "/media/../source.mp4", "/media/%2e%2e/source.mp4", "/media/job/source.mp4?path=other",
    "/media/job/other.mp4", "/media/job/overlay.mp4#frame", "javascript:alert(1)"]) {
    assert.equal(ui.evidenceUrl(value), null);
  }
});

test("unknown elapsed time is not represented as zero processing time", () => {
  assert.equal(ui.formatElapsed(0), "0:00");
  assert.equal(ui.formatElapsed(125.9), "2:05");
  for (const value of [null, undefined, NaN, Infinity, -1, "125"]) {
    assert.equal(ui.formatElapsed(value), "—");
  }
});

// A small DOM adapter exercises the existing browser event handlers. It does
// not simulate layout or replace the separate real-browser check.
class Element {
  constructor(tag = "div") {
    this.tagName = tag; this.children = []; this.listeners = {}; this.attributes = {};
    this.textContent = ""; this.hidden = false; this.disabled = false;
    this.firstChild = { textContent: "" };
    this.classList = { toggle() {}, add() {}, remove() {} };
  }
  addEventListener(type, listener) { this.listeners[type] = listener; }
  setAttribute(name, value) { this.attributes[name] = value; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  get childElementCount() { return this.children.length; }
  getAttribute(name) { return this.attributes[name] || null; }
  removeAttribute(name) { delete this.attributes[name]; }
  pause() {}
  load() {}
  focus() { this.focused = true; }
  click() { this.clicks = (this.clicks || 0) + 1; }
  scrollIntoView() { this.scrolledIntoView = true; }
}

async function mountFixture(responseFor, additions = {}, configExtra = {}) {
  const nodes = new Map(), events = {}, requests = [];
  const get = id => {
    if (!nodes.has(id)) nodes.set(id, new Element());
    return nodes.get(id);
  };
  const context = {
    document: { readyState: "loading", getElementById: get,
      createElement: tag => new Element(tag), addEventListener: (name, fn) => { events[name] = fn; } },
    window: { addEventListener() {} }, URL: { createObjectURL: () => "blob:local-fixture", revokeObjectURL() {} },
    setTimeout: () => 1, clearTimeout() {},
    fetch: async (url, options = {}) => {
      requests.push({ url, options });
      const payload = url === "/api/config" ? { reference_version: "fixed-test-v1", roster, limitations: [], ...configExtra }
        : responseFor(url, options);
      return { ok: true, json: async () => payload };
    }, ...additions
  };
  const script = fs.readFileSync(path.join(__dirname, "../src/pitch_analysis/local_app/app.js"), "utf8");
  vm.runInNewContext(script, context);
  await events.DOMContentLoaded();
  assert.deepEqual(requests.map(request => request.url), ["/api/config"]);
  return { get, requests, events };
}

test("the page wires optional angle controls to their real markup without changing the original mount contract", async () => {
  let mounted;
  const { get } = await mountFixture(() => ({}), {
    PitchAlignedComparison: { mount(controls) { mounted = controls; return { connect() {} }; } }
  });
  const html = fs.readFileSync(path.join(__dirname, "../src/pitch_analysis/local_app/index.html"), "utf8");
  const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map(match => match[1]);
  assert.equal(new Set(ids).size, ids.length);
  assert.equal(mounted.angleStatus, get("aligned-angle-status"));
  for (const [name, prefix] of [["throwing_elbow", "elbow"], ["lead_knee", "knee"]]) {
    for (const kind of ["query", "reference", "difference", "reason"]) {
      const id = `aligned-${prefix}-${kind}`;
      assert.ok(ids.includes(id));
      assert.equal(mounted.angleRows[name][kind], get(id));
    }
  }
  assert.ok(ids.includes("comparison-basis"));
});

async function submitFixture(job, additions = {}) {
  const { get, requests } = await mountFixture(url =>
    url === "/api/jobs" ? { job_id: "job_fixture", status: "queued" } : job, additions);
  get("video-file").listeners.change({ target: { files: [{ name: "test pitch.mp4", size: 2048 }] } });
  await get("upload-form").listeners.submit({ preventDefault() {} });
  assert.deepEqual(requests.map(request => request.url), ["/api/config", "/api/jobs", "/api/jobs/job_fixture"]);
  assert.equal(requests[1].options.method, "POST");
  assert.equal(requests[1].options.headers["X-Filename"], "test%20pitch.mp4");
  return get;
}

const currentContract = {
  schema_version: "query-result-contract-v1", scope: "input_conditioned_single_pitch_v1",
  complete_single_pitch_required: true, completeness_policy: "input_precondition_unverified",
  motion_completeness_confirmed: null, truncated_input_may_produce_distances: true,
  pointwise_reliability: "unknown", comparison_claim: "same_side_2d_engineering_distance",
  formal_acceptance: false, product_ranking_available: false
};

test("scope disclosure distinguishes current input conditions from saved legacy results", () => {
  assert.match(ui.resultScopeNote({ scope: currentContract.scope, result_contract: currentContract }), /完整單球為輸入前提/);
  assert.match(ui.resultScopeNote({ scope: currentContract.scope, result_contract: currentContract }), /截短影片仍可能產生距離/);
  assert.match(ui.resultScopeNote({}), /舊版結果/);
});

test("pre-distance refusal retains its current scope without weakening multiple-window rejection", async () => {
  const get = await submitFixture({ status: "completed", reason_codes: ["multiple_activity_windows"],
    result: { pipeline_status: "insufficient_evidence", throwing_side: "RIGHT", pitchers: [],
      scope: currentContract.scope, result_contract: currentContract, evidence: {} } });
  assert.match(get("result-outcome").textContent, /偵測到多段身體活動/);
  assert.equal(get("comparison-table").hidden, true);
  assert.equal(get("result-scope-note").hidden, false);
  assert.match(get("result-scope-note").textContent, /未確認準備／收尾完整/);
});

test("saved picker distinguishes case names and throwing sides and opens the selected saved job", async () => {
  const q02 = { job_id: "saved_left", display_name: "Q02", filename: "distances", status: "completed",
    result: { throwing_side: "LEFT", pitchers: [], evidence: {} } };
  const q04 = { job_id: "saved_right", display_name: "Q04", filename: "distances", status: "completed", from_saved_result: true,
    result: { throwing_side: "RIGHT", pitchers: [], evidence: {} } };
  const jobs = [q02, q04, { job_id: "saved_unknown", filename: "upload.mp4", status: "completed",
    result: { throwing_side: null } }, { job_id: "saved_failed", status: "failed", result: null }];
  const { get, requests } = await mountFixture(url => url === "/api/jobs" ? { jobs } : q04);

  await get("load-saved-jobs").listeners.click();
  const select = get("saved-job-select");
  assert.deepEqual(select.children.map(option => [option.value, option.textContent]), [
    ["saved_left", "Q02 · 左投 · 已保存"],
    ["saved_right", "Q04 · 右投 · 已保存"],
    ["saved_unknown", "upload.mp4 · 已保存"],
    ["saved_failed", "已保存工作 · 未完成"]
  ]);
  assert.equal(get("saved-job-picker").hidden, false);

  select.value = "saved_right";
  get("open-saved-job").listeners.click();
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(requests.map(request => request.url), ["/api/config", "/api/jobs", "/api/jobs/saved_right"]);
  assert.ok(requests.every(request => request.options.method === undefined));
  assert.match(get("query-side").textContent, /右投/);
  assert.equal(get("elapsed-status").hidden, true);
});

test("a completed development comparison keeps the completeness warning and product ranking closed", async () => {
  const get = await submitFixture({ status: "completed", elapsed_seconds: 2,
    reason_codes: [], result: { pipeline_status: "initial_distances_prepared", throwing_side: "RIGHT",
      numerical_coverage_status: "compared", pitchers, release_blockers: ["motion_completeness_unresolved"],
      product_ranking_available: false, evidence: {} } });
  assert.equal(get("job-status").textContent, "處理完成");
  // The scope disclaimer moves to the bottom section; the result header stays clean (11/27).
  assert.equal(get("job-detail").textContent, "工程距離已產生。限制說明見頁面最下方。");
  assert.equal(get("result-outcome").textContent, "右投 · 2 位同側投手可比較");
  assert.equal(get("result-summary").hidden, true);
  assert.match(get("disclaimer-scope").textContent, /舊版結果.*完整性仍待確認/);
  assert.match(get("disclaimer-scope").textContent, /產品排名關閉/);
  assert.equal(get("result-title").focused, true);
  assert.equal(get("comparison-basis").hidden, false);
  assert.equal(get("result-panel").scrolledIntoView, true);
  assert.deepEqual(get("reference-rows").children.map(row => row.children[0].textContent), ["Right A", "Right C"]);
  assert.deepEqual(get("roster-list").children.map(row => row.textContent), [
    "Right A · 右投 · 同側比較", "Left B · 左投 · 不適用", "Right C · 右投 · 同側比較"
  ]);
  // Release blockers of a completed comparison are stated once, in the bottom section.
  assert.equal(get("job-reasons").children.length, 0);
  assert.equal(get("job-reasons").hidden, true);
});

test("completed evidence-insufficient work is not rendered as an accepted comparison", async () => {
  const get = await submitFixture({ status: "completed", elapsed_seconds: 1,
    reason_codes: [], result: { pipeline_status: "insufficient_evidence", throwing_side: null,
      numerical_coverage_status: "incomplete_reference_coverage", pitchers: [], release_blockers: [], evidence: {} } });
  assert.match(get("job-detail").textContent, /證據不足/);
  assert.equal(get("query-side").textContent, "投球側尚未判定");
  assert.ok(!/PASSED|通過驗收|比較成功/.test(get("stage-label").textContent));
});

test("Q10 foreground ambiguity gives a reason and hides unavailable comparisons", async () => {
  const get = await submitFixture({ status: "completed", reason_codes: ["ambiguous_foreground_subjects"],
    result: { pipeline_status: "insufficient_evidence", throwing_side: null, pitchers: [],
      evidence: { source_url: "/media/job_fixture/source.mp4" } } });
  assert.equal(get("job-status").textContent, "證據不足");
  assert.equal(get("result-outcome").textContent, "證據不足 · 前景人物不唯一");
  assert.match(get("result-summary").textContent, /只有一位明確投手/);
  assert.equal(get("comparison-table").hidden, true);
  assert.equal(get("overlay-video").hidden, true);
  assert.equal(get("comparison-basis").hidden, true);
  assert.equal(get("evidence-link").hidden, false);
});

test("multiple movement intervals preserve the known side and show why comparison stopped", async () => {
  for (const [side, label] of [["LEFT", "左投"], ["RIGHT", "右投"]]) {
    const get = await submitFixture({ status: "completed", reason_codes: ["multiple_activity_windows"],
      result: { pipeline_status: "insufficient_evidence", throwing_side: side,
        pitchers: roster.map(person => ({ pitcher_id: person.id, status: "not_evaluated" })),
        evidence: { overlay_url: "/media/job_fixture/overlay.mp4" } } });
    assert.equal(get("query-side").hidden, false);
    assert.equal(get("query-side").textContent, `本次影片：${label}`);
    assert.equal(get("result-outcome").textContent, "證據不足 · 偵測到多段身體活動");
    assert.match(get("result-summary").textContent, /無法確定哪一段涵蓋完整投球/);
    assert.equal(get("comparison-table").hidden, true);
    assert.equal(get("reference-rows").children.length, 0);
    assert.equal(get("overlay-video").hidden, false);
  }
});

test("ambiguous side and missing sustained activity retain their own reasons", async () => {
  for (const [codes, title] of [
    [["ambiguous_throwing_side"], "無法分辨投球側"],
    [["ambiguous_throwing_side", "no_sustained_activity"], "未找到持續活動"]
  ]) {
    const get = await submitFixture({ status: "completed", reason_codes: codes,
      result: { pipeline_status: "insufficient_evidence", throwing_side: null, pitchers: [], evidence: {} } });
    assert.equal(get("result-outcome").textContent, `證據不足 · ${title}`);
    assert.equal(get("result-summary").textContent, ui.reasonLabel(codes[codes.length - 1]));
    assert.equal(get("query-side").textContent, "投球側尚未判定");
    assert.equal(get("comparison-table").hidden, true);
    assert.deepEqual(get("job-reasons").children.map(node => node.textContent), codes.map(ui.reasonLabel));
  }
});

test("a partial comparison still shows the available distances and missing reference rows", async () => {
  const get = await submitFixture({ status: "completed", reason_codes: ["incomplete_reference_coverage"],
    result: { pipeline_status: "initial_distances_prepared", throwing_side: "RIGHT",
      numerical_coverage_status: "incomplete_reference_coverage", pitchers: [pitchers[0]], evidence: {} } });
  assert.equal(get("comparison-table").hidden, false);
  assert.equal(get("result-outcome").textContent, "右投 · 1 位同側投手可比較");
  assert.deepEqual(get("reference-rows").children.map(row => row.children[2].textContent), ["—", "0.1000"]);
});

test("failed work exposes its failure and does not receive a success label", async () => {
  const get = await submitFixture({ status: "failed", elapsed_seconds: 1,
    reason_codes: ["automatic_query_failed"], error: { message: "fixture failure" }, result: null });
  assert.equal(get("job-status").textContent, "工作失敗");
  assert.equal(get("stage-label").textContent, "工作未完成");
  assert.equal(get("job-detail").textContent, "fixture failure");
  assert.equal(get("job-reasons").children[0].textContent, "全自動處理未完成");
});

test("state write failure keeps evidence available and allows choosing a new video", async () => {
  const get = await submitFixture({ status: "failed", stage: "state_save_failed", elapsed_seconds: 5,
    reason_codes: ["local_state_save_failed"],
    error: { message: "無法儲存工作狀態；目前可用的輸出已保留。" },
    result: { pipeline_status: "initial_distances_prepared", throwing_side: "RIGHT", pitchers,
      evidence: { source_url: "/media/job_fixture/source.mp4", overlay_url: "/media/job_fixture/overlay.mp4" } } });
  assert.equal(get("job-status").textContent, "工作失敗");
  assert.equal(get("stage-label").textContent, "工作狀態無法儲存");
  assert.match(get("job-detail").textContent, /可用的輸出已保留/);
  assert.equal(get("job-reasons").children[0].textContent, "工作狀態無法儲存，已保留目前可用的輸出");
  assert.equal(get("source-video").hidden, false);
  assert.equal(get("overlay-video").hidden, false);
  assert.equal(get("video-file").disabled, false);
  get("video-file").listeners.change({ target: { files: [{ name: "next.mp4", size: 1024 }] } });
  assert.equal(get("job-status").textContent, "等待處理");
  assert.equal(get("analyze-button").disabled, false);
  assert.equal(get("result-panel").hidden, true);
});

test("selecting another video after a completed job clears that job's completion and quality state", async () => {
  const get = await submitFixture({ status: "completed", elapsed_seconds: 125,
    reason_codes: ["query_edge_truncation_warning"], result: { pipeline_status: "initial_distances_prepared", throwing_side: "RIGHT",
      numerical_coverage_status: "compared", pitchers, release_blockers: ["motion_completeness_unresolved"],
      evidence: { source_url: "/media/job_fixture/source.mp4", overlay_url: "/media/job_fixture/overlay.mp4" } } });
  assert.equal(get("job-status").textContent, "處理完成");
  assert.equal(get("elapsed-time").textContent, "2:05");
  assert.equal(get("job-reasons").hidden, false);
  assert.equal(get("disclaimer-scope").hidden, false);
  get("video-file").listeners.change({ target: { files: [{ name: "next.mp4", size: 1024 }] } });
  assert.equal(get("disclaimer-scope").hidden, true);
  assert.equal(get("disclaimer-scope").textContent, "");
  assert.equal(get("job-status").textContent, "等待處理");
  assert.equal(get("job-status").className, "status-pill neutral");
  assert.equal(get("elapsed-time").textContent, "—");
  assert.equal(get("stage-label").textContent, "影片已選擇，準備開始");
  assert.match(get("job-detail").textContent, /建立新的分析工作/);
  assert.equal(get("activity-track").className, "activity-track");
  assert.equal(get("job-reasons").children.length, 0);
  assert.equal(get("job-reasons").hidden, true);
  assert.equal(get("query-side").textContent, "投球側尚未判定");
  assert.equal(get("overlay-video").hidden, true);
  assert.equal(get("analyze-button").disabled, false);
  assert.equal(get("result-panel").hidden, true);
  assert.equal(get("reference-roster").open, false);
  assert.equal(get("comparison-basis").hidden, true);
});

test("an invalid MP4 shows its readable input failure without implying pose completeness was assessed", async () => {
  const get = await submitFixture({ status: "failed", elapsed_seconds: 1,
    reason_codes: ["probe_failed", "motion_completeness_unresolved"], error: null,
    result: { pipeline_status: "unsupported_input", throwing_side: null, pitchers: [],
      release_blockers: ["motion_completeness_unresolved", "reference_bank_not_released"], evidence: {} } });
  assert.equal(get("job-status").textContent, "工作失敗");
  assert.match(get("job-detail").textContent, /不符合目前支援條件/);
  assert.deepEqual(get("job-reasons").children.map(node => node.textContent),
    ["無法讀取影片格式，檔案可能損壞或不是有效 MP4"]);
});

test("choosing a template refetches with it, names it without cards and resets for the next job", async () => {
  const templates = require("../src/pitch_analysis/local_app/template-differences.js");
  const rows = [
    { pitcher_id: "right_a", display_name: "Right A", throwing_side: "RIGHT", status: "compared", distance: .8 },
    { pitcher_id: "right_c", display_name: "Right C", throwing_side: "RIGHT", status: "compared", distance: .1 },
    { pitcher_id: "left_b", display_name: "Left B", throwing_side: "LEFT", status: "compared", distance: .001 }];
  const base = { job_id: "job_fixture", status: "completed", elapsed_seconds: 2, reason_codes: [],
    result: { pipeline_status: "initial_distances_prepared", throwing_side: "RIGHT", numerical_coverage_status: "compared",
      pitchers: rows, release_blockers: [], product_ranking_available: false, evidence: {} } };
  const differences = { schema_version: "template-differences-v1", status: "ready", pitcher_id: "right_a",
    pitcher_name: "Right A", display_pitch_id: "a1", reference_ball_count: 3, judged_frame_count: 9, segments: [],
    coordinate_space: "original_image_pixels_xy", pointwise_reliability: "unknown", used_in_distance: false };
  const { get, requests } = await mountFixture(url => url === "/api/jobs" ? { job_id: "job_fixture", status: "queued" }
    : url.endsWith("?template=right_a") ? { ...base, result: { ...base.result, template_differences: differences } }
      : base, { PitchTemplateDifferences: templates });
  get("video-file").listeners.change({ target: { files: [{ name: "pitch.mp4", size: 2048 }] } });
  await get("upload-form").listeners.submit({ preventDefault() {} });
  assert.equal(get("template-differences").hidden, false);
  assert.deepEqual(get("template-select").children.map(option => option.value), ["", "right_a", "right_c"]);
  // The page runs the template picker without difference cards (demo scope, 11/23).
  assert.equal(get("template-prompt").textContent, "請選擇範本選手，下方「同步動作對照」會改用這位投手並排比較。");

  get("template-select").value = "right_a";
  get("template-select").listeners.change();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(requests.at(-1).url, "/api/jobs/job_fixture?template=right_a");
  assert.equal(get("template-header").textContent, "");
  assert.equal(get("template-prompt").textContent, "已選範本：Right A。請在下方「同步動作對照」並排比較。");
  assert.equal(get("template-list").children.length, 0);
  assert.equal(get("template-select").value, "right_a");

  get("video-file").listeners.change({ target: { files: [{ name: "next.mp4", size: 2048 }] } });
  assert.equal(get("template-differences").hidden, true);
  await get("upload-form").listeners.submit({ preventDefault() {} });
  assert.equal(requests.at(-1).url, "/api/jobs/job_fixture");
});

test("a superseded poll that fails late cannot show an error over the newer template result", async () => {
  const templates = require("../src/pitch_analysis/local_app/template-differences.js");
  const rows = [{ pitcher_id: "right_a", display_name: "Right A", throwing_side: "RIGHT", status: "compared", distance: .8 }];
  const base = { job_id: "job_fixture", status: "completed", elapsed_seconds: 2, reason_codes: [],
    result: { pipeline_status: "initial_distances_prepared", throwing_side: "RIGHT", numerical_coverage_status: "compared",
      pitchers: rows, release_blockers: [], product_ranking_available: false, evidence: {} } };
  let plainCalls = 0, failLate;
  const { get } = await mountFixture(url => {
    if (url === "/api/jobs") return { job_id: "job_fixture", status: "queued" };
    if (url.includes("?template=")) return base;
    plainCalls += 1;
    return plainCalls === 1 ? base : new Promise((_, reject) => { failLate = reject; });
  }, { PitchTemplateDifferences: templates });
  get("video-file").listeners.change({ target: { files: [{ name: "pitch.mp4", size: 2048 }] } });
  await get("upload-form").listeners.submit({ preventDefault() {} });

  const stale = get("retry-status").listeners.click();
  await new Promise(resolve => setImmediate(resolve));
  get("template-select").value = "right_a";
  get("template-select").listeners.change();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(get("job-status").textContent, "處理完成");
  failLate(new Error("late network failure"));
  await stale;
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(get("retry-status").hidden, true);
  assert.notEqual(get("stage-label").textContent, "暫時無法取得工作狀態");
  assert.equal(get("video-file").disabled, false);
});

test("pick-a-moment suggestions follow the current pair, template and job", async () => {
  const templates = require("../src/pitch_analysis/local_app/template-differences.js");
  const moment = require("../src/pitch_analysis/local_app/moment-suggestions.js");
  let options = null, current = null;
  const aligned = { mount: value => { options = value; return {
    connect: payload => { current = payload ? [124, 58] : null; options.onMove?.(current); },
    jumpTo: () => false, currentPair: () => current }; } };
  const rows = [{ pitcher_id: "right_a", display_name: "Right A", throwing_side: "RIGHT", status: "compared", distance: .8 }];
  const joint = (query, low, high) => ({ query_deg: query, query_status: "calculated_from_model_xy",
    low_deg: low, high_deg: high, ball_count: 3 });
  const ranges = { schema_version: "template-angle-ranges-v2", used_in_distance: false, pointwise_reliability: "unknown",
    minimum_balls: 2, frames: { "124": { throwing_elbow: { ...joint(104.8, 61.2, 67.9), query_arm_toward_camera: false,
      toward_camera_ball_count: 0 }, lead_knee: joint(166.4, 160, 175), trunk_tilt: joint(1, -2, 3) } } };
  const base = { job_id: "job_fixture", status: "completed", elapsed_seconds: 2, reason_codes: [],
    result: { pipeline_status: "initial_distances_prepared", throwing_side: "RIGHT", numerical_coverage_status: "compared",
      pitchers: rows, release_blockers: [], product_ranking_available: false, evidence: {},
      aligned_comparison: { selection: "closest" } } };
  const withTemplate = { ...base, result: { ...base.result,
    template_differences: { schema_version: "template-differences-v1", status: "ready" },
    aligned_comparison: { selection: "template", template_angle_ranges: ranges } } };
  const { get, requests } = await mountFixture(url => url === "/api/jobs" ? { job_id: "job_fixture", status: "queued" }
    : url.endsWith("?template=right_a") ? withTemplate : base,
  { PitchTemplateDifferences: templates, PitchMomentSuggestions: moment, PitchAlignedComparison: aligned });
  get("video-file").listeners.change({ target: { files: [{ name: "pitch.mp4", size: 2048 }] } });
  await get("upload-form").listeners.submit({ preventDefault() {} });

  // Closest comparison: no template ranges, so the button stays off with a prompt.
  assert.equal(get("moment-advice-button").disabled, true);
  assert.equal(get("moment-advice-prompt").textContent, moment.PROMPT);
  assert.equal(get("moment-advice-card").hidden, true);

  get("template-select").value = "right_a";
  get("template-select").listeners.change();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(requests.at(-1).url, "/api/jobs/job_fixture?template=right_a");
  assert.equal(get("moment-advice-button").disabled, false);
  assert.equal(get("moment-advice-prompt").textContent, "");

  get("moment-advice-button").listeners.click();
  const card = get("moment-advice-card");
  assert.equal(card.hidden, false);
  const text = JSON.stringify(card.children.map(function flat(node) {
    return [node.textContent, ...node.children.map(flat)]; }));
  assert.match(text, /這一刻的比較（本次第 124 格 · 範本第 58 格）/);
  assert.match(text, /你的手肘比範本伸得更直約 37°。/);
  assert.match(text, /軀幹側傾/);
  assert.doesNotMatch(text, /僅供參考/);
  assert.doesNotMatch(text, /不是唯一正確的動作/);
  assert.doesNotMatch(text, /讓手肘|讓手臂/);
  assert.match(text, /在範本的正常範圍內。/);

  // Moving to another pair clears the card.
  options.onMove([125, 59]);
  assert.equal(card.hidden, true);
  assert.equal(card.children.length, 0);

  // A new job clears everything and disables the button again.
  get("moment-advice-button").listeners.click();
  assert.equal(card.hidden, false);
  get("video-file").listeners.change({ target: { files: [{ name: "next.mp4", size: 2048 }] } });
  assert.equal(card.hidden, true);
  assert.equal(get("moment-advice-button").disabled, true);
});

test("changing template clears the old suggestion at once and a template without ranges says so", async () => {
  const templates = require("../src/pitch_analysis/local_app/template-differences.js");
  const moment = require("../src/pitch_analysis/local_app/moment-suggestions.js");
  let current = null;
  const aligned = { mount: value => ({
    connect: payload => { current = payload ? [124, 58] : null; value.onMove?.(current); },
    jumpTo: () => false, currentPair: () => current }) };
  const rows = [
    { pitcher_id: "right_a", display_name: "Right A", throwing_side: "RIGHT", status: "compared", distance: .8 },
    { pitcher_id: "right_c", display_name: "Right C", throwing_side: "RIGHT", status: "compared", distance: .1 }];
  const joint = (query, low, high) => ({ query_deg: query, query_status: "calculated_from_model_xy",
    low_deg: low, high_deg: high, ball_count: 3 });
  const ranges = { schema_version: "template-angle-ranges-v2", used_in_distance: false, pointwise_reliability: "unknown",
    minimum_balls: 2, frames: { "124": { throwing_elbow: { ...joint(104.8, 61.2, 67.9), query_arm_toward_camera: false,
      toward_camera_ball_count: 0 }, lead_knee: joint(166.4, 160, 175), trunk_tilt: joint(1, -2, 3) } } };
  const base = { job_id: "job_fixture", status: "completed", elapsed_seconds: 2, reason_codes: [],
    result: { pipeline_status: "initial_distances_prepared", throwing_side: "RIGHT", numerical_coverage_status: "compared",
      pitchers: rows, release_blockers: [], product_ranking_available: false, evidence: {},
      aligned_comparison: { selection: "closest" } } };
  const withRanges = { ...base, result: { ...base.result,
    template_differences: { schema_version: "template-differences-v1", status: "ready" },
    aligned_comparison: { selection: "template", template_angle_ranges: ranges } } };
  const withoutRanges = { ...base, result: { ...base.result,
    template_differences: { schema_version: "template-differences-v1", status: "unavailable", reason: "evidence_mismatch" },
    aligned_comparison: { selection: "template" } } };
  let release;
  const { get } = await mountFixture(url => url === "/api/jobs" ? { job_id: "job_fixture", status: "queued" }
    : url.endsWith("?template=right_a") ? withRanges
      : url.endsWith("?template=right_c") ? new Promise(resolve => { release = () => resolve(withoutRanges); })
        : base,
  { PitchTemplateDifferences: templates, PitchMomentSuggestions: moment, PitchAlignedComparison: aligned });
  get("video-file").listeners.change({ target: { files: [{ name: "pitch.mp4", size: 2048 }] } });
  await get("upload-form").listeners.submit({ preventDefault() {} });
  get("template-select").value = "right_a";
  get("template-select").listeners.change();
  await new Promise(resolve => setImmediate(resolve));
  get("moment-advice-button").listeners.click();
  assert.equal(get("moment-advice-card").hidden, false);

  // Picking another template clears the old card before the new response arrives.
  get("template-select").value = "right_c";
  get("template-select").listeners.change();
  assert.equal(get("moment-advice-card").hidden, true);
  assert.equal(get("moment-advice-button").disabled, true);

  release();
  await new Promise(resolve => setImmediate(resolve));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(get("moment-advice-button").disabled, true);
  assert.equal(get("moment-advice-prompt").textContent, moment.NO_RANGES);
  assert.equal(moment.NO_RANGES, "這個範本目前沒有可比較的角度資料。");
});

test("disclaimers sit in one bottom section after the evidence videos", () => {
  const html = fs.readFileSync(path.join(__dirname, "../src/pitch_analysis/local_app/index.html"), "utf8");
  const bottom = html.indexOf('id="disclaimers"');
  assert.ok(bottom > html.indexOf('id="evidence-title"'));
  assert.ok(bottom < html.indexOf("</main>"));
  const after = html.slice(bottom);
  for (const text of ["請提供準備到收尾完整的單球", "肘角、膝角與軀幹側傾是同步影格的補充讀值", "二維模型投影角度；逐點可靠性未知",
    "不是唯一正確的動作", "手臂朝向鏡頭的時刻量不到肘角", 'id="disclaimer-scope"', 'id="config-limitations"', 'id="aligned-angle-note"']) {
    assert.ok(after.includes(text), text);
    assert.equal(html.indexOf(text), html.lastIndexOf(text), text);
  }
});

test("page text is at least 17px everywhere", () => {
  const css = fs.readFileSync(path.join(__dirname, "../src/pitch_analysis/local_app/style.css"), "utf8");
  const sizes = [...css.matchAll(/font-size:\s*([\d.]+)px/g)].map(match => Number(match[1]));
  assert.ok(sizes.length > 20);
  assert.ok(sizes.every(size => size >= 17), `smallest ${Math.min(...sizes)}px`);
});

test("each same-side pitcher shows its per-ball distance range when the server supplies it", () => {
  const rows = ui.referenceRows(roster, [
    { pitcher_id: "right_a", distance: .4, valid_reference_count: 3, reference_count: 5,
      ball_distance_range: { low_distance: .3835, high_distance: .4061, ball_count: 3 } },
    { pitcher_id: "right_c", distance: .1, valid_reference_count: 3, reference_count: 5,
      ball_distance_range: { low_distance: .2, high_distance: .05, ball_count: 3 } },
    { pitcher_id: "left_b", distance: .1, ball_distance_range: { low_distance: .1, high_distance: .2, ball_count: 2 } }
  ], "RIGHT");
  assert.equal(rows[0].range, "0.3835–0.4061");
  assert.equal(rows[1].range, "—");
  assert.equal(rows[2].range, "—");
  assert.equal(ui.referenceRows(roster, [{ pitcher_id: "right_a", distance: .4 }], "RIGHT")[0].range, "—");
});

test("demo jobs are listed first with readable names, and opening one shows a loading note", async () => {
  const skenes = "7".repeat(32), starnes = "a".repeat(32);
  const jobs = [
    { job_id: "other_job", filename: "L03.mp4", status: "completed", result: { throwing_side: "LEFT" } },
    { job_id: starnes, filename: "adf06f15.mp4", status: "completed", result: { throwing_side: "RIGHT" } },
    { job_id: skenes, display_name: "Q07", filename: "distances", status: "completed", result: { throwing_side: "RIGHT" } }];
  let release;
  const { get } = await mountFixture(url => url === "/api/jobs" ? { jobs }
    : new Promise(resolve => { release = () => resolve({ job_id: skenes, status: "completed", reason_codes: [],
      result: { pipeline_status: "insufficient_evidence", throwing_side: "RIGHT", pitchers: [], evidence: {} } }); }),
  {}, { demo_jobs: [{ job_id: skenes, label: "Paul Skenes（大聯盟，Q07）" },
    { job_id: starnes, label: "Logan Starnes（高中）" }, { job_id: "f".repeat(32), label: "不存在的工作" }] });
  await get("load-saved-jobs").listeners.click();
  const select = get("saved-job-select");
  assert.deepEqual(select.children.map(option => [option.value, option.textContent]), [
    [skenes, "★ Paul Skenes（大聯盟，Q07） · 右投 · 已保存"],
    [starnes, "★ Logan Starnes（高中） · 右投 · 已保存"],
    ["other_job", "L03.mp4 · 左投 · 已保存"]
  ]);
  select.value = skenes;
  get("open-saved-job").listeners.click();
  assert.equal(get("saved-job-note").hidden, false);
  assert.equal(get("saved-job-note").textContent, "正在載入結果，約需數秒…");
  release();
  await new Promise(resolve => setImmediate(resolve));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(get("saved-job-note").hidden, true);
});

function templateFixture() {
  const rows = [{ pitcher_id: "right_a", display_name: "Right A", throwing_side: "RIGHT", status: "compared", distance: .8 }];
  const base = { job_id: "job_fixture", status: "completed", elapsed_seconds: 2, reason_codes: [],
    result: { pipeline_status: "initial_distances_prepared", throwing_side: "RIGHT", numerical_coverage_status: "compared",
      pitchers: rows, release_blockers: [], product_ranking_available: false, evidence: {},
      aligned_comparison: { selection: "closest" } } };
  return base;
}

test("choosing a template shows a loading note until the new result arrives", async () => {
  const templates = require("../src/pitch_analysis/local_app/template-differences.js");
  const base = templateFixture();
  let release;
  const { get } = await mountFixture(url => url === "/api/jobs" ? { job_id: "job_fixture", status: "queued" }
    : url.endsWith("?template=right_a") ? new Promise(resolve => { release = () => resolve(base); }) : base,
  { PitchTemplateDifferences: templates });
  get("video-file").listeners.change({ target: { files: [{ name: "pitch.mp4", size: 2048 }] } });
  await get("upload-form").listeners.submit({ preventDefault() {} });
  assert.equal(get("template-loading").hidden, true);
  get("template-select").value = "right_a";
  get("template-select").listeners.change();
  assert.equal(get("template-loading").hidden, false);
  assert.equal(get("template-loading").textContent, "正在載入範本，約需數秒…");
  release();
  await new Promise(resolve => setImmediate(resolve));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(get("template-loading").hidden, true);
});

test("keyboard drives the aligned view without stealing keys from form controls", async () => {
  const base = templateFixture();
  const { get, events } = await mountFixture(url => url === "/api/jobs" ? { job_id: "job_fixture", status: "queued" } : base);
  get("video-file").listeners.change({ target: { files: [{ name: "pitch.mp4", size: 2048 }] } });
  await get("upload-form").listeners.submit({ preventDefault() {} });
  const press = (key, tagName = "BODY") => {
    const event = { key, target: { tagName }, prevented: false, preventDefault() { this.prevented = true; } };
    events.keydown(event);
    return event;
  };
  get("aligned-comparison").hidden = false;
  assert.equal(press("ArrowRight").prevented, true);
  assert.equal(get("aligned-next").clicks, 1);
  press("ArrowLeft");
  assert.equal(get("aligned-prev").clicks, 1);
  assert.equal(press(" ").prevented, true);
  assert.equal(get("aligned-play").clicks, 1);
  get("moment-advice-button").disabled = false;
  press("Enter");
  assert.equal(get("moment-advice-button").clicks, 1);
  // Form controls and buttons keep their own keys.
  for (const tag of ["INPUT", "SELECT", "TEXTAREA", "BUTTON", "SUMMARY", "A"]) {
    assert.equal(press("ArrowRight", tag).prevented, false);
  }
  assert.equal(get("aligned-next").clicks, 1);
  // Disabled controls and a hidden view ignore keys.
  get("moment-advice-button").disabled = true;
  press("Enter");
  assert.equal(get("moment-advice-button").clicks, 1);
  get("aligned-comparison").hidden = true;
  assert.equal(press("ArrowRight").prevented, false);
  assert.equal(get("aligned-next").clicks, 1);
});

test("the page opens with a three-step guide and a keyboard hint", () => {
  const html = fs.readFileSync(path.join(__dirname, "../src/pitch_analysis/local_app/index.html"), "utf8");
  const guide = html.slice(html.indexOf('id="steps-guide"'));
  assert.ok(html.indexOf('id="steps-guide"') > 0 && html.indexOf('id="steps-guide"') < html.indexOf('id="input-title"'));
  const order = ["上傳影片或開啟已保存結果", "選擇範本選手", "看這一刻的建議"].map(text => guide.indexOf(text));
  assert.ok(order.every(index => index > 0) && order[0] < order[1] && order[1] < order[2], String(order));
  assert.ok(html.includes('id="aligned-keys"'));
  assert.ok(html.includes("← →"));
});

test("a completed comparison draws closeness bars in the fixed roster order, next to the unchanged table", async () => {
  const bars = require("../src/pitch_analysis/local_app/similarity-bars.js");
  const get = await submitFixture({ status: "completed", elapsed_seconds: 2, reason_codes: [],
    result: { pipeline_status: "initial_distances_prepared", throwing_side: "RIGHT",
      numerical_coverage_status: "compared", pitchers, product_ranking_available: false, evidence: {} } },
    { PitchSimilarityBars: bars });
  assert.equal(get("similarity-bars").hidden, false);
  const items = get("similarity-list").children;
  assert.deepEqual(items.map(item => item.children[0].textContent), ["Right A", "Right C"]);
  assert.deepEqual(items.map(item => String(item.children[1].attributes.value)), ["13", "100"]);
  assert.equal(get("similarity-unclear").hidden, true);
  assert.deepEqual(get("reference-rows").children.map(row => row.children[0].textContent), ["Right A", "Right C"]);
});

test("the closeness chart stays hidden when nothing was compared", async () => {
  const bars = require("../src/pitch_analysis/local_app/similarity-bars.js");
  const get = await submitFixture({ status: "failed", elapsed_seconds: 2, reason_codes: ["terminal_track_break"],
    result: null }, { PitchSimilarityBars: bars });
  assert.equal(get("similarity-bars").hidden, true);
});
