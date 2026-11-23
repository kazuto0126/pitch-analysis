# 範本選手差異提示 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 比較頁讓使用者選一位同側範本投手，並列出與範本差最多的至多3段（兩肩傾斜、投球手肘高度），每段附並排畫面。

**Architecture:** 純函式計算兩個2D量值與差異段（新模組兩支），`comparison_evidence.py`新增「指定投手」的對齊選取，`server.py`以`?template=<pitcher_id>`把結果與對應範本球影片送出；前端新增一支顯示模組，並讓既有同步對照可跳到指定配對。距離、排名、`comparison.json`與保存檔皆不變。

**Tech Stack:** Python 3.12 標準庫＋既有`pitch_analysis`；`unittest`；瀏覽器原生JS（UMD風格同`aligned-comparison.js`）；`node --test`。

**Spec:** `docs/superpowers/specs/2026-11-23-template-difference-hints-design.md`

## Global Constraints

- 兩肩傾斜＝`atan2(T肩.y − L肩.y, |T肩.x − L肩.x|)`，度；正＝投球側肩膀較低。範圍[−90, 90]。
- 投球手肘高度＝`atan2(T肩.y − T肘.y, |T肘.x − T肩.x|)`，度；正＝手肘高於肩膀。範圍[−90, 90]。
- 只用`coordinate_state == "model_observed"`、在畫面內（`0 ≤ x < width`、`0 ≤ y < height`）的點；兩點距離<1像素為退化。缺值不補、不平滑。
- 最小差異門檻：兩肩傾斜`5.0`度、手肘高度`10.0`度；最少有效範本球`2`；最多`3`段。具名常數，不得以11/21批次結果調整。
- 輸出標記`used_in_distance: false`、`pointwise_reliability: "unknown"`；不改`comparison.json`、距離、`result_contract`、`angle_evidence`、保存工作檔；`product_ranking_available`仍`false`。
- 未選範本時，`aligned_comparison`與`/media/<job>/reference.mp4`行為與現在完全相同。
- 顯示文字不得出現「應該」「錯誤」「修正」。
- 測試指令（專案根目錄）：Python `.venv-analysis\Scripts\python.exe -B -m unittest discover -s tests -p "<檔名>"`；JS `node --test tests\<檔名>`。

## Review Focus

1. 範本切換時舊請求較晚回來：畫面必須只顯示最後一次選擇的結果（Task 5測試）。
2. `?template=`是另一側、未知、或亂碼ID：不可500或崩潰；工作API回`unavailable`與原因，媒體路由回404（Task 4測試）。
3. 並排影片與差異段的範本格必須來自同一顆球：`aligned_comparison.pitch_id`＝`template_differences.display_pitch_id`，且媒體檔SHA相同（Task 4測試）。
4. 使用者格缺點、但範本各球有值：該格不判定、不產生段（Task 2測試）。
5. 所選投手只有1顆球對齊成功：顯示「不足以判定」原因而非空白或「無差異」（Task 3、5測試）。

---

### Task 1: 兩個2D量值

**Files:**
- Create: `src/pitch_analysis/local_app/template_measures.py`
- Test: `tests/test_local_app_template_measures.py`

**Interfaces:**
- Produces: `measure(frame: dict | None, throwing_side: str, kind: str) -> tuple[float | None, str]`；`kind`為`"shoulder_tilt"`或`"elbow_height"`；狀態字串沿用`angle_evidence`：`"calculated_from_model_xy"`、`"missing_coordinates"`、`"outside_source_image"`、`"degenerate_geometry"`。`MEASURES = ("shoulder_tilt", "elbow_height")`。`throwing_side`非`LEFT`/`RIGHT`或未知`kind`拋`ValueError`。
- 幀格式同`tests/test_local_app_angles.py`的`frame()`（`image_size`、`landmarks`含`name`、`coordinate_state`、`x_px`、`y_px`）。

- [ ] **Step 1: 寫失敗測試**（沿用`test_local_app_angles.py`的`NAMES`/`frame`/`point`寫法建立夾具）
  - `test_shoulder_tilt_sign_is_relative_to_throwing_side`：RIGHT投、R肩(60,30)、L肩(20,20) → `measure(..., "RIGHT", "shoulder_tilt")[0]`≈`math.degrees(math.atan2(10, 40))`（正，投球側較低）；同點位以`"LEFT"`計算 → 約−14.04。
  - `test_elbow_height_is_mirror_invariant`：R肩(50,50)、R肘(80,30) → RIGHT約+33.69；把x鏡像成R肩(150,50)、R肘(120,30) → 仍約+33.69；肘低於肩(80,70) → 約−33.69。
  - `test_missing_outside_and_degenerate_points`：投球側肘`coordinate_state="missing"` → `(None, "missing_coordinates")`；肘x=200（寬200）→ `(None, "outside_source_image")`；肩與肘相距0.5px → `(None, "degenerate_geometry")`；`frame=None` → `(None, "missing_coordinates")`。
  - `test_rejects_unknown_side_or_kind`：`assertRaises(ValueError)`。
- [ ] **Step 2: 執行確認失敗**：`... -p "test_local_app_template_measures.py"` → ImportError。
- [ ] **Step 3: 實作`measure`**：點位檢查與`angle_evidence._angle`同規則（可直接讀取同欄位，不改該模組）；依Global Constraints公式計算。
- [ ] **Step 4: 執行確認通過**。
- [ ] **Step 5: Commit** `git commit -m "Add display-only shoulder tilt and elbow height measures"`

### Task 2: 差異判定

**Files:**
- Create: `src/pitch_analysis/local_app/template_differences.py`
- Test: `tests/test_local_app_template_differences.py`

**Interfaces:**
- Consumes: Task 1 `measure`, `MEASURES`。
- Produces:
  - 常數`MINIMUM_EXCESS_DEG = {"shoulder_tilt": 5.0, "elbow_height": 10.0}`、`MINIMUM_BALLS = 2`、`MAX_SEGMENTS = 3`。
  - `build_template_differences(query_frames: list[dict], balls: list[dict], throwing_side: str, *, pitcher_id: str, pitcher_name: str, display_pitch_id: str) -> dict`。`balls`每項`{"pitch_id": str, "frames": list[dict], "pairs": list[[int, int]]}`（pairs為`[使用者格, 該球格]`，順序同對齊路徑）；`display_pitch_id`必須是其中之一，否則`ValueError`。
  - 回傳：`{"schema_version": "template-differences-v1", "status": "ready", "pitcher_id", "pitcher_name", "display_pitch_id", "reference_ball_count": <len(balls)>, "thresholds_deg": MINIMUM_EXCESS_DEG, "minimum_balls": 2, "judged_frame_count": int, "segments": [...], "coordinate_space": "original_image_pixels_xy", "pointwise_reliability": "unknown", "used_in_distance": False}`。
  - 每個segment：`{"measure", "direction": "above"|"below", "start_query_frame", "end_query_frame", "representative_query_frame", "representative_reference_frame", "query_deg", "reference_min_deg", "reference_max_deg", "excess_deg"}`；`direction`以量值正負號定義（above＝使用者值大於範本最大值）。

演算法（規格5.3，實作者不可自行改變的部分）：

```text
for each measure m, each query frame q (ascending):
    qv = measure(query[q], side, m); skip if None
    per ball b: values = [measure(b.frames[r], side, m) for (q', r) in b.pairs if q' == q], drop None
                ball value = median(values) if values else none
    vals = ball values that exist; skip q if len(vals) < MINIMUM_BALLS
    q counts as judged (judged_frame_count = number of distinct q judged in ANY measure)
    lo, hi = min(vals), max(vals); excess = qv - hi if qv > hi else lo - qv if qv < lo else 0
    differing if excess > MINIMUM_EXCESS_DEG[m]
segments: consecutive query frames (q, q+1, ...) differing in same m with same direction
representative = frame with max excess (tie → smaller q)
representative_reference_frame = display ball's paired frames for that q, sorted; take index (n-1)//2
sort all segments by excess desc, then representative_query_frame asc; keep first MAX_SEGMENTS
```

- [ ] **Step 1: 寫失敗測試**（以Task 1夾具，直接設定各格肩／肘點位以控制量值）
  - `test_value_inside_reference_range_is_not_a_difference`：三球手肘高度分別0°、10°、20°，使用者15° → `segments == []`，`judged_frame_count == 1`。
  - `test_excess_must_exceed_threshold`：範本三球手肘高度0°、5°、10°。以點位造使用者值恰為`10 + 10.0`度（`excess == 10.0`，不大於門檻）→ 無段；造使用者值約`10 + 12`度 → 1段，`direction == "above"`、`excess_deg`約12。點位以`tan`反推，例如肩(50,50)、肘(50+100, 50−100·tan(θ))。
  - `test_fewer_than_two_valid_balls_is_not_judged`：兩球中一球該格肘點missing → `judged_frame_count == 0`、無段。
  - `test_missing_query_point_is_not_judged_even_when_references_exist`（Review Focus 4）。
  - `test_one_to_many_pairs_use_per_ball_median`：一球對同一q配三格，值0、0、30 → 該球值0（中位數），不是30。
  - `test_consecutive_frames_merge_and_direction_change_splits`：q0–q2 above、q3 below → 兩段，第一段`start 0, end 2`，代表格為其中excess最大者。
  - `test_top_three_by_excess_and_representative_reference_frame`：造4段 → 只回3段且依excess遞減；代表格在顯示球配對`[q,4],[q,5],[q,6]` → `representative_reference_frame == 5`；配對`[q,4],[q,5]` → `4`。
  - `test_rejects_unknown_display_pitch`：`ValueError`。
- [ ] **Step 2: 執行確認失敗**。
- [ ] **Step 3: 實作`build_template_differences`**（依上方演算法；輸入驗證比照`angle_evidence._frames_by_index`與pair檢查，可匯入重用）。
- [ ] **Step 4: 執行確認通過**。
- [ ] **Step 5: Commit** `git commit -m "Add template difference segments from per-ball reference ranges"`

### Task 3: 指定投手的對齊選取

**Files:**
- Modify: `src/pitch_analysis/local_app/comparison_evidence.py`（`closest_alignment`，約第32–95行）
- Test: `tests/test_local_app_comparison_evidence.py`

**Interfaces:**
- Produces: `template_alignment(comparison, catalog, query_sha, query_timeline, pitcher_id) -> tuple[dict | None, str | None]`。成功回`({"payload": <與closest_alignment第一個回傳值同欄位，另加"selection": "template">, "video_ref": dict, "record": dict, "balls": [{"pitch_id": str, "record": dict, "pairs": list}]}, None)`；失敗回`(None, reason)`，reason為`"unknown_or_other_side_pitcher"`、`"pitcher_not_compared"`、`"insufficient_aligned_balls"`、`"evidence_mismatch"`之一。
  - 顯示球＝該投手已對齊球中`(alignment.distance, pitch_id)`最小者（同現行挑球規則）。
  - `balls`包含該投手所有`status == "compared"`、`alignment.status == "aligned"`、且通過與現行相同catalog／SHA／時間軸核對的球；少於2顆回`insufficient_aligned_balls`。
  - 不要求另兩位同側投手皆compared（僅closest需要）。
- `closest_alignment`簽名與回傳不變；其payload加`"selection": "closest"`。把pairs擷取與catalog核對抽成私有helper共用，現有測試必須不改而通過。

- [ ] **Step 1: 寫失敗測試**（沿用現有`setUp`夾具，必要時再加第二顆同投手球的catalog record）
  - `test_template_alignment_uses_named_pitcher_not_closest`：`pitcher_id="one"` → `payload["pitcher_id"] == "one"`、`selection == "template"`。
  - `test_template_alignment_collects_all_aligned_balls_and_picks_display_ball`：投手two有p02（.1）與farther（.3）兩球皆有catalog record → `len(balls) == 2`、`payload["pitch_id"] == "p02"`。
  - `test_template_alignment_reports_reasons`：`"other_side"`→`unknown_or_other_side_pitcher`；`"missing"`→同；投手status改非compared→`pitcher_not_compared`；只剩1顆合格球→`insufficient_aligned_balls`（Review Focus 5）。
  - `test_closest_alignment_payload_marks_selection`：`self.selected()[0]["selection"] == "closest"`。
- [ ] **Step 2: 執行確認失敗**。
- [ ] **Step 3: 實作**。
- [ ] **Step 4: 執行`test_local_app_comparison_evidence.py`全部通過（含原有測試）**。
- [ ] **Step 5: Commit** `git commit -m "Select aligned evidence for a user-chosen template pitcher"`

### Task 4: 伺服器接線

**Files:**
- Modify: `src/pitch_analysis/local_app/server.py`（`JobManager.get`約第499行、`_aligned_comparison`約第362行、`media`約第563行、`Handler.do_GET`）
- Test: `tests/test_local_app_template_sources.py`（夾具比照`tests/test_local_app_angle_sources.py`，以真實保存格式的合成骨架檔與catalog建立）

**Interfaces:**
- Consumes: Task 2 `build_template_differences`、Task 3 `template_alignment`、既有`_angle_frames`、`BoundReader`。
- Produces:
  - `JobManager.get(jobid, *, include_timeline=True, template=None)`；`JobManager.media(jobid, kind, *, template=None)`。
  - `template`非None時：`result["template_differences"]`＝Task 2輸出（成功）或`{"schema_version": "template-differences-v1", "status": "unavailable", "pitcher_id": <請求值>, "reason": <Task 3 reason或"evidence_mismatch">}`；`result["aligned_comparison"]`改用`template_alignment`的payload，其`reference.url`為`/media/<job>/reference.mp4?template=<url-encoded id>`。template無法使用時不提供`aligned_comparison`。
  - `template`為None：輸出與現在完全相同（不含`template_differences`鍵）。
  - `Handler.do_GET`：從`urlsplit(self.path).query`讀`template`（`parse_qs`，只取一個值；空字串視為None），傳給`get`與`media`；`media`對無法使用的template拋`KeyError`→既有404。
  - 差異結果以與`angle_evidence_cache`相同方式快取（key含各球keypoints ref SHA、pairs、template），發佈前重新`bound.path`核對。
  - 不得修改任何保存檔。

- [ ] **Step 1: 寫失敗測試**
  - `test_no_template_keeps_existing_payload`：`get(job)`結果與加入功能前相同鍵集合，無`template_differences`。
  - `test_template_payload_and_reference_media_use_same_ball`（Review Focus 3）：`get(job, template="two")` → `template_differences.status == "ready"`、`aligned_comparison.pitch_id == template_differences.display_pitch_id`、`media(job, "reference", template="two")`的檔案SHA等於該球catalog `video_ref.sha256`。
  - `test_unusable_template_is_reported_not_raised`（Review Focus 2）：`template="right_a"`（另一側）、`"no_such"`、`"../x"` → `status == "unavailable"`且有reason；`media(..., template=同值)`拋`KeyError`。
  - `test_http_template_query_reaches_job_and_media`：經HTTP `GET /api/jobs/<id>?template=two` 200且含`template_differences`；`GET /media/<id>/reference.mp4?template=no_such` 404。
  - `test_template_evidence_is_display_only`：呼叫前後所有保存檔SHA不變。
- [ ] **Step 2: 執行確認失敗**。
- [ ] **Step 3: 實作**。
- [ ] **Step 4: 執行`test_local_app_template_sources.py`、`test_local_app.py`、`test_local_app_angle_sources.py`、`test_local_app_comparison_evidence.py`全部通過**。
- [ ] **Step 5: Commit** `git commit -m "Serve template differences and matching reference media"`

### Task 5: 前端：選範本、差異卡片、跳轉

**Files:**
- Create: `src/pitch_analysis/local_app/template-differences.js`
- Modify: `src/pitch_analysis/local_app/aligned-comparison.js`（`mount`回傳加`jumpTo`；`connect`依`selection`顯示文字）、`src/pitch_analysis/local_app/app.js`（範本選單、帶`?template=`重新取得工作）、`src/pitch_analysis/local_app/index.html`（新區塊與`<script src="/template-differences.js" defer>`）、`src/pitch_analysis/local_app/server.py`（`_ASSETS`加`/template-differences.js`）、`src/pitch_analysis/local_app/style.css`
- Test: `tests/test_local_app_template_differences.js`、`tests/test_local_app_aligned_comparison.js`

**Interfaces:**
- Consumes: Task 4 的`result.template_differences`、`result.aligned_comparison`（含`selection`）。
- Produces（`template-differences.js`，UMD同`aligned-comparison.js`，`module.exports`與`global.PitchTemplateDifferences`）：
  - `readTemplateDifferences(value) -> object | null`：驗證schema、`used_in_distance === false`、`pointwise_reliability === "unknown"`、段數≤3與欄位型別；不合格回null。
  - `describeSegment(segment) -> string`，固定文案：
    - shoulder_tilt above：`你的投球側肩膀比範本低約 ${N}°`；below：`你的投球側肩膀比範本高約 ${N}°`
    - elbow_height above：`你的手肘比範本高約 ${N}°`；below：`你的手肘比範本低約 ${N}°`
    - N＝`Math.round(excess_deg)`；範圍附註：`（範本此時為 ${a}° 至 ${b}°，你為 ${c}°）`，a、b、c四捨五入整數、正數加`+`。
  - `headerText(value)`：`與 ${pitcher_name} 的主要差異（範本 ${reference_ball_count} 球，樣本少，僅供參考）`
  - 固定說明：`二維模型投影，逐點可靠性未知；範本範圍來自 ${n} 球。不是投球好壞或傷害判斷。`
  - 無差異：`在可判定的 ${judged_frame_count} 格中，兩個部位都落在範本各球的範圍內。`
  - unavailable reason文案：`insufficient_aligned_balls`→`範本有效球少於 2 球，無法判定。`；`pitcher_not_compared`→`此投手沒有完整比較結果，無法判定。`；`unknown_or_other_side_pitcher`→`只能選擇同慣用手的投手。`；`evidence_mismatch`→`保存的證據無法核對，無法判定。`
  - 未選範本：區塊顯示`請選擇範本選手以查看差異。`，不呼叫伺服器。
  - `mount({panel, picker, list, note}, {onSelect, onJump})`回傳`{render(result, querySide), reset()}`。
- `aligned-comparison.js`：`mount(...)`回傳`{connect, jumpTo(queryFrame, referenceFrame) -> boolean}`，找第一個相符配對索引並沿用既有seek流程；找不到回false。`selection === "template"`時標題文字為`使用者選定範本 · 參考球 ${pitch_id}，單球距離 ${clip_distance.toFixed(4)}`，`"closest"`維持現行文字。
- `app.js`：範本選單列出`result.pitchers`中與`result.throwing_side`同側者；`status !== "compared"`者為停用選項並附`（無完整比較結果）`（規格5.1）；有效球不足要等伺服器回`unavailable`才知道，以reason文案顯示；選擇後以`/api/jobs/<id>?template=<id>`取得並更新兩區塊；以遞增請求序號丟棄過期回應（Review Focus 1）；換工作時重置為未選。

- [ ] **Step 1: 寫失敗測試**
  - `test_local_app_template_differences.js`：四種`describeSegment`文案與範圍附註正負號；所有輸出（含header、說明、無差異、四種reason）不含`應該`、`錯誤`、`修正`；`readTemplateDifferences`拒絕`used_in_distance: true`與4段；unavailable `insufficient_aligned_balls`顯示對應文案（Review Focus 5）；`render`後點「跳到這一刻」以代表格呼叫`onJump(q, r)`；未選範本時不呼叫`onSelect`以外的fetch。
  - 選範本過期回應：模擬兩次選擇、第一次回應較晚到達 → 只render第二次（Review Focus 1；若此邏輯在`app.js`，把序號判斷抽成`template-differences.js`的`createRequestGate()`並在此測）。
  - `test_local_app_aligned_comparison.js`新增：`jumpTo`對存在配對回true並更新格號文字、對不存在配對回false；`selection: "template"`顯示新標題文字，`"closest"`維持原文字。
- [ ] **Step 2: 執行確認失敗**：`node --test tests\test_local_app_template_differences.js`、`node --test tests\test_local_app_aligned_comparison.js`。
- [ ] **Step 3: 實作**（選單與卡片沿用`style.css`既有panel／evidence樣式；卡片內兩張縮圖用`<video>`定格於代表格，沿用`seekTime`）。
- [ ] **Step 4: 執行所有`tests\test_local_app*.js`與Task 4列出的Python測試通過**。
- [ ] **Step 5: Commit** `git commit -m "Add template picker and difference cards to the comparison page"`

### Task 6: 收尾驗證與文件

**Files:**
- Modify: `docs/local_app.md`（新增「選擇範本與差異提示」一節：用法、兩量值定義、門檻、限制）、`docs/TEST_PLAN.md`（新增本功能受影響測試紀錄）

- [ ] **Step 1:** 以既有保存工作Q03或Q04啟動本機介面（`.\scripts\start_local_app.cmd /reuse-qualified /four-thread-detector`），在瀏覽器選範本，確認卡片、並排定格與跳轉可用，並人工看各卡片的並排畫面是否確實呈現所述差異；結果記為開發檢查，不算正式驗收，不依此調門檻。
- [ ] **Step 2:** 執行受影響測試：Python `test_local_app*.py`、`test_query_result_contract.py`、`test_input_conditioned_evaluation.py`；JS全部`tests\*.js`。全部通過才繼續。
- [ ] **Step 3:** 寫入`docs/local_app.md`與`docs/TEST_PLAN.md`（含Step 1實看結果與未驗證事項；MVP仍`NOT_EVALUATED`、排名關閉）。
- [ ] **Step 4: Commit** `git commit -m "Document template difference hints and record affected tests"`
- 完整套件依TEST_PLAN於最終候選固定後另跑，不在本計畫內。
