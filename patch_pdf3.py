import sys, ast
sys.stdout.reconfigure(encoding='utf-8')

with open('login_dashboard.py', 'r', encoding='utf-8') as f:
    content = f.read()

old_start = '\ndef _generate_quotation_pdf(data: dict) -> bytes:'
old_end   = '\ndef show_quotation():'
si = content.find(old_start)
ei = content.find(old_end)
print(f"Found function at {si} to {ei}")

NEW_FN = r'''
def _generate_quotation_pdf(data: dict) -> bytes:
    """Generate PDF matching exact Permaweld quotation format — 3-column header."""
    import io, os, re, tempfile
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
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
    CTOT  = colors.HexColor('#DDDDDD')
    CBDR  = colors.HexColor('#AAAAAA')
    BLACK = colors.black

    def S(name, sz=8, bold=False, italic=False, color=colors.black, align=TA_LEFT, lead=None):
        fn = 'Helvetica'
        if bold and italic: fn = 'Helvetica-BoldOblique'
        elif bold:          fn = 'Helvetica-Bold'
        elif italic:        fn = 'Helvetica-Oblique'
        return ParagraphStyle(name, fontName=fn, fontSize=sz,
                              textColor=color, alignment=align,
                              leading=lead or sz + 2)

    ST  = S('T',  20, bold=True,  italic=True)
    SA  = S('A',   7, lead=11)
    SL  = S('L',   7, bold=True)
    SV  = S('V',   7)
    SH  = S('H',   7, bold=True,  align=TA_CENTER)
    SE  = S('E',   7, lead=10)
    SEB = S('EB',  7, bold=True)
    SO  = S('O',   8, bold=True)
    STC = S('TC',  7, lead=11)

    def P(txt, sty=None): return Paragraph(str(txt), sty or SV)

    def inr(v):
        try:    return f'Rs. {float(v):,.2f}'
        except: return 'Rs. 0.00'

    def esc(s):
        s = str(s)
        s = re.sub(r'&(?!amp;|lt;|gt;|nbsp;|#)', '&amp;', s)
        return s.replace('<', '&lt;').replace('>', '&gt;')

    def nopad():
        return [('LEFTPADDING',(0,0),(-1,-1),0), ('RIGHTPADDING',(0,0),(-1,-1),0),
                ('TOPPADDING',(0,0),(-1,-1),0),  ('BOTTOMPADDING',(0,0),(-1,-1),0)]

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
        'Our Tin No. 29900405656 &amp; GST No. 29AADCP6488R1Z9',
    ])
    scope    = data.get('scope', '')
    cstate   = client.get('state', 'Karnataka').strip()
    is_krnk  = cstate.lower() == 'karnataka'
    elements = []

    # 3-column: LEFT 40% | CENTER 30% | RIGHT 30%
    LW = CW * 0.40
    MW = CW * 0.30
    RW = CW * 0.30

    # LEFT — Quotation title + company address
    comp_html = (
        '<b>PERMAWELD PRIVATE LIMITED</b><br/>'
        'S. No.46, 473D/5A, 3rd Floor, 13th Cross Road,<br/>'
        'Yeshwanthpur Suburb 2nd Stage, Peenya Industrial<br/>'
        'Area, Phase IV, Peenya, Bangalore, Karnataka<br/>'
        'IN 560058<br/><br/>'
        '<b>GSTIN :</b> 29AADCP6488R1Z9<br/>'
        '<b>State Name:</b> Karnataka &nbsp;&nbsp;<b>Code :</b> 29'
    )
    left_inner = Table(
        [[P('Quotation', ST)],
         [Spacer(1, 2*mm)],
         [P(comp_html, SA)]],
        colWidths=[LW - 2*mm]
    )
    left_inner.setStyle(TableStyle(nopad() + [('VALIGN',(0,0),(-1,-1),'TOP')]))

    # CENTER — Logo
    logo_path = data.get('logo_path', r'C:\Users\rajpu\Desktop\permaweld_ai\permaweld_logo.png')
    logo_elem = P('<b>PERMAWELD<br/>PVT. LTD.</b>',
                  S('LC', 9, bold=True, align=TA_CENTER))
    try:
        if os.path.exists(logo_path):
            from PIL import Image as _PIL
            _img  = _PIL.open(logo_path).convert('RGB')
            _aw, _ah = _img.size
            _max_px  = 300
            _scale   = _max_px / max(_aw, _ah)
            _rw = int(_aw * _scale); _rh = int(_ah * _scale)
            _img = _img.resize((_rw, _rh), _PIL.LANCZOS)
            _aw, _ah = _rw, _rh
            _logo_w  = MW - 8*mm
            _logo_h  = _logo_w * (_ah / _aw)
            _tmp = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
            _img.save(_tmp.name, 'PNG')
            logo_elem = Image(_tmp.name, width=_logo_w, height=_logo_h)
    except Exception:
        pass

    center_inner = Table(
        [[logo_elem]],
        colWidths=[MW - 2*mm]
    )
    center_inner.setStyle(TableStyle(nopad() + [
        ('ALIGN',  (0,0),(-1,-1), 'CENTER'),
        ('VALIGN', (0,0),(-1,-1), 'TOP'),
    ]))

    # RIGHT — Terms & Conditions
    tc_lines = ['<b>TERMS &amp; CONDITIONS</b>']
    for i, t in enumerate(terms, 1):
        tc_lines.append(f'{i}. {esc(str(t))}')

    if scope:
        tc_lines.append('<br/><b>SCOPE OF WORK</b>')
        for ln in scope.split('\n'):
            if ln.strip():
                tc_lines.append(esc(ln.strip()))

    qno_ref = data.get('quote_no', '')
    qdate   = data.get('quote_date', '')
    if qdate:
        tc_lines.append(f'<br/>Email Enquiry Dt: {esc(qdate)}')
    tc_lines.append('<br/><i>This is a Computer Generated Quotation</i>')

    right_inner = Table(
        [[P('<br/>'.join(tc_lines), STC)]],
        colWidths=[RW - 2*mm]
    )
    right_inner.setStyle(TableStyle(nopad() + [('VALIGN',(0,0),(-1,-1),'TOP')]))

    # Combine 3 columns
    top_block = Table(
        [[left_inner, center_inner, right_inner]],
        colWidths=[LW, MW, RW]
    )
    top_block.setStyle(TableStyle(nopad() + [
        ('VALIGN',       (0,0),(-1,-1), 'TOP'),
        ('RIGHTPADDING', (0,0),(0,0),   3),
        ('RIGHTPADDING', (0,1),(1,-1),  3),
        ('BOX',          (0,0),(-1,-1), 0.4, BLACK),
        ('LINEAFTER',    (0,0),(1,-1),  0.4, BLACK),
    ]))
    elements.append(top_block)
    elements.append(Spacer(1, 2*mm))

    # CUSTOMER ADDRESS | QUOTATION NO/DATE
    cparts = ['<b>CUSTOMER ADDRESS</b>']
    if client.get('name'):
        cparts.append(f'<b>{esc(client["name"])}</b>')
    for ln in str(client.get('address', '')).split('\n'):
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

    cust_col_w = CW * 0.60
    cust_box   = Table([[P('<br/>'.join(cparts), SA)]], colWidths=[cust_col_w])
    cust_box.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('LEFTPADDING',   (0,0),(-1,-1), 5),
        ('RIGHTPADDING',  (0,0),(-1,-1), 5),
        ('TOPPADDING',    (0,0),(-1,-1), 4),
        ('BOTTOMPADDING', (0,0),(-1,-1), 4),
    ]))

    qno_col_w = CW - cust_col_w
    qno_t = Table([
        [P('<b>QUOTATION NO</b>',   SL), P(esc(qno_ref), SV)],
        [P('<b>QUOTATION DATE</b>', SL), P(esc(qdate),   SV)],
    ], colWidths=[qno_col_w * 0.50, qno_col_w * 0.50])
    qno_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('BACKGROUND',    (0,0),(0,-1),  CHDR),
        ('LEFTPADDING',   (0,0),(-1,-1), 4),
        ('RIGHTPADDING',  (0,0),(-1,-1), 4),
        ('TOPPADDING',    (0,0),(-1,-1), 3),
        ('BOTTOMPADDING', (0,0),(-1,-1), 3),
    ]))

    cust_row = Table([[cust_box, qno_t]], colWidths=[cust_col_w, qno_col_w])
    cust_row.setStyle(TableStyle(nopad() + [
        ('VALIGN',       (0,0),(-1,-1), 'TOP'),
        ('RIGHTPADDING', (0,0),(0,0),   3),
    ]))
    elements.append(cust_row)
    elements.append(Spacer(1, 2*mm))

    # PLACE OF SUPPLY
    pos_t = Table(
        [[P('<b>PLACE OF SUPPLY</b>', SL), P(esc(cstate), SV)]],
        colWidths=[CW * 0.22, CW * 0.78]
    )
    pos_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('BACKGROUND',    (0,0),(0,0),   CHDR),
        ('LEFTPADDING',   (0,0),(-1,-1), 4),
        ('RIGHTPADDING',  (0,0),(-1,-1), 4),
        ('TOPPADDING',    (0,0),(-1,-1), 3),
        ('BOTTOMPADDING', (0,0),(-1,-1), 3),
    ]))
    elements.append(pos_t)
    elements.append(Spacer(1, 2*mm))

    # ITEMS TABLE
    _mw = [14*mm, 30*mm, 50*mm, 11*mm, 11*mm, 23*mm]
    ICOLS = _mw + [CW - sum(_mw)]

    irows = [[
        P('<b>S/N<br/>Number</b>',         SH),
        P('<b>Product</b>',                SH),
        P('<b>Description</b>',            SH),
        P('<b>Qty</b>',                    SH),
        P('<b>UOM</b>',                    SH),
        P('<b>Unit Price</b>',             SH),
        P('<b>Amount<br/>Before Tax</b>',  SH),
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
        sno     = esc(item.get('sn_no', ''))
        hsn_lbl = f'<font size="5.5" color="grey">HSNAC: {esc(hsn)}</font>' if hsn else ''
        p_cell  = P(f'{prod}<br/>{hsn_lbl}' if hsn_lbl else prod, SE)
        q_str   = str(int(qty)) if qty == int(qty) else f'{qty:.2f}'
        irows.append([
            P(sno,  SE),
            p_cell,
            P(esc(item.get('description', '')), SE),
            P(q_str, SE),
            P(esc(item.get('uom', '')), SE),
            P(inr(rate), SE),
            P(inr(amt),  SE),
        ])

    items_t = Table(irows, colWidths=ICOLS, repeatRows=1)
    items_t.setStyle(TableStyle([
        ('BACKGROUND',    (0,0),(-1,0),  CHDR),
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
    elements.append(Spacer(1, 1*mm))

    # TOTALS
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
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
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

    # HSN / SAC TABLE
    if not hsn_map:
        hsn_map = {'34031900': subtotal}

    hsn_rows = [[
        P('<b>HSN/SAC</b>',                   SH),
        P('<b>Taxable Value</b>',             SH),
        P('<b>Integrated Tax<br/>Rate%</b>',  SH),
        P('<b>Amount</b>',                    SH),
        P('<b>Total Tax Amount</b>',          SH),
    ]]
    tot_tv = tot_ta = 0.0
    for code, tv in hsn_map.items():
        ta = tv * 0.18
        tot_tv += tv; tot_ta += ta
        hsn_rows.append([P(esc(code),SE), P(inr(tv),SE), P('18%',SE), P(inr(ta),SE), P(inr(ta),SE)])
    hsn_rows.append([
        P('<b>Total</b>',          SEB),
        P(f'<b>{inr(tot_tv)}</b>', SEB),
        P('',                      SE),
        P(f'<b>{inr(tot_ta)}</b>', SEB),
        P(f'<b>{inr(tot_ta)}</b>', SEB),
    ])
    _p = [0.12, 0.22, 0.20, 0.22]
    HCOLS = [CW*p for p in _p] + [CW*(1-sum(_p))]
    hsn_t = Table(hsn_rows, colWidths=HCOLS, repeatRows=1)
    hsn_t.setStyle(TableStyle([
        ('BACKGROUND',    (0,0),(-1,0),   CHDR),
        ('BACKGROUND',    (0,-1),(-1,-1), CHDR),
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
    print(f"Syntax error line {e.lineno}: {e.msg}")
    for i in range(max(0,e.lineno-3), min(len(ls),e.lineno+3)):
        print(f"  {i+1}: {repr(ls[i])}")
