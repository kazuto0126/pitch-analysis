(function (global) {
  "use strict";

  // Display-only closeness bars for viewers who cannot read engineering distances.
  // Pitchers keep the fixed roster order (product ranking is closed), the bars carry
  // no numbers or percentages, and the longest bar is never labelled as a winner.
  const MIN_PERCENT = 3;
  const UNCLEAR_TEXT = "長條最長的投手，和其他投手的各球距離範圍有重疊，差距並不明確。";

  const distanceOf = value => (typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : null);
  function rangeOf(item) {
    const low = distanceOf(item.low), high = distanceOf(item.high);
    return low !== null && high !== null && low <= high ? { low, high } : null;
  }

  // rows: [{ name, distance, low, high }] for same-side pitchers, in roster order.
  function buildBars(rows) {
    const items = (Array.isArray(rows) ? rows : []).map(row => ({ name: String(row?.name ?? ""),
      distance: distanceOf(row?.distance), range: rangeOf(row || {}) }));
    const known = items.filter(item => item.distance !== null);
    if (!known.length) return null;
    const smallest = Math.min(...known.map(item => item.distance));
    const percentOf = distance => {
      if (distance === smallest) return 100;
      return Math.max(MIN_PERCENT, Math.round((smallest / distance) * 100));
    };
    // Conservative: the longest bar is unclear when its per-ball range overlaps any other
    // pitcher's range, not only the runner-up's (Q07: Glasnow overlaps Ohtani, not Yamamoto).
    const [first, ...others] = [...known].sort((a, b) => a.distance - b.distance);
    const unclear = Boolean(first.range) && others.some(other => other.range &&
      first.range.low <= other.range.high && other.range.low <= first.range.high);
    return {
      items: items.map(item => ({ name: item.name, percent: item.distance === null ? null : percentOf(item.distance) })),
      unclear
    };
  }

  // parts: { panel, list, unclear }; createElement: tag => element.
  function render(parts, model, createElement) {
    parts.list.replaceChildren();
    parts.panel.hidden = !model;
    parts.unclear.hidden = !(model && model.unclear);
    parts.unclear.textContent = model && model.unclear ? UNCLEAR_TEXT : "";
    if (!model) return;
    model.items.forEach(item => {
      const li = createElement("li");
      li.className = "similarity-item";
      const name = createElement("span");
      name.className = "similarity-name";
      name.textContent = item.name;
      li.append(name);
      if (item.percent === null) {
        const missing = createElement("span");
        missing.className = "similarity-missing";
        missing.textContent = "證據不足";
        li.append(missing);
      } else {
        const meter = createElement("meter");
        meter.className = "similarity-meter";
        meter.setAttribute("min", 0);
        meter.setAttribute("max", 100);
        meter.setAttribute("value", item.percent);
        meter.setAttribute("aria-label", `${item.name} 的動作接近程度`);
        li.append(meter);
      }
      parts.list.append(li);
    });
  }

  const api = { buildBars, render, UNCLEAR_TEXT };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.PitchSimilarityBars = api;
})(typeof window !== "undefined" ? window : globalThis);
