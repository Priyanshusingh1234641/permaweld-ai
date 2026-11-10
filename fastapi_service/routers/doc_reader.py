from datetime import date as date_type
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()

IMAGE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}


@router.post("/extract")
async def extract(file: UploadFile = File(...)):
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    data = await file.read()

    if ext == "pdf":
        from document_reader import extract_from_pdf
        result = await run_in_threadpool(extract_from_pdf, data)
    elif ext in IMAGE_TYPES:
        from document_reader import extract_from_image
        result = await run_in_threadpool(extract_from_image, data, IMAGE_TYPES[ext])
    else:
        raise HTTPException(status_code=400, detail="Unsupported file type — use PDF, PNG, JPG, or WEBP")

    return result


class SaveRequest(BaseModel):
    data: dict


@router.post("/save-to-billing")
def save_to_billing(body: SaveRequest):
    from document_reader import save_to_billing as _save
    if not _save(body.data):
        raise HTTPException(status_code=500, detail="Failed to save — billing_data.xlsx must already exist")
    return {"status": "ok"}


@router.post("/save-to-tender")
def save_to_tender(body: SaveRequest):
    from document_reader import save_to_tender as _save
    if not _save(body.data):
        raise HTTPException(status_code=500, detail="Failed to save — tender_data.xlsx must already exist")
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Challan Vision OCR — MASTER TASK v4, Phase 3
# ---------------------------------------------------------------------------


def _map_permission_error(exc: PermissionError) -> HTTPException:
    return HTTPException(status_code=403, detail=str(exc))


@router.post("/extract-challan")
async def extract_challan(file: UploadFile = File(...), role: str = "desk4", username: str = "unknown"):
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext != "pdf" and ext not in IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported file type — use PDF, PNG, JPG, or WEBP")
    data = await file.read()

    from services.challan_intake_service import extract_challan as _extract

    try:
        return await run_in_threadpool(_extract, data, ext, role, username, file.filename or "upload")
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/challan-drafts")
def list_challan_drafts(role: str = "desk4", status: str | None = None) -> dict[str, Any]:
    from services.challan_intake_service import list_drafts

    try:
        return list_drafts(role, status)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.get("/challan-drafts/{draft_id}")
def get_challan_draft(draft_id: str, role: str = "desk4") -> dict[str, Any]:
    from services.challan_intake_service import get_draft

    try:
        return get_draft(draft_id, role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class ChallanDispatchEntryInput(BaseModel):
    date: date_type
    category: str = ""
    product: str
    client_name: str
    place: str = ""
    qty_dispatched: float
    invoice_no: str = ""
    courier: str = ""
    docket_no: str = ""
    remarks: str = ""


class ApproveChallanDraftRequest(BaseModel):
    role: str
    username: str
    entries: list[ChallanDispatchEntryInput]


@router.post("/challan-drafts/{draft_id}/approve")
def approve_challan_draft(draft_id: str, body: ApproveChallanDraftRequest) -> dict[str, Any]:
    from services.challan_intake_service import approve_draft

    try:
        return approve_draft(draft_id, body.role, body.username, [e.model_dump() for e in body.entries])
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409 if "already decided" in str(exc) else 400, detail=str(exc)) from exc


class RejectChallanDraftRequest(BaseModel):
    role: str
    username: str
    reason: str | None = None


@router.post("/challan-drafts/{draft_id}/reject")
def reject_challan_draft(draft_id: str, body: RejectChallanDraftRequest) -> dict[str, Any]:
    from services.challan_intake_service import reject_draft

    try:
        return reject_draft(draft_id, body.role, body.username, reason=body.reason)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
