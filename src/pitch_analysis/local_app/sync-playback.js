(function (global) {
  "use strict";

  const frames = typeof module !== "undefined" && module.exports
    ? require("../review_assets/native_motion_viewer.js") : global.NativeMotionViewer;

  function readTimeline(value, hasOverlay) {
    if (!value || typeof value.fps_fraction !== "string" ||
        !/^[1-9]\d*(?:\/[1-9]\d*)?$/.test(value.fps_fraction) ||
        !Number.isSafeInteger(value.frame_count) || value.frame_count < 1) return null;
    const [numerator, denominator = 1] = value.fps_fraction.split("/").map(Number);
    const fps = numerator / denominator;
    const offsets = hasOverlay ? [value.source_start_seconds, value.overlay_start_seconds] : [value.source_start_seconds];
    if (!Number.isSafeInteger(numerator) || !Number.isSafeInteger(denominator) || fps <= 0 ||
        offsets.some(offset => typeof offset !== "number" || !Number.isFinite(offset) || offset < 0)) return null;
    return { fps, count: value.frame_count, offsets };
  }

  function seekTime(timeline, frame, index) {
    return timeline.offsets[index] + frames.seekTimeForFrame(frame, timeline.fps, timeline.count);
  }

  function currentFrame(timeline, time, index, estimated) {
    return frames.frameIndexForMediaTime(time - timeline.offsets[index], timeline.fps, timeline.count, estimated);
  }

  function mount(elements) {
    const { controls, play, prev, next, seek, status, independent, source, overlay } = elements;
    let session = null;

    function connect(value, hasSource, hasOverlay) {
      session?.dispose();
      session = null;
      controls.hidden = true;
      status.hidden = true;
      if (!hasSource) return;
      const timeline = readTimeline(value, hasOverlay);
      if (!timeline) return;
      session = playback(timeline, hasOverlay ? [source, overlay] : [source], elements);
      controls.hidden = false;
      status.hidden = false;
    }

    play.addEventListener("click", () => session?.togglePlay());
    prev.addEventListener("click", () => session?.step(-1));
    next.addEventListener("click", () => session?.step(1));
    seek.addEventListener("input", () => session?.seek(Number(seek.value)));
    independent.addEventListener("click", () => session?.toggleIndependent());
    return { connect };
  }

  function playback(timeline, videos, {play, prev, next, seek, frame, status, independent}) {
    const paired = videos.length === 2;
    const exact = videos.every(video => typeof video.requestVideoFrameCallback === "function");
    const rendered = Array(videos.length).fill(null);
    const callbacks = Array(videos.length).fill(null);
    const events = new AbortController();
    const master = videos[0];
    const overlayMuted = paired && videos[1].muted;
    let target = 0, desiredPlayback = false, isolated = false, failed = false, disposed = false;
    let operation = 0;

    seek.max = String(timeline.count - 1);
    independent.hidden = !paired;
    independent.disabled = !paired;
    independent.textContent = "分開播放";
    independent.setAttribute("aria-pressed", "false");

    const ready = () => videos.every(video => video.readyState >= 1);
    const clamp = value => Math.min(timeline.count - 1, Math.max(0, value));
    const masterFrame = () => currentFrame(timeline, master.currentTime, 0, true);

    function draw(message) {
      const active = !isolated && !failed && ready();
      const shown = desiredPlayback ? (rendered[0] ?? masterFrame()) : target;
      play.disabled = seek.disabled = !active;
      prev.disabled = !active || shown === 0;
      next.disabled = !active || shown === timeline.count - 1;
      play.textContent = desiredPlayback ? "暫停" : paired ? "同步播放" : "播放";
      seek.value = String(shown);
      seek.setAttribute("aria-valuetext", `第 ${shown} 格，共 ${timeline.count} 格`);
      frame.textContent = `第 ${shown} 格／共 ${timeline.count} 格`;
      if (!message && active) {
        if (desiredPlayback) message = "播放中";
        else if (videos.some(video => video.seeking) || (exact && !rendered.every(value => value === target))) {
          message = "定位影格中";
        } else message = exact ? (paired ? "兩段影片已對齊" : "原片影格已定位") : "依播放時間估計影格";
      }
      message ||= "正在載入影片";
      if (status.textContent !== message) status.textContent = message;
    }

    function stop() {
      operation++;
      desiredPlayback = false;
      videos.forEach(video => video.pause());
    }

    function setPosition(video, index, position) {
      const time = seekTime(timeline, position, index);
      if (Math.abs(video.currentTime - time) > 0.0001) video.currentTime = time;
    }

    function seekFrame(value) {
      if (isolated || failed || !ready() || !Number.isInteger(value)) return;
      stop();
      target = clamp(value);
      videos.forEach((video, index) => setPosition(video, index, target));
      draw();
    }

    function fallBack(message) {
      stop();
      failed = true;
      videos.forEach(video => { video.controls = true; });
      if (paired) videos[1].muted = overlayMuted;
      independent.hidden = true;
      draw(message);
    }

    function togglePlay() {
      if (isolated || failed || !ready()) return;
      if (desiredPlayback) {
        seekFrame(rendered[0] ?? masterFrame());
        return;
      }
      if (master.ended || target === timeline.count - 1) seekFrame(0);
      else if (paired) setPosition(videos[1], 1, target);
      desiredPlayback = true;
      const token = ++operation;
      Promise.all(videos.map(video => video.play())).catch(() => {
        if (token === operation) {
          stop();
          draw("無法開始播放，請重試或分開播放");
        }
      });
      draw();
    }

    function toggleIndependent() {
      if (!paired || failed) return;
      target = masterFrame();
      stop();
      isolated = !isolated;
      videos.forEach(video => { video.controls = isolated; });
      videos[1].muted = isolated ? overlayMuted : true;
      independent.textContent = isolated ? "返回同步回看" : "分開播放";
      independent.setAttribute("aria-pressed", String(isolated));
      if (isolated) draw("使用各影片的播放器控制");
      else seekFrame(target);
    }

    function correctDrift() {
      if (!paired || !desiredPlayback || master.seeking) return;
      const follower = videos[1];
      if (follower.seeking) return;
      const drift = follower.currentTime - timeline.offsets[1] - master.currentTime + timeline.offsets[0];
      if (Math.abs(drift) > Math.max(2 / timeline.fps, 0.05)) {
        const desired = master.currentTime - timeline.offsets[0] + timeline.offsets[1];
        follower.currentTime = Math.max(timeline.offsets[1], Math.min(desired, seekTime(timeline, timeline.count - 1, 1)));
      }
    }

    function resumeFollower() {
      if (!paired || !desiredPlayback || !videos[1].paused || videos[1].ended) return;
      const token = operation;
      videos[1].play().catch(() => {
        if (token === operation) fallBack("骨架影片無法繼續同步，可分開觀看");
      });
    }

    function observe(video, index) {
      callbacks[index] = video.requestVideoFrameCallback((_, metadata) => {
        if (disposed) return;
        rendered[index] = currentFrame(timeline, metadata.mediaTime, index, false);
        if (!isolated && !failed) {
          if (index === 0) correctDrift();
          draw();
        }
        observe(video, index);
      });
    }

    function metadataReady() {
      if (!ready() || isolated || failed) return;
      if (videos.some((video, index) => !Number.isFinite(video.duration) ||
          video.duration <= seekTime(timeline, timeline.count - 1, index))) {
        fallBack("播放器的影片長度與保存時間軸不符，可分開觀看");
        return;
      }
      seekFrame(target);
    }

    videos.forEach((video, index) => {
      video.controls = false;
      video.addEventListener("loadedmetadata", metadataReady, {signal: events.signal});
      video.addEventListener("seeked", () => { if (!isolated && !failed) draw(); }, {signal: events.signal});
      video.addEventListener("error", () => fallBack("影片無法載入，可使用仍可播放的播放器"), {signal: events.signal});
      if (exact) observe(video, index);
      else if (index === 0) video.addEventListener("timeupdate", () => {
        if (!isolated && !failed) { correctDrift(); draw(); }
      }, {signal: events.signal});
    });
    if (paired) {
      videos[1].muted = true;
      master.addEventListener("waiting", () => { if (desiredPlayback) videos[1].pause(); }, {signal: events.signal});
      master.addEventListener("playing", resumeFollower, {signal: events.signal});
    }
    master.addEventListener("ended", () => {
      if (!isolated && !failed && desiredPlayback) seekFrame(timeline.count - 1);
    }, {signal: events.signal});
    draw();
    metadataReady();

    return {
      togglePlay, toggleIndependent, seek: seekFrame,
      step: delta => seekFrame((desiredPlayback ? (rendered[0] ?? masterFrame()) : target) + delta),
      dispose() {
        disposed = true;
        events.abort();
        stop();
        videos.forEach((video, index) => {
          if (callbacks[index] !== null) video.cancelVideoFrameCallback(callbacks[index]);
          video.controls = true;
        });
        if (paired) videos[1].muted = overlayMuted;
      }
    };
  }

  const api = {mount, readTimeline, seekTime, currentFrame};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.PitchSyncPlayback = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
