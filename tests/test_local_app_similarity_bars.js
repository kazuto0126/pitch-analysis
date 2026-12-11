"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const bars = require("../src/pitch_analysis/local_app/similarity-bars.js");

// Words that would turn the bars into a ranking or a judgement.
const FORBIDDEN = /%|百分|最接近|最像|第一名|排名|相似度|好壞|錯誤/;

class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.textContent = ""; this.hidden = false;
    this.attributes = {}; this.className = ""; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  setAttribute(name, value) { this.attributes[name] = String(value); }
}
const texts = node => [node.textContent, ...node.children.flatMap(texts)].filter(Boolean);
const find = (node, tag) => [node, ...node.children.flatMap(child => find(child, tag))].filter(n => n.tag === tag);

const row = (name, distance, low, high) => ({ name, distance, low, high });

test("bar length is relative to the smallest distance and the fixed order is kept", () => {
  const model = bars.buildBars([row("Ohtani", 0.4380, 0.3651, 0.5225), row("Glasnow", 0.3989, 0.3835, 0.4061),
    row("Yamamoto", 0.7978, 0.70, 0.90)]);
  assert.deepEqual(model.items.map(item => item.name), ["Ohtani", "Glasnow", "Yamamoto"]);
  assert.deepEqual(model.items.map(item => item.percent), [91, 100, 50]);
});

test("a very large distance still leaves a visible bar, and zero distance fills the bar", () => {
  assert.deepEqual(bars.buildBars([row("A", 0.01), row("B", 5)]).items.map(item => item.percent), [100, 3]);
  assert.deepEqual(bars.buildBars([row("A", 0), row("B", 0.2)]).items.map(item => item.percent), [100, 3]);
});

test("overlapping ranges with the longest bar are flagged as unclear", () => {
  const overlap = bars.buildBars([row("Ohtani", 0.4380, 0.3651, 0.5225), row("Glasnow", 0.3989, 0.3835, 0.4061),
    row("Yamamoto", 0.7978, 0.70, 0.90)]);
  assert.equal(overlap.unclear, true);
  const apart = bars.buildBars([row("Kershaw", 0.2202, 0.113, 0.217), row("Snell", 0.3789, 0.276, 0.459)]);
  assert.equal(apart.unclear, false);
});

test("unknown ranges or a single result never claim unclear", () => {
  assert.equal(bars.buildBars([row("A", 0.2), row("B", 0.3)]).unclear, false);
  assert.equal(bars.buildBars([row("A", 0.2, 0.1, 0.3)]).unclear, false);
  assert.equal(bars.buildBars([row("A", 0.2, 0.1, 0.3), row("B", 0.25, 0.4, 0.2)]).unclear, false);
});

test("pitchers without a distance show insufficient evidence; no distance at all hides the chart", () => {
  const model = bars.buildBars([row("A", null), row("B", 0.3)]);
  assert.deepEqual(model.items.map(item => item.percent), [null, 100]);
  for (const value of [null, undefined, NaN, -1, "0.2"]) assert.equal(bars.buildBars([row("A", value)]), null);
  assert.equal(bars.buildBars([]), null);
});

function parts() {
  return { panel: new Element("section"), list: new Element("ul"), unclear: new Element("p") };
}

test("render draws one meter per pitcher and no ranking or percentage wording", () => {
  const p = parts();
  bars.render(p, bars.buildBars([row("Ohtani", 0.4380, 0.3651, 0.5225), row("Glasnow", 0.3989, 0.3835, 0.4061),
    row("Snell", null)]), tag => new Element(tag));
  assert.equal(p.panel.hidden, false);
  assert.equal(p.list.children.length, 3);
  const meters = find(p.list, "meter");
  assert.deepEqual(meters.map(m => [m.attributes.min, m.attributes.max, m.attributes.value]),
    [["0", "100", "91"], ["0", "100", "100"]]);
  assert.equal(meters[0].attributes["aria-label"], "Ohtani 的動作接近程度");
  assert.match(texts(p.list.children[2]).join(" "), /證據不足/);
  assert.equal(p.unclear.hidden, false);
  assert.match(p.unclear.textContent, /差距並不明確/);
  for (const text of [...texts(p.list), p.unclear.textContent]) assert.doesNotMatch(text, FORBIDDEN);
});

test("render hides the chart and the unclear note when there is nothing to show", () => {
  const p = parts();
  bars.render(p, bars.buildBars([row("A", 0.2, 0.1, 0.3), row("B", 0.25, 0.22, 0.28)]), tag => new Element(tag));
  bars.render(p, null, tag => new Element(tag));
  assert.equal(p.panel.hidden, true);
  assert.equal(p.list.children.length, 0);
  assert.equal(p.unclear.hidden, true);
});

test("the longest bar overlapping any other pitcher, not only the runner-up, is unclear (Q07)", () => {
  const q07 = bars.buildBars([row("Yamamoto", 0.4687, 0.4470, 0.5271), row("Ohtani", 0.4947, 0.3651, 0.5225),
    row("Glasnow", 0.3989, 0.3835, 0.4061)]);
  assert.equal(q07.unclear, true);
});
