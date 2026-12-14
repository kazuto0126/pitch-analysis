(function (global) {
  "use strict";

  // Draws the user's skeleton (white) and the template's ghost skeleton (green) over the
  // user's video for the current aligned pair. The server already moved the template onto
  // the user's hips and torso size; this only maps video pixels to the on-screen box.
  const JOINTS = new Set(["LEFT_SHOULDER", "RIGHT_SHOULDER", "LEFT_ELBOW", "RIGHT_ELBOW", "LEFT_WRIST",
    "RIGHT_WRIST", "LEFT_HIP", "RIGHT_HIP", "LEFT_KNEE", "RIGHT_KNEE", "LEFT_ANKLE", "RIGHT_ANKLE"]);
  // The user's white lines get a dark outline so they stay visible on light uniforms.
  const STYLES = [["template", "rgba(92, 230, 150, 0.9)", 6], ["query", "rgba(20, 32, 26, 0.75)", 6],
    ["query", "rgba(255, 255, 255, 0.95)", 3]];

  function validPoints(points) {
    return points && typeof points === "object" && !Array.isArray(points) && Object.entries(points).every(
      ([name, xy]) => JOINTS.has(name) && Array.isArray(xy) && xy.length === 2 && xy.every(Number.isFinite));
  }

  function readOverlay(value, pairs) {
    if (value?.schema_version !== "skeleton-overlay-v1" || value.used_in_distance !== false ||
        value.coordinate_space !== "query_image_pixels_xy" || !Array.isArray(value.bones) ||
        !Array.isArray(value.pairs) || !Array.isArray(pairs) || value.pairs.length !== pairs.length) return null;
    const bonesOk = value.bones.every(bone => Array.isArray(bone) && bone.length === 2 && bone.every(name => JOINTS.has(name)));
    const pairsOk = value.pairs.every((entry, index) => entry?.query_frame === pairs[index][0] &&
      entry.reference_frame === pairs[index][1] && validPoints(entry.query) &&
      (entry.template === null || validPoints(entry.template)));
    return bonesOk && pairsOk ? { bones: value.bones, pairs: value.pairs } : null;
  }

  // Same geometry as CSS object-fit: contain.
  function fit(videoWidth, videoHeight, boxWidth, boxHeight) {
    if (!(videoWidth > 0 && videoHeight > 0 && boxWidth > 0 && boxHeight > 0)) return null;
    const scale = Math.min(boxWidth / videoWidth, boxHeight / videoHeight);
    return { scale, x: (boxWidth - videoWidth * scale) / 2, y: (boxHeight - videoHeight * scale) / 2 };
  }

  function segments(entry, bones, view) {
    const lines = points => !points ? [] : bones.filter(([a, b]) => points[a] && points[b]).map(([a, b]) =>
      [points[a][0], points[a][1], points[b][0], points[b][1]].map((value, i) =>
        value * view.scale + (i % 2 === 0 ? view.x : view.y)));
    return { query: lines(entry?.query), template: lines(entry?.template) };
  }

  function mount({ canvas, video, toggle, devicePixelRatio = global.devicePixelRatio || 1 }) {
    const context = canvas.getContext("2d");
    let entry = null, bones = [];

    function draw() {
      const width = Math.round(canvas.clientWidth * devicePixelRatio);
      const height = Math.round(canvas.clientHeight * devicePixelRatio);
      if (canvas.width !== width) canvas.width = width;
      if (canvas.height !== height) canvas.height = height;
      context.clearRect(0, 0, canvas.width, canvas.height);
      const view = fit(video.videoWidth, video.videoHeight, canvas.width, canvas.height);
      if (!entry || !view || (toggle && !toggle.checked)) return;
      const lines = segments(entry, bones, view);
      for (const [kind, color, lineWidth] of STYLES) {
        if (!lines[kind].length) continue;
        context.beginPath();
        for (const [x1, y1, x2, y2] of lines[kind]) { context.moveTo(x1, y1); context.lineTo(x2, y2); }
        context.strokeStyle = color;
        context.lineWidth = lineWidth * devicePixelRatio;
        context.lineCap = "round";
        context.stroke();
      }
    }

    toggle?.addEventListener("change", draw);
    video.addEventListener?.("loadedmetadata", draw);
    global.addEventListener?.("resize", draw);
    return {
      show(next, nextBones) { entry = next || null; bones = nextBones || []; draw(); },
      clear() { entry = null; draw(); },
    };
  }

  const api = { readOverlay, fit, segments, mount };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.PitchGhostOverlay = api;
})(typeof window !== "undefined" ? window : globalThis);
