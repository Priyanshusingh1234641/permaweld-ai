// Permaweld AI - GeM Portal keyword matcher.
//
// MASTER TASK v4, Phase 5. Pure, dependency-free matching logic — no
// chrome.* API calls here, so it can be loaded both as a classic
// content-script global (content.js lists this file before itself in
// manifest.json, so GemMatcher is already defined) AND required()
// directly from a plain Node test (see matcher.test.js), without any
// build step or bundler.
//
// FALLBACK_KEYWORDS is the extension's own built-in seed list — used
// only when the backend's editable keyword list (fetched live from
// GET /api/gem-extension/keywords, the "keyword list editable in the
// app" the task asks for) cannot be reached, so a scan never silently
// does nothing just because the ERP is offline.
(function (root) {
  const FALLBACK_KEYWORDS = [
    "leak survey",
    "psv",
    "air leak",
    "compressed air",
    "nitrogen",
    "n2",
    "insulation audit",
    "insulation survey",
    "grease",
    "lubricant",
    "omega",
    "ctrl",
    "valve",
    "high temp",
    "industrial paint",
    "mro",
    "iocl",
    "indian oil",
    "nayara",
    "hpcl",
    "bpcl",
    "ongc",
    "gail",
    "refinery",
  ];

  function isMatch(text, keywords) {
    if (!text) return false;
    const lower = text.toLowerCase();
    const list = keywords && keywords.length ? keywords : FALLBACK_KEYWORDS;
    return list.some((kw) => lower.includes(String(kw).toLowerCase()));
  }

  function extractBidNo(text) {
    const m = (text || "").match(/GEM\/\d{4}\/[B|R|C]\/\d+/i);
    return m ? m[0].trim() : null;
  }

  const GemMatcher = { FALLBACK_KEYWORDS, isMatch, extractBidNo };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = GemMatcher;
  } else {
    root.GemMatcher = GemMatcher;
  }
})(typeof self !== "undefined" ? self : this);
