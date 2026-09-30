"""
Data Analysis Agent - Combined Analysis Across All Three Desks
Purpose: Analyzes all data together and provides smart insights
"""
from agents.sales_agent    import SalesAgent
from agents.tender_agent   import TenderAgent
from agents.accounts_agent import AccountsAgent
from utils.ai_helper       import ask_claude
from rag.rag_manager       import RAGManager


class DataAnalysisAgent:
    def __init__(self):
        self.sales   = SalesAgent()
        self.tender  = TenderAgent()
        self.accounts= AccountsAgent()
        self.rag     = RAGManager()
        self.name    = "Data Analysis Agent"

    def get_combined_summary(self) -> dict:
        """Get data from all three desks together"""
        return {
            "desk1": self.sales.get_summary(),
            "desk2": self.tender.get_summary(),
            "desk3": self.accounts.get_summary(),
        }

    def get_combined_alerts(self) -> list:
        """Critical alerts from all three desks"""
        alerts = []

        d1 = self.sales.get_summary()
        d2 = self.tender.get_summary()
        d3 = self.accounts.get_summary()

        # Desk 1 alerts
        if d1.get("transit_issues", 0) > 2:
            alerts.append(f"DESK1 WARNING: {d1['transit_issues']} orders stuck in transit")
        if d1.get("out_of_stock", 0) > 0:
            alerts.append(f"DESK1 ACTION: {d1['out_of_stock']} products out of stock")

        # Desk 2 alerts
        if d2.get("deadline_missed", 0) > 0:
            alerts.append(f"DESK2 WARNING: {d2['deadline_missed']} tenders missed their deadline")
        if d2.get("po_pending", 0) > 2:
            alerts.append(f"DESK2 ACTION: {d2['po_pending']} POs still pending")

        # Desk 3 alerts
        alerts.extend(self.accounts.get_alerts())

        return alerts

    def analyze_combined(self, query: str = "") -> str:
        """Full combined analysis using Claude"""
        data   = self.get_combined_summary()
        alerts = self.get_combined_alerts()

        # RAG se historical context
        rag_context = self.rag.retrieve(
            query or "tender sales payment outstanding revenue profit"
        )

        d1 = data["desk1"]
        d2 = data["desk2"]
        d3 = data["desk3"]

        prompt = f"""You are Permaweld's Senior Business Analyst.
Analyze ALL THREE desks together and provide combined business insights.

DESK 1 - SALES & OPS:
- Win Rate: {d1.get('win_rate', '0%')}
- Revenue: Rs {d1.get('total_revenue', 0):,.0f}
- Top Product: {d1.get('top_product', 'N/A')}
- Transit Issues: {d1.get('transit_issues', 0)}

DESK 2 - TENDER MGMT:
- Total Tender Value: Rs {d2.get('total_tender_val', 0):,.0f}
- PO Received: {d2.get('po_received', 0)} / {d2.get('total_tenders', 0)}
- Avg Cost Overrun: Rs {d2.get('avg_cost_overrun', 0):,.0f}
- Deadlines Missed: {d2.get('deadline_missed', 0)}

DESK 3 - ACCOUNTS:
- Total Outstanding: Rs {d3.get('total_outstanding', 0):,.0f}
- OD Utilization: {d3.get('od_utilization', '0%')}
- OD Available: Rs {d3.get('od_available', 0):,.0f}
- Overdue Clients: {d3.get('overdue_clients', 0)}
- Total Contribution: Rs {d3.get('total_contribution', 0):,.0f}

ACTIVE ALERTS:
{chr(10).join(alerts) if alerts else 'No critical alerts'}

HISTORICAL CONTEXT (RAG):
{rag_context}

USER QUERY: {query or 'Give me complete business analysis'}

Provide:
1. Overall business health (Good/Warning/Critical)
2. Top 3 wins this period
3. Top 3 problems needing immediate action
4. Cash flow status (link Desk2 PO vs Desk3 OD)
5. One key recommendation for each desk
6. Next month prediction based on current trends

Write in Hindi/English mix. Be specific with numbers."""

        return ask_claude(prompt, system="You are Permaweld's expert Senior Business Analyst.")

    def run(self, query: str = "") -> dict:
        print(f"\n{'='*50}")
        print(f"DATA ANALYSIS AGENT — COMBINED REPORT")
        print(f"{'='*50}")

        data   = self.get_combined_summary()
        alerts = self.get_combined_alerts()

        d1 = data["desk1"]
        d2 = data["desk2"]
        d3 = data["desk3"]

        print(f"\nDESK 1  | Win Rate: {d1.get('win_rate','0%')} | Revenue: Rs {d1.get('total_revenue',0):,.0f}")
        print(f"DESK 2  | PO Received: {d2.get('po_received',0)} | Cost Overrun: Rs {d2.get('avg_cost_overrun',0):,.0f}")
        print(f"DESK 3  | Outstanding: Rs {d3.get('total_outstanding',0):,.0f} | OD Used: {d3.get('od_utilization','0%')}")

        if alerts:
            print(f"\nALERTS ({len(alerts)}):")
            for a in alerts:
                print(f"  {a}")

        print("\nAI Combined Insight:")
        insight = self.analyze_combined(query)
        print(insight)

        return {
            "agent":   self.name,
            "data":    data,
            "alerts":  alerts,
            "insight": insight,
        }