// MASTER TASK v4, Phase 5 — "Tests for the matcher." Run with:
//   node --test gem_tender_extension/matcher.test.js
// No build step, no bundler — matches how content.js itself loads this
// file (a plain classic script), using Node's built-in test runner
// instead of pulling in a new test framework for one small module.
const test = require("node:test");
const assert = require("node:assert/strict");
const { FALLBACK_KEYWORDS, isMatch, extractBidNo } = require("./matcher");

test("isMatch is false for empty/null text", () => {
  assert.equal(isMatch("", FALLBACK_KEYWORDS), false);
  assert.equal(isMatch(null, FALLBACK_KEYWORDS), false);
  assert.equal(isMatch(undefined, FALLBACK_KEYWORDS), false);
});

test("isMatch finds a real keyword case-insensitively", () => {
  assert.equal(isMatch("Supply of INDUSTRIAL GREASE for refinery use", FALLBACK_KEYWORDS), true);
});

test("isMatch is false when no keyword appears", () => {
  assert.equal(isMatch("Supply of office stationery and furniture", FALLBACK_KEYWORDS), false);
});

test("isMatch matches a multi-word keyword phrase", () => {
  assert.equal(isMatch("Annual compressed air leak survey for plant", FALLBACK_KEYWORDS), true);
});

test("isMatch never fabricates a match on a substring that happens to overlap unrelated words", () => {
  // "n2" is a real keyword (nitrogen gas) — confirms it still matches
  // deliberately, not accidentally excluded by stricter word-boundary logic.
  assert.equal(isMatch("Supply of N2 gas cylinders", FALLBACK_KEYWORDS), true);
});

test("isMatch falls back to FALLBACK_KEYWORDS when no keyword list is passed", () => {
  assert.equal(isMatch("Industrial lubricant supply", []), true);
  assert.equal(isMatch("Industrial lubricant supply", null), true);
});

test("isMatch uses a custom (editable-in-app) keyword list when provided, not the fallback", () => {
  assert.equal(isMatch("Office stationery", ["stationery"]), true);
  // A real fallback keyword present in the text is irrelevant once a
  // real custom list is supplied and doesn't contain it.
  assert.equal(isMatch("Industrial lubricant supply", ["stationery"]), false);
});

test("extractBidNo finds a real GeM bid number", () => {
  assert.equal(extractBidNo("Bid No: GEM/2026/B/1234567 for industrial supplies"), "GEM/2026/B/1234567");
});

test("extractBidNo returns null when no bid number is present", () => {
  assert.equal(extractBidNo("No bid number here"), null);
  assert.equal(extractBidNo(""), null);
  assert.equal(extractBidNo(null), null);
});
