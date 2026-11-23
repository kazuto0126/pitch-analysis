(function (global) {
  "use strict";

  // Display-only "where you differ from your chosen template" cards. Wording describes
  // differences only; it never judges quality, injury risk or what the user must change.
  const MEASURES = ["shoulder_tilt", "elbow_height"];
  const DIRECTIONS = ["above", "below"];
  const REASONS = {
    insufficient_aligned_balls: "範本有效球少於 2 球，無法判定。",
    pitcher_not_compared: "此投手沒有完整比較結果，無法判定。",
    no_judgeable_frames: "可判定的影格不足（骨架點缺漏或在畫面外），無法判定。",
    unknown_or_other_side_pitcher: "只能選擇同慣用手的投手。",
    evidence_mismatch: "保存的證據無法核對，無法判定。"
  };
  const PHRASES = {
    shoulder_tilt: { above: "你的投球側肩膀比範本低約", below: "你的投球側肩膀比範本高約" },
    elbow_height: { above: "你的手肘比範本高約", below: "你的手肘比範本低約" }
  };
  const finite = value => Number.isFinite(value);
  const frame = value => Number.isSafeInteger(value) && value >= 0;
  const text = value => typeof value === "string" && value.trim() !== "";

  function signed(value) {
    const rounded = Math.round(value);
    if (rounded === 0) return "0°";
    return `${rounded > 0 ? "+" : "−"}${Math.abs(rounded)}°`;
  }

  function validSegment(item) {
    return item && MEASURES.includes(item.measure) && DIRECTIONS.includes(item.direction) &&
      ["start_query_frame", "end_query_frame", "representative_query_frame", "representative_reference_frame"]
        .every(key => frame(item[key])) &&
      item.start_query_frame <= item.representative_query_frame &&
      item.representative_query_frame <= item.end_query_frame &&
      ["query_deg", "reference_min_deg", "reference_max_deg"].every(key => finite(item[key])) &&
      item.reference_min_deg <= item.reference_max_deg && finite(item.excess_deg) && item.excess_deg > 0;
  }

  function readTemplateDifferences(value) {
    if (value?.schema_version !== "template-differences-v1" || !text(value.pitcher_id)) return null;
    if (value.status === "unavailable") return Object.hasOwn(REASONS, value.reason) ? value : null;
    if (value.status !== "ready" || value.used_in_distance !== false || value.pointwise_reliability !== "unknown" ||
        !text(value.pitcher_name) || !Number.isSafeInteger(value.reference_ball_count) ||
        value.reference_ball_count < 2 || !Number.isSafeInteger(value.judged_frame_count) ||
        value.judged_frame_count < 0 || !Array.isArray(value.segments) || value.segments.length > 3 ||
        !value.segments.every(validSegment)) return null;
    return value;
  }

  const describeSegment = item => `${PHRASES[item.measure][item.direction]} ${Math.round(item.excess_deg)}°`;
  const rangeText = item =>
    `（範本此時為 ${signed(item.reference_min_deg)} 至 ${signed(item.reference_max_deg)}，你為 ${signed(item.query_deg)}）`;
  const headerText = value =>
    `與 ${value.pitcher_name} 的主要差異（範本 ${value.reference_ball_count} 球，樣本少，僅供參考）`;
  // Interim reminder until centered-rear recordings exist (view_mismatch_proposal_20261123).
  const noteText = value =>
    "只適用於站在投手正後方拍攝的影片；斜後方拍攝時，差異可能來自鏡位而非動作。" +
    `二維模型投影，逐點可靠性未知；範本範圍來自 ${value.reference_ball_count} 球。不是投球好壞或傷害判斷。`;
  const emptyText = value =>
    `在可判定的 ${value.judged_frame_count} 格中，兩個部位都落在範本各球的範圍內。`;
  const promptText = () => "請選擇範本選手以查看差異。";
  const reasonText = reason => REASONS[reason] || REASONS.evidence_mismatch;

  function createRequestGate() {
    let latest = 0;
    return { next: () => ++latest, current: token => token === latest };
  }

  function mount({ panel, picker, prompt, header, note, list },
    { onSelect, onJump, createElement, showDifferences = true }) {
    // showDifferences=false keeps only the template picker: the cards' image-horizontal
    // measures flip when the trunk bends (follow-through), so the 12/15 demo hides them.
    const make = createElement || (tag => global.document.createElement(tag));

    picker.addEventListener("change", () => onSelect(picker.value || null));

    function setOptions(pitchers, side, selected) {
      const placeholder = make("option");
      placeholder.value = "";
      placeholder.textContent = "選擇範本選手…";
      const options = [placeholder];
      for (const row of Array.isArray(pitchers) ? pitchers : []) {
        if (row?.throwing_side !== side || !text(row.pitcher_id)) continue;
        const option = make("option");
        option.value = row.pitcher_id;
        option.disabled = row.status !== "compared";
        option.textContent = option.disabled ? `${row.display_name}（無完整比較結果）` : row.display_name;
        options.push(option);
      }
      picker.replaceChildren(...options);
      picker.value = selected || "";
    }

    function show(message) {
      prompt.textContent = message;
      prompt.hidden = !message;
    }

    function render(raw) {
      header.textContent = "";
      note.textContent = "";
      list.replaceChildren();
      if (raw === null || raw === undefined) {
        show(showDifferences ? promptText() : "請選擇範本選手，下方「同步動作對照」會改用這位投手並排比較。");
        return;
      }
      const value = readTemplateDifferences(raw);
      if (!value) { show(reasonText("evidence_mismatch")); return; }
      if (value.status === "unavailable") { show(reasonText(value.reason)); return; }
      if (!showDifferences) {
        show(`已選範本：${value.pitcher_name}。請在下方「同步動作對照」並排比較。`);
        return;
      }
      if (value.judged_frame_count === 0) { show(reasonText("no_judgeable_frames")); return; }
      header.textContent = headerText(value);
      note.textContent = noteText(value);
      show(value.segments.length ? "" : emptyText(value));
      value.segments.forEach((item, index) => {
        const card = make("li");
        const title = make("p");
        title.textContent = `${index + 1}. ${describeSegment(item)}`;
        const range = make("p");
        range.textContent = rangeText(item);
        const frames = make("p");
        frames.textContent = `你 第 ${item.representative_query_frame} 格 · 範本 第 ${item.representative_reference_frame} 格`;
        const button = make("button");
        button.type = "button";
        button.textContent = "跳到這一刻";
        button.addEventListener("click", () =>
          onJump(item.representative_query_frame, item.representative_reference_frame));
        card.append(title, range, frames, button);
        list.append(card);
      });
    }

    function reset() {
      picker.replaceChildren();
      render(null);
      panel.hidden = true;
    }

    return { setOptions, render, reset };
  }

  const api = { mount, readTemplateDifferences, describeSegment, rangeText, headerText, noteText, emptyText,
    promptText, reasonText, createRequestGate };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.PitchTemplateDifferences = api;
})(typeof window !== "undefined" ? window : globalThis);
