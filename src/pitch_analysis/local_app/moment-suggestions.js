(function (global) {
  "use strict";

  // Display-only practice directions for a user-picked aligned pair. They compare two model-XY
  // joint angles and the signed trunk tilt with the chosen template's own per-ball range; never
  // a judgement of quality.
  const ADVICE_EXCESS_DEG = 10;
  const KINDS = [["throwing_elbow", "投球側肘角"], ["lead_knee", "前導膝角"], ["trunk_tilt", "軀幹側傾"]];
  const PROMPT = "請先在上方選擇範本選手，才能看這一刻的建議。";
  const NO_RANGES = "這個範本目前沒有可比較的角度資料。";
  // 12/14: every row gives a direction (user decision). Moments where the throwing arm points
  // toward the camera are flagged by the server and answered with "try a nearby pair" instead.
  const WORDS = {
    throwing_elbow: {
      above: ["你的手肘比範本伸得更直約 N°。", "可以試試看：這個時刻手肘保留多一點彎曲，對照範本畫面練習。"],
      below: ["你的手肘比範本彎得更多約 N°。", "可以試試看：這個時刻手臂再往外伸展一點，對照範本畫面練習。"],
    },
    trunk_tilt: {
      above: ["你的上半身比範本更往投球手那側倒約 N°。", "可以試試看：這個時刻上半身少往投球手那側倒一點，對照範本畫面練習。"],
      below: ["你的上半身比範本更往手套那側倒約 N°。", "可以試試看：這個時刻上半身少往手套那側倒一點，對照範本畫面練習。"],
    },
    lead_knee: {
      above: ["你的前腳膝蓋比範本更直約 N°。", "可以試試看：這個時刻前腳膝蓋保留多一點彎曲，對照範本畫面練習。"],
      below: ["你的前腳膝蓋比範本彎得更多約 N°。", "可以試試看：這個時刻前腳撐得更穩、更直一點，對照範本畫面練習。"],
    },
  };
  const UNAVAILABLE = {
    template_insufficient: "範本這一刻資料不足（少於 2 顆球），無法比較。",
    query_missing: "本次這一刻缺少座標，無法比較。",
    query_outside: "本次這一刻關節在畫面外，無法比較。",
    query_arm_camera: "這一刻你的手臂朝向鏡頭，畫面量不到肘角；拖到前後幾組再按一次。",
    template_arm_camera: "範本這一刻手臂朝向鏡頭，畫面量不到肘角；拖到前後幾組再按一次。",
  };
  const jointAngle = value => Number.isFinite(value) && value >= 0 && value <= 180;
  const signedTilt = value => Number.isFinite(value) && value >= -180 && value <= 180;

  function validJoint(entry, kind) {
    if (!entry || typeof entry !== "object" || !Number.isSafeInteger(entry.ball_count) || entry.ball_count < 0) return false;
    if (kind === "throwing_elbow" && (![true, false, null].includes(entry.query_arm_toward_camera) ||
        !Number.isSafeInteger(entry.toward_camera_ball_count) || entry.toward_camera_ball_count < 0)) return false;
    const angle = kind === "trunk_tilt" ? signedTilt : jointAngle;
    if (entry.query_deg !== null && !angle(entry.query_deg)) return false;
    if (entry.query_status === "calculated_from_model_xy" ? entry.query_deg === null : entry.query_deg !== null) return false;
    if (entry.low_deg === null || entry.high_deg === null) return entry.low_deg === entry.high_deg;
    return angle(entry.low_deg) && angle(entry.high_deg) && entry.low_deg <= entry.high_deg;
  }

  function readAngleRanges(value) {
    if (value?.schema_version !== "template-angle-ranges-v2" || value.used_in_distance !== false ||
        !value.frames || typeof value.frames !== "object") return null;
    const ok = Object.entries(value.frames).every(([key, row]) => /^\d+$/.test(key) &&
      KINDS.every(([kind]) => validJoint(row?.[kind], kind)));
    return ok ? value : null;
  }

  function judge(entry, kind = "lead_knee") {
    if (kind === "throwing_elbow" && entry?.query_arm_toward_camera === true)
      return { state: "unavailable", reason: "query_arm_camera" };
    if (kind === "throwing_elbow" && entry && entry.ball_count < 2 && entry.toward_camera_ball_count > 0)
      return { state: "unavailable", reason: "template_arm_camera" };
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
    if (verdict.state === "inside") return { comparison: "在範本的正常範圍內。", practice: null };
    if (verdict.state !== "outside") return { comparison: UNAVAILABLE[verdict.reason], practice: null };
    const [comparison, practice] = WORDS[kind][verdict.direction];
    return { comparison: comparison.replace("N", String(Math.round(verdict.excess))), practice };
  }

  // Trunk tilt is signed toward the throwing side; show the side in words instead of a sign.
  function tiltText(value, digits) {
    const size = Math.abs(value).toFixed(digits);
    if (Number(size) === 0) return `直立 ${size}°`;
    return `${value > 0 ? "投球手側" : "手套側"} ${size}°`;
  }

  function cardModel(ranges, pair) {
    const row = ranges?.frames?.[String(pair[0])];
    return {
      title: `這一刻的比較（本次第 ${pair[0]} 格 · 範本第 ${pair[1]} 格）`,
      rows: KINDS.map(([kind, label]) => {
        const entry = row?.[kind];
        const enough = entry && entry.ball_count >= 2 && entry.low_deg !== null;
        const tilt = kind === "trunk_tilt";
        const hasQuery = entry && entry.query_deg !== null;
        return {
          label,
          queryText: !hasQuery ? "你 —" : tilt ? `你 ${tiltText(entry.query_deg, 1)}` : `你 ${entry.query_deg.toFixed(1)}°`,
          rangeText: !enough ? "範本這一刻：—" : tilt
            ? `範本 ${entry.ball_count} 球在這一刻：${tiltText(entry.low_deg, 0)} 到 ${tiltText(entry.high_deg, 0)}`
            : `範本 ${entry.ball_count} 球在這一刻：${Math.round(entry.low_deg)}–${Math.round(entry.high_deg)}°`,
          ...describe(kind, judge(entry, kind)),
        };
      }),
    };
  }

  const api = { ADVICE_EXCESS_DEG, PROMPT, NO_RANGES, UNAVAILABLE, readAngleRanges, judge, describe, cardModel };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.PitchMomentSuggestions = api;
})(typeof window !== "undefined" ? window : globalThis);
