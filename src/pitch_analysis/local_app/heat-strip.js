(function (global) {
  "use strict";

  // Difference heat strip under the synced timeline: one row per measure, one cell per aligned
  // pair, darker where the user is further outside the template's own range. It reuses the
  // suggestion card's judgement, so the strip and the card can never disagree.
  const KINDS = [["throwing_elbow", "手肘"], ["lead_knee", "前腳膝蓋"], ["trunk_tilt", "上半身側傾"]];
  const THRESHOLD = 10, FULL = 40;
  const COLORS = { missing: "#f1f4ee", inside: "#e1e8dc" };

  function rows(ranges, pairs, judge) {
    return KINDS.map(([kind, label]) => ({ kind, label, cells: pairs.map(([q]) => {
      const verdict = judge(ranges?.frames?.[String(q)]?.[kind], kind);
      return verdict.state === "outside" ? verdict.excess : verdict.state === "inside" ? 0 : null;
    }) }));
  }

  function shade(excess) {
    return Math.max(0, Math.min(1, (excess - THRESHOLD) / (FULL - THRESHOLD)));
  }

  // One button per body part: its single biggest gap. Ranking all parts together let the
  // noisy rear-view elbow fill every slot on the demo clips (12/14), hiding knee and trunk.
  function topMoments(ranges, pairs, judge) {
    return rows(ranges, pairs, judge).flatMap(row => {
      let index = -1;
      row.cells.forEach((excess, i) => { if (excess > 0 && (index < 0 || excess > row.cells[index])) index = i; });
      if (index < 0) return [];
      const excess = row.cells[index];
      return [{ index, kind: row.kind, excess, label: `第 ${index + 1} 組 · ${row.label} ${Math.round(excess)}°` }];
    });
  }

  function mount({ panel, canvas, list, judge, onPick, createElement, devicePixelRatio = global.devicePixelRatio || 1 }) {
    const context = canvas.getContext("2d");
    let current = null;

    function draw() {
      const width = Math.round(canvas.clientWidth * devicePixelRatio);
      const height = Math.round(canvas.clientHeight * devicePixelRatio);
      if (canvas.width !== width) canvas.width = width;
      if (canvas.height !== height) canvas.height = height;
      context.clearRect(0, 0, width, height);
      if (!current) return;
      const gap = 3 * devicePixelRatio, rowHeight = (height - 2 * gap) / KINDS.length;
      const cell = width / current.pairs.length;
      current.rows.forEach((row, r) => row.cells.forEach((excess, i) => {
        context.fillStyle = excess === null ? COLORS.missing : excess === 0 ? COLORS.inside
          : `rgba(47, 107, 79, ${(0.3 + 0.7 * shade(excess)).toFixed(3)})`;
        context.fillRect(i * cell, r * (rowHeight + gap), Math.ceil(cell), rowHeight);
      }));
    }

    function update(ranges, pairs) {
      current = ranges && Array.isArray(pairs) && pairs.length ? { pairs, rows: rows(ranges, pairs, judge) } : null;
      panel.hidden = !current;
      list.replaceChildren(...(current ? topMoments(ranges, pairs, judge) : []).map(moment => {
        const button = createElement("button");
        button.type = "button";
        button.className = "heat-moment";
        button.textContent = moment.label;
        button.addEventListener("click", () => onPick(moment.index));
        return button;
      }));
      draw();
    }

    canvas.addEventListener("click", event => {
      if (!current) return;
      const box = canvas.getBoundingClientRect();
      const index = Math.floor((event.clientX - box.left) / box.width * current.pairs.length);
      if (index >= 0 && index < current.pairs.length) onPick(index);
    });
    global.addEventListener?.("resize", draw);
    return { update, clear: () => update(null, null) };
  }

  const api = { KINDS, rows, shade, topMoments, mount };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.PitchHeatStrip = api;
})(typeof window !== "undefined" ? window : globalThis);
