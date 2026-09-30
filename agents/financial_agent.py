"""
Permaweld Financial Agent — Fixed Version
Real Excel data se — no database needed
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import pandas as pd
import os
from datetime import datetime
from utils.ai_helper import ask_claude

FINANCE_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\finance\finance_data.xlsx"
SALES_FILE   = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales\sales_data.xlsx"


class FinancialAgent:
    def __init__(self):
        self.name = "Financial Agent"

    # ── Load Sales 23-24 ──────────────────────────────────────
    def _load_sales(self):
        try:
            xl  = pd.ExcelFile(SALES_FILE)
            reg = xl.parse("Sales 23-24", header=3)
            reg.columns = [str(c).strip() for c in reg.columns]
            reg.dropna(how="all", inplace=True)
            for c in reg.columns:
                cl = c.lower().strip()
                if cl == "client name":   reg.rename(columns={c:"client_name"}, inplace=True)
                elif cl == "consignee":   reg.rename(columns={c:"product"},     inplace=True)
                elif cl == "gross total": reg.rename(columns={c:"gross_total"},  inplace=True)
            if "client_name" in reg.columns:
                reg = reg[reg["client_name"].notna()]
                reg = reg[~reg["client_name"].astype(str).str.lower().str.strip().isin(
                    ["grand total","total","date","client name","consignee"]
                )]
            if "gross_total" in reg.columns:
                reg["gross_total"] = pd.to_numeric(reg["gross_total"], errors="coerce").fillna(0)
            return reg
        except Exception as e:
            print(f"Sales load error: {e}")
            return pd.DataFrame()

    # ── Load Billing ──────────────────────────────────────────
    def _load_billing(self):
        try:
            from agents.accounts_agent import _load_billing
            return _load_billing()
        except:
            try:
                from utils.billing_loader import load_billing
                return load_billing()
            except:
                return pd.DataFrame()

    # ── Load Tender ───────────────────────────────────────────
    def _load_tender(self):
        try:
            from utils.tender_loader import load_tender_data
            td = load_tender_data()
            frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
            return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
        except:
            return pd.DataFrame()

    # ── Load Outstanding ──────────────────────────────────────
    def _load_outstanding(self):
        try:
            from utils.outstanding_loader import load_outstanding
            data = load_outstanding()
            return data.get("sheet1", pd.DataFrame())
        except:
            return pd.DataFrame()

    # ── Load Finance File ─────────────────────────────────────
    def _load_finance(self) -> dict:
        result = {
            "expenses": pd.DataFrame(), "salary": pd.DataFrame(),
            "gst":      pd.DataFrame(), "bank":   pd.DataFrame()
        }
        if not os.path.exists(FINANCE_FILE):
            return result
        try:
            xl = pd.ExcelFile(FINANCE_FILE)
            if "Expenses" in xl.sheet_names: result["expenses"] = xl.parse("Expenses")
            if "Salary"   in xl.sheet_names: result["salary"]   = xl.parse("Salary")
            if "GST"      in xl.sheet_names: result["gst"]      = xl.parse("GST")
            if "Bank"     in xl.sheet_names: result["bank"]     = xl.parse("Bank")
        except Exception as e:
            print(f"Finance file error: {e}")
        return result

    # ══════════════════════════════════════════════════════
    # 1. P&L STATEMENT
    # ══════════════════════════════════════════════════════
    def get_pl_statement(self) -> dict:
        sales   = self._load_sales()
        billing = self._load_billing()
        tender  = self._load_tender()
        fin     = self._load_finance()

        # Revenue from Sales 23-24
        total_revenue = 0
        rev_by_product = {}
        rev_by_client  = {}
        if not sales.empty and "gross_total" in sales.columns:
            total_revenue = sales["gross_total"].sum()
            if "product" in sales.columns:
                rev_by_product = sales.groupby("product")["gross_total"].sum().nlargest(10).to_dict()
            if "client_name" in sales.columns:
                rev_by_client = sales.groupby("client_name")["gross_total"].sum().nlargest(10).to_dict()

        # Collections from billing
        total_collected   = 0
        total_outstanding = 0
        if not billing.empty:
            total_collected   = pd.to_numeric(billing.get("payment_received",   pd.Series()), errors="coerce").sum()
            total_outstanding = pd.to_numeric(billing.get("outstanding_amount", pd.Series()), errors="coerce").sum()

        # COGS from tender actual costs
        cogs = 0
        if not tender.empty and "tender_value" in tender.columns:
            cogs = pd.to_numeric(tender["tender_value"], errors="coerce").sum() * 0.6  # 60% approx cost

        gross_profit  = total_revenue - cogs
        gross_margin  = (gross_profit / total_revenue * 100) if total_revenue > 0 else 0

        # Expenses from finance file
        total_expenses     = 0
        expense_breakdown  = {}
        total_salary       = 0
        if not fin["expenses"].empty and "amount" in fin["expenses"].columns:
            total_expenses = pd.to_numeric(fin["expenses"]["amount"], errors="coerce").sum()
            if "category" in fin["expenses"].columns:
                expense_breakdown = fin["expenses"].groupby("category")["amount"].sum().to_dict()
        if not fin["salary"].empty and "amount" in fin["salary"].columns:
            total_salary = pd.to_numeric(fin["salary"]["amount"], errors="coerce").sum()

        total_opex    = total_expenses + total_salary
        ebitda        = gross_profit - total_opex
        ebitda_margin = (ebitda / total_revenue * 100) if total_revenue > 0 else 0

        return {
            "revenue":           total_revenue,
            "rev_by_product":    rev_by_product,
            "rev_by_client":     rev_by_client,
            "cogs":              cogs,
            "gross_profit":      gross_profit,
            "gross_margin":      gross_margin,
            "total_expenses":    total_expenses,
            "expense_breakdown": expense_breakdown,
            "total_salary":      total_salary,
            "total_opex":        total_opex,
            "ebitda":            ebitda,
            "ebitda_margin":     ebitda_margin,
            "total_outstanding": total_outstanding,
            "total_collected":   total_collected,
        }

    # ══════════════════════════════════════════════════════
    # 2. BALANCE SHEET
    # ══════════════════════════════════════════════════════
    def get_balance_sheet(self) -> dict:
        billing = self._load_billing()
        out_df  = self._load_outstanding()
        fin     = self._load_finance()

        # Assets
        accounts_receivable = 0
        if not billing.empty and "outstanding_amount" in billing.columns:
            accounts_receivable = pd.to_numeric(billing["outstanding_amount"], errors="coerce").sum()

        # Outstanding aging
        if not out_df.empty and "total_outstanding" in out_df.columns:
            accounts_receivable = pd.to_numeric(out_df["total_outstanding"], errors="coerce").sum()

        # Bank balance from finance file
        bank_balance = 0
        if not fin["bank"].empty and "balance" in fin["bank"].columns:
            bank_balance = pd.to_numeric(fin["bank"]["balance"], errors="coerce").iloc[-1] if len(fin["bank"]) > 0 else 0

        # Stock value (approximate)
        inventory_value = 0
        try:
            from utils.stock_loader import get_stock_summary
            summ = get_stock_summary()
            inventory_value = summ.get("total_products", 0) * 5000  # approx Rs 5000 per product
        except: pass

        # OD
        od_limit = 2500000  # default
        od_used  = 0
        if not billing.empty and "outstanding_amount" in billing.columns:
            od_used = min(pd.to_numeric(billing["outstanding_amount"], errors="coerce").sum() * 0.5, od_limit)
        od_avail = od_limit - od_used

        total_assets = accounts_receivable + bank_balance + inventory_value

        # Liabilities
        total_payables = 0
        if not fin["expenses"].empty and "paid" in fin["expenses"].columns:
            total_payables = fin["expenses"][fin["expenses"]["paid"]==False]["amount"].sum() if "paid" in fin["expenses"].columns else 0
        od_liability      = od_used
        total_liabilities = total_payables + od_liability
        net_worth         = total_assets - total_liabilities

        return {
            "accounts_receivable": accounts_receivable,
            "bank_balance":        bank_balance,
            "inventory_value":     inventory_value,
            "od_available":        od_avail,
            "total_assets":        total_assets,
            "total_payables":      total_payables,
            "od_liability":        od_liability,
            "total_liabilities":   total_liabilities,
            "net_worth":           net_worth,
        }

    # ══════════════════════════════════════════════════════
    # 3. CASH FLOW
    # ══════════════════════════════════════════════════════
    def get_cash_flow(self) -> dict:
        billing = self._load_billing()
        fin     = self._load_finance()

        # Inflows
        cash_collected  = 0
        pending_inflow  = 0
        if not billing.empty:
            cash_collected = pd.to_numeric(billing.get("payment_received",   pd.Series()), errors="coerce").sum()
            pending_inflow = pd.to_numeric(billing.get("outstanding_amount", pd.Series()), errors="coerce").sum()

        # Outflows
        salary_outflow  = 0
        expense_outflow = 0
        if not fin["salary"].empty and "amount" in fin["salary"].columns:
            salary_outflow  = pd.to_numeric(fin["salary"]["amount"],   errors="coerce").sum()
        if not fin["expenses"].empty and "amount" in fin["expenses"].columns:
            expense_outflow = pd.to_numeric(fin["expenses"]["amount"], errors="coerce").sum()

        tender_cost_out = 0  # No actual cost data without DB
        net_operating   = cash_collected - (salary_outflow + expense_outflow + tender_cost_out)

        # OD
        od_limit = 2500000
        od_used  = pending_inflow * 0.4  # approx
        od_pct   = od_used / od_limit * 100 if od_limit > 0 else 0

        # Bank
        bank_balance = 0
        if not fin["bank"].empty and "balance" in fin["bank"].columns:
            bank_balance = pd.to_numeric(fin["bank"]["balance"], errors="coerce").iloc[-1] if len(fin["bank"]) > 0 else 0

        return {
            "cash_collected":   cash_collected,
            "pending_inflow":   pending_inflow,
            "salary_outflow":   salary_outflow,
            "expense_outflow":  expense_outflow,
            "tender_cost_out":  tender_cost_out,
            "net_operating":    net_operating,
            "od_used":          od_used,
            "od_limit":         od_limit,
            "od_pct":           od_pct,
            "bank_balance":     bank_balance,
            "total_outflow":    salary_outflow + expense_outflow + tender_cost_out,
        }

    # ══════════════════════════════════════════════════════
    # 4. GST REPORT
    # ══════════════════════════════════════════════════════
    def get_gst_report(self) -> dict:
        sales   = self._load_sales()
        billing = self._load_billing()
        fin     = self._load_finance()

        # GST on sales
        total_revenue = 0
        if not sales.empty and "gross_total" in sales.columns:
            total_revenue = sales["gross_total"].sum()

        gst_on_sales = total_revenue * 0.18
        cgst_sales   = gst_on_sales / 2
        sgst_sales   = gst_on_sales / 2

        # GST on billing (invoiced)
        invoice_total   = 0
        if not billing.empty and "invoice_amount" in billing.columns:
            invoice_total = pd.to_numeric(billing["invoice_amount"], errors="coerce").sum()
        gst_on_invoices = invoice_total * 0.18

        # Input credit from finance file
        gst_input   = 0
        gst_monthly = {}
        if not fin["gst"].empty:
            if "gst_amount" in fin["gst"].columns:
                gst_input = pd.to_numeric(fin["gst"]["gst_amount"], errors="coerce").sum()
            if "month" in fin["gst"].columns and "gst_amount" in fin["gst"].columns:
                gst_monthly = fin["gst"].groupby("month")["gst_amount"].sum().to_dict()

        net_gst = gst_on_sales - gst_input

        return {
            "total_revenue":    total_revenue,
            "gst_on_sales":     gst_on_sales,
            "cgst_sales":       cgst_sales,
            "sgst_sales":       sgst_sales,
            "gst_input_credit": gst_input,
            "net_gst_payable":  net_gst,
            "invoice_total":    invoice_total,
            "gst_on_invoices":  gst_on_invoices,
            "gst_monthly":      gst_monthly,
        }

    # ══════════════════════════════════════════════════════
    # 5. SALARY & EXPENSES
    # ══════════════════════════════════════════════════════
    def get_salary_expense_report(self) -> dict:
        fin = self._load_finance()

        total_salary    = 0
        salary_by_dept  = {}
        salary_by_emp   = {}
        if not fin["salary"].empty:
            if "amount"     in fin["salary"].columns:
                total_salary   = pd.to_numeric(fin["salary"]["amount"], errors="coerce").sum()
            if "department" in fin["salary"].columns:
                salary_by_dept = fin["salary"].groupby("department")["amount"].sum().to_dict()
            if "employee"   in fin["salary"].columns:
                salary_by_emp  = fin["salary"].groupby("employee")["amount"].sum().to_dict()

        total_expenses    = 0
        expense_by_cat    = {}
        expense_by_month  = {}
        if not fin["expenses"].empty:
            if "amount"   in fin["expenses"].columns:
                total_expenses   = pd.to_numeric(fin["expenses"]["amount"], errors="coerce").sum()
            if "category" in fin["expenses"].columns:
                expense_by_cat   = fin["expenses"].groupby("category")["amount"].sum().to_dict()
            if "month"    in fin["expenses"].columns:
                expense_by_month = fin["expenses"].groupby("month")["amount"].sum().to_dict()

        return {
            "total_salary":      total_salary,
            "salary_by_dept":    salary_by_dept,
            "salary_by_emp":     salary_by_emp,
            "total_expenses":    total_expenses,
            "expense_by_cat":    expense_by_cat,
            "expense_by_month":  expense_by_month,
            "total_opex":        total_salary + total_expenses,
        }

    # ══════════════════════════════════════════════════════
    # 6. AI INSIGHTS
    # ══════════════════════════════════════════════════════
    def get_ai_insights(self, query: str = "") -> str:
        pl  = self.get_pl_statement()
        cf  = self.get_cash_flow()
        gst = self.get_gst_report()
        sal = self.get_salary_expense_report()

        prompt = f"""You are Permaweld's Senior Financial Analyst (CFO level).
Permaweld is a 36-year-old industrial energy solutions company in India.

FINANCIAL DATA:
- Total Revenue (Sales 23-24): Rs {pl['revenue']:,.0f}
- Total Collected: Rs {pl['total_collected']:,.0f}
- Outstanding: Rs {pl['total_outstanding']:,.0f}
- Gross Profit: Rs {pl['gross_profit']:,.0f} ({pl['gross_margin']:.1f}%)
- EBITDA: Rs {pl['ebitda']:,.0f} ({pl['ebitda_margin']:.1f}%)
- Cash Collected: Rs {cf['cash_collected']:,.0f}
- Pending: Rs {cf['pending_inflow']:,.0f}
- Net Operating: Rs {cf['net_operating']:,.0f}
- GST on Sales: Rs {gst['gst_on_sales']:,.0f}
- Net GST Payable: Rs {gst['net_gst_payable']:,.0f}
- Total Salary: Rs {sal['total_salary']:,.0f}
- Total Expenses: Rs {sal['total_expenses']:,.0f}

QUERY: {query or 'Complete financial health analysis'}

Provide:
1. Overall financial health score (1-10)
2. Top 3 strengths
3. Top 3 risks
4. Cash flow recommendation
5. Action items for Revenue, Collections, Cost

Hindi/English mix. Be specific with Rs amounts."""

        return ask_claude(prompt)

    # ══════════════════════════════════════════════════════
    # EXPORT TO EXCEL
    # ══════════════════════════════════════════════════════
    def export_to_excel(self, output_path: str = None) -> str:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment

        if not output_path:
            ts = datetime.now().strftime("%Y%m%d_%H%M")
            output_path = rf"C:\Users\rajpu\Desktop\permaweld_ai\outputs\Permaweld_Financial_{ts}.xlsx"

        pl  = self.get_pl_statement()
        bs  = self.get_balance_sheet()
        cf  = self.get_cash_flow()
        gst = self.get_gst_report()
        sal = self.get_salary_expense_report()

        wb = openpyxl.Workbook()

        def hdr(cell, text, bg="1B5E20"):
            cell.value = text
            cell.font  = Font(bold=True, color="FFFFFF", size=11)
            cell.fill  = PatternFill("solid", start_color=bg)
            cell.alignment = Alignment(horizontal="center", vertical="center")

        def val(cell, text, bold=False):
            cell.value = text
            cell.font  = Font(bold=bold, size=10)

        def num(cell, value, bold=False):
            cell.value         = value
            cell.number_format = '#,##0'
            cell.font          = Font(bold=bold, size=10)
            cell.alignment     = Alignment(horizontal="right")

        # P&L Sheet
        ws1 = wb.active; ws1.title = "P&L Statement"
        ws1.column_dimensions["A"].width = 30
        ws1.column_dimensions["B"].width = 20
        hdr(ws1["A1"], "P&L Statement — Permaweld"); ws1.merge_cells("A1:B1")
        rows = [
            ("Total Revenue (Sales 23-24)", pl["revenue"],        True,  "E8F5E9"),
            ("Total Collected",             pl["total_collected"], False, None),
            ("Outstanding",                 pl["total_outstanding"],False,None),
            ("COGS (approx)",               pl["cogs"],            False, None),
            ("Gross Profit",                pl["gross_profit"],    True,  "C8E6C9"),
            (f"Gross Margin",               f"{pl['gross_margin']:.1f}%", True, "C8E6C9"),
            ("Total Salary",                pl["total_salary"],    False, None),
            ("Total Expenses",              pl["total_expenses"],  False, None),
            ("Total OpEx",                  pl["total_opex"],      True,  None),
            ("EBITDA",                      pl["ebitda"],          True,  "A5D6A7"),
            (f"EBITDA Margin",              f"{pl['ebitda_margin']:.1f}%", True, "A5D6A7"),
        ]
        for i, (label, value, bold, bg) in enumerate(rows, 2):
            val(ws1.cell(i,1), label, bold)
            if bg:
                ws1.cell(i,1).fill = PatternFill("solid", start_color=bg)
                ws1.cell(i,2).fill = PatternFill("solid", start_color=bg)
            if isinstance(value, (int,float)):
                num(ws1.cell(i,2), value, bold)
            elif value:
                val(ws1.cell(i,2), value, bold)

        # Balance Sheet
        ws2 = wb.create_sheet("Balance Sheet")
        ws2.column_dimensions["A"].width = 30; ws2.column_dimensions["B"].width = 20
        hdr(ws2["A1"], "Balance Sheet — Permaweld"); ws2.merge_cells("A1:B1")
        rows_bs = [
            ("Accounts Receivable", bs["accounts_receivable"], False, None),
            ("Bank Balance",        bs["bank_balance"],        False, None),
            ("Inventory (approx)", bs["inventory_value"],     False, None),
            ("TOTAL ASSETS",       bs["total_assets"],        True,  "E8F5E9"),
            ("Accounts Payable",   bs["total_payables"],      False, None),
            ("OD Utilized",        bs["od_liability"],        False, None),
            ("TOTAL LIABILITIES",  bs["total_liabilities"],   True,  "FFEBEE"),
            ("NET WORTH",          bs["net_worth"],           True,  "C8E6C9"),
        ]
        for i, (label, value, bold, bg) in enumerate(rows_bs, 2):
            val(ws2.cell(i,1), label, bold)
            if bg:
                ws2.cell(i,1).fill = PatternFill("solid", start_color=bg)
                ws2.cell(i,2).fill = PatternFill("solid", start_color=bg)
            if isinstance(value, (int,float)):
                num(ws2.cell(i,2), value, bold)

        # Cash Flow
        ws3 = wb.create_sheet("Cash Flow")
        ws3.column_dimensions["A"].width = 30; ws3.column_dimensions["B"].width = 20
        hdr(ws3["A1"], "Cash Flow — Permaweld"); ws3.merge_cells("A1:B1")
        rows_cf = [
            ("Cash Collected",    cf["cash_collected"],  False, None),
            ("Pending Inflow",    cf["pending_inflow"],  False, None),
            ("Salary Outflow",    cf["salary_outflow"],  False, None),
            ("Expense Outflow",   cf["expense_outflow"], False, None),
            ("Total Outflow",     cf["total_outflow"],   True,  None),
            ("NET OPERATING",     cf["net_operating"],   True,  "C8E6C9"),
            ("Bank Balance",      cf["bank_balance"],    False, None),
        ]
        for i, (label, value, bold, bg) in enumerate(rows_cf, 2):
            val(ws3.cell(i,1), label, bold)
            if bg:
                ws3.cell(i,1).fill = PatternFill("solid", start_color=bg)
                ws3.cell(i,2).fill = PatternFill("solid", start_color=bg)
            if isinstance(value, (int,float)):
                num(ws3.cell(i,2), value, bold)
            elif value:
                val(ws3.cell(i,2), value, bold)

        # GST
        ws4 = wb.create_sheet("GST Report")
        ws4.column_dimensions["A"].width = 30; ws4.column_dimensions["B"].width = 20
        hdr(ws4["A1"], "GST Report — Permaweld"); ws4.merge_cells("A1:B1")
        rows_gst = [
            ("Total Revenue",     gst["total_revenue"],    False, None),
            ("GST on Sales (18%)",gst["gst_on_sales"],     False, None),
            ("CGST (9%)",         gst["cgst_sales"],        False, None),
            ("SGST (9%)",         gst["sgst_sales"],        False, None),
            ("Input Credit",      gst["gst_input_credit"], False, None),
            ("NET GST PAYABLE",   gst["net_gst_payable"],  True,  "FFF8E1"),
        ]
        for i, (label, value, bold, bg) in enumerate(rows_gst, 2):
            val(ws4.cell(i,1), label, bold)
            if bg:
                ws4.cell(i,1).fill = PatternFill("solid", start_color=bg)
                ws4.cell(i,2).fill = PatternFill("solid", start_color=bg)
            if isinstance(value, (int,float)):
                num(ws4.cell(i,2), value, bold)

        # Salary
        ws5 = wb.create_sheet("Salary & Expenses")
        ws5.column_dimensions["A"].width = 30; ws5.column_dimensions["B"].width = 20
        hdr(ws5["A1"], "Salary & Expenses — Permaweld"); ws5.merge_cells("A1:B1")
        rows_sal = [
            ("Total Salary",   sal["total_salary"],   False, None),
            ("Total Expenses", sal["total_expenses"],  False, None),
            ("TOTAL OPEX",     sal["total_opex"],      True,  "C8E6C9"),
        ]
        for dept, amt in sal.get("salary_by_dept", {}).items():
            rows_sal.insert(1, (f"  Salary — {dept}", amt, False, None))
        for cat, amt in sal.get("expense_by_cat", {}).items():
            rows_sal.insert(-1, (f"  Expense — {cat}", amt, False, None))
        for i, (label, value, bold, bg) in enumerate(rows_sal, 2):
            val(ws5.cell(i,1), label, bold)
            if bg:
                ws5.cell(i,1).fill = PatternFill("solid", start_color=bg)
                ws5.cell(i,2).fill = PatternFill("solid", start_color=bg)
            if isinstance(value, (int,float)):
                num(ws5.cell(i,2), value, bold)

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        wb.save(output_path)
        return output_path