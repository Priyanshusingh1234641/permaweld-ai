import cookieParser from "cookie-parser";
import cors from "cors";
import express from "express";
import rateLimit from "express-rate-limit";
import { loginLimiterByIp, loginLimiterByUsername } from "./middleware/loginRateLimit";
import helmet from "helmet";

import { env } from "./config/env";
import { errorHandler } from "./middleware/errorHandler";
import accountsRoutes from "./routes/accounts.routes";
import agentCoreApprovalsRoutes from "./routes/agentCoreApprovals.routes";
import agentCoreOperationsRoutes from "./routes/agentCoreOperations.routes";
import agentCoreTestRoutes from "./routes/agentCoreTest.routes";
import adminRoutes from "./routes/admin.routes";
import alertAcknowledgementsRoutes from "./routes/alertAcknowledgements.routes";
import alertsRoutes from "./routes/alerts.routes";
import alertHistoryRoutes from "./routes/alertHistory.routes";
import analyticsRoutes from "./routes/analytics.routes";
import authRoutes from "./routes/auth.routes";
import backupRoutes from "./routes/backup.routes";
import clientRoutes from "./routes/client.routes";
import customerHistoryRoutes from "./routes/customerHistory.routes";
import customerIdentityRoutes from "./routes/customerIdentity.routes";
import dataAccuracyRoutes from "./routes/dataAccuracy.routes";
import businessIntelligenceRoutes from "./routes/businessIntelligence.routes";
import businessPerformanceRoutes from "./routes/businessPerformance.routes";
import businessReportDigestRoutes from "./routes/businessReportDigest.routes";
import actionCenterRoutes from "./routes/actionCenter.routes";
import aiChatRoutes from "./routes/aiChat.routes";
import analystFeedbackRoutes from "./routes/analystFeedback.routes";
import commandCenterRoutes from "./routes/commandCenter.routes";
import dailySnapshotRoutes from "./routes/dailySnapshot.routes";
import memoryRoutes from "./routes/memory.routes";
import morningBriefingRoutes from "./routes/morningBriefing.routes";
import dataEntryRoutes from "./routes/dataEntry.routes";
import dataIngestionRoutes from "./routes/dataIngestion.routes";
import dailyReportRoutes from "./routes/dailyReport.routes";
import quotationFollowupRoutes from "./routes/quotationFollowup.routes";
import collectionIntelligenceRoutes from "./routes/collectionIntelligence.routes";
import docReaderRoutes from "./routes/docReader.routes";
import gemExtensionRoutes from "./routes/gemExtension.routes";
import whatsappCloudRoutes from "./routes/whatsappCloud.routes";
import auditLogRoutes from "./routes/auditLog.routes";
import forecastingRoutes from "./routes/forecasting.routes";
import gmailRoutes from "./routes/gmail.routes";
import importPlanningRoutes from "./routes/importPlanning.routes";
import invoicesRoutes from "./routes/invoices.routes";
import learningRoutes from "./routes/learning.routes";
import liveSyncRoutes from "./routes/liveSync.routes";
import notificationsRoutes from "./routes/notifications.routes";
import outstandingIntelligenceRoutes from "./routes/outstandingIntelligence.routes";
import overviewRoutes from "./routes/overview.routes";
import patternIntelligenceRoutes from "./routes/patternIntelligence.routes";
import predictionsRoutes from "./routes/predictions.routes";
import presentationRoutes from "./routes/presentation.routes";
import quarterValidationRoutes from "./routes/quarterValidation.routes";
import quotationRoutes from "./routes/quotation.routes";
import reportsRoutes from "./routes/reports.routes";
import salesRoutes from "./routes/sales.routes";
import schedulerRoutes from "./routes/scheduler.routes";
import searchRoutes from "./routes/search.routes";
import settingsRoutes from "./routes/settings.routes";
import smartStockRoutes from "./routes/smartStock.routes";
import stockRoutes from "./routes/stock.routes";
import stockIntelligenceRoutes from "./routes/stockIntelligence.routes";
import stockManagerReportsRoutes from "./routes/stockManagerReports.routes";
import tallyConnectRoutes from "./routes/tallyConnect.routes";
import tallyRoutes from "./routes/tally.routes";
import freshnessRoutes from "./routes/freshness.routes";
import tenderRoutes from "./routes/tender.routes";
import contributionRoutes from "./routes/contribution.routes";
import testOutboxRoutes from "./routes/testOutbox.routes";
import visitTrackerRoutes from "./routes/visitTracker.routes";
import voiceTtsRoutes from "./routes/voiceTts.routes";

// Phase 14, Part 1 — extracted from index.ts (which previously built the app
// AND called app.listen()/started schedulers in one file, making it
// impossible to import the app for testing without binding a real port and
// starting real cron schedulers as a side effect). This file is responsible
// ONLY for building and configuring the Express app object — creation,
// middleware, and routes. It does NOT call app.listen() and does NOT start
// any scheduler. index.ts remains the only place that does either, so
// importing this module (e.g. from a test) is always side-effect-free.
//
// Every middleware/route line below is copied verbatim, in the same order,
// from index.ts's prior single-file version — no behavior change.
const app = express();

// INCIDENT FIX, 2026-12-07 — staff login OTPs silently never arrived.
//
// Every browser request reaches this process through two proxies
// (cloudflared -> Next.js's /api/* rewrite -> here), so the socket peer
// is ALWAYS 127.0.0.1 and `req.ip` was identical for every member of
// staff. Both rate limiters below therefore shared ONE bucket across the
// whole company: 5 login attempts per 15 minutes for everyone combined.
// A 429 is returned before the route handler runs, so no code was
// generated, no email was attempted, and nothing was written to
// login_history.json — the user just saw a generic error and no OTP.
//
// express-rate-limit had been reporting this itself since 2026-12-02 (the
// day the tunnel went up): ERR_ERL_UNEXPECTED_X_FORWARDED_FOR, "the
// 'X-Forwarded-For' header is set but the Express 'trust proxy' setting
// is false", 54 times into logs/express_task.log.
//
// "loopback" (not `true`, and not a hop count) is the safe setting here:
// this process binds to 127.0.0.1 only, so its one possible peer is the
// local Next.js proxy. Trusting exactly that hop makes req.ip the real
// client again without trusting an X-Forwarded-For from anyone who can
// reach the public tunnel.
app.set("trust proxy", "loopback");

// Explicit CSP (default-src 'self' matches next-app's same-origin rewrite
// proxy — this API is never meant to serve a third-party script/style/
// frame) and HSTS gated on env.isProd, same posture as every cookie's own
// `secure: env.isProd` above: no TLS terminates in front of this process
// in local dev (see PRODUCTION_READINESS_AUDIT.md), so forcing HSTS there
// would just break plain-HTTP local access.
app.use(
  helmet({
    contentSecurityPolicy: {
      directives: {
        defaultSrc: ["'self'"],
        frameAncestors: ["'none'"],
        objectSrc: ["'none'"],
      },
    },
    hsts: env.isProd ? { maxAge: 180 * 24 * 60 * 60, includeSubDomains: true } : false,
  })
);
if (env.isProd && env.corsAllowedOrigins === false) {
  console.warn(
    "[CORS] No CORS_ALLOWED_ORIGINS (or legacy WEB_ORIGIN) configured in production — " +
      "all cross-origin requests will be rejected. Set CORS_ALLOWED_ORIGINS to the real " +
      "deployed frontend origin(s) if any browser client needs to call this API cross-origin."
  );
}
app.use(
  cors({
    origin: env.corsAllowedOrigins,
    credentials: true,
  })
);
// MASTER TASK v4, Phase 6 — the WhatsApp Cloud API webhook needs the
// EXACT raw request bytes Meta sent to verify X-Hub-Signature-256 (a
// re-serialized, parsed-and-rebuilt JSON body can legitimately differ
// byte-for-byte and would make a genuine delivery look invalid) — its
// own router captures that raw buffer itself (express.raw(), scoped to
// just that one path), so the global JSON parser below must skip it
// rather than consuming the stream first.
const WHATSAPP_WEBHOOK_PATH = "/api/whatsapp-cloud/webhook";
app.use((req, res, next) => {
  if (req.path === WHATSAPP_WEBHOOK_PATH && req.method === "POST") return next();
  express.json()(req, res, next);
});
app.use(cookieParser());

const globalLimiter = rateLimit({ windowMs: 60 * 1000, limit: 120 });
app.use("/api", globalLimiter);

// INCIDENT FIX, 2026-12-07 — the login limiter is now keyed by
// USERNAME, with a loose per-IP ceiling underneath it as an anti-bot
// backstop. See middleware/loginRateLimit.ts for why.
app.use("/api/auth/login", loginLimiterByUsername, loginLimiterByIp);

app.get("/health", (_req, res) => res.json({ status: "ok" }));

app.use("/api/auth", authRoutes);
app.use("/api/overview", overviewRoutes);
app.use("/api/stock", stockRoutes);
app.use("/api/search", searchRoutes);
app.use("/api/sales", salesRoutes);
app.use("/api/tender", tenderRoutes);
// Contribution engine, 2026-12-14 (the MD's brief) — md-only, read-only.
app.use("/api/contribution", contributionRoutes);
app.use("/api/accounts", accountsRoutes);
app.use("/api/agent-core-test", agentCoreTestRoutes);
app.use("/api/agent-core/approvals", agentCoreApprovalsRoutes);
app.use("/api/agent-core/operations", agentCoreOperationsRoutes);
app.use("/api/client", clientRoutes);
app.use("/api/customer-history", customerHistoryRoutes);
app.use("/api/customer-identity", customerIdentityRoutes);
app.use("/api/business-intelligence", businessIntelligenceRoutes);
app.use("/api/business-performance", businessPerformanceRoutes);
app.use("/api/action-center", actionCenterRoutes);
app.use("/api/ai", aiChatRoutes);
app.use("/api/data-entry", dataEntryRoutes);
app.use("/api/data-ingestion", dataIngestionRoutes);
app.use("/api/daily-report", dailyReportRoutes);
app.use("/api/quotation-followup", quotationFollowupRoutes);
app.use("/api/collection-intelligence", collectionIntelligenceRoutes);
app.use("/api/tally", tallyRoutes);
app.use("/api/freshness", freshnessRoutes);
app.use("/api/alerts", alertsRoutes);
app.use("/api/alert-acknowledgements", alertAcknowledgementsRoutes);
app.use("/api/alert-history", alertHistoryRoutes);
app.use("/api/predictions", predictionsRoutes);
app.use("/api/analytics", analyticsRoutes);
app.use("/api/quotation", quotationRoutes);
app.use("/api/visit-tracker", visitTrackerRoutes);
// Voice Phase 3 (master task Part 6) — Sarvam TTS passthrough.
app.use("/api/voice", voiceTtsRoutes);
app.use("/api/backup", backupRoutes);
app.use("/api/reports", reportsRoutes);
app.use("/api/admin", adminRoutes);
app.use("/api/tally-connect", tallyConnectRoutes);
app.use("/api/forecasting", forecastingRoutes);
app.use("/api/import-planning", importPlanningRoutes);
app.use("/api/invoices", invoicesRoutes);
app.use("/api/learning", learningRoutes);
app.use("/api/presentation", presentationRoutes);
app.use("/api/doc-reader", docReaderRoutes);
// MASTER TASK v4, Phase 5 — GeM Chrome Extension backend.
app.use("/api/gem-extension", gemExtensionRoutes);
// MASTER TASK v4, Phase 6 — WhatsApp Cloud API, built but kept
// structurally disabled (WHATSAPP_ENABLED=false by default).
app.use("/api/whatsapp-cloud", whatsappCloudRoutes);
// MASTER TASK v4, Phase 7 — hash-chained audit log viewer.
app.use("/api/audit-log", auditLogRoutes);
app.use("/api/gmail", gmailRoutes);
app.use("/api/notifications", notificationsRoutes);
app.use("/api/live-sync", liveSyncRoutes);
app.use("/api/settings", settingsRoutes);
app.use("/api/scheduler", schedulerRoutes);
app.use("/api/quarter-validation", quarterValidationRoutes);
app.use("/api/command-center", commandCenterRoutes);
app.use("/api/daily-snapshot", dailySnapshotRoutes);
app.use("/api/analyst-feedback", analystFeedbackRoutes);
app.use("/api/memory", memoryRoutes);
app.use("/api/outstanding-intelligence", outstandingIntelligenceRoutes);
app.use("/api/stock-intelligence", stockIntelligenceRoutes);
app.use("/api/stock-manager-reports", stockManagerReportsRoutes);
app.use("/api/smart-stock", smartStockRoutes);
app.use("/api/morning-briefing", morningBriefingRoutes);
app.use("/api/business-report-digest", businessReportDigestRoutes);
app.use("/api/test-outbox", testOutboxRoutes);
// MASTER TASK v3, Part 2 — this registration was written and tested
// (dataAccuracy.routes.ts, next-app/lib/api/data-accuracy.ts) but never
// actually mounted here, found while wiring Part 4's own route alongside
// it (confirmed via git log -p that no commit, ever, added this line) —
// restoring it rather than leaving the already-built Data Accuracy page
// unreachable through the real Express chain.
app.use("/api/data-accuracy", dataAccuracyRoutes);
app.use("/api/pattern-intelligence", patternIntelligenceRoutes);

app.use(errorHandler);

export default app;
