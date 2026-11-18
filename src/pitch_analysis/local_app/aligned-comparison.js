(function (global) {
  "use strict";

  const frames = typeof module !== "undefined" && module.exports
    ? require("../review_assets/native_motion_viewer.js") : global.NativeMotionViewer;
  const finiteNonnegative = value => Number.isFinite(value) && value >= 0;
  const nonempty = value => typeof value === "string" && value.trim() !== "";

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
    const clips = [readClip(value.query, `/media/${jobId}/source.mp4`),
      readClip(value.reference, `/media/${jobId}/reference.mp4`)];
    const pairs = value.frame_pairs;
    if (clips.some(clip => !clip) || !Array.isArray(pairs) || !pairs.length) return null;
    const valid = pairs.every((pair, index) => Array.isArray(pair) && pair.length === 2 &&
      pair.every((frame, side) => Number.isSafeInteger(frame) && frame >= 0 && frame < clips[side].count &&
        (!index || frame >= pairs[index - 1][side])));
    return valid ? { clips, pairs } : null;
  }

  function seekTime(clip, frame) {
    return clip.start + frames.seekTimeForFrame(frame, clip.fps, clip.count);
  }

  function mount({ panel, link, selection, pitcher, queryFrame, referenceFrame, query, reference,
    seek, step, play, prev, next, status }) {
    const videos = [query, reference];
    let dispose = null;

    function connect(value, jobId) {
      dispose?.();
      dispose = null;
      const comparison = readComparison(value, jobId);
      panel.hidden = link.hidden = !comparison;
      if (!comparison) return;

      pitcher.textContent = value.pitcher_name;
      selection.textContent = `同側投手工程距離最小 · ${value.pitcher_distance.toFixed(4)} · 參考球 ${value.pitch_id}，單球距離 ${value.clip_distance.toFixed(4)}`;
      const { clips, pairs } = comparison;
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

    return { connect };
  }

  const api = { mount, readComparison, seekTime };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.PitchAlignedComparison = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
