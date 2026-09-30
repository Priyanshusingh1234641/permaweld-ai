import os

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()


def _serve(filepath: str) -> Response:
    if not filepath or not os.path.exists(filepath):
        raise HTTPException(status_code=500, detail="Report generation failed")
    with open(filepath, "rb") as f:
        pdf_bytes = f.read()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{os.path.basename(filepath)}"'},
    )


@router.get("/full")
def full_report():
    from utils.pdf_generator import PermaweldPDFGenerator
    return _serve(PermaweldPDFGenerator().generate_full_report())


@router.get("/client/{client_name}")
def client_report(client_name: str):
    from utils.pdf_generator import PermaweldPDFGenerator
    return _serve(PermaweldPDFGenerator().generate_client_report(client_name))


@router.get("/monthly")
def monthly_report(month: str = "", year: int | None = None):
    from utils.pdf_generator import PermaweldPDFGenerator
    return _serve(PermaweldPDFGenerator().generate_monthly_report(month, year))


@router.get("/stock")
def stock_report():
    from utils.pdf_generator import PermaweldPDFGenerator
    return _serve(PermaweldPDFGenerator().generate_stock_report())


@router.get("/dispatch")
def dispatch_report():
    from utils.pdf_generator import PermaweldPDFGenerator
    return _serve(PermaweldPDFGenerator().generate_dispatch_report())


@router.get("/billing")
def billing_report():
    from utils.pdf_generator import PermaweldPDFGenerator
    return _serve(PermaweldPDFGenerator().generate_billing_report())
