(function (global) {
  "use strict";

  const frames = typeof module !== "undefined" && module.exports
    ? require("../review_assets/native_motion_viewer.js") : global.NativeMotionViewer;
  const finiteNonnegative = value => Number.isFinite(value) && value >= 0;
  const nonempty = value => typeof value === "string" && value.trim() !== "";
  const angleKinds = [["throwing_elbow", "投球側肘角"], ["lead_knee", "前導膝角"], ["trunk_tilt", "軀幹側傾"]];
  const angleReasons = { missing_coordinates: "缺少座標", outside_source_image: "關節在畫面外",
    degenerate_geometry: "點位重合，無法計算" };
  const validAngle = value => Number.isFinite(value) && value >= 0 && value <= 180;
  // Trunk tilt is signed toward the throwing side, so its values and differences have wider ranges.
  const validTilt = value => Number.isFinite(value) && value >= -180 && value <= 180;
  const validTiltDifference = value => Number.isFinite(value) && value >= 0 && value <= 360;

  function readAngleEvidence(value, pairs) {
    if (value?.schema_version !== "aligned-model-xy-angles-v1" ||
        value.coordinate_space !== "original_image_pixels_xy" || value.pointwise_reliability !== "unknown" ||
        value.used_in_distance !== false || !Array.isArray(value.measurements) ||
        value.measurements.length !== pairs.length) return null;
    const valid = value.measurements.every((row, index) => {
      if (row?.query_frame !== pairs[index][0] || row.reference_frame !== pairs[index][1]) return false;
      return angleKinds.every(([name]) => {
        const joint = row[name];
        const tilt = name === "trunk_tilt";
        const value = tilt ? validTilt : validAngle, gap = tilt ? validTiltDifference : validAngle;
        if (!joint || !["query", "reference"].every(side => {
          const status = joint[`${side}_status`], angle = joint[`${side}_deg`];
          return status === "calculated_from_model_xy" ? value(angle)
            : Object.hasOwn(angleReasons, status) && angle === null;
        })) return false;
        const q = joint.query_deg, r = joint.reference_deg, difference = joint.difference_deg;
        if (q === null || r === null) return difference === null;
        // This only checks floating-point arithmetic consistency; it is not a quality gate.
        return gap(difference) && Math.abs(difference - Math.abs(q - r)) <=
          8 * Number.EPSILON * Math.max(1, Math.abs(q), Math.abs(r));
      });
    });
    return valid ? value.measurements : null;
  }

  function formatAngle(value) { return validAngle(value) ? `${value.toFixed(1)}°` : "—"; }

  function formatTilt(value) {
    if (!validTilt(value)) return "—";
    const size = Math.abs(value).toFixed(1);
    return Number(size) === 0 ? `直立 ${size}°` : `${value > 0 ? "投球手側" : "手套側"} ${size}°`;
  }

  function formatCell(name, side, value) {
    if (name !== "trunk_tilt") return formatAngle(value);
    if (side !== "difference") return formatTilt(value);
    return validTiltDifference(value) ? `${value.toFixed(1)}°` : "—";
  }

  function readClip(clip, url) {
    if (clip?.url !== url || typeof clip.fps_fraction !== "string" ||
        !/^[1-9]\d*(?:\/[1-9]\d*)?$/.test(clip.fps_fraction) ||
        !Number.isSafeInteger(clip.frame_count) || clip.frame_count < 1 ||
        !finiteNonnegative(clip.start_seconds)) return null;
    const [numerator, denominator = 1] = clip.fps_fraction.split("/").map(Number);
    if (!Number.isSafeInteger(numerator) || !Number.isSafeInteger(denominator)) return null;
    return { url, count: clip.frame_count, fps: numerator / denominator, start: clip.start_seconds };
  }

  function readComparison(value, jobId) {
    if (!value || typeof jobId !== "string" || !/^[a-f0-9]{32}$/.test(jobId) ||
        !nonempty(value.pitcher_name) || !nonempty(value.pitch_id) ||
        !finiteNonnegative(value.pitcher_distance) || !finiteNonnegative(value.clip_distance)) return null;
    const template = value.selection === "template";
    if (template && !nonempty(value.pitcher_id)) return null;
    // A chosen template serves its own reference ball; the closest view keeps the plain URL.
    const referenceUrl = `/media/${jobId}/reference.mp4` +
      (template ? `?template=${encodeURIComponent(value.pitcher_id)}` : "");
    const clips = [readClip(value.query, `/media/${jobId}/source.mp4`), readClip(value.reference, referenceUrl)];
    const pairs = value.frame_pairs;
    if (clips.some(clip => !clip) || !Array.isArray(pairs) || !pairs.length) return null;
    const valid = pairs.every((pair, index) => Array.isArray(pair) && pair.length === 2 &&
      pair.every((frame, side) => Number.isSafeInteger(frame) && frame >= 0 && frame < clips[side].count &&
        (!index || frame >= pairs[index - 1][side])));
    return valid ? { clips, pairs, angles: readAngleEvidence(value.angle_evidence, pairs) } : null;
  }

  function seekTime(clip, frame) {
    return clip.start + frames.seekTimeForFrame(frame, clip.fps, clip.count);
  }

  function mount({ panel, link, selection, pitcher, queryFrame, referenceFrame, query, reference,
    seek, step, play, prev, next, status, angleStatus = null, angleRows = null, onMove = null, ghost = null }) {
    const videos = [query, reference];
    let dispose = null, jump = null, current = null, notified;

    // Report the current pair only when it changes; null when evidence is cleared.
    function setCurrent(pair) {
      current = pair ? [pair[0], pair[1]] : null;
      const key = current ? current.join(":") : null;
      if (key === notified) return;
      notified = key;
      onMove?.(current ? [...current] : null);
    }

    function drawAngles(angles, index, pairs) {
      if (angleStatus) angleStatus.textContent = angles
        ? `本次第 ${pairs[index][0]} 格 · 參考第 ${pairs[index][1]} 格`
        : "這份結果未提供可核對的角度資料。";
      angleKinds.forEach(([name, label]) => {
        const cells = angleRows?.[name];
        if (!cells) return;
        const joint = angles?.[index][name];
        for (const side of ["query", "reference", "difference"]) {
          if (cells[side]) cells[side].textContent = formatCell(name, side, joint?.[`${side}_deg`]);
        }
        if (cells.reason) {
          const reasons = joint ? [["query", "本次"], ["reference", "參考"]]
            .filter(([side]) => joint[`${side}_status`] !== "calculated_from_model_xy")
            .map(([side, title]) => `${title}：${angleReasons[joint[`${side}_status`]]}`) : [];
          cells.reason.textContent = reasons.length ? `${label}－${reasons.join("；")}` : "";
          cells.reason.hidden = reasons.length === 0;
        }
      });
    }

    function connect(value, jobId) {
      dispose?.();
      dispose = null;
      jump = null;
      setCurrent(null);
      drawAngles(null);
      ghost?.view.clear();
      const comparison = readComparison(value, jobId);
      panel.hidden = link.hidden = !comparison;
      if (!comparison) return;

      pitcher.textContent = value.pitcher_name;
      selection.textContent = value.selection === "template"
        ? `使用者選定範本 · 參考球 ${value.pitch_id}，單球距離 ${value.clip_distance.toFixed(4)}`
        : `同側投手工程距離最小 · ${value.pitcher_distance.toFixed(4)} · 參考球 ${value.pitch_id}，單球距離 ${value.clip_distance.toFixed(4)}`;
      const { clips, pairs, angles } = comparison;
      // Optional display-only ghost skeleton; a missing or invalid overlay just draws nothing.
      const overlay = ghost ? ghost.read(value.skeleton_overlay, pairs) : null;
      const events = new AbortController();
      const options = { signal: events.signal };
      const last = pairs.length - 1;
      let target = 0, timer = null, playing = false, failure = "";
      const matches = (video, side) => video.readyState >= 2 && !video.seeking &&
        Math.abs(video.currentTime - seekTime(clips[side], pairs[target][side])) < 0.0005;
      const ready = () => !failure && videos.every(video => video.readyState >= 1);

      function stop() {
        clearTimeout(timer);
        timer = null;
        playing = false;
      }

      function draw() {
        const available = ready();
        const settled = available && videos.every(matches);
        play.disabled = !available || last === 0;
        seek.disabled = !available;
        prev.disabled = !available || target === 0;
        next.disabled = !available || target === last;
        play.textContent = playing ? "暫停" : "同步慢放";
        seek.value = String(target);
        step.textContent = `第 ${target + 1} 組／共 ${pairs.length} 組`;
        seek.setAttribute("aria-valuetext", step.textContent);
        queryFrame.textContent = `原片第 ${pairs[target][0]} 格`;
        referenceFrame.textContent = `原片第 ${pairs[target][1]} 格`;
        drawAngles(angles, target, pairs);
        ghost?.view.show(overlay?.pairs[target], overlay?.bones);
        setCurrent(pairs[target]);
        const message = failure || (!available ? "正在載入兩支影片" :
          !settled ? "正在定位配對影格" : playing ? "沿對齊影格慢放中" : "已定位這組配對影格");
        if (status.textContent !== message) status.textContent = message;
        if (playing && settled && timer === null) {
          timer = setTimeout(() => {
            timer = null;
            move(target + 1);
          }, 90);
        }
      }

      function move(index) {
        if (!ready() || !Number.isInteger(index)) return;
        target = Math.max(0, Math.min(last, index));
        if (target === last) stop();
        videos.forEach((video, side) => {
          const time = seekTime(clips[side], pairs[target][side]);
          if (Math.abs(video.currentTime - time) >= 0.0005) video.currentTime = time;
        });
        draw();
      }

      function manualMove(index) { stop(); move(index); }

      jump = (queryIndex, referenceIndex) => {
        const index = pairs.findIndex(([q, r]) => q === queryIndex && r === referenceIndex);
        if (index < 0) return false;
        stop();
        target = index;
        if (ready()) move(index); else draw();
        return true;
      };

      function fail(message) {
        failure = message;
        stop();
        draw();
      }

      seek.max = String(last);
      play.addEventListener("click", () => {
        if (!ready()) return;
        if (playing) { stop(); draw(); return; }
        playing = true;
        move(target === last ? 0 : target);
      }, options);
      prev.addEventListener("click", () => manualMove(target - 1), options);
      next.addEventListener("click", () => manualMove(target + 1), options);
      seek.addEventListener("input", () => manualMove(Number(seek.value)), options);
      videos.forEach((video, side) => {
        video.addEventListener("loadedmetadata", () => {
          const end = seekTime(clips[side], pairs[last][side]);
          if (!Number.isFinite(video.duration) || video.duration <= end) {
            fail("影片時間軸與保存的配對不符");
          } else if (ready()) move(target);
        }, options);
        video.addEventListener("error", () => fail("無法載入配對影片，請重新開啟工作"), options);
        for (const event of ["seeked", "loadeddata"]) video.addEventListener(event, draw, options);
        video.src = clips[side].url;
        video.load();
      });
      draw();

      dispose = () => {
        events.abort();
        stop();
        videos.forEach(video => {
          video.pause();
          video.removeAttribute("src");
          video.load();
        });
      };
    }

    return { connect, jumpTo: (queryIndex, referenceIndex) => Boolean(jump?.(queryIndex, referenceIndex)),
      currentPair: () => (current ? [...current] : null) };
  }

  const api = { mount, readComparison, seekTime, readAngleEvidence, formatAngle };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.PitchAlignedComparison = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
