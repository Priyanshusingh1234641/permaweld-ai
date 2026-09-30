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
