import sys

# The wrapped utils/*.py modules print emoji (e.g. tender_loader.py's "✅"),
# which crashes with UnicodeEncodeError under Windows when this process's
# stdout isn't a UTF-8 console (e.g. redirected to a log file by uvicorn).
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from core import config
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from routers import (
    accounts,
    action_center,
    agent_core_approvals,
    agent_core_operations,
    agent_core_test,
    ai_chat,
    alert_acknowledgements,
    alert_lifecycle,
    alerts,
    analyst_feedback,
    analytics,
    audit_log,
    contribution,
    backup,
    business_intelligence,
    business_performance,
    business_report_digest,
    client,
    collection_intelligence,
    command_center,
    customer_history,
    customer_identity,
    daily_report,
    daily_snapshot,
    data_accuracy,
    data_entry,
    data_ingestion,
    doc_reader,
    forecasting,
    gem_extension,
    gmail,
    health,
    import_planning,
    invoices,
    learning,
    live_sync,
    memory,
    morning_briefing,
    notifications,
    outstanding_intelligence,
    overview,
    pattern_intelligence,
    predictions,
    presentation,
    quarter_validation,
    quotation,
    quotation_followup,
    reports,
    sales,
    search,
    smart_stock,
    stock,
    stock_intelligence,
    stock_manager_reports,
    tally,
    tally_connect,
    tender,
    test_outbox,
    visit_tracker,
    voice_tts,
    whatsapp_cloud,
)

app = FastAPI(title="Permaweld AI Service")



# Routes hit directly by the browser (not proxied through Express), so they
# can't carry the internal shared-secret header: the OAuth redirect dance
# only works if Google's redirect and the user's browser can reach these URLs
# directly on 127.0.0.1.
#
# /health/ready (Phase 44) joins /health here for the same reason /health
# already was: an external process supervisor / container healthcheck /
# ops script needs to reach it without knowing the internal shared secret.
# It never returns secrets or business data — only ok/unavailable status
# strings and generic exception type names (see health.py).
_PUBLIC_PATHS = {"/health", "/health/ready", "/gmail/oauth/callback"}


@app.middleware("http")
async def require_shared_secret(request: Request, call_next):
    # Defense-in-depth: this service is bound to 127.0.0.1 only (never exposed
    # externally), but still require the header Express sends on every call.
    if request.url.path not in _PUBLIC_PATHS and not request.url.path.startswith("/gmail/connect/"):
        if request.headers.get("x-internal-secret") != config.FASTAPI_SHARED_SECRET:
            return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
    return await call_next(request)


app.include_router(health.router)
app.include_router(overview.router, prefix="/overview")
app.include_router(stock.router, prefix="/stock")
app.include_router(search.router, prefix="/search")
app.include_router(sales.router, prefix="/sales")
app.include_router(tender.router, prefix="/tender")
app.include_router(accounts.router, prefix="/accounts")
app.include_router(client.router, prefix="/client")
app.include_router(data_entry.router, prefix="/data-entry")
app.include_router(data_ingestion.router, prefix="/data-ingestion")
app.include_router(daily_report.router, prefix="/daily-report")
app.include_router(tally.router, prefix="/tally")
app.include_router(alerts.router, prefix="/alerts")
app.include_router(alert_acknowledgements.router, prefix="/alert-acknowledgements")
app.include_router(alert_lifecycle.router, prefix="/agent-core/alert-lifecycle")
app.include_router(predictions.router, prefix="/predictions")
app.include_router(analytics.router, prefix="/analytics")
# MASTER TASK v4, Phase 7 — the hash-chained, append-only audit log.
app.include_router(audit_log.router, prefix="/audit-log")
# Contribution engine, 2026-12-14 (the MD's brief). md-only, read-only;
# the role is checked in the router as well as in Express.
app.include_router(contribution.router, prefix="/contribution")
app.include_router(quotation.router, prefix="/quotation")
app.include_router(quotation_followup.router, prefix="/quotation-followup")
app.include_router(collection_intelligence.router, prefix="/collection-intelligence")
app.include_router(visit_tracker.router, prefix="/visit-tracker")
# Voice Phase 3 (master task Part 6) — Sarvam TTS. Mirrors ai_chat's own
# registration pattern exactly (no auth dependency here either — role/
# username come from the verified-JWT-derived request body, same as
# every other ai_chat-adjacent endpoint).
app.include_router(voice_tts.router, prefix="/voice/tts")
# MASTER TASK v4, Phase 6 — WhatsApp Cloud API, built but kept
# structurally disabled (WHATSAPP_ENABLED=false by default).
app.include_router(whatsapp_cloud.router, prefix="/whatsapp-cloud")
app.include_router(backup.router, prefix="/backup")
app.include_router(reports.router, prefix="/reports")
app.include_router(tally_connect.router, prefix="/tally-connect")
app.include_router(forecasting.router, prefix="/forecasting")
app.include_router(import_planning.router, prefix="/import-planning")
app.include_router(invoices.router, prefix="/invoices")
app.include_router(presentation.router, prefix="/presentation")
app.include_router(doc_reader.router, prefix="/doc-reader")
# MASTER TASK v4, Phase 5 — GeM Chrome Extension backend.
app.include_router(gem_extension.router, prefix="/gem-extension")
app.include_router(gmail.router, prefix="/gmail")
app.include_router(notifications.router, prefix="/notifications")
app.include_router(live_sync.router, prefix="/live-sync")
app.include_router(quarter_validation.router, prefix="/quarter-validation")
app.include_router(command_center.router, prefix="/command-center")
app.include_router(agent_core_test.router, prefix="/agent-core-test")
app.include_router(agent_core_approvals.router, prefix="/agent-core")
app.include_router(agent_core_operations.router, prefix="/agent-core")
app.include_router(daily_snapshot.router, prefix="/daily-snapshot")
app.include_router(data_accuracy.router, prefix="/data-accuracy")
app.include_router(analyst_feedback.router, prefix="/analyst-feedback")
app.include_router(memory.router, prefix="/memory")
app.include_router(learning.router, prefix="/learning")
app.include_router(outstanding_intelligence.router, prefix="/outstanding-intelligence")
app.include_router(stock_intelligence.router, prefix="/stock-intelligence")
app.include_router(stock_manager_reports.router, prefix="/stock-manager-reports")
app.include_router(smart_stock.router, prefix="/smart-stock")
app.include_router(morning_briefing.router, prefix="/morning-briefing")
app.include_router(business_report_digest.router, prefix="/business-report-digest")
app.include_router(test_outbox.router, prefix="/test-outbox")
app.include_router(customer_history.router, prefix="/customer-history")
app.include_router(pattern_intelligence.router, prefix="/pattern-intelligence")
app.include_router(customer_identity.router, prefix="/customer-identity")
app.include_router(business_intelligence.router, prefix="/business-intelligence")
app.include_router(business_performance.router, prefix="/business-performance")
app.include_router(action_center.router, prefix="/action-center")
app.include_router(ai_chat.router, prefix="/ai/chat")
