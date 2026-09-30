import sys
sys.stdout.reconfigure(encoding='utf-8')

with open('login_dashboard.py', 'r', encoding='utf-8') as f:
    content = f.read()

old_start = '\ndef _generate_quotation_pdf(data: dict) -> bytes:'
old_end   = '\ndef show_quotation():'
si = content.find(old_start)
ei = content.find(old_end)
print(f"Found: {si} to {ei}")

NEW_FN = '''
def _generate_quotation_pdf(data: dict) -> bytes:
    """Generate PDF matching exact Permaweld screenshot layout."""
    import io, os, re, tempfile
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image, HRFlowable
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT

    buf    = io.BytesIO()
    PW, PH = A4
    M      = 12 * mm
    CW     = PW - 2 * M

    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=M, rightMargin=M,
                            topMargin=M, bottomMargin=M)

    CHDR  = colors.HexColor('#F2F2F2')
    CTOT  = colors.HexColor('#E0E0E0')
    CBDR  = colors.HexColor('#AAAAAA')
    CBDRB = colors.black

    def S(name, sz=8, bold=False, italic=False, color=colors.black, align=TA_LEFT, lead=None, sa=0):
        fn = 'Helvetica'
        if bold and italic: fn = 'Helvetica-BoldOblique'
        elif bold:          fn = 'Helvetica-Bold'
        elif italic:        fn = 'Helvetica-Oblique'
        return ParagraphStyle(name, fontName=fn, fontSize=sz,
                              textColor=color, alignment=align,
                              leading=lead or (sz + 3), spaceAfter=sa)

    ST  = S('T',  22, bold=True, italic=True)
    SC  = S('C',  10, bold=True, align=TA_RIGHT)
    SA  = S('A',   7, lead=10)
    SL  = S('L',   7, bold=True)
    SV  = S('V',   7)
    SH  = S('H',   7, bold=True, align=TA_CENTER)
    SE  = S('E',   7, lead=9)
    SEB = S('EB',  7, bold=True)
    SO  = S('O',   8, bold=True)
    SR  = S('R',   7, lead=10)
    SS  = S('SS',  8, bold=True)
    SF  = S('F',   7, bold=True, align=TA_CENTER)
    STC = S('TC',  7, lead=10)

    def P(txt, sty=None): return Paragraph(str(txt), sty or SV)

    def inr(v):
        try:    return f'Rs. {float(v):,.2f}'
        except: return 'Rs. 0.00'

    def esc(s):
        s = str(s)
        s = re.sub(r'&(?!amp;|lt;|gt;|nbsp;|#)', '&amp;', s)
        return s.replace('<', '&lt;').replace('>', '&gt;')

    def nopad():
        return [
            ('LEFTPADDING',  (0,0),(-1,-1), 0),
            ('RIGHTPADDING', (0,0),(-1,-1), 0),
            ('TOPPADDING',   (0,0),(-1,-1), 0),
            ('BOTTOMPADDING',(0,0),(-1,-1), 0),
        ]

    # ── Data ────────────────────────────────────────────────────
    client   = data.get('client', {})
    items    = data.get('items', [])
    terms    = data.get('terms', [
        'Price: FOR To Your Works',
        'Tax: GST Extra @18% &amp; HSN Code: 34031900',
        'Delivery: Within 20 days.',
        'Payment Terms: 100% payment within 30 Days',
        'Discount: Not Applicable',
        'Packing &amp; Forwarding Charge: Extra @ 2%',
        'Insurance to our account.',
        'Prices are valid for 30 days.',
        'Our GST No. 29AADCP6488R1Z9',
    ])
    scope    = data.get('scope', '')
    cstate   = client.get('state', 'Karnataka').strip()
    is_krnk  = cstate.lower() == 'karnataka'
    elements = []

    LW = CW * 0.55   # left column width
    RW = CW * 0.45   # right column width

    # ════════════════════════════════════════════
    # SECTION 1 — Two-column top block
    # LEFT: Title + Company address
    # RIGHT: Logo + Terms & Conditions + Scope
    # ════════════════════════════════════════════

    # LEFT column content
    left_rows = []

    # Title "Quotation"
    left_rows.append([P('Quotation', ST)])

    # Company address box
    comp_html = (
        '<b>PERMAWELD PRIVATE LIMITED</b><br/>'
        'S. No.46, 473D/5A, 3rd Floor, 13th Cross Road,<br/>'
        'Yeshwanthpur Suburb 2nd Stage, Peenya Industrial<br/>'
        'Area, Phase IV, Peenya, Bangalore, Karnataka<br/>'
        'IN 560058<br/><br/>'
        '<b>GSTIN :</b> 29AADCP6488R1Z9<br/>'
        '<b>State Name:</b> Karnataka &nbsp;&nbsp;<b>Code :</b> 29'
    )
    comp_box = Table([[P(comp_html, SA)]], colWidths=[LW - 4*mm])
    comp_box.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, CBDRB),
        ('LEFTPADDING',   (0,0),(-1,-1), 5),
        ('RIGHTPADDING',  (0,0),(-1,-1), 5),
        ('TOPPADDING',    (0,0),(-1,-1), 4),
        ('BOTTOMPADDING', (0,0),(-1,-1), 4),
    ]))
    left_rows.append([comp_box])

    left_t = Table(left_rows, colWidths=[LW - 4*mm])
    left_t.setStyle(TableStyle(nopad() + [('VALIGN',(0,0),(-1,-1),'TOP'), ('BOTTOMPADDING',(0,0),(-1,-1),3)]))

    # RIGHT column content — Logo + Terms + Scope + Footer note
    logo_path = data.get('logo_path', r'C:\Users\rajpu\Desktop\permaweld_ai\permaweld_logo.png')
    logo_elem = P('<b>PERMAWELD PVT. LTD.</b>', SC)
    try:
        if os.path.exists(logo_path):
            from PIL import Image as _PIL
            _img = _PIL.open(logo_path)
            _img.thumbnail((480, 150), _PIL.LANCZOS)
            _tmp = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
            _img.save(_tmp.name, 'PNG')
            logo_elem = Image(_tmp.name, width=50*mm, height=17*mm)
    except Exception:
        pass

    # Terms list
    tc_lines = ['<b>TERMS &amp; CONDITIONS</b>']
    for i, t in enumerate(terms, 1):
        tc_lines.append(f'{i}. {esc(str(t))}')

    if scope:
        tc_lines.append('<br/><b>SCOPE OF WORK</b>')
        for ln in scope.split('\\n'):
            if ln.strip():
                tc_lines.append(esc(ln.strip()))

    qno_ref = data.get('quote_no', '')
    qdate   = data.get('quote_date', '')
    if qno_ref:
        tc_lines.append(
            f'<br/><font size="6" color="grey">Email Enquiry: As per your last PO No. '
            f'{esc(qno_ref)} dt. {esc(qdate)} (PO Enclosed).</font>'
        )

    right_rows = [
        [logo_elem],
        [P('<br/>'.join(tc_lines), STC)],
        [P('<i>This is a Computer Generated Quotation</i>',
           S('FI', 7, italic=True, align=TA_CENTER))],
    ]
    right_t = Table(right_rows, colWidths=[RW - 2*mm])
    right_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, CBDRB),
        ('LEFTPADDING',   (0,0),(-1,-1), 5),
        ('RIGHTPADDING',  (0,0),(-1,-1), 5),
        ('TOPPADDING',    (0,0),(-1,-1), 4),
        ('BOTTOMPADDING', (0,0),(-1,-1), 4),
        ('ALIGN',         (0,0),(0,0),   'RIGHT'),
        ('VALIGN',        (0,0),(-1,-1), 'TOP'),
    ]))

    # Combine left and right columns
    top_block = Table(
        [[left_t, right_t]],
        colWidths=[LW, RW]
    )
    top_block.setStyle(TableStyle(nopad() + [
        ('VALIGN', (0,0),(-1,-1), 'TOP'),
        ('RIGHTPADDING', (0,0),(0,0), 3),
    ]))
    elements.append(top_block)
    elements.append(Spacer(1, 2*mm))

    # ════════════════════════════════════════════
    # SECTION 2 — Customer Address | Quotation No/Date
    # ════════════════════════════════════════════
    cparts = ['<b>CUSTOMER ADDRESS</b>']
    if client.get('name'):
        cparts.append(f'<b>{esc(client["name"])}</b>')
    for ln in str(client.get('address', '')).split('\\n'):
        if ln.strip(): cparts.append(esc(ln.strip()))
    cs = ', '.join(filter(None, [client.get('city',''), client.get('state','')]))
    if cs: cparts.append(esc(cs))
    cp = f'India {client.get("pincode","")}'.strip()
    if cp != 'India': cparts.append(esc(cp))
    cparts.append('')
    if client.get('gstin'):
        cparts.append(f'<b>GSTIN :</b> {esc(client["gstin"])}')
    if client.get('state_code'):
        cparts.append(
            f'<b>State Name:</b> {esc(client.get("state",""))}'
            f' &nbsp;&nbsp;<b>Code :</b> {esc(client.get("state_code",""))}'
        )
    cust_box = Table([[P('<br/>'.join(cparts), SA)]], colWidths=[CW * 0.57])
    cust_box.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, CBDRB),
        ('LEFTPADDING',   (0,0),(-1,-1), 5),
        ('RIGHTPADDING',  (0,0),(-1,-1), 5),
        ('TOPPADDING',    (0,0),(-1,-1), 4),
        ('BOTTOMPADDING', (0,0),(-1,-1), 4),
    ]))

    qno_t = Table([
        [P('<b>QUOTATION NO</b>',   SL), P(esc(data.get('quote_no','')),   SV)],
        [P('<b>QUOTATION DATE</b>', SL), P(esc(data.get('quote_date','')), SV)],
    ], colWidths=[CW * 0.22, CW * 0.21])
    qno_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, CBDRB),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('BACKGROUND',    (0,0),(0,-1),  CHDR),
        ('LEFTPADDING',   (0,0),(-1,-1), 4),
        ('RIGHTPADDING',  (0,0),(-1,-1), 4),
        ('TOPPADDING',    (0,0),(-1,-1), 3),
        ('BOTTOMPADDING', (0,0),(-1,-1), 3),
    ]))

    cust_row = Table([[cust_box, qno_t]], colWidths=[CW * 0.57, CW * 0.43])
    cust_row.setStyle(TableStyle(nopad() + [
        ('VALIGN', (0,0),(-1,-1), 'TOP'),
        ('RIGHTPADDING', (0,0),(0,0), 3),
    ]))
    elements.append(cust_row)
    elements.append(Spacer(1, 2*mm))

    # ════════════════════════════════════════════
    # SECTION 3 — Place of Supply
    # ════════════════════════════════════════════
    pos_t = Table(
        [[P('<b>PLACE OF SUPPLY</b>', SL), P(esc(cstate), SV)]],
        colWidths=[CW * 0.22, CW * 0.78]
    )
    pos_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, CBDRB),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('BACKGROUND',    (0,0),(0,0),   CHDR),
        ('LEFTPADDING',   (0,0),(-1,-1), 4),
        ('RIGHTPADDING',  (0,0),(-1,-1), 4),
        ('TOPPADDING',    (0,0),(-1,-1), 3),
        ('BOTTOMPADDING', (0,0),(-1,-1), 3),
    ]))
    elements.append(pos_t)
    elements.append(Spacer(1, 2*mm))

    # ════════════════════════════════════════════
    # SECTION 4 — Items table
    # ════════════════════════════════════════════
    _mw = [14, 32, 52, 12, 12, 24]
    ICOLS = [c*mm for c in _mw] + [CW - sum(c*mm for c in _mw)]

    irows = [[
        P('<b>S.N.<br/>Number</b>',    SH),
        P('<b>Product</b>',           SH),
        P('<b>Description</b>',       SH),
        P('<b>Qty</b>',               SH),
        P('<b>UOM</b>',               SH),
        P('<b>Unit Price</b>',        SH),
        P('<b>Amount<br/>Before Tax</b>',SH),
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
        hsn_lbl = f'<font size="5.5" color="grey">HSN/SAC: {esc(hsn)}</font>' if hsn else ''
        p_cell  = P(f'{prod}<br/>{hsn_lbl}' if hsn_lbl else prod, SE)
        q_str   = str(int(qty)) if qty == int(qty) else f'{qty:.2f}'
        irows.append([
            P(esc(item.get('sn_no', '')), SE),
            p_cell,
            P(esc(item.get('description', '')), SE),
            P(q_str,  SE),
            P(esc(item.get('uom', '')), SE),
            P(inr(rate), SE),
            P(inr(amt),  SE),
        ])

    items_t = Table(irows, colWidths=ICOLS, repeatRows=1)
    items_t.setStyle(TableStyle([
        ('BACKGROUND',    (0,0),(-1,0),  CHDR),
        ('BOX',           (0,0),(-1,-1), 0.5, CBDRB),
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
    elements.append(Spacer(1, 1*mm))

    # ════════════════════════════════════════════
    # SECTION 5 — Totals (right-aligned)
    # ════════════════════════════════════════════
    if is_krnk:
        cgst    = subtotal * 0.09
        sgst    = subtotal * 0.09
        tax_amt = cgst + sgst
    else:
        tax_amt = subtotal * 0.18
        cgst = sgst = 0.0

    exact   = subtotal + tax_amt
    rounded = round(exact)
    rnd_off = rounded - exact

    tot_rows = [[P('Subtotal', SV), P(inr(subtotal), SV)]]
    if is_krnk:
        tot_rows += [[P('CGST', SV), P(inr(cgst), SV)],
                     [P('SGST', SV), P(inr(sgst), SV)]]
    else:
        tot_rows.append([P('IGST', SV), P(inr(tax_amt), SV)])
    tot_rows.append([P('Rounding Off', SV), P(inr(rnd_off), SV)])
    tot_rows.append([P('<b>Total</b>', SO), P(f'<b>{inr(rounded)}</b>', SO)])

    TW    = [38*mm, 28*mm]
    tot_t = Table(tot_rows, colWidths=TW)
    tot_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, CBDRB),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('ALIGN',         (1,0),(1,-1),  'RIGHT'),
        ('BACKGROUND',    (0,-1),(-1,-1), CTOT),
        ('LEFTPADDING',   (0,0),(-1,-1), 4),
        ('RIGHTPADDING',  (0,0),(-1,-1), 4),
        ('TOPPADDING',    (0,0),(-1,-1), 2),
        ('BOTTOMPADDING', (0,0),(-1,-1), 2),
    ]))
    gap  = CW - sum(TW)
    wrap = Table([[None, tot_t]], colWidths=[gap, sum(TW)])
    wrap.setStyle(TableStyle(nopad()))
    elements.append(wrap)
    elements.append(Spacer(1, 2*mm))

    # ════════════════════════════════════════════
    # SECTION 6 — HSN/SAC table
    # ════════════════════════════════════════════
    if not hsn_map:
        hsn_map = {'34031900': subtotal}

    hsn_rows = [[
        P('<b>HSN/SAC</b>',          SH),
        P('<b>Taxable Value</b>',    SH),
        P('<b>Integrated Tax</b><br/><b>Rate%</b>', SH),
        P('<b>Amount</b>',           SH),
        P('<b>Total Tax Amount</b>', SH),
    ]]
    tot_tv = tot_ta = 0.0
    for code, tv in hsn_map.items():
        ta = tv * 0.18
        tot_tv += tv; tot_ta += ta
        hsn_rows.append([P(esc(code),SE), P(inr(tv),SE), P('18%',SE), P(inr(ta),SE), P(inr(ta),SE)])
    hsn_rows.append([
        P('<b>Total</b>', SEB),
        P(f'<b>{inr(tot_tv)}</b>', SEB),
        P('', SE),
        P(f'<b>{inr(tot_ta)}</b>', SEB),
        P(f'<b>{inr(tot_ta)}</b>', SEB),
    ])
    _p = [0.12, 0.22, 0.20, 0.22]
    HCOLS = [CW*p for p in _p] + [CW*(1-sum(_p))]
    hsn_t = Table(hsn_rows, colWidths=HCOLS, repeatRows=1)
    hsn_t.setStyle(TableStyle([
        ('BACKGROUND',    (0,0),(-1,0),   CHDR),
        ('BACKGROUND',    (0,-1),(-1,-1), CHDR),
        ('BOX',           (0,0),(-1,-1),  0.5, CBDRB),
        ('INNERGRID',     (0,0),(-1,-1),  0.3, CBDR),
        ('ALIGN',         (0,0),(-1,0),   'CENTER'),
        ('ALIGN',         (1,1),(-1,-1),  'RIGHT'),
        ('LEFTPADDING',   (0,0),(-1,-1),  3),
        ('RIGHTPADDING',  (0,0),(-1,-1),  3),
        ('TOPPADDING',    (0,0),(-1,-1),  2),
        ('BOTTOMPADDING', (0,0),(-1,-1),  2),
    ]))
    elements.append(hsn_t)

    doc.build(elements)
    return buf.getvalue()

'''

new_content = content[:si] + NEW_FN + content[ei:]

with open('login_dashboard.py', 'w', encoding='utf-8') as f:
    f.write(new_content)

import ast
try:
    ast.parse(new_content)
    print(f"SUCCESS — Syntax OK — {new_content.count(chr(10))} lines")
except SyntaxError as e:
    ls = new_content.split('\n')
    print(f"Syntax error line {e.lineno}: {e.msg}")
    for i in range(max(0,e.lineno-3), min(len(ls),e.lineno+3)):
        print(f"  {i+1}: {repr(ls[i])}")
