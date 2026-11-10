// Permaweld AI - GeM Portal Popup Controller
const BACKEND_URL = "http://localhost:4000";

let detectedBids = [];
let authToken = null;

// DOM Elements
const serverDot = document.getElementById("server-dot");
const connText = document.getElementById("conn-text");
const authBox = document.getElementById("auth-box");
const authStatus = document.getElementById("auth-status");
const banner = document.getElementById("banner");
const btnLogin = document.getElementById("btn-login");
const btnScan = document.getElementById("btn-scan");
const btnSyncAll = document.getElementById("btn-sync-all");
const bidsSection = document.getElementById("bids-section");
const bidsList = document.getElementById("bids-list");
const countLabel = document.getElementById("count-label");

function showBanner(msg, type = "success") {
  banner.innerText = msg;
  banner.className = `banner ${type}`;
  banner.style.display = "block";
  setTimeout(() => {
    banner.style.display = "none";
  }, 4000);
}

// 1. Initialize & Check Auth State
document.addEventListener("DOMContentLoaded", async () => {
  // Check Chrome Storage for saved token
  chrome.storage.local.get(["permaweld_token", "permaweld_user"], (res) => {
    if (res.permaweld_token) {
      authToken = res.permaweld_token;
      authBox.style.display = "none";
      authStatus.innerText = `Connected (${res.permaweld_user || "User"})`;
      authStatus.style.color = "#10b981";
    }
  });

  // Check Backend Health
  try {
    const resp = await fetch(`${BACKEND_URL}/health`, { method: "GET" });
    if (resp.ok) {
      serverDot.style.background = "#10b981";
      serverDot.style.boxShadow = "0 0 8px #10b981";
      connText.innerText = "Backend Online";
      connText.style.color = "#10b981";
    }
  } catch (err) {
    serverDot.style.background = "#ef4444";
    serverDot.style.boxShadow = "0 0 8px #ef4444";
    connText.innerText = "Backend Offline";
    connText.style.color = "#ef4444";
  }
});

// 2. Handle Login
btnLogin.addEventListener("click", async () => {
  const username = document.getElementById("username").value.trim();
  const password = document.getElementById("password").value.trim();

  if (!username || !password) {
    showBanner("Please enter username and password", "error");
    return;
  }

  try {
    const res = await fetch(`${BACKEND_URL}/api/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password })
    });
    const data = await res.json();

    if (!res.ok || !data.accessToken) {
      showBanner(data.error || "Login failed", "error");
      return;
    }

    authToken = data.accessToken;
    chrome.storage.local.set({
      permaweld_token: authToken,
      permaweld_user: data.user?.username || username
    });

    authBox.style.display = "none";
    authStatus.innerText = `Connected (${data.user?.username || username})`;
    authStatus.style.color = "#10b981";
    showBanner("Connected to Permaweld AI successfully!", "success");
  } catch (err) {
    showBanner(`Connection error: ${err.message}`, "error");
  }
});

// 3. Scan Active Tab
btnScan.addEventListener("click", async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !tab.id) {
    showBanner("No active tab found", "error");
    return;
  }

  if (!tab.url || !tab.url.includes("gem.gov.in")) {
    showBanner("Please open a GeM portal bids page first (bidplus.gem.gov.in)", "error");
    return;
  }

  btnScan.disabled = true;
  btnScan.innerText = "⏳ Scanning GeM DOM...";

  try {
    chrome.tabs.sendMessage(tab.id, { action: "SCAN_BIDS" }, (response) => {
      btnScan.disabled = false;
      btnScan.innerText = "🔍 Scan Current GeM Page for Bids";

      if (chrome.runtime.lastError) {
        showBanner("Refresh the GeM page and try again", "error");
        return;
      }

      if (!response || !response.bids || response.bids.length === 0) {
        showBanner("No matching refinery/MRO tenders found on this page", "error");
        bidsSection.style.display = "none";
        return;
      }

      detectedBids = response.bids;
      countLabel.innerText = `Matching Tenders: ${detectedBids.length}`;
      renderBids(detectedBids);
      bidsSection.style.display = "block";
      showBanner(`Found ${detectedBids.length} matching tenders!`, "success");
    });
  } catch (err) {
    btnScan.disabled = false;
    btnScan.innerText = "🔍 Scan Current GeM Page for Bids";
    showBanner(err.message, "error");
  }
});

// 4. Render Bids List
function renderBids(bids) {
  bidsList.innerHTML = "";
  bids.forEach((bid, idx) => {
    const card = document.createElement("div");
    card.className = "bid-card";
    card.innerHTML = `
      <div class="bid-header">
        <span class="bid-no">${bid.offer_no}</span>
        <button class="btn-sync" id="btn-sync-${idx}">Send to Permaweld</button>
      </div>
      <div class="bid-buyer">${bid.client_name}</div>
      <div class="bid-scope">${bid.service_type}</div>
      <div style="display: flex; justify-content: space-between; color: #64748b; font-size: 10px;">
        <span>${bid.validity}</span>
        <span>${bid.category}</span>
      </div>
    `;

    const syncBtn = card.querySelector(`#btn-sync-${idx}`);
    syncBtn.addEventListener("click", () => sendBidToPermaweld(bid, syncBtn));
    bidsList.appendChild(card);
  });
}

// 5. Send a single detected bid to Permaweld as a tender LEAD — a
// lighter, separate record from a confirmed/tracked tender (see
// agent_core/gem_tender_extension/tender_lead_store.py's own
// docstring). A human reviews it in the app's Tender > GeM Leads tab
// before deciding whether to actually track it.
async function sendBidToPermaweld(bid, btn) {
  if (!authToken) {
    showBanner("Please login first to send tenders", "error");
    authBox.style.display = "block";
    return;
  }

  btn.disabled = true;
  btn.innerText = "Sending...";

  try {
    const payload = {
      offer_no: bid.offer_no,
      client_name: bid.client_name,
      items_summary: bid.service_type,
      link: bid.link,
      category: bid.category,
      validity: bid.validity
    };

    const res = await fetch(`${BACKEND_URL}/api/gem-extension/leads`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${authToken}`
      },
      body: JSON.stringify(payload)
    });

    if (res.ok) {
      btn.className = "btn-sync synced";
      btn.innerText = "Sent ✅";
      showBanner(`Tender ${bid.offer_no} sent to Permaweld as a lead!`, "success");
    } else {
      const errData = await res.json();
      btn.disabled = false;
      btn.innerText = "Retry";
      showBanner(`Send failed: ${errData.error || res.statusText}`, "error");
    }
  } catch (err) {
    btn.disabled = false;
    btn.innerText = "Retry";
    showBanner(`Network error: ${err.message}`, "error");
  }
}

// 6. Send All
btnSyncAll.addEventListener("click", async () => {
  for (let i = 0; i < detectedBids.length; i++) {
    const btn = document.getElementById(`btn-sync-${i}`);
    if (btn && !btn.classList.contains("synced")) {
      await sendBidToPermaweld(detectedBids[i], btn);
    }
  }
});
