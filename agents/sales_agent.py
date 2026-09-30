"""
Desk 1 - Sales & Operations Agent
Purpose: Tracks Offers, Tenders, Orders, Stock, and Transit
"""
import pandas as pd
from config.settings import DESK1_FILE
from utils.ai_helper import ask_claude
from rag.rag_manager import RAGManager


class SalesAgent:
    def __init__(self):
        self.rag = RAGManager()
        self.name = "Desk 1 - Sales Agent"

    def load_data(self) -> pd.DataFrame:
        try:
            return pd.read_excel(DESK1_FILE)
        except Exception as e:
            print(f"Error loading Desk 1 data: {e}")
            return pd.DataFrame()

    def get_summary(self) -> dict:
        """Sales data ka summary nikalo"""
        df = self.load_data()
        if df.empty:
            return {}

        summary = {
            "total_tenders":    len(df),
            "won":              len(df[df["status"] == "won"]),
            "lost":             len(df[df["status"] == "lost"]),
            "pending":          len(df[df["status"] == "pending"]),
            "win_rate":         f"{len(df[df['status']=='won']) / len(df) * 100:.1f}%",
            "total_revenue":    df[df["status"] == "won"]["order_value"].sum(),
            "top_product":      df["product"].value_counts().index[0],
            "transit_issues":   len(df[df["transit_status"].isin(["in_transit", "delayed"])]),
            "out_of_stock":     len(df[df["stock_status"] == "out_of_stock"]),
        }
        return summary

    def get_pending_orders(self) -> pd.DataFrame:
        """List pending orders"""
        df = self.load_data()
        if df.empty:
            return pd.DataFrame()
        return df[df["order_complete"] == "No"][
            ["client_name", "order_value", "product", "transit_status"]
        ]

    def analyze(self, query: str = "") -> str:
        """Smart analysis using RAG + Claude"""
        summary = self.get_summary()
        pending = self.get_pending_orders()

        # RAG se historical context lo
        rag_context = self.rag.retrieve_by_desk(
            query or "sales tender order status stock", "desk1"
        )

        prompt = f"""You are Permaweld's Sales & Operations analyst.

CURRENT SALES DATA:
- Total Tenders: {summary.get('total_tenders', 0)}
- Won: {summary.get('won', 0)} | Lost: {summary.get('lost', 0)} | Pending: {summary.get('pending', 0)}
- Win Rate: {summary.get('win_rate', '0%')}
- Total Revenue: Rs {summary.get('total_revenue', 0):,.0f}
- Top Product: {summary.get('top_product', 'N/A')}
- Transit Issues: {summary.get('transit_issues', 0)}
- Out of Stock: {summary.get('out_of_stock', 0)}

PENDING ORDERS:
{pending.to_string() if not pending.empty else 'None'}

HISTORICAL CONTEXT (from RAG):
{rag_context}

USER QUERY: {query or 'Give me a complete sales status report'}

Provide insights in Hindi/English mix. Be specific with numbers.
Flag any urgent issues. Give 3 actionable recommendations."""

        return ask_claude(prompt, system="You are Permaweld's expert Sales Operations analyst.")

    def run(self, query: str = "") -> dict:
        print(f"\n{'='*50}")
        print(f"DESK 1 — SALES & OPERATIONS AGENT")
        print(f"{'='*50}")

        summary = self.get_summary()
        print(f"Total Tenders : {summary.get('total_tenders', 0)}")
        print(f"Win Rate      : {summary.get('win_rate', '0%')}")
        print(f"Total Revenue : Rs {summary.get('total_revenue', 0):,.0f}")
        print(f"Top Product   : {summary.get('top_product', 'N/A')}")
        print(f"Transit Issues: {summary.get('transit_issues', 0)}")

        print("\nAI Insight:")
        insight = self.analyze(query)
        print(insight)

        return {"agent": self.name, "summary": summary, "insight": insight}