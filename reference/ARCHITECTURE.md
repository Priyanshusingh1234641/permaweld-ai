# Permaweld AI — system architecture (MASTER TASK v4, Phase 11)

One diagram of the real v4 system as it exists today — every box below is a
real module/file this master task either built or confirmed already existed
and is wired up; nothing here is aspirational. **LIVE** (solid, green) means
it runs for real right now; **DISABLED / NOT YET DEPLOYED** (dashed, red)
means it is fully built but structurally blocked, by a deliberate flag or by
a missing prerequisite (Phase 10's own hosting prep), per this master task's
own hard safety rules (`reference/MASTER_V4_PROGRESS.md`'s own header).

```mermaid
flowchart TB
    classDef live fill:#1b6b3a,stroke:#0d3a1f,color:#ffffff
    classDef disabled fill:#8a2020,stroke:#4a1010,color:#ffffff,stroke-dasharray: 5 5
    classDef store fill:#274b6d,stroke:#132536,color:#ffffff
    classDef external fill:#5a5a5a,stroke:#2a2a2a,color:#ffffff

    subgraph Clients["People and external systems"]
        Desk["Desk1-4 / MD browsers"]:::live
        GemExt["GeM Chrome Extension<br/>(desk2, keyword scan on click only)"]:::live
        MetaWA["Meta WhatsApp Cloud servers"]:::external
    end

    subgraph Frontend["Next.js :3000"]
        NextApp["Dashboard, Approvals, Automation Center,<br/>Outstanding/Stock Intelligence, Tender, Settings..."]:::live
    end

    subgraph Backend["Express :4000 — thin proxy, JWT auth, role gating, schedulers"]
        Auth["JWT auth + requireMd/requireRole middleware"]:::live
        Routes["API routes -> FastAPI (pyClient)"]:::live
        Schedulers["Centralized schedule config (Phase 8)<br/>13 cron jobs: core x3, snapshot, tallyIngestion,<br/>alertObservation, dataIngestion, dailyReport,<br/>morningBriefing, businessReportDigest,<br/>quotationFollowup, collectionFollowup,<br/>stockManagerEmailFetch, tenderDeadlineReminder"]:::live
        WAWebhook["WhatsApp webhook<br/>/api/whatsapp-cloud/webhook<br/>HMAC-signature verified"]:::live
    end

    subgraph FastAPI["FastAPI :8000 — agent_core business logic"]
        RFQ["Smart RFQ Quote Agent (Phase 1)"]:::live
        PayChaser["Payment Chaser (Phase 2)"]:::live
        Challan["Challan Vision OCR -> Dispatch Ledger (Phase 3)"]:::live
        Tender["Tender Parser + deadline reminders, in-app only (Phase 4)"]:::live
        WAInbound["WhatsApp inbound routing -> RFQ / Challan"]:::disabled
        WAOutbound["WhatsApp outbound templates (3, pre-approved)"]:::disabled
        OutstandingIntel["Outstanding Intelligence<br/>30s TTL cache (Phase 9e)"]:::live
        StockIntel["Stock Intelligence<br/>30s TTL cache (Phase 9e)"]:::live
        SmartStock["Smart Stock Calculator<br/>(stock manager Excel report)"]:::live
        ApprovalEngine["ApprovalEngine + 5 draft stores<br/>(RFQ, Payment Chaser, Challan,<br/>Tender, WhatsApp outbound)"]:::live
        UnifiedApprovals["Unified /approvals read-aggregation (Phase 7)"]:::live
        ActionFirewall["Action Firewall<br/>SAFE / CONSEQUENTIAL / FORBIDDEN"]:::live
        AuditLog["Hash-chained Audit Log (Phase 7)"]:::live
        KillSwitch["Kill Switch<br/>LIVE_SEND_ENABLED = false"]:::disabled
    end

    subgraph DataStores["Data — no new database"]
        TallyDB[("Tally :9000<br/>READ-ONLY, never switches/closes companies")]:::store
        ExcelJSON[("Excel / JSON stores<br/>stock, outstanding, drafts, tenders,<br/>automation config, schedule overrides")]:::store
        DuckDB[("DuckDB analytics store<br/>query_metric() — sales/purchase/outstanding/stock")]:::store
        Outbox[("TEST MODE outbox<br/>email + WhatsApp, never a real send")]:::store
    end

    subgraph Hosting["Hosting Stage 1 — PREP ONLY, nothing installed (Phase 10)"]
        Tailscale["Tailscale private mesh<br/>NOT YET INSTALLED"]:::disabled
        CFTunnel["Cloudflare Tunnel, scoped to<br/>/api/whatsapp-cloud/webhook only<br/>NOT YET INSTALLED"]:::disabled
    end

    Desk --> NextApp
    NextApp --> Routes
    GemExt -. "CORS, localhost:4000 only today" .-> Routes
    MetaWA -. "blocked — no public URL yet" .-> CFTunnel
    CFTunnel -. "not deployed" .-> WAWebhook

    Routes --> Auth
    Routes --> RFQ
    Routes --> PayChaser
    Routes --> Challan
    Routes --> Tender
    Routes --> OutstandingIntel
    Routes --> StockIntel
    Routes --> SmartStock
    Routes --> UnifiedApprovals
    WAWebhook --> WAInbound
    WAInbound --> RFQ
    WAInbound --> Challan

    RFQ --> ApprovalEngine
    PayChaser --> ApprovalEngine
    Challan --> ApprovalEngine
    Tender --> ApprovalEngine
    WAOutbound --> ApprovalEngine
    ApprovalEngine --> UnifiedApprovals
    ApprovalEngine -. "every approve/reject" .-> AuditLog
    ActionFirewall -. "enforce(): raises on any forbidden action, no bypass" .-> ApprovalEngine

    RFQ --> ExcelJSON
    PayChaser --> ExcelJSON
    Challan --> ExcelJSON
    Tender --> ExcelJSON
    SmartStock --> ExcelJSON
    OutstandingIntel --> ExcelJSON
    StockIntel --> ExcelJSON
    OutstandingIntel -. "query_metric() for simple aggregates" .-> DuckDB
    Schedulers --> TallyDB
    Schedulers --> ExcelJSON

    PayChaser -. "reminder send" .-> KillSwitch
    WAOutbound -. "template send" .-> KillSwitch
    Schedulers -. "morningBriefing / businessReportDigest" .-> KillSwitch
    KillSwitch -. "blocked while false — TEST MODE only" .-> Outbox

    Desk -. "once Tailscale is installed" .-> Tailscale
    Tailscale -. "private, once installed" .-> NextApp
```

## Legend

| Style | Meaning |
|---|---|
| **Solid green** | Running for real today — no flag blocks it, confirmed live during this master task. |
| **Dashed red** | Fully built, deliberately not active — a safety flag (`WHATSAPP_ENABLED`, `LIVE_SEND_ENABLED`) is off, or a prerequisite (a public URL, an installed tunnel) doesn't exist yet. |
| **Blue (data stores)** | Where real data actually lives — no new database was introduced anywhere in this master task; every store above is a pre-existing file format (Excel, JSON) or the one pre-existing DuckDB analytics file. |
| **Gray (external)** | Outside this codebase entirely — Meta's own infrastructure. |

## What "DISABLED / NOT YET DEPLOYED" means for each box, specifically

- **Kill Switch (`LIVE_SEND_ENABLED = false`)** — the single master gate every real
  outbound send (Payment Chaser reminders, WhatsApp templates, the Morning
  Briefing/Business Report Digest's own queued sends) passes through before
  it could ever leave this app. While false, every one of those paths writes
  a TEST MODE outbox entry instead and nothing else. This is a deliberate,
  explicit owner decision to flip — never something any phase in this master
  task changed.
- **WhatsApp inbound/outbound (`WHATSAPP_ENABLED = false`)** — built in full
  (Phase 6): a text message would become a real RFQ draft, a photo a real
  Challan draft, an approved template would queue for real send — but this
  flag plus the Kill Switch both gate it off today. The webhook route itself
  is live and HMAC-verified (so it is safe to eventually expose publicly),
  but nothing reaches it yet because of the next item.
- **Cloudflare Tunnel / Tailscale** — Phase 10 produced the step-by-step
  checklist and config templates (`reference/HOSTING_STAGE1_SETUP.md`,
  `reference/hosting/`) but explicitly did not install or run either tool.
  Until the tunnel exists, Meta has no URL to deliver anything to, and until
  Tailscale exists, no desk/MD device reaches this app from outside the
  office network.

## What is genuinely live right now (the rest of the diagram)

Every agent (RFQ, Payment Chaser, Challan→Dispatch Ledger, Tender), the
Outstanding/Stock Intelligence services (now with a 30-second cache per Phase
9e), Smart Stock, the unified Approval Center, the Action Firewall's static
guarantees, the hash-chained Audit Log, the GeM Chrome Extension (from the
office PC only, until Phase 10's Tailscale step is carried out), and all 13
centrally-configured scheduled jobs (Phase 8) run continuously today, reading
real Tally/Excel data and writing only to this app's own existing stores —
never to Tally, never to a real bank/payment rail (the Action Firewall's own
static-scan tests, `tests/test_phase_v4_action_firewall.py`, prove no such
code path exists anywhere in the repository).

See `reference/MASTER_V4_PROGRESS.md` for the full phase-by-phase build log
each box above came from, and `reference/HOSTING_PLAN.md` /
`reference/HOSTING_STAGE1_SETUP.md` for what moving the dashed-red hosting
boxes to solid-green actually requires.
