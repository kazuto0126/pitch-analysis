(function (global) {
  "use strict";

  const GROUPS = [
    ["shoulder", "肩"], ["elbow", "肘"], ["wrist", "腕"],
    ["hip", "髖"], ["knee", "膝"], ["ankle", "踝"]
  ];
  const REASONS = {
    probe_failed: "無法讀取影片格式，檔案可能損壞或不是有效 MP4",
    motion_completeness_unresolved: "投球動作完整性尚未確認",
    reference_bank_not_released: "參考版本尚未發布",
    insufficient_group_coverage: "可用關節組覆蓋不足",
    incomplete_reference_coverage: "同側參考資料不足",
    multiple_activity_windows: "偵測到多段活動，無法確認單一投球窗口",
    no_single_automatic_activity_window: "尚未取得唯一動作窗口",
    throwing_side_unresolved: "無法確定投球側",
    terminal_track_break: "投手追蹤中斷",
    subject_selection_ambiguous: "無法唯一選定投手",
    automatic_query_failed: "全自動處理未完成",
    query_distance_preparation_failed: "比較資料準備未完成"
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
        hasResult: applicable && row && formatDistance(row.distance) !== "—"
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
      awaiting_similarity_implementation: "動作證據已產生", processing: "正在處理影片"
    };
    return labels[stage] || "正在處理影片";
  }
  function reasonLabel(value) { return REASONS[value] || value; }

  const api = { formatDistance, knownSide, sideLabel, safeCount, evidenceUrl, formatElapsed, referenceRows, stageLabel, reasonLabel };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.PitchLocalUI = api;
  if (typeof document === "undefined") return;

  const byId = id => document.getElementById(id);
  let config = null, selectedFile = null, previewUrl = null, activeJob = null, pollTimer = null;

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
  function renderRows(result) {
    const body = byId("reference-rows");
    body.replaceChildren();
    if (!config) return;
    const rows = referenceRows(config.roster, result && result.pitchers, result && result.throwing_side);
    rows.forEach(row => {
      const tr = element("tr", undefined, row.applicable ? "" : "muted-row");
      tr.append(element("td", row.name), element("td", sideLabel(row.side)));
      const state = element("td");
      state.append(element("span", row.applicability === "同側比較" ? (row.hasResult ? "距離已產生" : "證據不足") : row.applicability, "table-status"));
      tr.append(state, element("td", row.distance, "numeric distance-value"),
        element("td", row.applicable ? `${row.valid === null ? "—" : row.valid} / ${row.total === null ? "—" : row.total} 球` : "—", "numeric"));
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
    pill.textContent = ({ queued: "等待處理", running: "處理中", completed: "處理完成", failed: "工作失敗" })[status] || "狀態未知";
    pill.className = `status-pill ${running ? "running" : status === "failed" ? "failed" : "completed"}`;
    byId("activity-track").className = `activity-track ${running ? "active" : status === "completed" ? "done" : ""}`;
    byId("elapsed-time").textContent = formatElapsed(job.elapsed_seconds);
    byId("stage-label").textContent = status === "queued" ? stageLabel("queued") : running ? stageLabel(job.stage) : status === "failed" ? "工作未完成" : "處理結果可供檢視";
    const result = job.result;
    const messages = {
      initial_distances_prepared: "工程距離已產生。動作完整性尚未確認，產品排名保持關閉。",
      insufficient_evidence: "目前證據不足，尚無完整的比較結果。可觀看影片與可用的骨架證據。",
      unsupported_input: "這支影片不符合目前支援條件，請依下方原因檢查影片。",
      failed: "分析未完成，請查看下方原因。",
      motion_prepared: "動作證據已產生，尚未取得完整比較結果。"
    };
    const error = job.error && (typeof job.error === "string" ? job.error : job.error.message);
    byId("job-detail").textContent = error || (running ? "這個工作正在本機執行。請等待處理結果。" : result ? (messages[result.pipeline_status] || "已保留處理結果與資料限制。") : "工作已停止，尚未產生比較結果。");
    const reasons = [...(Array.isArray(job.reason_codes) ? job.reason_codes : []), ...((result && Array.isArray(result.release_blockers)) ? result.release_blockers : [])];
    const inputOrJobFailed = status === "failed" || (result && ["failed", "unsupported_input"].includes(result.pipeline_status));
    renderReasons(inputOrJobFailed ? reasons.filter(reason => !["motion_completeness_unresolved", "reference_bank_not_released"].includes(reason)) : reasons);
    byId("retry-status").hidden = true;
    setLocked(running);
    if (result) {
      byId("query-side").textContent = knownSide(result.throwing_side) ? `本次影片：${sideLabel(result.throwing_side)}` : "投球側尚未判定";
      byId("result-summary").textContent = result.numerical_coverage_status === "compared" ? "三位同側投手已有工程距離，以下依固定名單顯示。完整性仍未確認，結果尚未通過產品驗收。" : "以下保留六位參考投手的適用狀態與可用資料；缺少證據的距離保持空白。";
      renderRows(result);
      const evidence = result.evidence || {};
      const sourceUrl = evidenceUrl(evidence.source_url), overlayUrl = evidenceUrl(evidence.overlay_url);
      if (sourceUrl) setVideo("source-video", "source-placeholder", sourceUrl);
      setVideo("overlay-video", "overlay-placeholder", overlayUrl);
      if (!overlayUrl && !running) byId("overlay-placeholder-text").textContent = "這個工作目前沒有可觀看的 overlay";
    }
    return running;
  }
  async function jsonResponse(response) {
    let payload;
    try { payload = await response.json(); } catch (_) { throw new Error("本機服務未回傳可讀取的結果。"); }
    if (!response.ok) throw new Error(payload.error && (payload.error.message || payload.error) || "本機服務無法完成這項操作。");
    return payload;
  }
  async function pollJob() {
    if (!activeJob) return;
    if (pollTimer) clearTimeout(pollTimer);
    try {
      const job = await jsonResponse(await fetch(`/api/jobs/${encodeURIComponent(activeJob)}`, { cache: "no-store" }));
      if (renderJob(job)) pollTimer = setTimeout(pollJob, 1000);
    } catch (error) {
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
    pollTimer = null; activeJob = null;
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
    byId("elapsed-time").textContent = "—";
    byId("stage-label").textContent = "影片已選擇，準備開始";
    byId("activity-track").className = "activity-track";
    byId("job-detail").textContent = "按「開始處理」後，系統會建立新的分析工作。";
    byId("retry-status").hidden = true;
    renderReasons([]);
    byId("query-side").textContent = "投球側尚未判定";
    byId("result-summary").textContent = "開始處理後，系統會自動判定投球側與可用比較資料。";
    renderRows(null); setLocked(false);
  }
  async function loadSavedJobs() {
    const button = byId("load-saved-jobs"); button.disabled = true;
    const note = byId("saved-job-note"); note.hidden = false; note.textContent = "正在讀取本機已保存工作…";
    try {
      const payload = await jsonResponse(await fetch("/api/jobs", { cache: "no-store" }));
      const jobs = Array.isArray(payload.jobs) ? payload.jobs : [];
      const select = byId("saved-job-select"); select.replaceChildren();
      jobs.filter(job => typeof job.job_id === "string" && job.job_id).forEach(job => {
        const name = job.display_name || job.filename || "已保存工作";
        const side = knownSide(job.result?.throwing_side);
        const state = job.status === "running" || job.status === "queued" ? "處理中" : job.status === "failed" ? "未完成" : "已保存";
        const option = element("option", side ? `${name} · ${sideLabel(side)} · ${state}` : `${name} · ${state}`);
        option.value = job.job_id; select.append(option);
      });
      byId("saved-job-picker").hidden = select.childElementCount === 0;
      note.textContent = select.childElementCount ? "開啟已有結果，不會重新分析影片。" : "這次本機服務尚無已保存工作。";
    } catch (error) { note.textContent = error.message; }
    finally { button.disabled = false; }
  }
  function openSavedJob() {
    const id = byId("saved-job-select").value;
    if (!id) return;
    if (pollTimer) clearTimeout(pollTimer);
    activeJob = id; selectedFile = null;
    if (previewUrl) { URL.revokeObjectURL(previewUrl); previewUrl = null; }
    byId("video-file").value = "";
    byId("file-label").textContent = "選擇或拖入 MP4 影片";
    byId("file-detail").textContent = "固定後方視角 · 全身完整 · 正常速度";
    setVideo("source-video", "source-placeholder", null);
    setVideo("overlay-video", "overlay-placeholder", null);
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
      activeJob = job.job_id;
      if (typeof activeJob !== "string" || !activeJob) throw new Error("本機服務沒有提供工作識別資料。");
      await pollJob();
    } catch (error) {
      setError(error.message); setLocked(false);
      byId("job-status").textContent = "尚未開始"; byId("job-status").className = "status-pill neutral";
      byId("stage-label").textContent = "無法建立工作"; byId("activity-track").className = "activity-track";
      byId("job-detail").textContent = "請確認本機服務與影片，再重新開始。";
    }
  }
  async function initialize() {
    byId("upload-form").addEventListener("submit", startJob);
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
      renderRows(null); setLocked(false);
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
