import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

from agents.sales_agent    import SalesAgent
from agents.tender_agent   import TenderAgent
from agents.accounts_agent import AccountsAgent
from utils.ai_helper       import ask_claude
from rag.rag_manager       import get_rag_manager  # ← singleton


class DataAnalysisAgent:
    def __init__(self):
        self.sales    = SalesAgent()
        self.tender   = TenderAgent()
        self.accounts = AccountsAgent()
        self.rag      = get_rag_manager()  # ← loaded only once (singleton)
        self.name     = "Data Analysis Agent"

    def get_combined_summary(self) -> dict:
        return {
            "desk1": self.sales.get_summary(),
            "desk2": self.tender.get_summary(),
            "desk3": self.accounts.get_summary(),
        }

    def get_combined_alerts(self) -> list:
        alerts = []
        try:
            d1 = self.sales.get_summary()
            d2 = self.tender.get_summary()
            if d1.get("transit_issues", 0) > 2:
                alerts.append(f"DESK1 WARNING: {d1['transit_issues']} orders stuck in transit")
            if d1.get("out_of_stock", 0) > 0:
                alerts.append(f"DESK1 ACTION: {d1['out_of_stock']} products out of stock")
            if d2.get("deadline_missed", 0) > 0:
                alerts.append(f"DESK2 WARNING: {d2['deadline_missed']} tenders deadline miss kiye")
            if d2.get("po_pending", 0) > 2:
                alerts.append(f"DESK2 ACTION: {d2['po_pending']} POs still pending")
            alerts.extend(self.accounts.get_alerts())
        except Exception as e:
            alerts.append(f"Alert generation error: {e}")
        return alerts

    def analyze_combined(self, query: str = "") -> str:
        try:
            data   = self.get_combined_summary()
            alerts = self.get_combined_alerts()
            d1 = data["desk1"]; d2 = data["desk2"]; d3 = data["desk3"]

            rag_context = ""
            try:
                rag_context = self.rag.retrieve(query or "tender sales payment outstanding revenue")
            except Exception:
                rag_context = ""

            prompt = f"""You are Permaweld's Senior Business Analyst.

DESK 1 - SALES:
- Win Rate: {d1.get('win_rate', '0%')}
- Revenue: Rs {d1.get('total_revenue', 0):,.0f}
- Top Product: {d1.get('top_product', 'N/A')}
- Transit Issues: {d1.get('transit_issues', 0)}

DESK 2 - TENDER:
- Total Value: Rs {d2.get('total_tender_val', 0):,.0f}
- PO Received: {d2.get('po_received', 0)}/{d2.get('total_tenders', 0)}
- Cost Overrun: Rs {d2.get('avg_cost_overrun', 0):,.0f}
- Deadlines Missed: {d2.get('deadline_missed', 0)}

DESK 3 - ACCOUNTS:
- Outstanding: Rs {d3.get('total_outstanding', 0):,.0f}
- OD Utilization: {d3.get('od_utilization', '0%')}
- OD Available: Rs {d3.get('od_available', 0):,.0f}
- Overdue Clients: {d3.get('overdue_clients', 0)}

ALERTS: {chr(10).join(alerts) if alerts else 'None'}
{f"RAG CONTEXT: {rag_context}" if rag_context else ""}

QUERY: {query or 'Complete business analysis do'}

Provide:
1. Overall business health
2. Top 3 wins
3. Top 3 problems
4. Cash flow status
5. One recommendation per desk

Write in English only."""

            return ask_claude(prompt, system="You are Permaweld's expert Senior Business Analyst.")
        except Exception as e:
            return f"Analysis error: {str(e)}"

    def run(self, query: str = "") -> dict:
        print(f"\n{'='*50}\nDATA ANALYSIS AGENT\n{'='*50}")
        data   = self.get_combined_summary()
        alerts = self.get_combined_alerts()
        d1 = data["desk1"]; d2 = data["desk2"]; d3 = data["desk3"]
        print(f"DESK 1 | Win Rate: {d1.get('win_rate','0%')} | Revenue: Rs {d1.get('total_revenue',0):,.0f}")
        print(f"DESK 2 | PO Received: {d2.get('po_received',0)} | Overrun: Rs {d2.get('avg_cost_overrun',0):,.0f}")
        print(f"DESK 3 | Outstanding: Rs {d3.get('total_outstanding',0):,.0f} | OD: {d3.get('od_utilization','0%')}")
        if alerts:
            print(f"\nALERTS:"); [print(f"  {a}") for a in alerts]
        insight = self.analyze_combined(query)
        print(f"\nAI Insight:\n{insight}")
        return {"agent": self.name, "data": data, "alerts": alerts, "insight": insight}