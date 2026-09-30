import sys, ast
sys.stdout.reconfigure(encoding='utf-8')

with open('login_dashboard.py', 'r', encoding='utf-8') as f:
    content = f.read()

old_start = '\ndef _generate_quotation_pdf(data: dict) -> bytes:'
old_end   = '\ndef show_quotation():'
si = content.find(old_start)
ei = content.find(old_end)
print(f"Found: {si} to {ei}")

NEW_FN = r'''
def _generate_quotation_pdf(data: dict) -> bytes:
    """Exact Permaweld quotation format — Page1: content, Page2: T&C."""
    import io, os, re
    from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
                                    Paragraph, Spacer, PageBreak, Image)
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT

    buf    = io.BytesIO()
    M      = 15 * mm
    PW, PH = A4
    CW     = PW - 2 * M

    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=M, rightMargin=M,
                            topMargin=M, bottomMargin=M)

    CGRY  = colors.HexColor('#F5F5F5')
    CBDR  = colors.HexColor('#CCCCCC')
    CTOT  = colors.HexColor('#E8E8E8')
    BLACK = colors.black
    SCOL  = colors.HexColor('#607D8B')

    def S(name, sz=9, bold=False, italic=False,
          color=BLACK, align=TA_LEFT, lead=None):
        fn = 'Helvetica'
        if bold and italic: fn = 'Helvetica-BoldOblique'
        elif bold:          fn = 'Helvetica-Bold'
        elif italic:        fn = 'Helvetica-Oblique'
        return ParagraphStyle(name, fontName=fn, fontSize=sz,
                              textColor=color, alignment=align,
                              leading=lead or sz + 3)

    S_TITLE = S('TTL', 22, bold=True, italic=True)
    S_ADDR  = S('ADR',  8, lead=12)
    S_CADR  = S('CA',   8, lead=12)
    S_LBL   = S('LBL',  8, bold=True)
    S_VAL   = S('VAL',  8)
    S_TH    = S('TH',   8, bold=True, align=TA_CENTER)
    S_TD    = S('TD',   8, lead=11)
    S_TDB   = S('TDB',  8, bold=True)
    S_TOT   = S('TOT',  9, bold=True)
    S_TC_H  = S('TCH',  9, bold=True)
    S_TC    = S('TC',   8, lead=13)
    S_SC_H  = S('SCH',  9, bold=True, color=SCOL)
    S_SC    = S('SC',   8, lead=13)
    S_FTR   = S('FTR',  9, bold=True, align=TA_CENTER)

    def P(txt, sty=None): return Paragraph(str(txt), sty or S_VAL)

    def inr(v):
        try:    return f'Rs. {float(v):,.2f}'
        except: return 'Rs. 0.00'

    def esc(s):
        s = str(s)
        s = re.sub(r'&(?!amp;|lt;|gt;|nbsp;|#)', '&amp;', s)
        return s.replace('<', '&lt;').replace('>', '&gt;')

    def nopad():
        return [('LEFTPADDING',(0,0),(-1,-1),0),
                ('RIGHTPADDING',(0,0),(-1,-1),0),
                ('TOPPADDING',(0,0),(-1,-1),0),
                ('BOTTOMPADDING',(0,0),(-1,-1),0)]

    client   = data.get('client', {})
    items    = data.get('items', [])
    terms    = data.get('terms', [
        'Price: FOR To Your Works',
        'Tax: GST Extra @18% & HSN Code: 34031900',
        'Delivery: Within 20 days.',
        'Payment Terms:100% payment within 30 Days',
        'Discount: Not Applicable',
        'Packing & Forwarding Charge: Extra @ 2%',
        'Insurance to our account.',
        'Prices are valid for 30 days.',
        'Our Tin No. 29900405656 & GST No. 29AADCP6488R1Z9',
    ])
    scope    = data.get('scope', '')
    cstate   = client.get('state', 'Karnataka').strip()
    is_krnk  = cstate.lower() == 'karnataka'
    qno_ref  = data.get('quote_no', '')
    qdate    = data.get('quote_date', '')
    elements = []

    # ── HEADER: Quotation (left 42%) | Logo (right 58%) ───────────
    LW_h = CW * 0.42
    RW_h = CW * 0.58
    fmt_logo = r'C:\Users\rajpu\Desktop\permaweld_ai\permaweld_format_logo.png'
    _lw = RW_h - 4*mm
    _lh = _lw / 3.68
    logo_elem = (Image(fmt_logo, width=_lw, height=_lh)
                 if os.path.exists(fmt_logo)
                 else P('<b>PERMAWELD PVT. LTD.</b>',
                        S('LF', 14, bold=True, align=TA_CENTER)))
    hdr = Table([[P('Quotation', S_TITLE), logo_elem]], colWidths=[LW_h, RW_h])
    hdr.setStyle(TableStyle(nopad() + [
        ('VALIGN', (0,0),(-1,-1), 'MIDDLE'),
        ('ALIGN',  (1,0),(1,0),   'RIGHT'),
    ]))
    elements.append(hdr)
    elements.append(Spacer(1, 3*mm))

    # ── COMPANY ADDRESS ────────────────────────────────────────────
    comp = (
        'PERMAWELD PRIVATE LIMITED<br/>'
        'S. No.46, 473D/5A, 3rd Floor, 13th Cross Road,<br/>'
        'Yeshwanthpur Suburb 2nd Stage, Peenya Industrial<br/>'
        'Area, Phase IV, Peenya, Bangalore, Karnataka<br/>'
        'IN 560058<br/>'
        '<b>GSTIN :</b> 29AADCP6488R1Z9<br/>'
        '<b>State Name:</b> Karnataka &nbsp;&nbsp;<b>Code :</b> 29'
    )
    elements.append(P(comp, S_ADDR))
    elements.append(Spacer(1, 4*mm))

    # ── CUSTOMER ADDRESS | QUOTATION NO/DATE ──────────────────────
    cparts = ['<b>CUSTOMER ADDRESS</b>']
    if client.get('name'):
        cparts.append(f'<b>{esc(client["name"])}</b>')
    for ln in str(client.get('address', '')).split('\n'):
        if ln.strip(): cparts.append(esc(ln.strip()))
    cs = ', '.join(filter(None, [client.get('city',''), client.get('state','')]))
    if cs: cparts.append(esc(cs))
    cp = f'India {client.get("pincode","")}'.strip()
    if cp != 'India': cparts.append(esc(cp))
    if client.get('gstin'):
        cparts.append(f'<b>GSTIN :</b> {esc(client["gstin"])}')
    if client.get('state_code'):
        cparts.append(
            f'<b>State Name:</b> {esc(client.get("state",""))}'
            f' &nbsp;&nbsp;<b>Code :</b> {esc(client.get("state_code",""))}'
        )
    cust_w = CW * 0.60
    qno_w  = CW - cust_w
    cust_box = Table([[P('<br/>'.join(cparts), S_CADR)]], colWidths=[cust_w])
    cust_box.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('LEFTPADDING',   (0,0),(-1,-1), 5),
        ('RIGHTPADDING',  (0,0),(-1,-1), 5),
        ('TOPPADDING',    (0,0),(-1,-1), 4),
        ('BOTTOMPADDING', (0,0),(-1,-1), 4),
    ]))
    qno_t = Table([
        [P('<b>QUOTATION NO</b>',   S_LBL), P(esc(qno_ref), S_VAL)],
        [P('<b>QUOTATION DATE</b>', S_LBL), P(esc(qdate),   S_VAL)],
    ], colWidths=[qno_w * 0.52, qno_w * 0.48])
    qno_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('BACKGROUND',    (0,0),(0,-1),  CGRY),
        ('LEFTPADDING',   (0,0),(-1,-1), 4),
        ('RIGHTPADDING',  (0,0),(-1,-1), 4),
        ('TOPPADDING',    (0,0),(-1,-1), 3),
        ('BOTTOMPADDING', (0,0),(-1,-1), 3),
    ]))
    cust_row = Table([[cust_box, qno_t]], colWidths=[cust_w, qno_w])
    cust_row.setStyle(TableStyle(nopad() + [
        ('VALIGN',       (0,0),(-1,-1), 'TOP'),
        ('RIGHTPADDING', (0,0),(0,0),   3),
    ]))
    elements.append(cust_row)
    elements.append(Spacer(1, 3*mm))

    # ── PLACE OF SUPPLY ────────────────────────────────────────────
    pos_t = Table(
        [[P('<b>PLACE OF SUPPLY</b>', S_LBL), P(esc(cstate), S_VAL)]],
        colWidths=[CW * 0.22, CW * 0.78]
    )
    pos_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('BACKGROUND',    (0,0),(0,0),   CGRY),
        ('LEFTPADDING',   (0,0),(-1,-1), 4),
        ('RIGHTPADDING',  (0,0),(-1,-1), 4),
        ('TOPPADDING',    (0,0),(-1,-1), 3),
        ('BOTTOMPADDING', (0,0),(-1,-1), 3),
    ]))
    elements.append(pos_t)
    elements.append(Spacer(1, 3*mm))

    # ── ITEMS TABLE ────────────────────────────────────────────────
    C = [13*mm, 28*mm, 52*mm, 11*mm, 11*mm, 24*mm]
    ICOLS = C + [CW - sum(C)]
    irows = [[
        P('<b>S/N<br/>Number</b>',        S_TH),
        P('<b>Product</b>',               S_TH),
        P('<b>Description</b>',           S_TH),
        P('<b>Qty</b>',                   S_TH),
        P('<b>UOM</b>',                   S_TH),
        P('<b>Unit Price</b>',            S_TH),
        P('<b>Amount<br/>Before Tax</b>', S_TH),
    ]]
    subtotal = 0.0
    hsn_map  = {}
    for item in items:
        qty  = float(item.get('qty',  0) or 0)
        rate = float(item.get('rate', 0) or 0)
        amt  = qty * rate
        subtotal += amt
        hsn = str(item.get('hsn', ''))
        if hsn: hsn_map[hsn] = hsn_map.get(hsn, 0.0) + amt
        prod    = esc(item.get('product', ''))
        hsn_lbl = (f'<font size="6" color="grey">HSNAC: {esc(hsn)}</font>'
                   if hsn else '')
        p_cell  = P(f'{prod}<br/>{hsn_lbl}' if hsn_lbl else prod, S_TD)
        q_str   = str(int(qty)) if qty == int(qty) else f'{qty:.2f}'
        irows.append([
            P(esc(item.get('sn_no', '')), S_TD),
            p_cell,
            P(esc(item.get('description', '')), S_TD),
            P(q_str, S_TD),
            P(esc(item.get('uom', '')), S_TD),
            P(inr(rate), S_TD),
            P(inr(amt),  S_TD),
        ])
    items_t = Table(irows, colWidths=ICOLS, repeatRows=1)
    items_t.setStyle(TableStyle([
        ('BACKGROUND',    (0,0),(-1,0),  CGRY),
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('VALIGN',        (0,0),(-1,-1), 'TOP'),
        ('ALIGN',         (0,0),(-1,0),  'CENTER'),
        ('ALIGN',         (3,1),(4,-1),  'CENTER'),
        ('ALIGN',         (5,1),(6,-1),  'RIGHT'),
        ('LEFTPADDING',   (0,0),(-1,-1), 3),
        ('RIGHTPADDING',  (0,0),(-1,-1), 3),
        ('TOPPADDING',    (0,0),(-1,-1), 2),
        ('BOTTOMPADDING', (0,0),(-1,-1), 2),
    ]))
    elements.append(items_t)
    elements.append(Spacer(1, 2*mm))

    # ── TOTALS ─────────────────────────────────────────────────────
    if is_krnk:
        cgst = subtotal * 0.09; sgst = subtotal * 0.09; tax_amt = cgst + sgst
    else:
        tax_amt = subtotal * 0.18; cgst = sgst = 0.0
    exact   = subtotal + tax_amt
    rounded = round(exact)
    rnd_off = rounded - exact
    tot_rows = [[P('Subtotal', S_VAL), P(inr(subtotal), S_VAL)]]
    if is_krnk:
        tot_rows += [[P('CGST', S_VAL), P(inr(cgst), S_VAL)],
                     [P('SGST', S_VAL), P(inr(sgst), S_VAL)]]
    else:
        tot_rows.append([P('IGST', S_VAL), P(inr(tax_amt), S_VAL)])
    tot_rows.append([P('Rounding Off', S_VAL), P(inr(rnd_off), S_VAL)])
    tot_rows.append([P('<b>Total</b>', S_TOT), P(f'<b>{inr(rounded)}</b>', S_TOT)])
    TW    = [38*mm, 30*mm]
    tot_t = Table(tot_rows, colWidths=TW)
    tot_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('ALIGN',         (1,0),(1,-1),  'RIGHT'),
        ('BACKGROUND',    (0,-1),(-1,-1), CTOT),
        ('LEFTPADDING',   (0,0),(-1,-1), 4),
        ('RIGHTPADDING',  (0,0),(-1,-1), 4),
        ('TOPPADDING',    (0,0),(-1,-1), 2),
        ('BOTTOMPADDING', (0,0),(-1,-1), 2),
    ]))
    wrap = Table([[None, tot_t]], colWidths=[CW - sum(TW), sum(TW)])
    wrap.setStyle(TableStyle(nopad()))
    elements.append(wrap)
    elements.append(Spacer(1, 3*mm))

    # ── HSN / SAC TABLE ────────────────────────────────────────────
    if not hsn_map:
        hsn_map = {'34031900': subtotal}
    hsn_rows = [[
        P('<b>HSN/SAC</b>',                  S_TH),
        P('<b>Taxable Value</b>',            S_TH),
        P('<b>Integrated Tax<br/>Rate%</b>', S_TH),
        P('<b>Amount</b>',                   S_TH),
        P('<b>Total Tax Amount</b>',         S_TH),
    ]]
    tot_tv = tot_ta = 0.0
    for code, tv in hsn_map.items():
        ta = tv * 0.18
        tot_tv += tv; tot_ta += ta
        hsn_rows.append([P(esc(code),S_TD), P(inr(tv),S_TD),
                         P('18%',S_TD), P(inr(ta),S_TD), P(inr(ta),S_TD)])
    hsn_rows.append([
        P('<b>Total</b>', S_TDB), P(f'<b>{inr(tot_tv)}</b>', S_TDB),
        P('', S_TD),
        P(f'<b>{inr(tot_ta)}</b>', S_TDB), P(f'<b>{inr(tot_ta)}</b>', S_TDB),
    ])
    _p = [0.12, 0.22, 0.20, 0.22]
    HCOLS = [CW*p for p in _p] + [CW*(1-sum(_p))]
    hsn_t = Table(hsn_rows, colWidths=HCOLS, repeatRows=1)
    hsn_t.setStyle(TableStyle([
        ('BACKGROUND',    (0,0),(-1,0),   CGRY),
        ('BACKGROUND',    (0,-1),(-1,-1), CGRY),
        ('BOX',           (0,0),(-1,-1),  0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1),  0.3, CBDR),
        ('ALIGN',         (0,0),(-1,0),   'CENTER'),
        ('ALIGN',         (1,1),(-1,-1),  'RIGHT'),
        ('LEFTPADDING',   (0,0),(-1,-1),  3),
        ('RIGHTPADDING',  (0,0),(-1,-1),  3),
        ('TOPPADDING',    (0,0),(-1,-1),  2),
        ('BOTTOMPADDING', (0,0),(-1,-1),  2),
    ]))
    elements.append(hsn_t)

    # ── PAGE 2: TERMS & CONDITIONS ─────────────────────────────────
    elements.append(PageBreak())
    elements.append(P('<b>TERMS &amp; CONDITIONS</b>', S_TC_H))
    elements.append(Spacer(1, 3*mm))
    for i, t in enumerate(terms, 1):
        elements.append(P(f'{i}.&nbsp;&nbsp;&nbsp;{esc(str(t))}', S_TC))
    elements.append(Spacer(1, 5*mm))

    if scope:
        elements.append(P('<b>SCOPE OF WORK</b>', S_SC_H))
        elements.append(Spacer(1, 3*mm))
        for ln in scope.split('\n'):
            if ln.strip():
                elements.append(P(esc(ln.strip()), S_SC))
        elements.append(Spacer(1, 8*mm))

    elements.append(P('<b>This is a Computer Generated Quotation</b>', S_FTR))

    doc.build(elements)
    return buf.getvalue()

'''

new_content = content[:si] + NEW_FN + content[ei:]

with open('login_dashboard.py', 'w', encoding='utf-8') as f:
    f.write(new_content)

try:
    ast.parse(new_content)
    print(f"SUCCESS — Syntax OK — {new_content.count(chr(10))} lines")
except SyntaxError as e:
    ls = new_content.split('\n')
    print(f"SyntaxError line {e.lineno}: {e.msg}")
    for i in range(max(0,e.lineno-3), min(len(ls),e.lineno+3)):
        print(f"  {i+1}: {repr(ls[i])}")
