from datetime import date as date_type, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set, invalidate

router = APIRouter()


class VisitEntry(BaseModel):
    visit_date: date_type
    client_name: str
    location: str = ""
    purpose: str = ""
    contact_person: str = ""
    discussion: str = ""
    outcome: str = ""
    next_followup_date: date_type | None = None
    next_action: str = ""
    salesperson: str = ""


@router.get("")
def visits():
    def compute():
        from visit_tracker import load_visits
        df = load_visits()
        if df.empty:
            return {"rows": []}
        return {"rows": df.fillna("").to_dict(orient="records")}

    data, _ = get_or_set("visits:all", ttl=60, loader=compute)
    return data


@router.get("/followups-due")
def followups_due(days: int = 7):
    from visit_tracker import get_followups_due, get_overdue_followups

    due = get_followups_due(days)
    overdue = get_overdue_followups()
    return {
        "due": due.fillna("").to_dict(orient="records") if not due.empty else [],
        "overdue": overdue.fillna("").to_dict(orient="records") if not overdue.empty else [],
    }


@router.post("")
def save_visit_entry(body: VisitEntry):
    from visit_tracker import save_visit

    if not body.client_name:
        raise HTTPException(status_code=400, detail="client_name is required")

    data = {
        "Visit Date": str(body.visit_date),
        "Client Name": body.client_name,
        "Location": body.location,
        "Purpose": body.purpose,
        "Contact Person": body.contact_person,
        "Discussion": body.discussion,
        "Outcome": body.outcome,
        "Next Follow-up Date": str(body.next_followup_date) if body.next_followup_date else "",
        "Next Action": body.next_action,
        "Salesperson": body.salesperson,
        "Entry Date": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }

    if not save_visit(data):
        raise HTTPException(status_code=500, detail="Failed to save visit")
    invalidate("visits:")
    return {"status": "ok"}
