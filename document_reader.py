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
        model="claude-sonnet-4-6",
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

    raw = response.content[0].text.strip()

    # Clean JSON
    if "```json" in raw: raw = raw.split("```json")[1].split("```")[0]
    elif "```" in raw:   raw = raw.split("```")[1].split("```")[0]

    return json.loads(raw.strip())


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
        model="claude-sonnet-4-6",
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

    raw = response.content[0].text.strip()
    if "```json" in raw: raw = raw.split("```json")[1].split("```")[0]
    elif "```" in raw:   raw = raw.split("```")[1].split("```")[0]

    return json.loads(raw.strip())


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