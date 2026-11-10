"""
Permaweld Document Reader Agent
Upload PDF/Image → Auto extract data → Save to billing/tender
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import os
import base64
import json
from datetime import datetime
from utils.ai_helper import ask_claude

OUTPUT_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data\extracted_docs"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# MASTER TASK v4, Phase 3 fix — was hardcoded "claude-sonnet-4-6" (a stale
# model id) separately in both extract_from_image and extract_from_pdf.
# One real, current model id, reused everywhere in this file (including
# the new challan extractors below) — never a second stale copy.
CLAUDE_MODEL = "claude-sonnet-5"


def _strip_json_fence(raw: str) -> str:
    """Claude sometimes wraps its JSON answer in a ```json fence — strips
    it if present, otherwise returns the text unchanged. Was duplicated
    verbatim in extract_from_image/extract_from_pdf; factored out once
    here instead of a third copy for the new challan extractors."""
    raw = raw.strip()
    if "```json" in raw:
        return raw.split("```json")[1].split("```")[0].strip()
    if "```" in raw:
        return raw.split("```")[1].split("```")[0].strip()
    return raw


def extract_from_image(image_bytes: bytes, image_type: str = "image/jpeg") -> dict:
    """Extract data from image using Claude Vision"""
    import anthropic

    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    image_b64 = base64.standard_b64encode(image_bytes).decode("utf-8")

    prompt = """You are an expert document reader for an Indian industrial company.

Extract ALL data from this invoice/PO document and return ONLY valid JSON:

{
    "doc_type": "invoice" or "purchase_order" or "quotation" or "other",
    "doc_number": "invoice/PO number",
    "doc_date": "DD-MM-YYYY format",
    "client_name": "company/party name",
    "client_address": "address if visible",
    "gstin": "GST number if visible",
    "products": [
        {
            "name": "product name",
            "description": "description",
            "quantity": number,
            "unit": "KG/Nos/Ltrs etc",
            "rate": number,
            "amount": number,
            "gst_percent": number
        }
    ],
    "subtotal": number,
    "gst_amount": number,
    "total_amount": number,
    "payment_terms": "payment terms if visible",
    "delivery_date": "DD-MM-YYYY if visible",
    "remarks": "any other important info"
}

Return ONLY the JSON object, nothing else."""

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=2000,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": image_type,
                        "data": image_b64,
                    },
                },
                {"type": "text", "text": prompt}
            ],
        }]
    )

    return json.loads(_strip_json_fence(response.content[0].text))


def extract_from_pdf(pdf_bytes: bytes) -> dict:
    """Extract data from PDF using Claude"""
    import anthropic

    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    pdf_b64 = base64.standard_b64encode(pdf_bytes).decode("utf-8")

    prompt = """Extract ALL data from this invoice/PO document and return ONLY valid JSON:

{
    "doc_type": "invoice" or "purchase_order" or "quotation" or "other",
    "doc_number": "invoice/PO number",
    "doc_date": "DD-MM-YYYY format",
    "client_name": "company/party name",
    "client_address": "address if visible",
    "gstin": "GST number if visible",
    "products": [
        {
            "name": "product name",
            "description": "description",
            "quantity": number,
            "unit": "KG/Nos/Ltrs etc",
            "rate": number,
            "amount": number,
            "gst_percent": number
        }
    ],
    "subtotal": number,
    "gst_amount": number,
    "total_amount": number,
    "payment_terms": "payment terms if visible",
    "delivery_date": "DD-MM-YYYY if visible",
    "remarks": "any other important info"
}

Return ONLY the JSON object, nothing else."""

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=2000,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "document",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": pdf_b64,
                    },
                },
                {"type": "text", "text": prompt}
            ],
        }]
    )

    return json.loads(_strip_json_fence(response.content[0].text))


# ---------------------------------------------------------------------------
# Challan Vision OCR — MASTER TASK v4, Phase 3. Extends this same
# Document Intake Agent with a challan/gate-pass-specific extraction,
# separate from the invoice/PO extractors above (a different document
# shape, different fields) and with PER-FIELD confidence — something the
# invoice extractor above has never had — so a human reviewing a
# pre-filled dispatch form can see exactly which fields to double-check
# before saving, rather than trusting every field equally.
# ---------------------------------------------------------------------------

CHALLAN_PROMPT = """You are an expert document reader for an Indian industrial company, reading a delivery challan or gate pass (NOT an invoice).

Extract the real fields visible on this document and return ONLY valid JSON in this exact shape. For every field, set "confidence" to "high" (clearly printed/typed and unambiguous), "medium" (legible but some uncertainty, e.g. handwritten or partly obscured), or "low" (a guess). If a field is genuinely not visible on the document, set its "value" to null and "confidence" to "low" — never invent a value.

{
    "challan_no": {"value": "challan/gate pass number or null", "confidence": "high/medium/low"},
    "challan_date": {"value": "YYYY-MM-DD or null", "confidence": "high/medium/low"},
    "customer_name": {"value": "receiving party/customer name or null", "confidence": "high/medium/low"},
    "vehicle_no": {"value": "vehicle registration number or null", "confidence": "high/medium/low"},
    "transporter": {"value": "transporter/courier name or null", "confidence": "high/medium/low"},
    "lr_no": {"value": "LR number / docket number or null", "confidence": "high/medium/low"},
    "items": [
        {"description": "item/product name as written", "qty": number or null, "unit": "KG/Nos/Ltrs etc or null", "confidence": "high/medium/low"}
    ]
}

Return ONLY the JSON object, nothing else."""


def extract_challan_from_image(image_bytes: bytes, image_type: str = "image/jpeg") -> dict:
    """Extract challan/gate-pass fields (with per-field confidence) from a
    photo using Claude Vision. Never guesses silently — a field the model
    cannot read comes back null with confidence "low", not a fabricated
    value."""
    import anthropic

    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    image_b64 = base64.standard_b64encode(image_bytes).decode("utf-8")

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=2000,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": image_type, "data": image_b64}},
                {"type": "text", "text": CHALLAN_PROMPT},
            ],
        }],
    )
    return json.loads(_strip_json_fence(response.content[0].text))


def extract_challan_from_pdf(pdf_bytes: bytes) -> dict:
    """Same as extract_challan_from_image but for a PDF challan/gate pass."""
    import anthropic

    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    pdf_b64 = base64.standard_b64encode(pdf_bytes).decode("utf-8")

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=2000,
        messages=[{
            "role": "user",
            "content": [
                {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": pdf_b64}},
                {"type": "text", "text": CHALLAN_PROMPT},
            ],
        }],
    )
    return json.loads(_strip_json_fence(response.content[0].text))


def save_to_billing(data: dict) -> bool:
    """Save extracted invoice to billing_data.xlsx"""
    try:
        import openpyxl
        BILLING_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\billing_data.xlsx"

        if not os.path.exists(BILLING_FILE):
            return False

        wb = openpyxl.load_workbook(BILLING_FILE)

        sheet_name = "Extracted Invoices"
        if sheet_name not in wb.sheetnames:
            ws = wb.create_sheet(sheet_name)
            headers = ["Invoice No","Date","Client Name","Amount","GST","Total","Products","Payment Terms","Extracted On"]
            from openpyxl.styles import Font, PatternFill, Alignment
            for ci, h in enumerate(headers, 1):
                cell = ws.cell(1, ci, h)
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="1B5E20")
        else:
            ws = wb[sheet_name]

        products_str = ", ".join([p.get("name","") for p in data.get("products",[])])
        next_row = ws.max_row + 1
        ws.append([
            data.get("doc_number",""),
            data.get("doc_date",""),
            data.get("client_name",""),
            data.get("subtotal", 0),
            data.get("gst_amount", 0),
            data.get("total_amount", 0),
            products_str,
            data.get("payment_terms",""),
            datetime.now().strftime("%Y-%m-%d %H:%M"),
        ])
        wb.save(BILLING_FILE)
        return True
    except Exception as e:
        print(f"Save billing error: {e}")
        return False


def save_to_tender(data: dict) -> bool:
    """Save extracted PO to tender_data.xlsx"""
    try:
        import openpyxl
        TENDER_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk2_tender\tender_data.xlsx"

        if not os.path.exists(TENDER_FILE):
            return False

        wb = openpyxl.load_workbook(TENDER_FILE)

        sheet_name = "Extracted POs"
        if sheet_name not in wb.sheetnames:
            ws = wb.create_sheet(sheet_name)
            headers = ["PO Number","Date","Client Name","Total Amount","Products","Delivery Date","Extracted On"]
            from openpyxl.styles import Font, PatternFill
            for ci, h in enumerate(headers, 1):
                cell = ws.cell(1, ci, h)
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="1B5E20")
        else:
            ws = wb[sheet_name]

        products_str = ", ".join([p.get("name","") for p in data.get("products",[])])
        ws.append([
            data.get("doc_number",""),
            data.get("doc_date",""),
            data.get("client_name",""),
            data.get("total_amount", 0),
            products_str,
            data.get("delivery_date",""),
            datetime.now().strftime("%Y-%m-%d %H:%M"),
        ])
        wb.save(TENDER_FILE)
        return True
    except Exception as e:
        print(f"Save tender error: {e}")
        return False


# ---------------------------------------------------------------------------
# Tender Parser — MASTER TASK v4, Phase 4. Extends this same Document
# Intake Agent with a tender-notice-specific extraction (GeM or other),
# separate from the invoice/PO and challan extractors above — a
# different document shape (deadlines, EMD, BOQ, eligibility) — with
# the same per-field confidence discipline Phase 3's challan extractor
# established.
# ---------------------------------------------------------------------------

TENDER_PROMPT = """You are an expert document reader for an Indian industrial company, reading a tender notice (GeM bid document or any other tender/RFP PDF).

Extract the real fields visible on this document and return ONLY valid JSON in this exact shape. For every field, set "confidence" to "high" (clearly printed and unambiguous), "medium" (legible but some uncertainty), or "low" (a guess). If a field is genuinely not visible, set its "value" to null and "confidence" to "low" — never invent a value, a date, or an amount.

{
    "tender_no": {"value": "tender/bid number or null", "confidence": "high/medium/low"},
    "buyer": {"value": "buyer/department/organisation name or null", "confidence": "high/medium/low"},
    "emd_amount": {"value": number or null, "confidence": "high/medium/low"},
    "bid_end_date": {"value": "YYYY-MM-DD or null", "confidence": "high/medium/low"},
    "pre_bid_date": {"value": "YYYY-MM-DD or null (meeting/query date, if any)", "confidence": "high/medium/low"},
    "opening_date": {"value": "YYYY-MM-DD or null (technical/financial bid opening date)", "confidence": "high/medium/low"},
    "eligibility_notes": {"value": "a short plain-language summary of eligibility/qualification criteria, or null", "confidence": "high/medium/low"},
    "boq_items": [
        {"description": "item/service name as written", "qty": number or null, "unit": "Nos/KG/Ltrs/Lot etc or null", "confidence": "high/medium/low"}
    ]
}

Return ONLY the JSON object, nothing else."""


def extract_tender_from_pdf(pdf_bytes: bytes) -> dict:
    """Extract tender-notice fields (with per-field confidence) from a
    GeM or other tender PDF using Claude. Never guesses silently — a
    field the model cannot read comes back null with confidence "low"."""
    import anthropic

    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    pdf_b64 = base64.standard_b64encode(pdf_bytes).decode("utf-8")

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=2000,
        messages=[{
            "role": "user",
            "content": [
                {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": pdf_b64}},
                {"type": "text", "text": TENDER_PROMPT},
            ],
        }],
    )
    return json.loads(_strip_json_fence(response.content[0].text))