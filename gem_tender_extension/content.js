// Permaweld AI - GeM Portal Content Script
// Resilient DOM parser for bidplus.gem.gov.in. MASTER TASK v4, Phase 5 —
// keyword matching logic itself now lives in matcher.js (loaded before
// this file by manifest.json's content_scripts list), shared verbatim
// with matcher.test.js. No pagination, no auto-navigation, no form
// submission — this only ever reads the page the user is already
// looking at, triggered by an explicit "Scan" click from the popup.

const BACKEND_URL = "http://127.0.0.1:4000";
const KEYWORDS_CACHE_KEY = "permaweld_gem_keywords_cache";

// The keyword list editable in the app (GET /api/gem-extension/keywords,
// deliberately public/unauthenticated). Falls back to the last
// successfully-fetched list (cached in chrome.storage.local), and
// finally to matcher.js's own built-in FALLBACK_KEYWORDS — a scan never
// silently does nothing just because the backend is unreachable.
async function getKeywords() {
  try {
    const resp = await fetch(`${BACKEND_URL}/api/gem-extension/keywords`, { method: "GET" });
    if (resp.ok) {
      const data = await resp.json();
      const list = (data.keywords || []).map((k) => k.keyword);
      if (list.length > 0) {
        chrome.storage.local.set({ [KEYWORDS_CACHE_KEY]: list });
        return list;
      }
    }
  } catch (e) {
    // Backend unreachable — fall through to cache/fallback below.
  }
  return new Promise((resolve) => {
    chrome.storage.local.get([KEYWORDS_CACHE_KEY], (res) => {
      resolve(res[KEYWORDS_CACHE_KEY] && res[KEYWORDS_CACHE_KEY].length ? res[KEYWORDS_CACHE_KEY] : GemMatcher.FALLBACK_KEYWORDS);
    });
  });
}

function parseGeMBids(keywords) {
  const bids = [];
  const processedNos = new Set();

  // Strategy 1: Look for card containers
  const cardSelectors = [
    ".card",
    ".bid_card",
    ".border.block",
    "[class*='bid-card']",
    "[class*='block_card']"
  ];
  let cards = [];
  for (const sel of cardSelectors) {
    const found = document.querySelectorAll(sel);
    if (found.length > 0) {
      cards = Array.from(found);
      break;
    }
  }

  // Strategy 2: If no standard card container, look for blocks containing "GEM/"
  if (cards.length === 0) {
    const allElements = document.querySelectorAll("div, section, tr, article");
    cards = Array.from(allElements).filter((el) => {
      return (
        el.innerText &&
        /GEM\/\d{4}\/[B|R|C]\/\d+/i.test(el.innerText) &&
        el.children.length < 25 &&
        el.innerText.length < 2000
      );
    });
  }

  cards.forEach((card) => {
    const cardText = card.innerText || "";
    const bidNo = GemMatcher.extractBidNo(cardText);
    if (!bidNo) return;
    if (processedNos.has(bidNo)) return;
    processedNos.add(bidNo);

    // Check if tender matches Permaweld domain keywords (the EDITABLE,
    // app-managed list — see getKeywords() above).
    if (!GemMatcher.isMatch(cardText, keywords)) return;

    // Extract Buyer / Department
    let buyer = "Government / PSU Buyer";
    const buyerMatch = cardText.match(
      /(?:Department|Ministry|Buyer|Organisation)[\s\S]*?:([^\n\r]+)/i
    );
    if (buyerMatch && buyerMatch[1]) {
      buyer = buyerMatch[1].trim();
    } else if (/indian oil|iocl/i.test(cardText)) {
      buyer = "Indian Oil Corporation Limited (IOCL)";
    } else if (/nayara/i.test(cardText)) {
      buyer = "Nayara Energy Limited";
    } else if (/hpcl/i.test(cardText)) {
      buyer = "Hindustan Petroleum Corporation Limited (HPCL)";
    } else if (/bpcl/i.test(cardText)) {
      buyer = "Bharat Petroleum Corporation Limited (BPCL)";
    } else if (/ongc/i.test(cardText)) {
      buyer = "Oil and Natural Gas Corporation (ONGC)";
    } else if (/gail/i.test(cardText)) {
      buyer = "GAIL (India) Limited";
    }

    // Extract Items / Scope of Work
    let items = "Industrial Services / MRO Supplies";
    const itemMatch = cardText.match(/(?:Items?|Title|Scope|Description)[\s\S]*?:([^\n\r]+)/i);
    if (itemMatch && itemMatch[1]) {
      items = itemMatch[1].trim();
    }

    // Extract End Date
    let endDate = "";
    const dateMatch = cardText.match(
      /(?:End Date|Bid End|Submission Date)[\s\S]*?:?([0-9]{2}-[0-9]{2}-[0-9]{4}|[0-9]{4}-[0-9]{2}-[0-9]{2})/i
    );
    if (dateMatch && dateMatch[1]) {
      endDate = dateMatch[1].trim();
    }

    // Extract Quantity
    let qty = "1";
    const qtyMatch = cardText.match(/(?:Quantity|Qty)[\s\S]*?:([0-9,]+)/i);
    if (qtyMatch && qtyMatch[1]) {
      qty = qtyMatch[1].trim();
    }

    // Extract PDF Document link if available; fall back to the bid
    // listing page itself so "link" is always a real, usable URL.
    const docLink = card.querySelector("a[href*='showbidDocument'], a[href*='.pdf']");
    const docUrl = docLink ? docLink.href : window.location.href;

    // Highlight card visually on GeM page with a subtle cyan glow
    try {
      card.style.outline = "2px solid #06b6d4";
      card.style.boxShadow = "0 0 15px rgba(6, 182, 212, 0.3)";
      card.style.position = "relative";
    } catch (e) {}

    bids.push({
      offer_no: bidNo,
      client_name: buyer,
      date: new Date().toISOString().split("T")[0],
      category: /survey|audit|inspection/i.test(cardText) ? "Services" : "Consumables",
      service_type: items,
      validity: endDate ? `Ends: ${endDate}` : "90 Days",
      remarks: `GeM Portal scan | Qty: ${qty}`,
      link: docUrl,
      status: "In Progress"
    });
  });

  return bids;
}

// Listen for messages from popup
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  if (request.action === "SCAN_BIDS") {
    getKeywords().then((keywords) => {
      const results = parseGeMBids(keywords);
      sendResponse({ count: results.length, bids: results });
    });
    return true; // keep the message channel open for the async response
  }
  return true;
});
