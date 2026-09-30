"""
Desk 2 - Tender Management Agent
Purpose: Tracks PO, Manpower, Cost, and Deadlines
"""
import pandas as pd
from config.settings import DESK2_FILE
from utils.ai_helper import ask_claude
from rag.rag_manager import RAGManager


class TenderAgent:
    def __init__(self):
        self.rag = RAGManager()
        self.name = "Desk 2 - Tender Agent"

    def load_data(self) -> pd.DataFrame:
        try:
            return pd.read_excel(DESK2_FILE)
        except Exception as e:
            print(f"Error loading Desk 2 data: {e}")
            return pd.DataFrame()

    def get_summary(self) -> dict:
        """Tender management summary"""
        df = self.load_data()
        if df.empty:
            return {}

        df["cost_overrun"] = df["actual_cost"] - df["estimated_cost"]
        df["manpower_diff"] = df["actual_manpower"] - df["allocated_manpower"]

        summary = {
            "total_tenders":     len(df),
            "po_received":       len(df[df["po_received"] == True]),
            "po_pending":        len(df[df["po_received"] == False]),
            "submitted_on_time": len(df[df["submitted_on_time"] == True]),
            "deadline_missed":   len(df[df["submitted_on_time"] == False]),
            "avg_cost_overrun":  df[df["actual_cost"] > 0]["cost_overrun"].mean(),
            "total_tender_val":  df["tender_value"].sum(),
            "manpower_overused": len(df[df["manpower_diff"] > 0]),
            "current_year_po":   len(df[df["current_year_po"] == "Yes"]),
        }
        return summary

    def get_cost_analysis(self) -> pd.DataFrame:
        """Cost vs actual comparison"""
        df = self.load_data()
        if df.empty:
            return pd.DataFrame()
        df = df[df["actual_cost"] > 0].copy()
        df["overrun_rs"]  = df["actual_cost"] - df["estimated_cost"]
        df["overrun_pct"] = ((df["actual_cost"] - df["estimated_cost"]) / df["estimated_cost"] * 100).round(1)
        return df[["client_name", "estimated_cost", "actual_cost", "overrun_rs", "overrun_pct"]]

    def get_manpower_analysis(self) -> pd.DataFrame:
        """Manpower utilization"""
        df = self.load_data()
        if df.empty:
            return pd.DataFrame()
        df["util_pct"] = (df["actual_manpower"] / df["allocated_manpower"] * 100).round(1)
        return df[["client_name", "allocated_manpower", "actual_manpower", "util_pct"]]

    def analyze(self, query: str = "") -> str:
        """RAG + Claude se tender analysis"""
        summary = self.get_summary()
        cost    = self.get_cost_analysis()
        manpwr  = self.get_manpower_analysis()

        rag_context = self.rag.retrieve_by_desk(
            query or "tender PO manpower cost deadline", "desk2"
        )

        prompt = f"""You are Permaweld's Tender Management analyst.

CURRENT TENDER DATA:
- Total Tenders: {summary.get('total_tenders', 0)}
- PO Received: {summary.get('po_received', 0)} | PO Pending: {summary.get('po_pending', 0)}
- On Time Submissions: {summary.get('submitted_on_time', 0)}
- Deadlines Missed: {summary.get('deadline_missed', 0)}
- Avg Cost Overrun: Rs {summary.get('avg_cost_overrun', 0):,.0f}
- Total Tender Value: Rs {summary.get('total_tender_val', 0):,.0f}
- Manpower Overused: {summary.get('manpower_overused', 0)} tenders
- Current Year POs: {summary.get('current_year_po', 0)}

COST ANALYSIS:
{cost.to_string() if not cost.empty else 'No data'}

MANPOWER UTILIZATION:
{manpwr.to_string() if not manpwr.empty else 'No data'}

HISTORICAL CONTEXT (from RAG):
{rag_context}

USER QUERY: {query or 'Give complete tender management status'}

Give insights in Hindi/English. Highlight cost overruns and manpower issues.
Give 3 specific recommendations."""

        return ask_claude(prompt, system="You are Permaweld's expert Tender Management analyst.")

    def run(self, query: str = "") -> dict:
        print(f"\n{'='*50}")
        print(f"DESK 2 — TENDER MANAGEMENT AGENT")
        print(f"{'='*50}")

        summary = self.get_summary()
        print(f"Total Tenders   : {summary.get('total_tenders', 0)}")
        print(f"PO Received     : {summary.get('po_received', 0)}")
        print(f"PO Pending      : {summary.get('po_pending', 0)}")
        print(f"Deadline Missed : {summary.get('deadline_missed', 0)}")
        print(f"Avg Cost Overrun: Rs {summary.get('avg_cost_overrun', 0):,.0f}")

        print("\nAI Insight:")
        insight = self.analyze(query)
        print(insight)

        return {"agent": self.name, "summary": summary, "insight": insight}