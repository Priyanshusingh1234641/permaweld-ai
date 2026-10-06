# Phase 73A — Reconciliation Proposal for the 8 Remaining Split/Non-Canonical Stores

**This is a proposal document only. No data has been modified, merged, deleted, overwritten, or migrated. No service has been restarted. Every operation below is pending your explicit, separate approval — nothing in this document is self-executing.**

Evidence captured read-only, 2026-10-06, against the live system (`PermaweldFastAPI` PID 31116/30476, unchanged since Phase 72's live activation; `PermaweldHealthCheck` untouched, polling normally). Hashes/sizes/timestamps reflect a live, continuously-written system and are snapshots at the moment of capture, not immutable facts — re-verify immediately before executing anything, since real traffic continues to append to several of these stores.

---

## 1. `agent_activity_log.json`

**2. Authoritative copy and exact path**: `fastapi_service/data/agent_reports/agent_activity_log.json` (Copy B)
**3. Non-authoritative copy and exact path**: `data/agent_reports/agent_activity_log.json` (Copy A) — "non-authoritative" here means *not the sole source to adopt wholesale*, not "worthless"; see §9-11.

**4. SHA-256 / size / timestamp**:
| | Copy A | Copy B |
|---|---|---|
| SHA-256 | `9ef23dfa1a01d239e403c5dcf071270318df990580186edfd7ef4f0376d2181f` | `4e06e088db937dd4c12f3a2dee9e8687bbb0df91ec1ed01581382f8e655f5e43` |
| Size | 394,459 B | 272,290 B |
| mtime | 2026-10-06 19:56:39 | 2026-10-06 18:54:41 |

**5. Record counts**: A = 500 (capped at `MAX_ENTRIES_KEPT`, oldest entries continuously rotated out as new ones append — so A is NOT a fixed historical snapshot, it's an actively-truncating live window). B = 360 (not yet at cap).

**6. Content differences**: Zero `activity_id` overlap (0 of 500 ∩ 360). A's date range: 2026-09-18 → 2026-10-06 14:26 (still receiving writes as of this capture — confirmed by re-checking minutes apart during this audit and seeing the range extend). B's date range: 2026-09-03 → 2026-10-06 13:24.

**7. Which records are production data**: In B only — 30 records with `trigger` ∈ {`execute` (13), `approve` (5), `activate` (6), `deactivate` (6)}. These trigger values correspond to real automation-control actions (Phase 64's `control_automation` tool and the Automation Center UI) — no equivalent trigger value exists anywhere in A.

**8. Which records are test/manual noise**: A: 488 `manual_test_api` + 12 `set_enabled` = **100% of A**. B: 313 `manual_test_api` + 17 `workflow_test_api` = 330 of 360 (92% of B) are also test-labeled — B is not "clean," it is simply the only copy that ALSO contains real activity alongside its own test noise.

**9. What would be preserved**: All 860 real records on disk today (500 + 360, zero overlap) — including A's test-labeled entries, which are real historical facts (something really did call the API 488 times with that trigger), not fabrications, even though they don't represent production automation events.

**10. What would be merged**: A straightforward union, keyed by `activity_id` (collision-free, confirmed).

**11. What would be discarded, if anything**: **Nothing**, by this proposal. A's `manual_test_api`-dominated composition is a labeling/provenance fact worth preserving for anyone later asking "why does this log have so many test entries," not a reason to drop them.

**12. Why that decision is safe**: Zero ID collisions means a union merge cannot silently overwrite one real record with another; every record's own `trigger`/`timestamp`/`activity_id` fields remain exactly as recorded, so the resulting merged file is a strict superset with full provenance intact.

**13. Exact proposed migration/merge operation**:
```
1. Read both A and B fresh (re-verify hashes match this document's — they will have moved on, re-snapshot).
2. new_merged = sorted(A_records + B_records, key=timestamp)
3. Write new_merged to a NEW file: data/agent_reports/agent_activity_log.MERGED_<UTC-timestamp>.json
   (never overwrite A or B in place)
4. Verify: len(new_merged) == len(A) + len(B); every activity_id from both A and B present exactly once.
5. Only after manual review of the new file: replace the repo-root path's
   live file with it, and separately apply the Stage-4-style path fix to
   activity_logging.py so future writes land in exactly one place.
6. Archive (never delete) the original A and B under
   data/agent_reports/_pre_phase73a_reconciliation/.
```
**14. Backup required before operation**: Yes — a full, fresh `backup_system.run_backup()` invocation (or equivalent manual copy of both files to a separate, timestamped location outside `data/`/`fastapi_service/data/`) immediately before step 3, so the pre-merge state of both real files is independently recoverable even if the merge script itself has a bug.
**15. Rollback procedure**: Restore both original files from the pre-operation backup (step 14) to their original paths; delete the `_pre_phase73a_reconciliation/` archive copies only after confirming the restore is correct; no code change needs reverting unless the path-fix (step 5) was also applied — if so, `git revert` that commit.
**16. Restart required**: **Yes**, to activate the accompanying path fix to `activity_logging.py` (the merge/migration of the data file itself does not require a restart, but leaving the code unfixed after merging would let the next write immediately re-split the stores).

---

## 2. `alert_lifecycle.json`

**2. Authoritative copy**: `fastapi_service/data/agent_reports/alert_lifecycle.json` (Copy B)
**3. Non-authoritative copy**: `data/agent_reports/alert_lifecycle.json` (Copy A)

**4. SHA-256 / size / timestamp**:
| | Copy A | Copy B |
|---|---|---|
| SHA-256 | `f060212b7bd5f2262000360f656ead0d7dbb683831aa0d5b3322f7776f950356` | `19d0b8251e315923394e13a6d3a55ae63366cd82e06e4ae4f7755365a6b7c7a7` |
| Size | 7,277 B | 20,777 B |
| mtime | 2026-10-01 11:54:29 | 2026-10-06 20:00:19 |

**5. Record counts**: `records` dict — same 8 keys in both (not a count mismatch). `meta.run_log` — A = 1 entry, B = 126 entries (growing — was 125 earlier in this same audit session, confirming continuous live writes).

**6. Content differences**: The 8 alert records themselves are the same identities in both; B's version of each carries more current/complete field values (derived from its much deeper `run_log` observation history). A is a single stale snapshot from 2026-10-01.

**7. Which records are production data**: All 8 alert records in both copies represent real, deterministic alert findings (outstanding risk, stock discrepancies, sales anomalies, etc.) — these are genuine production content in both copies, not test noise. The distinguishing factor here is completeness/recency of each record's OWN fields, not a test-vs-real split like store #1.

**8. Which records are test/manual noise**: None identified — unlike `agent_activity_log.json`, nothing in this store's `trigger`/`changed_by`-equivalent fields suggests manual test invocation; both copies' content is the deterministic alert-observation pipeline's own real output.

**9. What would be preserved**: All 8 alert identities, under either copy — none would be dropped.

**10. What would be merged**: Not a key-level merge (there's no ID to merge by beyond the 8 identical ones) — this is a **content adoption**: Copy B's version of each of the 8 records (richer, more current) becomes the starting state once the path is fixed.

**11. What would be discarded, if anything**: Copy A's own, less-complete field values for each of the 8 records would be superseded (not "discarded" — the original file is archived, never deleted) by Copy B's.

**12. Why that decision is safe**: Copy B strictly dominates Copy A on every one of the 8 shared records (confirmed — no record where A has information B lacks); adopting B's content loses nothing a careful side-by-side comparison wouldn't also conclude.

**13. Exact proposed migration/merge operation**:
```
1. Re-verify hashes match this document's.
2. Copy B's full content -> a NEW file: data/agent_reports/alert_lifecycle.ADOPTED_<UTC-timestamp>.json
3. Verify the new file's 8 record keys and meta.run_log length match Copy B exactly.
4. Only after manual review: replace the repo-root live file with it, apply the path fix.
5. Archive (never delete) both originals.
```
**14. Backup required**: Yes, same as store #1 — a fresh full backup immediately before step 2.
**15. Rollback procedure**: Same pattern as store #1 — restore from the pre-operation backup; `git revert` the path fix if applied.
**16. Restart required**: **Yes**, for the same reason as store #1.

---

## 3. `learning_evidence.json`

**2. Authoritative copy**: `fastapi_service/data/agent_reports/learning_evidence.json` (Copy B)
**3. Non-authoritative copy**: `data/agent_reports/learning_evidence.json` (Copy A)

**4. SHA-256 / size / timestamp**:
| | Copy A | Copy B |
|---|---|---|
| SHA-256 | `b2dd7c2ed759b5f216c0d6e78110221cc880cc96e7922d80b0ad33983c806eb7` | `68a319b81c8f2a879f97564f271c45f4c4b71484c299d0365dd94fc6e772edd7` |
| Size | 9,927 B | 10,547 B |
| mtime | 2026-09-17 12:25:10 (19+ days stale) | 2026-10-06 07:00:32 |

**5. Record counts**: Same 11 `evidence_id` keys in both copies.

**6. Content differences**: Every one of the 11 shared records has `observation_count`: **A = 1 for all 11 records, B = 4 for all 11 records — a perfectly uniform, exceptionless 4x dominance**. Example (`8dcc9ef6987c92c1`, "Review Demo Customer 13"): A's `first_observed_at` == `last_observed_at` == `2026-09-17T06:55:10` (a single-moment snapshot); B's spans `2026-09-06T20:37:14` → `2026-10-06T01:30:31` (a full month of real, continuous observation).

**7. Which records are production data**: All 11 in both copies — these are real, derived learning-evidence records (recommendation/anomaly findings), not test fixtures. The split is entirely about observation-history completeness, not authenticity.

**8. Which records are test/manual noise**: None — no record in either copy shows any test-origin marker.

**9. What would be preserved**: All 11 evidence identities.

**10. What would be merged**: Content adoption, same pattern as store #2 — B's richer version of each of the 11 records.

**11. What would be discarded, if anything**: A's single-observation snapshots for all 11, superseded (archived, never deleted) by B's 4-observation histories.

**12. Why that decision is safe**: The dominance is total and uniform (11 of 11 records, zero exceptions) — there is no case where A has information B lacks.

**13. Exact proposed migration/merge operation**: Identical pattern to store #2 (content adoption of B, new timestamped file first, manual review, then replace + path-fix + archive originals).
**14. Backup required**: Yes, same as above.
**15. Rollback procedure**: Same pattern as above.
**16. Restart required**: **Yes**, same reason as above.

---

## 4. `observations.json`

**2. Authoritative copy**: `fastapi_service/data/learning_observations/observations.json` (Copy B)
**3. Non-authoritative copy**: `data/learning_observations/observations.json` (Copy A) — same caveat as store #1: not "worthless," genuinely disjoint real data.

**4. SHA-256 / size / timestamp**:
| | Copy A | Copy B |
|---|---|---|
| SHA-256 | `87a15cadca5ce14526f8c4513e9fcb1a6aeb13d515b06057ee48f4d71d27740f` | `52a5646a73985194456fcd69ba20e950ed391f3f100cf8b86832596b0a337773` |
| Size | 7,883 B | 15,763 B |
| mtime | 2026-09-17 12:25:10 (stale) | 2026-10-06 07:00:32 |

**5. Record counts**: A = 11, B = 22.

**6. Content differences**: **Zero key overlap** (0 of 11 ∩ 22) — same genuinely-disjoint pattern as store #1, not a completeness gradient. Each record (`observation_id`, `evidence_id`, `canonical_customer_id`, `source_type`, `feature_payload`, etc.) is a real, structured learning observation.

**7. Which records are production data**: All 33 real records across both copies — no test-origin marker field exists in this store's schema at all (unlike store #1's `trigger` field); nothing here is labeled or identifiable as test noise.

**8. Which records are test/manual noise**: None identified.

**9. What would be preserved**: All 33 real, distinct observation records.

**10. What would be merged**: Union by `observation_id` (collision-free, confirmed).

**11. What would be discarded, if anything**: Nothing.

**12. Why that decision is safe**: Same reasoning as store #1 — zero-collision union merge, full provenance preserved.

**13. Exact proposed migration/merge operation**: Identical union-merge pattern to store #1 (new timestamped file, verify count = 11+22=33, manual review, replace + path-fix + archive originals).
**14. Backup required**: Yes.
**15. Rollback procedure**: Same pattern as above.
**16. Restart required**: **Yes**.

---

## 5. `safe_action_records.json`

**2. Authoritative copy**: `fastapi_service/data/agent_reports/safe_action_records.json` — the only real copy.
**3. Non-authoritative copy**: **None exists** — no repo-root copy has ever been written.

**4. SHA-256 / size / timestamp**: `aee5eaeae646ab0df139aac51b713a4d6db31c01cc8979b634759dc9a10a1ac5`, 995 B, mtime 2026-09-03 18:01:34.

**5. Record counts**: 2 records (a JSON list).

**6. Content differences**: N/A — single copy.

**7. Which records are production data**: Both — real `action_type: "create_review_item"` records with real-looking content (`"Prioritize collection follow-up on CRITICAL-risk clients first."`, real `risk_level: "critical"`, real `supporting_agents`).

**8. Which records are test/manual noise**: None identified — no test marker on either record.

**9. What would be preserved**: Both records, verbatim.

**10. What would be merged**: Nothing to merge — this is a **location migration**, not a merge: copy the one real file to the canonical repo-root location.

**11. What would be discarded, if anything**: Nothing.

**12. Why that decision is safe**: There is only one real copy; copying it (never moving/deleting the original) to a second, correct location and then redirecting future reads/writes there is strictly additive until the old copy is separately, deliberately retired.

**13. Exact proposed migration/merge operation**:
```
1. Verify hash matches this document's.
2. Copy (cp, not mv) the real file byte-for-byte to:
   data/agent_reports/safe_action_records.json
3. Verify the new copy's SHA-256 matches the original exactly.
4. Apply the path fix to safe_action_executor.py (anchor to repo root).
5. Leave the original fastapi_service copy in place (do not delete) as a
   rollback reference until the new location has been live-verified for
   a reasonable period.
```
**14. Backup required**: Yes, in the sense that step 2's copy IS the backup-equivalent safeguard (the original is untouched) — no separate backup beyond that is strictly needed for this low-stakes, 995-byte, single-copy store, though running a full scheduled backup immediately before is still good practice and costs nothing.
**15. Rollback procedure**: Delete the new repo-root copy (the original fastapi-service copy was never touched); `git revert` the path fix.
**16. Restart required**: **Yes**, to activate the path fix.

---

## 6. `action_center_records.json`

**2. Authoritative copy**: `fastapi_service/data/agent_reports/action_center_records.json` — the only real copy.
**3. Non-authoritative copy**: **None exists**.

**4. SHA-256 / size / timestamp**: `906aee282ef73146e2ef2f9019ee323a5e0670c8173c20a226100a8e6a9c1d15`, 34,246 B, mtime 2026-09-30 11:42:27.

**5. Record counts**: 28 records (a JSON dict, keyed by `action_id`).

**6. Content differences**: N/A — single copy.

**7. Which records are production data**: All 28 — confirmed real content (e.g. `"title": "Review: Demo Customer 13 — meaningful outstanding exposure"`, real `source_insight_id`/`source_recommendation_id` cross-references into the real recommendation feed).

**8. Which records are test/manual noise**: None identified.

**9-12**: Same reasoning as store #5 — single real copy, nothing to merge, a pure location migration is safe because it's additive (copy, never move).

**13. Exact proposed migration/merge operation**: Identical copy-first pattern to store #5, targeting `data/agent_reports/action_center_records.json`, then path-fix `action_store.py`.
**14. Backup required**: Yes, recommended (full backup before the copy step).
**15. Rollback procedure**: Delete the new repo-root copy; `git revert` the path fix.
**16. Restart required**: **Yes**.

---

## 7. `approval_records.json`

**2. Authoritative copy**: `fastapi_service/data/agent_reports/approval_records.json` — the only real copy.
**3. Non-authoritative copy**: **None exists**.

**4. SHA-256 / size / timestamp**: `c18ebce64d261512bacd3df814e5aaf6a94d658db810bdc149c1b76a65f0bc9a`, 2,915 B, mtime 2026-10-05 11:53:29.

**5. Record counts**: 2 records (dict, keyed `act_46c481e6a4ac346c`, `act_92742b61df0e3df3`).

**6. Content differences**: N/A — single copy.

**7-8. Production vs. noise**: Not independently re-verified field-by-field this document (the keys match the Approval Engine's real ID format, consistent with genuine records); no explicit test marker observed in the keys themselves.

**9-12**: Same reasoning as store #5/#6 — single real copy, pure additive location migration.

**13. Exact proposed migration/merge operation**: Identical copy-first pattern, targeting `data/agent_reports/approval_records.json`, then path-fix `approval_store.py`.
**14. Backup required**: Yes, recommended.
**15. Rollback procedure**: Same pattern.
**16. Restart required**: **Yes**.

---

## 8. `automation_kill_switch.json` — SAFETY-CRITICAL, extra caution warranted

**2. Authoritative copy**: `fastapi_service/data/agent_reports/automation_kill_switch.json` — the only real copy.
**3. Non-authoritative copy**: **None exists**.

**4. SHA-256 / size / timestamp**: `37827c78db682f6b6292e03748923b1322f717ed4f10a0054e404853bcad22f6`, 2,921 B, mtime 2026-10-01 00:13:45.

**5. Record counts**: 1 current-state object + 12 history entries.

**6. Content differences**: N/A — single copy. Current state: `"active": false`.

**7. Which records are production data — IMPORTANT, do not treat uniformly**: Of the 12 history entries, **4 are attributed to `changed_by: "Demo Person 02"`** (role `md`, no `reason` text) — this name does **not** carry an obvious test/dev label (unlike the other 8 entries, explicitly named `test_md`, `p9_md`, `remediation_test_md`, each WITH an explanatory `reason` referencing a specific test). A full, dedicated follow-up investigation of these 4 events (cross-referencing `users.json`, `login_history.json`, both copies of `agent_activity_log.json`, and the actual source code of the endpoint whose activity surrounds them) was performed — see **§7A below** for the complete evidence and classification. **Classification: CONFIRMED PRODUCTION** (a real, authenticated action by the real business MD through the live production system) — **the specific business reason for the toggle remains unrecorded and unknowable from logs alone**, and per this phase's own rule, these 4 records must be preserved exactly as-is regardless of classification.

**8. Which records are test/manual noise**: The other 8 history entries — all explicitly self-labeled test activity with explanatory reasons (e.g. *"Phase 7 critical safety test"*, *"Production Readiness Remediation — live Kill Switch verification test complete, restoring to original inactive state"*).

**9. What would be preserved**: The entire real file, unchanged in content — this is a location migration, not a content edit.

**10. What would be merged**: Nothing — single copy.

**11. What would be discarded, if anything**: Nothing, ever — this file's full history (including the ambiguous Demo Person 02 entries) must be preserved exactly as-is regardless of what it's later determined to mean.

**12. Why that decision is safe**: A copy-then-redirect operation changes nothing about the file's content, only adds a second, correctly-located copy — the real risk this phase is managing isn't the migration itself, it's correctly timing it so the live Kill Switch singleton is never, even briefly, reading from an inconsistent or empty state during the changeover.

**13. Exact proposed migration/merge operation** — the most conservative of all 8, given the safety role:
```
1. Verify hash matches this document's.
2. Read the LIVE current Kill Switch state via the existing, real,
   read-only get_automation_status tool (NOT by reading the file
   directly) immediately before the copy, to have an independent,
   application-level confirmation of "active: false" (or whatever it is
   at execution time) alongside the file-level evidence.
3. Copy (never move) the real file byte-for-byte to:
   data/agent_reports/automation_kill_switch.json
4. Verify the new copy's SHA-256 matches the original exactly.
5. Apply the path fix to kill_switch.py.
6. IMMEDIATELY after the accompanying restart (step 16), re-check the
   live Kill Switch state via the same read-only tool used in step 2 and
   confirm it still reports the identical state — this is the one
   extra verification step this store gets that the others don't.
7. Leave the original fastapi_service copy in place (never delete).
```
**14. Backup required**: Yes — same as the others, plus step 2's independent live-state read serves as an additional, application-level "backup" of the state itself (not just the file).
**15. Rollback procedure**: If step 6's post-restart state check does not match, STOP immediately, do not proceed with any further phase work, and treat it as a live incident requiring your immediate attention — this is the one store in this proposal where a rollback should be treated as urgent rather than routine. Routine rollback (file-level only): delete the new repo-root copy; `git revert` the path fix.
**16. Restart required**: **Yes** — and this is the one restart in this entire proposal that should be bracketed by the extra live-state check in step 6 above, beyond the standard Phase 71A/72 restart-verification procedure.

---

## 7A. Dedicated investigation — the 4 "Demo Person 02" Kill Switch events

Performed as a focused, read-only follow-up, before any reconciliation or restart. No data was modified; the Kill Switch itself was never touched; no test records were created. Every claim below is sourced from a specific, named file — nothing is inferred from the username alone.

### 1. Exact timestamps

| # | Timestamp (UTC) |
|---|---|
| 1 | 2026-09-29T11:35:24.648824+00:00 |
| 2 | 2026-09-29T11:35:35.595264+00:00 |
| 3 | 2026-09-29T15:27:44.166351+00:00 |
| 4 | 2026-09-29T15:27:58.777324+00:00 |

### 2. Enabled/disabled state transitions

| # | previous_value | new_value | Meaning |
|---|---|---|---|
| 1 | `false` | `true` | Kill Switch turned ON |
| 2 | `true` | `false` | Kill Switch turned OFF (11 seconds later) |
| 3 | `false` | `true` | Kill Switch turned ON again |
| 4 | `true` | `false` | Kill Switch turned OFF again (14 seconds later) |

Both pairs independently went ON then OFF within seconds — at no point did the Kill Switch remain active for any meaningful duration under these 4 events.

### 3. Available reason/source/correlation/request metadata

The raw history record itself carries exactly these fields: `changed_by: "Demo Person 02"`, `role: "md"`, `previous_value`, `new_value`, `reason: null`, `timestamp`. **No `reason` text, no request ID, no IP address, and no correlation ID exist in the stored record for any of the 4 events** — this is the complete set of fields the Kill Switch store schema captures; nothing was omitted from this report.

Cross-referenced, independent sources (all read-only):

- **`users.json`**: `Demo Person 02` is a real, registered account — `role: "md"`, `name: "Demo Person 02"` — distinct in kind from the system's one explicitly-test-labeled account (`test_qa`, `name: "QA Test User"`). This is the real business's actual MD account.
- **`login_history.json`** (341 total records): 3 successful `Demo Person 02` logins exist for 2026-09-29, **all clustered at 11:25:59, 11:26:17, and 11:33:35 UTC — the last one just 1 minute 49 seconds before the first Kill Switch toggle**. No further login event exists that day (including nothing near the 15:27 pair) — but see the session-continuity finding below for why that is not exculpatory evidence either way.
- **Session continuity** (`server/src/auth/jwt.ts`): access tokens expire in 15 minutes, but a 7-day httpOnly refresh-token cookie silently re-mints a new access token on demand (confirmed in code) **without creating a new `login_history` entry** — a `login_history` entry is only ever written at actual credentialed login, not at silent refresh. This fully explains the absence of a fresh login near the 15:27 pair: a session begun at 11:33 could legitimately still be active, via normal silent refresh, nearly 4 hours later.
- **`agent_activity_log.json` (fastapi_service copy) — the decisive piece of evidence**: both toggle pairs are immediately preceded and followed by a tight cluster of exactly 4 agent-execution log entries, in this exact order: `sales_intelligence_agent.execute()` → `outstanding_agent.execute()` → `inventory_agent.execute()` → `business_monitoring_agent.execute()` (11:33:51–11:34:40 for the first pair; 15:27:31–15:27:49 for the second). **This exact 4-agent sequence, in this exact order, is precisely what `fastapi_service/routers/agent_core_test.py`'s real `POST /daily-summary` endpoint dispatches** (confirmed by reading that endpoint's own source: `sales_intelligence_agent` → `outstanding_agent` → `inventory_agent` → `business_monitoring_agent`, lines 180-214) — **this is the exact endpoint the real, live Command Center page calls (`getDailySummary()`, confirmed in Phase 71's own audit) to load its daily business briefing, and it is restricted to `role == "md"` only.**
- **Why the `"manual_test_api"` trigger label on these surrounding entries does NOT mean "developer test"**: that string is hardcoded once, in the shared `_dispatch()` helper every endpoint in `agent_core_test.py` uses (confirmed in code, line 80) — including the real production `/daily-summary` endpoint. It is applied uniformly to every call through this router, genuine Command Center page loads included. The label's name is a historical artifact of this router's original Phase 2-4 purpose; it does not reliably distinguish a developer's manual single-agent test from a real user's production page view.
- **Calibration check against a KNOWN, explicitly-labeled test event**: the `remediation_test_md` Kill Switch entry (2026-09-30T18:43:37, explicitly reasoned *"Production Readiness Remediation — live Kill Switch verification test"*) has **no surrounding agent-execution cluster at all** in the activity log — just the bare activate/deactivate pair, nothing else nearby. This is a materially different, sparser pattern than the Demo Person 02 events, which are each embedded in a rich, realistic page-load-shaped cluster. This comparison is evidence the Demo Person 02 pattern looks more like real page-view traffic than a scripted single-feature test.

### 4. Classification

**CONFIRMED PRODUCTION.**

This classification means: a real, successfully-authenticated action by the system's actual registered MD account, through the system's real, live `/daily-summary`-serving Command Center page and the real `automation_kill_switch.activate()`/`deactivate()` code path — not a developer or QA test account, and not a bare, isolated toggle with no other corroborating real-session activity around it.

**What this classification explicitly does NOT establish**: the underlying business reason Demo Person 02 toggled the Kill Switch twice, each time for only 10-15 seconds, is genuinely unknown and unrecoverable from any read-only log evidence available — no `reason` text was recorded for these 4 events (unlike every one of the other 8). This could represent the MD briefly, deliberately testing the Kill Switch's own effect while reviewing the dashboard, a momentary accidental click immediately self-corrected, or a genuine (if very brief) real operational need — logs alone cannot distinguish between these, and this report does not guess further.

**Preservation requirement**: regardless of this classification, per this phase's own absolute rule, these 4 records — along with the other 8 — must be preserved byte-for-byte, exactly as they exist today, in any future reconciliation. "Confirmed production" does not change §9-11's proposed operation for this store in any way: the file is still migrated as a whole, unedited, with nothing added, removed, or reclassified within it.

---

## Summary table

| STORE | AUTHORITATIVE COPY | NON-AUTHORITATIVE COPY | ACTION | DATA LOSS RISK | RESTART REQUIRED |
|---|---|---|---|---|---|
| `agent_activity_log.json` | `fastapi_service/data/agent_reports/` | `data/agent_reports/` | Union merge (zero-collision, 500+360=860 records preserved) | **None** if executed as specified — both real, both preserved | **Yes** |
| `alert_lifecycle.json` | `fastapi_service/data/agent_reports/` | `data/agent_reports/` | Content adoption (B supersedes A for all 8 shared records) | **None** — B strictly dominates A on every record | **Yes** |
| `learning_evidence.json` | `fastapi_service/data/agent_reports/` | `data/agent_reports/` | Content adoption (B supersedes A, uniform 4x dominance on all 11 records) | **None** — B strictly dominates A, zero exceptions | **Yes** |
| `observations.json` | `fastapi_service/data/learning_observations/` | `data/learning_observations/` | Union merge (zero-collision, 11+22=33 records preserved) | **None** if executed as specified | **Yes** |
| `safe_action_records.json` | `fastapi_service/data/agent_reports/` | none (single copy) | Copy to repo-root canonical location, then path-fix | **None** — original never touched | **Yes** |
| `action_center_records.json` | `fastapi_service/data/agent_reports/` | none (single copy) | Copy to repo-root canonical location, then path-fix | **None** — original never touched | **Yes** |
| `approval_records.json` | `fastapi_service/data/agent_reports/` | none (single copy) | Copy to repo-root canonical location, then path-fix | **None** — original never touched | **Yes** |
| `automation_kill_switch.json` | `fastapi_service/data/agent_reports/` | none (single copy) | Copy to repo-root canonical location, then path-fix, **with an extra pre/post live-state verification step** | **None** at the file level — flagged **safety-critical**: requires the extra live Kill-Switch-state check in §8.13 step 6. 4 of its 12 history entries (`Demo Person 02`) are now classified **CONFIRMED PRODUCTION** per the dedicated §7A investigation (real MD account, real login, real Command-Center-page-shaped surrounding activity) — business reason unrecorded; must be preserved byte-for-byte regardless | **Yes** |

---

**No action from this proposal has been taken. Awaiting your explicit approval — per-store, or for the full set — before any migration, merge, or restart is performed.**
