import json
import os

import pandas as pd
from fastapi import APIRouter, HTTPException

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set
from services.data_helpers import load_billing_df

from agent_core.alerts.legacy_alert_access import KNOWN_ROLES, filter_legacy_alerts_for_role

router = APIRouter()

# Smart Features Phase 8 Part 1 — this endpoint predates Phase 3's role-gated
# intelligence endpoints and originally had NO role filtering at all
# (`requireAuth` only on the Express side): any authenticated user of any
# role could see every group, including cross-desk customer names and
# rupee amounts. `web/`'s own /alerts route confirms this — it renders
# every group unconditionally and is not wrapped in a RoleRoute, unlike
# every other page in that app (see LEGACY_ALERT_ENDPOINT_SECURITY_REPORT.md
# for the full audit). `web/` is a real, active consumer of this endpoint
# (Alerts.tsx, Sidebar.tsx's unread badge) and must not be modified or
# broken, so the RESPONSE SHAPE below is unchanged — only which groups are
# populated changes per role. The real filtering logic lives in
# agent_core/alerts/legacy_alert_access.py (thin HTTP layer here, same
# convention as every other router in this service).


def _compute_alerts() -> dict:
    alerts = {"outstanding": [], "billing": [], "stock": [], "tender": []}

    # ── Outstanding: Critical (>360d) / High (180-360d) ────────
    try:
        from utils.outstanding_loader import load_outstanding

        out_data = load_outstanding()
        df = out_data.get("sheet1", pd.DataFrame())
        if not df.empty and "aging_category" in df.columns:
            for _, row in df[df["aging_category"] == "Critical (>360 days)"].iterrows():
                alerts["outstanding"].append({
                    "priority": "CRITICAL",
                    "client": row.get("client_name", ""),
                    "amount": float(row.get("total_outstanding", 0) or 0),
                    "message": f"{row.get('client_name','')} — Rs {row.get('total_outstanding',0):,.0f} overdue >360 days",
                })
            for _, row in df[df["aging_category"] == "High (180-360 days)"].iterrows():
                alerts["outstanding"].append({
                    "priority": "HIGH",
                    "client": row.get("client_name", ""),
                    "amount": float(row.get("total_outstanding", 0) or 0),
                    "message": f"{row.get('client_name','')} — Rs {row.get('total_outstanding',0):,.0f} overdue 180-360 days",
                })
    except Exception:
        pass

    # ── Billing: pending invoices ───────────────────────────────
    try:
        billing = load_billing_df()
        if not billing.empty and "payment_status" in billing.columns:
            pending = billing[billing["payment_status"].astype(str).str.lower() == "pending"]
            for _, row in pending.head(20).iterrows():
                alerts["billing"].append({
                    "priority": "MEDIUM",
                    "client": row.get("client_name", ""),
                    "amount": float(row.get("outstanding_amount", 0) or 0),
                    "message": f"{row.get('client_name','')} — Invoice {row.get('invoice_no','')} pending",
                })
    except Exception:
        pass

    # ── Stock: out of stock / low stock ─────────────────────────
    try:
        from utils.stock_loader import get_stock_summary

        summary = get_stock_summary()
        oos = summary.get("out_of_stock", 0)
        low = summary.get("low_stock", 0)
        if oos:
            alerts["stock"].append({"priority": "CRITICAL", "message": f"{oos} products out of stock"})
        if low:
            alerts["stock"].append({"priority": "MEDIUM", "message": f"{low} products low on stock"})
    except Exception:
        pass

    # ── Tender: PO pending ───────────────────────────────────────
    try:
        from utils.tender_loader import get_combined_tender_df

        tdf = get_combined_tender_df()
        if not tdf.empty and "po_status" in tdf.columns:
            pending_pos = tdf[~tdf["po_status"].astype(str).str.lower().str.contains("received|order received", na=False)]
            if len(pending_pos) > 0:
                alerts["tender"].append({
                    "priority": "HIGH",
                    "message": f"{len(pending_pos)} tenders have PO pending",
                })
    except Exception:
        pass

    all_alerts = [a for group in alerts.values() for a in group]
    priority_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    all_alerts.sort(key=lambda a: priority_order.get(a.get("priority", "LOW"), 3))

    return {
        "groups": alerts,
        "critical_count": len([a for a in all_alerts if a["priority"] == "CRITICAL"]),
        "high_count": len([a for a in all_alerts if a["priority"] == "HIGH"]),
        "total_count": len(all_alerts),
    }


@router.get("")
def alerts(role: str):
    if role not in KNOWN_ROLES:
        raise HTTPException(status_code=403, detail=f"role '{role}' is not recognized")
    # The underlying computation is role-independent (same raw data for
    # everyone), so it is still cached once under the original key; the
    # per-role filter is applied fresh on every request, after the cache
    # read, so a cached response is never accidentally served across roles.
    data, _ = get_or_set("alerts:all", ttl=120, loader=_compute_alerts)
    return filter_legacy_alerts_for_role(data, role)


# ════════════════════════════════════════════════════════════
# CROSS-DESK NOTIFICATIONS — mirrors login_dashboard.py's
# _cdn_load/get_unread_notifs/mark_notif_read, shown on the Alerts page under
# "Cross-Desk Notifications". Written to by tender.py when a tender is
# marked Won/Lost.
# ════════════════════════════════════════════════════════════

_CDN_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\cross_desk_notifications.json"


def _cdn_load() -> list:
    try:
        if os.path.exists(_CDN_FILE):
            with open(_CDN_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return []


def _cdn_save(notifs: list):
    os.makedirs(os.path.dirname(_CDN_FILE), exist_ok=True)
    with open(_CDN_FILE, "w", encoding="utf-8") as f:
        json.dump(notifs, f, indent=2, ensure_ascii=False, default=str)


@router.get("/notifications")
def notifications(role: str):
    all_for_role = [n for n in _cdn_load() if role in n.get("to_desks", [])]
    unread = [n for n in all_for_role if role not in n.get("read_by", [])]
    return {"unread": list(reversed(unread)), "all": list(reversed(all_for_role))}


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(notif_id: str, role: str):
    notifs = _cdn_load()
    for n in notifs:
        if n["id"] == notif_id and role not in n.get("read_by", []):
            n.setdefault("read_by", []).append(role)
    _cdn_save(notifs)
    return {"status": "ok"}


@router.get("/notifications/unread-count")
def unread_count(role: str):
    count = len([n for n in _cdn_load() if role in n.get("to_desks", []) and role not in n.get("read_by", [])])
    return {"count": count}
