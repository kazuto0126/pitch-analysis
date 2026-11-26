(function (global) {
  "use strict";

  // Display-only practice directions for a user-picked aligned pair. They compare two model-XY
  // joint angles with the chosen template's own per-ball range; never a judgement of quality.
  const ADVICE_EXCESS_DEG = 10;
  const KINDS = [["throwing_elbow", "投球側肘角"], ["lead_knee", "前導膝角"]];
  const CAVEAT = "這是和你選的範本比較，不是唯一正確的動作。二維畫面角度會受鏡頭角度影響；逐點可靠性未驗證。";
  const PROMPT = "請先在上方選擇範本選手，才能看這一刻的建議。";
  const NO_RANGES = "這個範本目前沒有可比較的角度資料。";
  // Rear-view 2D elbow angles collapse when the arm points toward the camera (11/26 check on
  // the demo clips), so the elbow row is reference-only; only the lead knee gets a direction.
  const ELBOW_NOTE = "從後方拍攝時，肘角容易因手臂朝向鏡頭而失真，僅供參考。";
  const WORDS = {
    lead_knee: {
      above: ["你的前腳膝蓋比範本更直約 N°。", "可以試試看：這個時刻前腳膝蓋保留多一點彎曲，對照範本畫面練習。"],
      below: ["你的前腳膝蓋比範本彎得更多約 N°。", "可以試試看：這個時刻前腳撐得更穩、更直一點，對照範本畫面練習。"],
    },
  };
  const UNAVAILABLE = {
    template_insufficient: "範本這一刻資料不足（少於 2 顆球），無法比較。",
    query_missing: "本次這一刻缺少座標，無法比較。",
    query_outside: "本次這一刻關節在畫面外，無法比較。",
  };
  const angle = value => Number.isFinite(value) && value >= 0 && value <= 180;

  function validJoint(entry) {
    if (!entry || typeof entry !== "object" || !Number.isSafeInteger(entry.ball_count) || entry.ball_count < 0) return false;
    if (entry.query_deg !== null && !angle(entry.query_deg)) return false;
    if (entry.query_status === "calculated_from_model_xy" ? entry.query_deg === null : entry.query_deg !== null) return false;
    if (entry.low_deg === null || entry.high_deg === null) return entry.low_deg === entry.high_deg;
    return angle(entry.low_deg) && angle(entry.high_deg) && entry.low_deg <= entry.high_deg;
  }

  function readAngleRanges(value) {
    if (value?.schema_version !== "template-angle-ranges-v1" || value.used_in_distance !== false ||
        !value.frames || typeof value.frames !== "object") return null;
    const ok = Object.entries(value.frames).every(([key, row]) => /^\d+$/.test(key) &&
      KINDS.every(([kind]) => validJoint(row?.[kind])));
    return ok ? value : null;
  }

  function judge(entry) {
    if (!entry || entry.ball_count < 2 || entry.low_deg === null || entry.high_deg === null)
      return { state: "unavailable", reason: "template_insufficient" };
    if (entry.query_deg === null)
      return { state: "unavailable", reason: entry.query_status === "outside_source_image" ? "query_outside" : "query_missing" };
    const value = entry.query_deg;
    const excess = value > entry.high_deg ? value - entry.high_deg : value < entry.low_deg ? entry.low_deg - value : 0;
    if (!(excess > ADVICE_EXCESS_DEG)) return { state: "inside" };
    return { state: "outside", direction: value > entry.high_deg ? "above" : "below", excess };
  }

  function describe(kind, verdict) {
    if (kind === "throwing_elbow") return { comparison: ELBOW_NOTE, practice: null };
    if (verdict.state === "inside") return { comparison: "在範本的正常範圍內。", practice: null };
    if (verdict.state !== "outside") return { comparison: UNAVAILABLE[verdict.reason], practice: null };
    const [comparison, practice] = WORDS[kind][verdict.direction];
    return { comparison: comparison.replace("N", String(Math.round(verdict.excess))), practice };
  }

  function cardModel(ranges, pair) {
    const row = ranges?.frames?.[String(pair[0])];
    return {
      title: `這一刻的比較（本次第 ${pair[0]} 格 · 範本第 ${pair[1]} 格）`,
      rows: KINDS.map(([kind, label]) => {
        const entry = row?.[kind];
        const enough = entry && entry.ball_count >= 2 && entry.low_deg !== null;
        return {
          label,
          queryText: `你 ${entry && entry.query_deg !== null ? entry.query_deg.toFixed(1) : "—"}°`.replace("—°", "—"),
          rangeText: enough
            ? `範本 ${entry.ball_count} 球在這一刻：${Math.round(entry.low_deg)}–${Math.round(entry.high_deg)}°`
            : "範本這一刻：—",
          ...describe(kind, judge(entry)),
        };
      }),
      caveat: CAVEAT,
    };
  }

  const api = { ADVICE_EXCESS_DEG, CAVEAT, PROMPT, NO_RANGES, ELBOW_NOTE, readAngleRanges, judge, describe, cardModel };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.PitchMomentSuggestions = api;
})(typeof window !== "undefined" ? window : globalThis);
