import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";
import ts from "typescript";

function fixture({ width = 390, reduced = false } = {}) {
  const exports = {};
  const source = readFileSync(new URL("../lib/home-carousel.ts", import.meta.url), "utf8");
  vm.runInNewContext(ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText, { exports, window: { matchMedia(query) {
    return { matches: query.includes("reduced-motion") ? reduced : width <= 768 || width >= 791 };
  } } });
  const cards = [0, 100, 200].map(left => {
    const properties = new Map(); const classes = new Set();
    return {
      properties, classes,
      getBoundingClientRect: () => ({ left, width: 100 }),
      style: { setProperty: (k, v) => properties.set(k, v), removeProperty: k => properties.delete(k) },
      classList: { add: k => classes.add(k), remove: k => classes.delete(k), toggle: (k, on) => on ? classes.add(k) : classes.delete(k) },
    };
  });
  const track = { querySelectorAll: () => cards, clientWidth: 300, getBoundingClientRect: () => ({ left: 0, width: 300 }) };
  return { ...exports, cards, track };
}

test("spherical carousel centers the closest card and bounds depth", () => {
  const f = fixture();
  f.updateFeatureDepth(f.track);
  assert.equal(f.getClosestFeatureIndex(f.track), 1);
  assert.equal(f.cards[1].properties.get("--mobile-card-scale"), "1.080");
  assert.equal(f.cards[1].classes.has("is-carousel-active"), true);
  assert.equal(f.cards[0].classes.has("is-carousel-active"), false);
  for (const card of f.cards) {
    const scale = Number(card.properties.get("--mobile-card-scale"));
    assert.ok(scale >= 0.72 && scale <= 1.08);
    assert.ok(Number.parseFloat(card.properties.get("--mobile-card-depth")) >= -108);
  }
});

test("reduced motion clears transforms but retains the selected feature", () => {
  const f = fixture({ reduced: true });
  for (const card of f.cards) card.style.setProperty("--mobile-card-scale", "0.8");
  f.updateFeatureDepth(f.track);
  assert.equal(f.cards[1].classes.has("is-carousel-active"), true);
  assert.ok(f.cards.every(card => card.properties.size === 0));
});

test("desktop animates the carousel and honors reduced motion", () => {
  const desktop = fixture({ width: 1440 });
  desktop.updateFeatureDepth(desktop.track);
  assert.equal(desktop.cards[1].properties.get("--mobile-card-scale"), "1.080");

  const reduced = fixture({ width: 1440, reduced: true });
  reduced.updateFeatureDepth(reduced.track);
  assert.ok(reduced.cards.every(card => card.properties.size === 0));
});

test("the intermediate layout and an empty track remain safe", () => {
  const f = fixture({ width: 780 });
  f.updateFeatureDepth(f.track);
  assert.ok(f.cards.every(card => card.properties.size === 0));
  assert.equal(f.getClosestFeatureIndex({ querySelectorAll: () => [] }), 0);
});
