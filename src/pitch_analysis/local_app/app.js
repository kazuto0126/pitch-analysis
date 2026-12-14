(function (global) {
  "use strict";

  const GROUPS = [
    ["shoulder", "肩"], ["elbow", "肘"], ["wrist", "腕"],
    ["hip", "髖"], ["knee", "膝"], ["ankle", "踝"]
  ];
  const REASONS = {
    probe_failed: "無法讀取影片格式，檔案可能損壞或不是有效 MP4",
    motion_completeness_unresolved: "投球動作完整性尚未確認",
    comparison_validity_not_validated: "比較有效性尚未通過驗收",
    cold_query_latency_not_validated: "整批新影片的處理速度尚未通過驗收",
    reference_bank_not_released: "參考版本尚未發布",
    insufficient_group_coverage: "可用關節組覆蓋不足",
    incomplete_reference_coverage: "同側參考資料不足",
    multiple_activity_windows: "骨架顯示數段分開的身體活動，無法確定哪一段涵蓋完整投球。",
    no_sustained_activity: "骨架未提供持續活動的證據，無法定位投球區段。",
    ambiguous_throwing_side: "左右手臂的活動證據不足以分辨投球側，無法選定同側參考投手。",
    no_single_automatic_activity_window: "尚未取得唯一動作窗口",
    throwing_side_unresolved: "無法確定投球側",
    terminal_track_break: "投手追蹤中斷",
    ambiguous_foreground_subjects: "前景人物不唯一，無法選定投手",
    subject_selection_ambiguous: "無法唯一選定投手",
    automatic_query_failed: "全自動處理未完成",
    query_distance_preparation_failed: "比較資料準備未完成",
    local_state_save_failed: "工作狀態無法儲存，已保留目前可用的輸出"
  };

  function formatDistance(value) {
    return typeof value === "number" && Number.isFinite(value) && value >= 0 ? value.toFixed(4) : "—";
  }
  function knownSide(value) { return value === "LEFT" || value === "RIGHT" ? value : null; }
  function sideLabel(value) { return value === "LEFT" ? "左投" : value === "RIGHT" ? "右投" : "尚未判定"; }
  function safeCount(value) { return Number.isInteger(value) && value >= 0 ? value : null; }
  function evidenceUrl(value) {
    return typeof value === "string" && /^\/media\/[A-Za-z0-9_-]+\/(?:source|overlay)\.mp4$/.test(value) ? value : null;
  }
  function formatElapsed(value) {
    if (typeof value !== "number" || !Number.isFinite(value) || value < 0) return "—";
    const seconds = Math.floor(value);
    return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  }
  // Per-ball min..max distance; overlapping ranges mean the ordering is not clear-cut.
  function rangeText(value) {
    const low = value?.low_distance, high = value?.high_distance;
    if (formatDistance(low) === "—" || formatDistance(high) === "—" || low > high) return "—";
    return `${formatDistance(low)}–${formatDistance(high)}`;
  }
  function referenceRows(roster, pitchers, querySide) {
    const map = new Map((Array.isArray(pitchers) ? pitchers : []).map(row => [row.pitcher_id, row]));
    const side = knownSide(querySide);
    return (Array.isArray(roster) ? roster : []).map(person => {
      const row = map.get(person.id);
      const applicable = side !== null && knownSide(person.throws) === side;
      return {
        id: person.id, name: person.display_name || person.id, side: knownSide(person.throws),
        applicability: side === null ? "等待分析" : applicable ? "同側比較" : "不適用",
        applicable, distance: applicable && row ? formatDistance(row.distance) : "—",
        valid: applicable && row ? safeCount(row.valid_reference_count) : null,
        total: applicable && row ? safeCount(row.reference_count) : null,
        groups: applicable && row && row.per_group_median_distances && typeof row.per_group_median_distances === "object" ? row.per_group_median_distances : {},
        hasResult: applicable && row && formatDistance(row.distance) !== "—",
        range: applicable && row ? rangeText(row.ball_distance_range) : "—",
        // Raw numbers for the closeness bars; the table keeps the formatted text above.
        bar: applicable && row ? { distance: row.distance, low: row.ball_distance_range?.low_distance,
          high: row.ball_distance_range?.high_distance } : null
      };
    });
  }
  function stageLabel(stage) {
    const labels = {
      queued: "工作已排入等待", preparation: "正在檢查影片並尋找投手",
      technical_inspection: "正在檢查影片格式與時間軸",
      detection: "正在尋找投手", person_detection: "正在尋找投手", subject_selection: "正在選定投手",
      native_pose: "正在擷取原生骨架", pose: "正在擷取原生骨架",
      automatic_motion_assessment: "正在判讀動作證據", motion: "正在判讀動作證據",
      comparison: "正在計算工程距離", reference_comparison: "正在計算工程距離", distances: "正在計算工程距離",
      awaiting_similarity_implementation: "動作證據已產生", processing: "正在處理影片",
      state_save_failed: "工作狀態無法儲存"
    };
    return labels[stage] || "正在處理影片";
  }
  function reasonLabel(value) { return REASONS[value] || value; }

  function resultScopeNote(result) {
    const contract = result?.result_contract;
    if (result?.scope === "input_conditioned_single_pitch_v1" &&
        contract?.schema_version === "query-result-contract-v1" &&
        contract.scope === result.scope && contract.completeness_policy === "input_precondition_unverified" &&
        contract.motion_completeness_confirmed === null && contract.formal_acceptance === false &&
        contract.product_ranking_available === false) {
      return "完整單球為輸入前提；系統未確認準備／收尾完整，截短影片仍可能產生距離。比較有效性與速度尚未通過驗收，產品排名關閉。";
    }
    return "舊版結果：投球動作完整性仍待確認，產品排名關閉。";
  }

  function comparisonOutcome(status, result, rows, reasons) {
    const count = rows.filter(row => row.hasResult).length;
    const side = knownSide(result?.throwing_side);
    const pipeline = result?.pipeline_status;
    if (status === "completed" && pipeline === "initial_distances_prepared" && side && count) {
      return {
        heading: `${sideLabel(side)} · ${count} 位同側投手可比較`, kind: "compared",
        detail: resultScopeNote(result)
      };
    }
    if (reasons.includes("ambiguous_foreground_subjects")) {
      return {
        heading: "證據不足 · 前景人物不唯一", kind: "limited",
        detail: "系統無法唯一選定投手。可改用固定後方視角、只有一位明確投手的影片。"
      };
    }
    if (pipeline === "unsupported_input") {
      return { heading: "影片不符合輸入條件", kind: "limited",
        detail: reasons.includes("probe_failed") ? reasonLabel("probe_failed") : "請依處理狀態中的原因檢查影片。" };
    }
    if (status === "failed" || pipeline === "failed") {
      return { heading: "工作未完成", kind: "limited", detail: "請查看處理狀態中的原因。" };
    }
    if (pipeline === "insufficient_evidence") {
      const motionReasons = [
        ["multiple_activity_windows", "偵測到多段身體活動"],
        ["no_sustained_activity", "未找到持續活動"],
        ["ambiguous_throwing_side", "無法分辨投球側"]
      ];
      const refusal = motionReasons.find(([code]) => reasons.includes(code));
      if (refusal) return { heading: `證據不足 · ${refusal[1]}`, kind: "limited", detail: reasonLabel(refusal[0]) };
    }
    return { heading: "證據不足 · 無完整比較", kind: "limited",
      detail: "可查看處理原因及已有的影片證據。投球動作完整性仍待確認。" };
  }

  const api = { formatDistance, knownSide, sideLabel, safeCount, evidenceUrl, formatElapsed, referenceRows, stageLabel, reasonLabel, resultScopeNote };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.PitchLocalUI = api;
  if (typeof document === "undefined") return;

  const byId = id => document.getElementById(id);
  let config = null, selectedFile = null, previewUrl = null, activeJob = null, pollTimer = null;
  let waitingForResult = false;
  let sync = null, alignedComparison = null;
  // The user-chosen template pitcher for the active job; null shows the original view.
  let templateView = null, templatePitcher = null;
  // Template joint-angle ranges for pick-a-moment suggestions; null keeps the button off.
  const moment = global.PitchMomentSuggestions || null;
  let momentRanges = null, momentPairs = null, heatView = null;

  function clearMomentCard() {
    const card = byId("moment-advice-card");
    card.replaceChildren();
    card.hidden = true;
  }

  function setMomentRanges(value, pairs = null) {
    momentRanges = moment && templatePitcher ? moment.readAngleRanges(value) : null;
    momentPairs = momentRanges && Array.isArray(pairs) ? pairs : null;
    heatView?.update(momentRanges, momentPairs);
    byId("moment-advice-button").disabled = !momentRanges;
    byId("moment-advice-prompt").textContent = momentRanges || !moment ? ""
      : templatePitcher ? moment.NO_RANGES : moment.PROMPT;
    clearMomentCard();
  }

  function showMomentCard() {
    const pair = alignedComparison?.currentPair?.();
    if (!momentRanges || !pair) return;
    const model = moment.cardModel(momentRanges, pair);
    const make = (tag, text, className) => {
      const node = document.createElement(tag);
      node.textContent = text;
      if (className) node.className = className;
      return node;
    };
    const rows = model.rows.map(row => {
      const item = make("div", "", "moment-row");
      item.append(make("h4", row.label), make("p", `${row.queryText} · ${row.rangeText}`, "moment-values"),
        make("p", row.comparison, "moment-comparison"));
      if (row.practice) item.append(make("p", row.practice, "moment-practice"));
      return item;
    });
    const card = byId("moment-advice-card");
    card.replaceChildren(make("h3", model.title), ...rows);
    card.hidden = false;
  }
  const requestGate = global.PitchTemplateDifferences?.createRequestGate() ||
    { next: () => 0, current: () => true };
  const jobUrl = jobId => `/api/jobs/${encodeURIComponent(jobId)}` +
    (templatePitcher ? `?template=${encodeURIComponent(templatePitcher)}` : "");

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = String(text);
    if (className) node.className = className;
    return node;
  }
  function setError(message) {
    const target = byId("form-error");
    target.textContent = message || "";
    target.hidden = !message;
  }
  function setLocked(locked) {
    byId("video-file").disabled = locked;
    byId("file-drop").classList.toggle("locked", locked);
    byId("analyze-button").disabled = locked || !config || !selectedFile;
    byId("open-saved-job").disabled = locked;
    byId("analyze-button").firstChild.textContent = locked ? "處理中，請稍候" : "開始處理";
  }
  function setVideo(id, placeholderId, url) {
    const video = byId(id);
    if (url) {
      if (video.getAttribute("src") !== url) { video.src = url; video.load(); }
      video.hidden = false; byId(placeholderId).hidden = true;
    } else {
      video.pause(); video.removeAttribute("src"); video.load();
      video.hidden = true; byId(placeholderId).hidden = false;
    }
  }
  function renderRows(rows) {
    const body = byId("reference-rows");
    body.replaceChildren();
    const list = byId("roster-list");
    list.replaceChildren();
    const applicable = rows.filter(row => row.applicable);
    const comparisonAvailable = applicable.some(row => row.hasResult || row.total !== null);
    rows.forEach(row => {
      const label = row.applicable && !comparisonAvailable ? "同側參考" : row.applicability;
      list.append(element("li", [row.name, sideLabel(row.side), label].join(" · ")));
    });
    byId("reference-roster").hidden = rows.length === 0;
    byId("comparison-table").hidden = !comparisonAvailable;
    byId("distance-note").hidden = !applicable.some(row => row.hasResult);
    byId("comparison-basis").hidden = !applicable.some(row => row.hasResult);
    const bars = global.PitchSimilarityBars;
    if (bars) {
      const model = comparisonAvailable
        ? bars.buildBars(applicable.map(row => ({ name: row.name, ...(row.bar || {}) }))) : null;
      bars.render({ panel: byId("similarity-bars"), list: byId("similarity-list"),
        unclear: byId("similarity-unclear") }, model, tag => document.createElement(tag));
    }
    if (!comparisonAvailable) return;
    applicable.forEach(row => {
      const tr = element("tr");
      tr.append(element("td", row.name));
      const state = element("td");
      state.append(element("span", row.hasResult ? "距離已產生" : "證據不足", "table-status"));
      tr.append(state, element("td", row.distance, "numeric distance-value"), element("td", row.range, "numeric"),
        element("td", `${row.valid ?? "—"} / ${row.total ?? "—"} 球`, "numeric"));
      const groupCell = element("td");
      if (row.applicable && GROUPS.some(([key]) => formatDistance(row.groups[key]) !== "—")) {
        const details = element("details", undefined, "group-details");
        details.append(element("summary", "查看六組"));
        const list = element("dl", undefined, "group-list");
        GROUPS.forEach(([key, label]) => list.append(element("dt", label), element("dd", formatDistance(row.groups[key]))));
        details.append(list); groupCell.append(details);
      } else groupCell.textContent = "—";
      tr.append(groupCell); body.append(tr);
    });
  }
  function renderReasons(reasons) {
    const target = byId("job-reasons"); target.replaceChildren();
    const unique = [...new Set((Array.isArray(reasons) ? reasons : []).filter(value => typeof value === "string" && value))];
    unique.forEach(reason => target.append(element("li", reasonLabel(reason))));
    target.hidden = unique.length === 0;
  }
  function renderJob(job) {
    const status = job.status;
    const running = status === "queued" || status === "running";
    const pill = byId("job-status");
    const result = job.result;
    const insufficient = status === "completed" && result?.pipeline_status === "insufficient_evidence";
    pill.textContent = insufficient ? "證據不足" :
      ({ queued: "等待處理", running: "處理中", completed: "處理完成", failed: "工作失敗" })[status] || "狀態未知";
    pill.className = `status-pill ${running ? "running" : status === "failed" ? "failed" : "completed"}`;
    byId("activity-track").className = `activity-track ${running ? "active" : status === "completed" ? "done" : ""}`;
    byId("elapsed-status").hidden = job.from_saved_result === true;
    byId("elapsed-time").textContent = formatElapsed(job.elapsed_seconds);
    const stateSaveFailed = status === "failed" && job.stage === "state_save_failed";
    byId("stage-label").textContent = stateSaveFailed ? stageLabel(job.stage) : status === "queued" ? stageLabel("queued") : running ? stageLabel(job.stage) : status === "failed" ? "工作未完成" : "處理結果可供檢視";
    const messages = {
      initial_distances_prepared: "工程距離已產生。限制說明見頁面最下方。",
      insufficient_evidence: "目前證據不足，尚無完整的比較結果。可觀看影片與可用的骨架證據。",
      unsupported_input: "這支影片不符合目前支援條件，請依下方原因檢查影片。",
      failed: "分析未完成，請查看下方原因。",
      motion_prepared: "動作證據已產生，尚未取得完整比較結果。"
    };
    const error = job.error && (typeof job.error === "string" ? job.error : job.error.message);
    byId("job-detail").textContent = error || (running ? "這個工作正在本機執行。請等待處理結果。" : result ? (messages[result.pipeline_status] || "已保留處理結果與資料限制。") : "工作已停止，尚未產生比較結果。");
    const reasons = [...(Array.isArray(job.reason_codes) ? job.reason_codes : []), ...((result && Array.isArray(result.release_blockers)) ? result.release_blockers : [])];
    const inputOrJobFailed = status === "failed" || (result && ["failed", "unsupported_input"].includes(result.pipeline_status));
    // Failed input hides release blockers; a completed comparison states them in the bottom section (11/27).
    const compared = status === "completed" && result?.pipeline_status === "initial_distances_prepared";
    renderReasons(inputOrJobFailed || compared
      ? reasons.filter(reason => !["motion_completeness_unresolved", "reference_bank_not_released"].includes(reason)) : reasons);
    byId("retry-status").hidden = true;
    setLocked(running);
    if (!running) {
      const side = knownSide(result?.throwing_side);
      byId("query-side").textContent = side ? `本次影片：${sideLabel(side)}` : "投球側尚未判定";
      const rows = referenceRows(config?.roster, result?.pitchers, side);
      const outcome = comparisonOutcome(status, result, rows, reasons);
      byId("query-side").hidden = outcome.kind === "compared";
      byId("result-outcome").textContent = outcome.heading;
      byId("result-outcome").setAttribute("data-kind", outcome.kind);
      byId("result-summary").textContent = outcome.kind === "compared" ? "" : outcome.detail;
      byId("result-summary").hidden = outcome.kind === "compared";
      // Scope and completeness limits are listed once, in the bottom disclaimer section (11/27).
      byId("disclaimer-scope").textContent = result ? resultScopeNote(result) : "";
      byId("disclaimer-scope").hidden = !result;
      byId("result-scope-note").textContent = result ? resultScopeNote(result) : "";
      byId("result-scope-note").hidden = !result || outcome.kind === "compared";
      renderRows(rows);
      alignedComparison?.connect(outcome.kind === "compared" ? result.aligned_comparison : null, job.job_id);
      setMomentRanges(outcome.kind === "compared" ? result.aligned_comparison?.template_angle_ranges : null,
        result?.aligned_comparison?.frame_pairs);
      if (templateView) {
        const compared = outcome.kind === "compared";
        byId("template-differences").hidden = !compared;
        if (compared) {
          templateView.setOptions(result.pitchers, side, templatePitcher);
          // A chosen template without evidence renders as unverifiable, never as "no difference".
          templateView.render(templatePitcher ? (result.template_differences || {}) : null);
        }
      }
      const evidence = result?.evidence || {};
      const sourceUrl = evidenceUrl(evidence.source_url), overlayUrl = evidenceUrl(evidence.overlay_url);
      sync?.connect(null);
      if (sourceUrl) setVideo("source-video", "source-placeholder", sourceUrl);
      setVideo("overlay-video", "overlay-placeholder", overlayUrl);
      sync?.connect(result?.timeline, Boolean(sourceUrl), Boolean(overlayUrl));
      byId("overlay-placeholder-text").textContent = "這個工作目前沒有可觀看的骨架影片";
      byId("evidence-link").hidden = !sourceUrl && !overlayUrl && !previewUrl;
      byId("result-panel").hidden = false;
      if (waitingForResult) {
        waitingForResult = false;
        byId("result-title").focus({ preventScroll: true });
        byId("result-panel").scrollIntoView({ block: "start" });
      }
    }
    return running;
  }
  async function jsonResponse(response) {
    let payload;
    try { payload = await response.json(); } catch (_) { throw new Error("本機服務未回傳可讀取的結果。"); }
    if (!response.ok) throw new Error(payload.error && (payload.error.message || payload.error) || "本機服務無法完成這項操作。");
    return payload;
  }
  let savedLoading = false;
  // Hide the "loading" notes once a requested result (saved job or template) arrives or fails.
  function endSavedLoading() {
    byId("template-loading").hidden = true;
    if (!savedLoading) return;
    savedLoading = false;
    byId("saved-job-note").hidden = true;
    byId("saved-job-note").textContent = "";
  }
  // Stage keys for the aligned view; form controls and buttons keep their own keys.
  const ALIGNED_KEYS = { ArrowRight: "aligned-next", ArrowLeft: "aligned-prev", " ": "aligned-play",
    Enter: "moment-advice-button" };
  function alignedKeys(event) {
    const tag = event.target?.tagName;
    if (["INPUT", "SELECT", "TEXTAREA", "BUTTON", "SUMMARY", "A"].includes(tag) || event.target?.isContentEditable) return;
    if (byId("aligned-comparison").hidden) return;
    const id = ALIGNED_KEYS[event.key];
    const control = id && byId(id);
    if (!control || control.disabled) return;
    event.preventDefault();
    control.click();
  }
  async function pollJob() {
    if (!activeJob) return;
    if (pollTimer) clearTimeout(pollTimer);
    const jobId = activeJob;
    const token = requestGate.next();
    try {
      const job = await jsonResponse(await fetch(jobUrl(jobId), { cache: "no-store" }));
      // A later request (another poll or template choice) supersedes this response.
      if (activeJob !== jobId || !requestGate.current(token)) return;
      endSavedLoading();
      if (renderJob(job)) pollTimer = setTimeout(pollJob, 1000);
    } catch (error) {
      if (activeJob !== jobId || !requestGate.current(token)) return;
      endSavedLoading();
      byId("stage-label").textContent = "暫時無法取得工作狀態";
      byId("job-detail").textContent = "工作可能仍在執行。重新讀取狀態不會重新分析影片。";
      setError(error.message);
      byId("retry-status").hidden = false;
      setLocked(true);
    }
  }
  function chooseFile(file) {
    if (byId("video-file").disabled || !file) return;
    if (!/\.mp4$/i.test(file.name)) { setError("請選擇 MP4 影片。"); return; }
    if (pollTimer) clearTimeout(pollTimer);
    pollTimer = null; activeJob = null; templatePitcher = null;
    selectedFile = file; setError("");
    byId("file-label").textContent = file.name;
    byId("file-detail").textContent = `${(file.size / (1024 * 1024)).toFixed(1)} MB · 已選擇本機影片`;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = URL.createObjectURL(file);
    setVideo("source-video", "source-placeholder", previewUrl);
    setVideo("overlay-video", "overlay-placeholder", null);
    byId("overlay-placeholder-text").textContent = "處理後顯示可用的骨架影片";
    byId("job-status").textContent = "等待處理";
    byId("job-status").className = "status-pill neutral";
    byId("elapsed-status").hidden = false;
    byId("elapsed-time").textContent = "—";
    byId("stage-label").textContent = "影片已選擇，準備開始";
    byId("activity-track").className = "activity-track";
    byId("job-detail").textContent = "按「開始處理」後，系統會建立新的分析工作。";
    byId("retry-status").hidden = true;
    renderReasons([]);
    clearResult(); setLocked(false);
  }
  function clearResult() {
    sync?.connect(null);
    alignedComparison?.connect(null);
    templateView?.reset();
    setMomentRanges(null);
    byId("result-panel").hidden = true;
    byId("comparison-basis").hidden = true;
    byId("reference-roster").open = false;
    byId("query-side").textContent = "投球側尚未判定";
    byId("disclaimer-scope").textContent = "";
    byId("disclaimer-scope").hidden = true;
  }
  async function loadSavedJobs() {
    const button = byId("load-saved-jobs"); button.disabled = true;
    const note = byId("saved-job-note"); note.hidden = false; note.textContent = "正在讀取本機已保存工作…";
    try {
      const payload = await jsonResponse(await fetch("/api/jobs", { cache: "no-store" }));
      const jobs = Array.isArray(payload.jobs) ? payload.jobs : [];
      const select = byId("saved-job-select"); select.replaceChildren();
      // Jobs named in the project's demo list come first, in that order, with readable names.
      const demo = new Map((Array.isArray(config?.demo_jobs) ? config.demo_jobs : [])
        .filter(item => typeof item?.job_id === "string" && typeof item.label === "string")
        .map((item, index) => [item.job_id, { label: item.label, index }]));
      const listed = jobs.filter(job => typeof job.job_id === "string" && job.job_id);
      const ordered = [...listed.filter(job => demo.has(job.job_id)).sort((a, b) => demo.get(a.job_id).index - demo.get(b.job_id).index),
        ...listed.filter(job => !demo.has(job.job_id))];
      ordered.forEach(job => {
        const name = demo.has(job.job_id) ? `★ ${demo.get(job.job_id).label}` : job.display_name || job.filename || "已保存工作";
        const side = knownSide(job.result?.throwing_side);
        const state = job.status === "running" || job.status === "queued" ? "處理中" :
          job.status === "failed" ? "未完成" : job.result?.pipeline_status === "insufficient_evidence" ? "證據不足" : "已保存";
        const option = element("option", side ? `${name} · ${sideLabel(side)} · ${state}` : `${name} · ${state}`);
        option.value = job.job_id; select.append(option);
      });
      byId("saved-job-picker").hidden = select.childElementCount === 0;
      note.textContent = select.childElementCount ? "" : "目前沒有已保存工作。";
      note.hidden = select.childElementCount > 0;
    } catch (error) { note.textContent = error.message; }
    finally { button.disabled = false; }
  }
  function openSavedJob() {
    const id = byId("saved-job-select").value;
    if (!id || byId("video-file").disabled) return;
    if (pollTimer) clearTimeout(pollTimer);
    activeJob = id; selectedFile = null; templatePitcher = null;
    if (previewUrl) { URL.revokeObjectURL(previewUrl); previewUrl = null; }
    byId("video-file").value = "";
    byId("file-label").textContent = "選擇或拖入 MP4 影片";
    byId("file-detail").textContent = "固定後方視角 · 全身完整 · 正常速度";
    setVideo("source-video", "source-placeholder", null);
    setVideo("overlay-video", "overlay-placeholder", null);
    clearResult();
    waitingForResult = true;
    const note = byId("saved-job-note"); note.hidden = false; note.textContent = "正在載入結果，約需數秒…";
    savedLoading = true;
    setError(""); setLocked(true); pollJob();
  }
  async function startJob(event) {
    event.preventDefault();
    if (!selectedFile || !config || byId("analyze-button").disabled) return;
    setError(""); setLocked(true);
    byId("job-status").textContent = "傳送至本機"; byId("job-status").className = "status-pill running";
    byId("stage-label").textContent = "正在建立工作";
    byId("activity-track").className = "activity-track active";
    renderReasons([]);
    try {
      const job = await jsonResponse(await fetch("/api/jobs", {
        method: "POST", headers: { "Content-Type": "application/octet-stream", "X-Filename": encodeURIComponent(selectedFile.name) }, body: selectedFile
      }));
      activeJob = job.job_id; templatePitcher = null;
      if (typeof activeJob !== "string" || !activeJob) throw new Error("本機服務沒有提供工作識別資料。");
      waitingForResult = true;
      await pollJob();
    } catch (error) {
      setError(error.message); setLocked(false);
      byId("job-status").textContent = "尚未開始"; byId("job-status").className = "status-pill neutral";
      byId("stage-label").textContent = "無法建立工作"; byId("activity-track").className = "activity-track";
      byId("job-detail").textContent = "請確認本機服務與影片，再重新開始。";
    }
  }
  async function initialize() {
    sync = global.PitchSyncPlayback?.mount({
      controls: byId("sync-controls"), play: byId("sync-play"), prev: byId("sync-prev"),
      next: byId("sync-next"), seek: byId("sync-seek"), frame: byId("sync-frame"), status: byId("sync-status"),
      independent: byId("sync-independent"), source: byId("source-video"), overlay: byId("overlay-video")
    });
    // Optional display-only views; the fake DOM in tests has no canvas, so both stay off there.
    const canDraw = id => typeof byId(id).getContext === "function";
    const ghostView = global.PitchGhostOverlay && canDraw("aligned-ghost") ? global.PitchGhostOverlay.mount({
      canvas: byId("aligned-ghost"), video: byId("aligned-query"), toggle: byId("aligned-ghost-toggle") }) : null;
    heatView = global.PitchHeatStrip && moment && canDraw("heat-canvas") ? global.PitchHeatStrip.mount({
      panel: byId("heat-strip"), canvas: byId("heat-canvas"), list: byId("heat-moments"), judge: moment.judge,
      createElement: tag => document.createElement(tag),
      onPick: index => {
        const pair = momentPairs?.[index];
        if (pair && alignedComparison?.jumpTo(pair[0], pair[1])) showMomentCard();
      } }) : null;
    alignedComparison = global.PitchAlignedComparison?.mount({
      panel: byId("aligned-comparison"), link: byId("aligned-link"), selection: byId("aligned-selection"),
      pitcher: byId("aligned-pitcher"), queryFrame: byId("aligned-query-frame"), referenceFrame: byId("aligned-reference-frame"),
      query: byId("aligned-query"), reference: byId("aligned-reference"), seek: byId("aligned-seek"),
      step: byId("aligned-step"), play: byId("aligned-play"), prev: byId("aligned-prev"),
      next: byId("aligned-next"), status: byId("aligned-status"), angleStatus: byId("aligned-angle-status"),
      onMove: () => clearMomentCard(),
      ghost: ghostView ? { read: global.PitchGhostOverlay.readOverlay, view: ghostView } : null,
      angleRows: {
        throwing_elbow: { query: byId("aligned-elbow-query"), reference: byId("aligned-elbow-reference"),
          difference: byId("aligned-elbow-difference"), reason: byId("aligned-elbow-reason") },
        lead_knee: { query: byId("aligned-knee-query"), reference: byId("aligned-knee-reference"),
          difference: byId("aligned-knee-difference"), reason: byId("aligned-knee-reason") },
        trunk_tilt: { query: byId("aligned-trunk-query"), reference: byId("aligned-trunk-reference"),
          difference: byId("aligned-trunk-difference"), reason: byId("aligned-trunk-reason") }
      }
    });
    templateView = global.PitchTemplateDifferences?.mount({
      panel: byId("template-differences"), picker: byId("template-select"), prompt: byId("template-prompt"),
      header: byId("template-header"), note: byId("template-note"), list: byId("template-list")
    }, {
      createElement: tag => document.createElement(tag),
      // 12/15 demo scope: choose a template for the synced view; difference cards stay off.
      showDifferences: false,
      onSelect: id => {
        templatePitcher = id;
        // The previous template's card and ranges never outlive the choice, even if the refetch fails.
        setMomentRanges(null);
        byId("template-loading").textContent = "正在載入範本，約需數秒…";
        byId("template-loading").hidden = !id;
        if (pollTimer) clearTimeout(pollTimer);
        pollJob();
      },
      onJump: (queryFrame, referenceFrame) => {
        if (alignedComparison?.jumpTo(queryFrame, referenceFrame)) {
          byId("aligned-comparison").scrollIntoView({ block: "start" });
        }
      }
    }) || null;
    byId("upload-form").addEventListener("submit", startJob);
    document.addEventListener("keydown", alignedKeys);
    byId("moment-advice-button").addEventListener("click", showMomentCard);
    byId("video-file").addEventListener("change", event => chooseFile(event.target.files[0]));
    byId("retry-status").addEventListener("click", () => { setError(""); pollJob(); });
    byId("load-saved-jobs").addEventListener("click", loadSavedJobs);
    byId("open-saved-job").addEventListener("click", openSavedJob);
    const drop = byId("file-drop");
    drop.addEventListener("keydown", event => {
      if ((event.key === "Enter" || event.key === " ") && !byId("video-file").disabled) {
        event.preventDefault(); byId("video-file").click();
      }
    });
    ["dragenter", "dragover"].forEach(type => drop.addEventListener(type, event => { event.preventDefault(); if (!byId("video-file").disabled) drop.classList.add("drag-over"); }));
    ["dragleave", "drop"].forEach(type => drop.addEventListener(type, event => { event.preventDefault(); drop.classList.remove("drag-over"); }));
    drop.addEventListener("drop", event => chooseFile(event.dataTransfer.files[0]));
    window.addEventListener("beforeunload", () => { if (previewUrl) URL.revokeObjectURL(previewUrl); });
    try {
      config = await jsonResponse(await fetch("/api/config", { cache: "no-store" }));
      if (!config.reference_version || !Array.isArray(config.roster)) throw new Error("固定參考版本資料不完整。");
      byId("reference-version").textContent = config.reference_version;
      const list = byId("config-limitations");
      (Array.isArray(config.limitations) ? config.limitations : []).filter(value => typeof value === "string").forEach(value => list.append(element("li", value)));
      list.hidden = list.childElementCount === 0;
      setLocked(false);
    } catch (error) {
      config = null;
      byId("reference-version").textContent = "參考版本無法讀取";
      byId("stage-label").textContent = "請先確認本機參考版本";
      byId("job-detail").textContent = "固定版本可讀取後，才能開始新的分析工作。";
      setError(error.message); setLocked(false);
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initialize);
  else initialize();
})(typeof globalThis !== "undefined" ? globalThis : this);
