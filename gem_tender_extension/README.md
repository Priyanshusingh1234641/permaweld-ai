# Permaweld AI - GeM Portal Chrome Extension

MASTER TASK v4, Phase 5. A Manifest V3 extension that works ONLY on GeM
bid pages (`bidplus.gem.gov.in`) you are already viewing — no auto-login,
no CAPTCHA handling, no background crawling, no automatic pagination,
no form submission. Every scan is a manual click on the current page;
every send to Permaweld is a manual click per tender.

## Step 1 — Load the extension in Chrome

1. Open **Google Chrome**.
2. Go to `chrome://extensions`.
3. Toggle **Developer mode** ON (top-right).
4. Click **Load unpacked**.
5. Select this folder: `gem_tender_extension/` (inside the permaweld_ai repo).
6. The **Permaweld AI** icon appears in your Chrome toolbar.

## Step 2 — Allow the extension through CORS (one-time)

The extension's popup logs in and sends data to the real Permaweld
backend — this only works once its exact origin is allowed through
CORS ("CORS locked to the extension," never a blanket allowance):

1. On `chrome://extensions`, find "Permaweld AI - GeM Tender Tracker"
   and copy its **ID** (a long string under the extension's name).
2. In the repo's root `.env`, set `GEM_EXTENSION_ID=<that ID>`.
3. Restart the Express server (`server/`) so it picks up the new value.

Until this is set, the popup's login/send calls will fail with a CORS
error — this is the intended safe default, not a bug.

## Step 3 — Use it

1. Open [GeM Portal Bids](https://bidplus.gem.gov.in/all-bids).
2. Click the **Permaweld AI** extension icon.
3. Log in with your real Permaweld username/password (same account you
   use on the app) — the extension stores only the resulting session
   token, in the extension's own isolated storage.
4. Click **Scan Current GeM Page for Bids**. The content script reads
   only the page you're currently on and matches each bid's text
   against Permaweld's keyword list.
5. Click **Send to Permaweld** on a matching bid (or **Send All to
   Permaweld**) to post it to the app as a **tender lead** — a
   lightweight "worth a look" record, not an automatically-tracked
   tender. Review captured leads in the app under **Tender → GeM
   Leads**; decide from there whether to actually track one (via New
   Tender or the Tender Parser).

## The keyword list is editable in the app, not hardcoded here

`matcher.js`'s `FALLBACK_KEYWORDS` is only a built-in fallback for when
the backend is unreachable. The real, current keyword list lives in the
app and is fetched live on every scan (`GET /api/gem-extension/keywords`
— intentionally public, since a keyword string carries no business-
sensitive data). An MD can add/remove/confirm keywords under **Tender →
GeM Keywords** — no new extension build or reload needed.

The seeded list (product/service terms from Permaweld's own product
groups, plus major refinery/PSU buyer names) is a first draft from this
session — **the owner should review and confirm each one** (shown as
"needs confirmation" in the app until an MD explicitly confirms it).

## Testing the matcher

`matcher.js` has no Chrome-API dependency — it's a plain, dual-mode
module (classic script global for content.js, `require()`-able for
tests). Run its tests with:

```
node --test gem_tender_extension/matcher.test.js
```
