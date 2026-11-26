# 自選時刻的練習建議 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In the aligned comparison, a user-picked pair gets a card comparing throwing-elbow and lead-knee angles with the chosen template's per-ball range, plus a neutral practice direction.

**Architecture:** The server computes, for every query frame in the template alignment, each template ball's median joint angle over its paired reference frames and publishes min/max (≥2 balls) beside the query angle, as display-only data inside the template's `aligned_comparison` payload. A new browser module applies the 10° rule and fixed wording; `app.js` wires a button and card to the current pair.

**Tech Stack:** Python 3.12 stdlib (`unittest`), UMD browser JS with `node:test`.

**Spec:** `docs/superpowers/specs/2026-11-26-pick-a-moment-suggestions-design.md`

## Global Constraints

- Display only: payload carries `used_in_distance: false` and `pointwise_reliability: "unknown"`; no change to distances, ranking, alignment, models or gates.
- Range needs at least 2 template balls with a value at that query frame (`MINIMUM_BALLS = 2`).
- Advice only when excess beyond range is strictly greater than `10` degrees (`ADVICE_EXCESS_DEG = 10`); fixed constant, never tuned on evaluated results.
- Angles reuse `angle_evidence._angle` and its role joints (throwing `SHOULDER-ELBOW-WRIST`, lead `HIP-KNEE-ANKLE`).
- No displayed text contains 錯誤, 應該, 必須, 修正. Card always shows the fixed caveat sentence from spec §6.
- Card clears on pair change, template change, job change.
- Wording is exactly the spec §6 table; N is the rounded integer excess.

## Review Focus

1. A query frame where only one template ball has a value → "範本這一刻資料不足", not advice. (Task 1 test, Task 3 test)
2. Query angle missing / outside image → shows the reason, no advice. (Task 1, Task 3)
3. Excess exactly 10.0° → "在範本的正常範圍內". (Task 3)
4. Card from the previous pair/template/job stays visible after a change. (Task 4)
5. Closest (non-template) comparison or template unavailable → button disabled with prompt to pick a template. (Task 4)

---

### Task 1: Template angle ranges (Python)

**Files:**
- Create: `src/pitch_analysis/local_app/template_angle_ranges.py`
- Test: `tests/test_local_app_template_angle_ranges.py`

**Interfaces:**
- Produces: `build_template_angle_ranges(query_frames, balls, throwing_side, query_frames_needed) -> dict` where `balls` is `[{"pitch_id": str, "frames": iterable, "pairs": [(q, r), ...]}]` (same shape `build_template_differences` takes) and `query_frames_needed` is the iterable of query frame indices to report. Returns `{"schema_version": "template-angle-ranges-v1", "used_in_distance": False, "pointwise_reliability": "unknown", "minimum_balls": 2, "frames": {"<q>": {"throwing_elbow": {...}, "lead_knee": {...}}}}`; each joint entry is `{"query_deg": float|None, "query_status": str, "low_deg": float|None, "high_deg": float|None, "ball_count": int}`. `low/high` are None when `ball_count < 2`.

- [ ] **Step 1: Write failing tests** using frame fixtures built like `tests/test_local_app_template_measures.py` (import its builder as top-level module). Cases: (a) 3 balls → `low/high` equal to min/max of per-ball medians, `ball_count == 3`; (b) one ball's pairs map q to two reference frames → that ball contributes the median; (c) only 1 ball has a value at q → `ball_count == 1`, `low_deg is None`; (d) query wrist outside image → `query_status == "outside_source_image"`, `query_deg is None`; (e) invalid side raises `ValueError`; (f) frame keys are strings of ints and only requested frames appear.
- [ ] **Step 2: Run** `PYTHONPATH=src .venv-analysis/Scripts/python.exe -B -m unittest discover -s tests -p "test_local_app_template_angle_ranges.py"` — Expected: FAIL (module missing).
- [ ] **Step 3: Implement** reusing `_frames_by_index`, `_pairs` (from `template_differences`), `_angle` and role names (factor the role dict out of `build_angle_evidence` into a helper `angle_roles(throwing_side)` in `angle_evidence.py`; `build_angle_evidence` uses it, behavior unchanged).
- [ ] **Step 4: Run** the Task 1 tests and `test_local_app_angle_evidence*.py` — Expected: PASS.
- [ ] **Step 5: Commit** `feat: template joint-angle ranges per query frame`.

### Task 2: Serve ranges with the template comparison

**Files:**
- Modify: `src/pitch_analysis/local_app/server.py` (`_template_comparison`, `_template_differences`)
- Test: `tests/test_local_app_template_sources.py`

**Interfaces:**
- Consumes: Task 1 `build_template_angle_ranges`.
- Produces: when `?template=` succeeds, `result.aligned_comparison.template_angle_ranges` = Task 1 dict for every query frame in `payload["frame_pairs"]`; absent otherwise (closest selection never has it). Computed in the same SHA-bound read and cached under the same key as template differences (cache value becomes `(differences, ranges)`).

- [ ] **Step 1: Write failing tests** in the existing manager fixture: template request → payload has `template_angle_ranges` with `schema_version == "template-angle-ranges-v1"` and keys covering every pair's query frame; closest request → no key; second request hits cache (load count unchanged, as the existing cache test counts); tampered ball keypoints → template unavailable as today.
- [ ] **Step 2: Run** `... -p "test_local_app_template_sources.py"` — Expected: new tests FAIL.
- [ ] **Step 3: Implement** in `_template_differences` (rename internal helper if useful) and attach in `_template_comparison` only when `include_differences` is true.
- [ ] **Step 4: Run** template sources, comparison evidence and `test_local_app.py` — Expected: PASS.
- [ ] **Step 5: Commit** `feat: serve template angle ranges with template comparison`.

### Task 3: Suggestion rules and wording (JS module)

**Files:**
- Create: `src/pitch_analysis/local_app/moment-suggestions.js` (UMD, global `PitchMomentSuggestions`)
- Test: `tests/test_local_app_moment_suggestions.js`

**Interfaces:**
- Produces: `ADVICE_EXCESS_DEG = 10`; `readAngleRanges(value) -> object|null` (schema check, finite numbers, `low<=high`); `judge(entry) -> {state:"outside", direction:"above"|"below", excess:number} | {state:"inside"} | {state:"unavailable", reason:"query_missing"|"query_outside"|"template_insufficient"}`; `describe(kind, verdict) -> {comparison:string, practice:string|null}` (kind `throwing_elbow`|`lead_knee`); `CAVEAT` string; `cardModel(ranges, pair) -> {title, rows:[{label, queryText, rangeText, comparison, practice}], caveat}` where `pair=[q,r]`.

- [ ] **Step 1: Write failing tests**: excess 10.0 → inside; 10.5 above → outside/above with N=11 in text; below cases for both kinds produce the exact four spec sentences; ball_count 1 → "範本這一刻資料不足（少於 2 顆球）"; query statuses map to "本次這一刻缺少座標"/"本次這一刻關節在畫面外"; range text "範本 3 球在這一刻：61–68°"; title "這一刻的比較（本次第 q 格 · 範本第 r 格）"; no output string contains 錯誤/應該/必須/修正; `readAngleRanges` rejects wrong schema or NaN.
- [ ] **Step 2: Run** `node --test tests/test_local_app_moment_suggestions.js` — Expected: FAIL.
- [ ] **Step 3: Implement** with the spec §6 wording verbatim; inside text "在範本的正常範圍內。".
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat: moment suggestion rules and wording`.

### Task 4: Button, card and wiring

**Files:**
- Modify: `src/pitch_analysis/local_app/aligned-comparison.js` (mount accepts `onMove(pair|null)`; returns `currentPair()`), `src/pitch_analysis/local_app/app.js`, `src/pitch_analysis/local_app/index.html` (button `#moment-advice-button`, prompt `#moment-advice-prompt`, card `#moment-advice-card`, script tag), `src/pitch_analysis/local_app/style.css`, `src/pitch_analysis/local_app/server.py` (`_ASSETS` adds `/moment-suggestions.js`)
- Test: `tests/test_local_app_ui.js`, `tests/test_local_app_aligned_comparison.js`

**Interfaces:**
- Consumes: Task 2 payload key, Task 3 `cardModel`/`readAngleRanges`.

- [ ] **Step 1: Write failing tests**: aligned mount calls `onMove` with the new pair on next/prev/seek and `null` on connect(null); `currentPair()` returns the current pair. UI: with template payload containing ranges, clicking the button renders title + two rows + caveat; moving to another pair clears the card; choosing another template or opening another job clears it; closest payload (no ranges) → button disabled and prompt "請先在上方選擇範本選手，才能看這一刻的建議。"; asset route serves the new JS.
- [ ] **Step 2: Run** `node --test tests/*.js` and `... -p "test_local_app.py"` — Expected: new tests FAIL.
- [ ] **Step 3: Implement** (button below the angle table; card uses `createElement`/`textContent` only).
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat: pick-a-moment suggestion button and card`.

### Task 5: Demo, docs and verification

**Files:**
- Modify: `docs/demo_script_20261215.md`, `docs/local_app.md`, `docs/TEST_PLAN.md`, `README.md`, `docs/STATUS.md`, `docs/MVP_NEXT_STAGE_PLAN_20261120.md` (demo scope adds this feature), `docs/demo_recording_20261124.md`
- Recording: `analysis_results/demo_recording_20261126_01/` (re-record with `record_demo.cjs` extended to press the button once per pitcher)

- [ ] **Step 1:** Run the full suite `scripts\run_project_tests.cmd /full` in the main checkout after fast-forward — Expected: all pass (2 known symlink skips).
- [ ] **Step 2:** Browser check on Q07 and Starnes with Glasnow: pick 2–3 pairs each, confirm card values match the angle table and text; pick demo pairs for the script.
- [ ] **Step 3:** Update docs and demo script steps 5–7 with the chosen pairs; re-record backup video; update `start_demo.cmd` backup path if the folder changes (with its test).
- [ ] **Step 4: Commit** `docs: demo script and records for moment suggestions`.
