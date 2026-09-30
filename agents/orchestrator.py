"""
Permaweld Multi-Agent Orchestrator System
Coordinates all agents — Sales, Accounts, Tender, Stock, Dollar
Runs automatically, sends alerts, suggests actions
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import os
import json
import requests
import pandas as pd
from datetime import datetime, timedelta
from utils.ai_helper import ask_claude

REPORTS_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data\agent_reports"
os.makedirs(REPORTS_DIR, exist_ok=True)


# ════════════════════════════════════════════════════════════
# LIVE DATA FETCHERS
# ════════════════════════════════════════════════════════════

def get_live_usd_inr() -> dict:
    """Fetch live USD/INR rate"""
    try:
        # Free API
        url = "https://api.exchangerate-api.com/v4/latest/USD"
        r   = requests.get(url, timeout=5)
        data= r.json()
        rate= data["rates"]["INR"]
        return {
            "rate":     rate,
            "date":     data.get("date",""),
            "status":   "live",
            "source":   "exchangerate-api"
        }
    except:
        # Fallback
        return {"rate": 96.13, "date": datetime.now().strftime("%Y-%m-%d"), "status": "cached"}


def get_dollar_trend() -> dict:
    """Get dollar trend analysis"""
    current = get_live_usd_inr()
    rate    = current["rate"]

    # Historical comparison
    history = {
        "1_year_ago": 84.78,
        "6_months_ago": 86.50,
        "3_months_ago": 87.20,
        "1_month_ago":  92.30,
        "current":      rate
    }

    change_1y  = ((rate - history["1_year_ago"]) / history["1_year_ago"] * 100)
    change_1m  = ((rate - history["1_month_ago"]) / history["1_month_ago"] * 100)

    return {
        "current_rate":   rate,
        # Additive fields (Batch 5 / next-app migration) — get_live_usd_inr()
        # already computed these but they were dropped before reaching this
        # function's return value, so no caller could tell a genuine live
        # exchangerate-api.com quote from the hardcoded 96.13 fallback used
        # when that call fails. No existing field or calculation changed.
        "rate_status":    current.get("status", "unknown"),
        "rate_source":    current.get("source", "fallback constant"),
        "change_1_year":  f"{change_1y:+.1f}%",
        "change_1_month": f"{change_1m:+.1f}%",
        "trend":          "UP" if change_1m > 0 else "DOWN",
        "alert":          rate > 95,
        "recommendation": "ORDER NOW — Dollar high, may go higher" if rate > 95 else "WAIT — Dollar may come down"
    }


# ════════════════════════════════════════════════════════════
# INDIVIDUAL AGENTS
# ════════════════════════════════════════════════════════════

class SalesAgent:
    name = "📦 Sales Agent"

    def analyze(self) -> dict:
        try:
            from utils.sales_loader import load_register_by_year, get_available_years
            yrs    = get_available_years()
            latest = yrs[-1] if yrs else "2023-24"
            df     = load_register_by_year(latest)
            if df.empty:
                return {"status": "no_data", "alerts": [], "actions": [], "insights": []}

            df["gross_total"] = pd.to_numeric(df["gross_total"], errors="coerce").fillna(0)
            df["date"]        = pd.to_datetime(df["date"], errors="coerce")

            alerts  = []
            actions = []
            insights= []

            # ── Churned clients ───────────────────────────────
            if "client_name" in df.columns and "date" in df.columns:
                today     = pd.Timestamp.today()
                cutoff_3m = today - pd.Timedelta(days=90)
                cutoff_6m = today - pd.Timedelta(days=180)

                last_order = df.groupby("client_name")["date"].max()
                churned_3m = last_order[last_order < cutoff_3m]
                churned_6m = last_order[last_order < cutoff_6m]

                if not churned_3m.empty:
                    top_churned = df[df["client_name"].isin(churned_3m.index)].groupby("client_name")["gross_total"].sum().nlargest(5)
                    for client, rev in top_churned.items():
                        days = (today - last_order[client]).days
                        alerts.append({
                            "type":     "CHURN_RISK",
                            "priority": "HIGH" if days > 180 else "MEDIUM",
                            "message":  f"{client} — No order in {days} days! Last revenue: Rs {rev:,.0f}",
                            "action":   f"Call {client} — follow up on order"
                        })

            # ── Revenue trend ─────────────────────────────────
            if "date" in df.columns:
                df["month"] = df["date"].dt.to_period("M")
                monthly     = df.groupby("month")["gross_total"].sum()
                if len(monthly) >= 2:
                    last_m  = monthly.iloc[-1]
                    prev_m  = monthly.iloc[-2]
                    growth  = ((last_m - prev_m) / prev_m * 100) if prev_m > 0 else 0
                    if growth < -20:
                        alerts.append({
                            "type":     "REVENUE_DROP",
                            "priority": "HIGH",
                            "message":  f"Revenue {growth:.1f}% down last month! Rs {last_m:,.0f} vs Rs {prev_m:,.0f}",
                            "action":   "Review sales team performance — check targets"
                        })
                    elif growth > 20:
                        insights.append(f"📈 Revenue {growth:.1f}% UP last month — great performance!")

            # ── Top clients ───────────────────────────────────
            if "client_name" in df.columns:
                total_rev  = df["gross_total"].sum()
                top_clients= df.groupby("client_name")["gross_total"].sum().nlargest(5)
                insights.append(f"🏆 Top client: {top_clients.index[0]} — Rs {top_clients.iloc[0]:,.0f}")

            # ── Salesperson performance ───────────────────────
            if "salesperson" in df.columns:
                sp_rev  = df.groupby("salesperson")["gross_total"].sum().sort_values(ascending=False)
                top_sp  = sp_rev.index[0] if not sp_rev.empty else "N/A"
                insights.append(f"👤 Top SP: {top_sp} — Rs {sp_rev.iloc[0]:,.0f}")

            # ── Actions ───────────────────────────────────────
            actions.append(f"Total revenue {latest}: Rs {df['gross_total'].sum():,.0f}")
            actions.append(f"Total clients: {df['client_name'].nunique() if 'client_name' in df.columns else 0}")

            return {
                "status":   "ok",
                "alerts":   alerts,
                "actions":  actions,
                "insights": insights,
                "data_summary": {
                    "year":    latest,
                    "records": len(df),
                    "revenue": df["gross_total"].sum(),
                    "clients": df["client_name"].nunique() if "client_name" in df.columns else 0
                }
            }
        except Exception as e:
            return {"status": "error", "error": str(e), "alerts": [], "actions": [], "insights": []}


class AccountsAgent:
    name = "💳 Accounts Agent"

    def analyze(self) -> dict:
        try:
            from agents.accounts_agent import _load_billing
            df = _load_billing()
            if df.empty:
                return {"status": "no_data", "alerts": [], "actions": [], "insights": []}

            alerts  = []
            actions = []
            insights= []

            if "outstanding_amount" in df.columns and "client_name" in df.columns:
                df["outstanding_amount"] = pd.to_numeric(df["outstanding_amount"], errors="coerce").fillna(0)
                total_out = df["outstanding_amount"].sum()

                # Critical outstanding
                if total_out > 500000:
                    alerts.append({
                        "type":     "HIGH_OUTSTANDING",
                        "priority": "CRITICAL",
                        "message":  f"Total outstanding: Rs {total_out:,.0f} — CRITICAL!",
                        "action":   "Immediate payment follow-up required"
                    })

                # Top pending clients
                if "payment_status" in df.columns:
                    pending = df[df["payment_status"] == "pending"]
                    if not pending.empty:
                        top_pending = pending.groupby("client_name")["outstanding_amount"].sum().nlargest(5)
                        for client, amt in top_pending.items():
                            priority = "CRITICAL" if amt > 200000 else "HIGH" if amt > 100000 else "MEDIUM"
                            alerts.append({
                                "type":     "PAYMENT_PENDING",
                                "priority": priority,
                                "message":  f"{client} — Rs {amt:,.0f} pending",
                                "action":   f"Send payment reminder to {client}"
                            })

                # OD utilization
                od_limit = 2500000
                od_pct   = min(total_out / od_limit * 100, 100)
                if od_pct > 80:
                    alerts.append({
                        "type":     "OD_CRITICAL",
                        "priority": "CRITICAL",
                        "message":  f"OD {od_pct:.0f}% used — Rs {total_out:,.0f} of Rs {od_limit:,.0f}",
                        "action":   "Collect payments immediately — OD limit critical!"
                    })

                insights.append(f"💰 Total outstanding: Rs {total_out:,.0f}")
                insights.append(f"📊 OD utilization: {od_pct:.1f}%")

            if "invoice_amount" in df.columns:
                total_inv = df["invoice_amount"].sum()
                total_rec = df["payment_received"].sum() if "payment_received" in df.columns else 0
                collection_eff = (total_rec / total_inv * 100) if total_inv > 0 else 0
                insights.append(f"✅ Collection efficiency: {collection_eff:.1f}%")

            return {
                "status":   "ok",
                "alerts":   alerts,
                "actions":  actions,
                "insights": insights
            }
        except Exception as e:
            return {"status": "error", "error": str(e), "alerts": [], "actions": [], "insights": []}


class TenderAgent:
    name = "📝 Tender Agent"

    def analyze(self) -> dict:
        try:
            from utils.tender_loader import get_combined_tender_df
            df = get_combined_tender_df()
            if df.empty:
                return {"status": "no_data", "alerts": [], "actions": [], "insights": []}

            alerts  = []
            actions = []
            insights= []

            # PO pending analysis
            if "po_status" in df.columns:
                df["po_status"] = df["po_status"].astype(str).str.strip().str.lower()
                pending_pos = df[~df["po_status"].str.contains("received|yes|order received", na=False)]

                if not pending_pos.empty:
                    alerts.append({
                        "type":     "PO_PENDING",
                        "priority": "HIGH",
                        "message":  f"{len(pending_pos)} tenders have PO pending!",
                        "action":   "Follow up with clients for PO confirmation"
                    })

                    if "client_name" in pending_pos.columns:
                        top_pending = pending_pos["client_name"].value_counts().head(5)
                        for client, count in top_pending.items():
                            alerts.append({
                                "type":     "CLIENT_PO_PENDING",
                                "priority": "MEDIUM",
                                "message":  f"{client} — {count} tender(s) PO pending",
                                "action":   f"Call {client} for PO update"
                            })

            # Tender value analysis
            if "tender_value" in df.columns:
                df["tender_value"] = pd.to_numeric(df["tender_value"], errors="coerce").fillna(0)
                total_value = df["tender_value"].sum()
                insights.append(f"💰 Total tender value: Rs {total_value:,.0f}")
                insights.append(f"📋 Total tenders: {len(df)}")

            # Win rate
            if "po_status" in df.columns:
                won = df[df["po_status"].str.contains("received|yes|order received", na=False)]
                win_rate = (len(won) / len(df) * 100) if len(df) > 0 else 0
                insights.append(f"🏆 Win rate: {win_rate:.1f}%")
                if win_rate < 30:
                    alerts.append({
                        "type":     "LOW_WIN_RATE",
                        "priority": "MEDIUM",
                        "message":  f"Win rate is only {win_rate:.1f}% — needs improvement!",
                        "action":   "Review pricing strategy and follow-up process"
                    })

            return {
                "status":   "ok",
                "alerts":   alerts,
                "actions":  actions,
                "insights": insights
            }
        except Exception as e:
            return {"status": "error", "error": str(e), "alerts": [], "actions": [], "insights": []}


class StockAgent:
    name = "📊 Stock Agent"

    def analyze(self) -> dict:
        try:
            from utils.stock_loader import get_combined_stock_df
            df = get_combined_stock_df()
            if df.empty:
                return {"status": "no_data", "alerts": [], "actions": [], "insights": []}

            alerts  = []
            actions = []
            insights= []

            if "balance" in df.columns:
                df["balance"] = pd.to_numeric(df["balance"], errors="coerce").fillna(0)

                # OOS products
                oos = df[df["balance"] <= 0]
                if not oos.empty:
                    for _, row in oos.head(5).iterrows():
                        alerts.append({
                            "type":     "OUT_OF_STOCK",
                            "priority": "CRITICAL",
                            "message":  f"{row.get('product','Unknown')} — OUT OF STOCK!",
                            "action":   f"Order {row.get('product','')} immediately"
                        })

                # Low stock
                low = df[(df["balance"] > 0) & (df["balance"] <= 5)]
                if not low.empty:
                    for _, row in low.head(5).iterrows():
                        alerts.append({
                            "type":     "LOW_STOCK",
                            "priority": "HIGH",
                            "message":  f"{row.get('product','Unknown')} — only {row['balance']:.0f} remaining!",
                            "action":   f"Reorder {row.get('product','')} soon"
                        })

                insights.append(f"📦 Total products: {len(df)}")
                insights.append(f"🚨 OOS products: {len(oos)}")
                insights.append(f"⚠️ Low stock products: {len(low)}")

            return {
                "status":   "ok",
                "alerts":   alerts,
                "actions":  actions,
                "insights": insights
            }
        except Exception as e:
            return {"status": "error", "error": str(e), "alerts": [], "actions": [], "insights": []}


class DollarAgent:
    name = "💱 Dollar Agent"

    def analyze(self) -> dict:
        try:
            trend = get_dollar_trend()
            rate  = trend["current_rate"]

            alerts  = []
            actions = []
            insights= []

            # High rate alert
            if rate > 95:
                alerts.append({
                    "type":     "HIGH_DOLLAR",
                    "priority": "HIGH",
                    "message":  f"USD/INR = {rate:.2f} — Record high! Import cost bahut badh gaya!",
                    "action":   "Review pricing — costs 11.6% higher than last year"
                })

            # Impact calculation
            impact_10k  = (rate - 84.78) * 10000
            insights.append(f"💱 Current USD/INR: ₹{rate:.2f}")
            insights.append(f"📈 Change vs last year: {trend['change_1_year']}")
            insights.append(f"💸 Extra cost per $10K order: ₹{impact_10k:,.0f}")
            insights.append(f"💡 Recommendation: {trend['recommendation']}")

            # Price adjustment suggestion
            actions.append(f"Review product prices — USD rate changed by {trend['change_1_year']}")
            actions.append("Clearly mention dollar rate in quotes")

            return {
                "status":       "ok",
                "alerts":       alerts,
                "actions":      actions,
                "insights":     insights,
                "current_rate": rate,
                "trend":        trend
            }
        except Exception as e:
            return {"status": "error", "error": str(e), "alerts": [], "actions": [], "insights": []}


# ════════════════════════════════════════════════════════════
# MASTER ORCHESTRATOR
# ════════════════════════════════════════════════════════════

class MasterOrchestrator:
    """Master brain — coordinates all agents"""

    def __init__(self):
        self.agents = {
            "sales":    SalesAgent(),
            "accounts": AccountsAgent(),
            "tender":   TenderAgent(),
            "stock":    StockAgent(),
            "dollar":   DollarAgent(),
        }

    def run_all(self) -> dict:
        """Run all agents and compile results"""
        results  = {}
        all_alerts  = []
        all_insights= []
        all_actions = []

        print(f"\n{'='*50}")
        print(f"🧠 MASTER ORCHESTRATOR — {datetime.now().strftime('%d-%b-%Y %H:%M')}")
        print(f"{'='*50}")

        for name, agent in self.agents.items():
            print(f"\n🤖 Running {agent.name}...")
            result = agent.analyze()
            results[name] = result

            if result.get("status") == "ok":
                all_alerts.extend(result.get("alerts", []))
                all_insights.extend(result.get("insights", []))
                all_actions.extend(result.get("actions", []))
                print(f"   ✅ {len(result.get('alerts',[]))} alerts, {len(result.get('insights',[]))} insights")
            else:
                print(f"   ⚠️ Status: {result.get('status')} — {result.get('error','')}")

        # Sort by priority
        priority_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        all_alerts.sort(key=lambda x: priority_order.get(x.get("priority","LOW"), 3))

        # AI Summary
        print("\n🧠 Generating AI summary...")
        ai_summary = self._generate_ai_summary(all_alerts, all_insights, results)

        # Top actions
        top_actions = self._get_top_actions(all_alerts)

        compiled = {
            "timestamp":    datetime.now().isoformat(),
            "agents":       results,
            "all_alerts":   all_alerts,
            "all_insights": all_insights,
            "top_actions":  top_actions,
            "ai_summary":   ai_summary,
            "critical_count": len([a for a in all_alerts if a.get("priority") == "CRITICAL"]),
            "high_count":     len([a for a in all_alerts if a.get("priority") == "HIGH"]),
        }

        # Save report
        self._save_report(compiled)

        return compiled

    def _get_top_actions(self, alerts: list) -> list:
        """Get top 5 actions for today"""
        actions = []
        for alert in alerts[:5]:
            if alert.get("action"):
                actions.append({
                    "priority": alert.get("priority"),
                    "action":   alert.get("action"),
                    "reason":   alert.get("message"),
                })
        return actions

    def _generate_ai_summary(self, alerts: list, insights: list, results: dict) -> str:
        """Generate AI-powered daily briefing"""
        try:
            # Build context
            dollar_rate = results.get("dollar",{}).get("current_rate", 96.13)
            sales_data  = results.get("sales",{}).get("data_summary",{})
            critical    = [a for a in alerts if a.get("priority") == "CRITICAL"]
            high        = [a for a in alerts if a.get("priority") == "HIGH"]

            prompt = f"""You are the Chief Intelligence Officer for Permaweld Pvt Ltd.
            
Today: {datetime.now().strftime('%d-%b-%Y %A')}
USD/INR: {dollar_rate:.2f}

CRITICAL ALERTS ({len(critical)}):
{json.dumps(critical[:3], indent=2)}

HIGH ALERTS ({len(high)}):
{json.dumps(high[:3], indent=2)}

KEY INSIGHTS:
{chr(10).join(insights[:10])}

SALES SUMMARY:
{json.dumps(sales_data, indent=2)}

Generate a concise daily briefing in English:
1. Good morning greeting with date
2. Top 3 urgent actions needed TODAY
3. Business health status (1 line)
4. Dollar impact on business
5. One motivational closing line

Keep it under 200 words. Be specific with numbers."""

            return ask_claude(prompt)
        except Exception as e:
            return f"AI Summary unavailable: {e}"

    def _save_report(self, data: dict):
        """Save daily report to file"""
        try:
            fname = os.path.join(REPORTS_DIR,
                f"report_{datetime.now().strftime('%Y%m%d_%H%M')}.json")
            with open(fname, "w") as f:
                # Convert non-serializable objects
                json.dump(data, f, indent=2, default=str)
            print(f"\n📄 Report saved: {fname}")
        except Exception as e:
            print(f"Save error: {e}")

    def load_last_report(self) -> dict:
        """Load most recent report"""
        try:
            import glob
            files = sorted(glob.glob(os.path.join(REPORTS_DIR, "report_*.json")), reverse=True)
            if not files:
                return {}
            with open(files[0], "r") as f:
                return json.load(f)
        except:
            return {}

    def query(self, user_query: str, agent_name: str = "all") -> str:
        """Answer any business query using all real data"""
        context_parts = []

        # ── Real Sales Data ───────────────────────────────────
        if agent_name in ["all", "sales"]:
            try:
                from utils.sales_loader import load_register_by_year, get_available_years
                yrs = get_available_years()
                if yrs:
                    df = load_register_by_year(yrs[-1])
                    if not df.empty:
                        rev   = df["gross_total"].sum() if "gross_total" in df.columns else 0
                        cl    = df["client_name"].nunique() if "client_name" in df.columns else 0
                        top5c = df.groupby("client_name")["gross_total"].sum().nlargest(5).to_dict() if "client_name" in df.columns else {}
                        top5p = df.groupby("product")["gross_total"].sum().nlargest(5).to_dict() if "product" in df.columns else {}
                        context_parts.append(f"""SALES DATA ({yrs[-1]}):
- Revenue: Rs {rev:,.0f}
- Clients: {cl}, Transactions: {len(df)}
- Top Clients: {', '.join([f"{k[:20]}: Rs {v:,.0f}" for k,v in list(top5c.items())[:5]])}
- Top Products: {', '.join([f"{k}: Rs {v:,.0f}" for k,v in list(top5p.items())[:5]])}""")
            except Exception as e:
                context_parts.append(f"SALES: Error loading - {e}")

        # ── Real Outstanding Data ─────────────────────────────
        if agent_name in ["all", "accounts"]:
            try:
                from smart_accounts import load_outstanding, calculate_pl
                df_out = load_outstanding()
                if not df_out.empty and "pending_amount" in df_out.columns:
                    total  = df_out["pending_amount"].sum()
                    over90 = df_out[df_out.get("overdue_days", pd.Series([0]*len(df_out))) > 90]["pending_amount"].sum() if "overdue_days" in df_out.columns else 0
                    top3   = df_out.groupby("client_name")["pending_amount"].sum().nlargest(3).to_dict() if "client_name" in df_out.columns else {}
                    context_parts.append(f"""OUTSTANDING:
- Total: Rs {total:,.0f}
- Overdue >90d: Rs {over90:,.0f}
- Top 3: {', '.join([f"{k[:20]}: Rs {v:,.0f}" for k,v in list(top3.items())])}""")
                pl = calculate_pl()
                context_parts.append(f"""P&L:
- Revenue: Rs {pl.get('total_revenue',0):,.0f}
- Net Profit: Rs {pl.get('net_profit',0):,.0f} ({pl.get('np_margin',0):.1f}%)
- EBITDA: Rs {pl.get('ebitda',0):,.0f} ({pl.get('ebitda_margin',0):.1f}%)""")
            except Exception as e:
                context_parts.append(f"ACCOUNTS: Error - {e}")

        # ── Real Stock Data ───────────────────────────────────
        if agent_name in ["all", "stock"]:
            try:
                from utils.stock_loader import load_stock_data, get_stock_summary
                df_stk = load_stock_data()
                ss     = get_stock_summary()
                if not df_stk.empty:
                    low_items = []
                    oos_items = []
                    if "current_stock" in df_stk.columns and "product_name" in df_stk.columns:
                        oos_items = df_stk[df_stk["current_stock"]<=0]["product_name"].tolist()[:5]
                        if "min_stock" in df_stk.columns:
                            low_items = df_stk[(df_stk["current_stock"]>0) & (df_stk["current_stock"]<=df_stk["min_stock"])]["product_name"].tolist()[:5]
                    context_parts.append(f"""STOCK:
- Products: {ss.get('total_products',0)}, Value: Rs {ss.get('total_value',0):,.0f}
- Low Stock: {ss.get('low_stock',0)} items: {', '.join(low_items) if low_items else 'None'}
- Out of Stock: {ss.get('out_of_stock',0)} items: {', '.join(oos_items) if oos_items else 'None'}""")
            except Exception as e:
                context_parts.append(f"STOCK: Error - {e}")

        # ── Real Tender Data ──────────────────────────────────
        if agent_name in ["all", "tender"]:
            try:
                from utils.tender_loader import get_tender_summary, get_combined_tender_df
                ts  = get_tender_summary()
                df_t = get_combined_tender_df()
                pending = []
                if not df_t.empty and "po_status" in df_t.columns and "client_name" in df_t.columns:
                    pend_df = df_t[df_t["po_status"].astype(str).str.lower().str.contains("pending|open|submitted",na=False)]
                    pending = pend_df["client_name"].tolist()[:5]
                context_parts.append(f"""TENDERS:
- Total: {ts.get('total_tenders',0)}, Value: Rs {ts.get('total_value',0):,.0f}
- PO Received: {ts.get('po_received',0)}, Win Rate: {ts.get('win_rate',0):.1f}%
- Top Client: {ts.get('top_client','N/A')}
- Pending: {', '.join(pending[:3]) if pending else 'None'}""")
            except Exception as e:
                context_parts.append(f"TENDER: Error - {e}")

        # ── Dollar Rate ───────────────────────────────────────
        if agent_name in ["all", "dollar"]:
            try:
                dollar = get_live_usd_inr()
                context_parts.append(f"""DOLLAR RATE:
- USD/INR: {dollar.get('rate',96.13):.2f} ({dollar.get('status','cached')})
- Date: {dollar.get('date','')}""")
            except: pass

        context = "\n\n".join(context_parts)

        prompt = f"""You are the Master Business Intelligence Agent for Permaweld Pvt Ltd.

REAL-TIME BUSINESS DATA:
{context}

Today: {datetime.now().strftime('%d-%b-%Y %H:%M')}

USER QUERY: {user_query}

Instructions:
- Answer specifically using the data above
- Give exact numbers from the data
- Flag any risks or issues
- Suggest actionable steps
- Be concise, clear and professional
- Answer in English"""

        return ask_claude(prompt,
            system="You are Permaweld's expert business intelligence agent. Always give specific, actionable answers with exact numbers from the data provided.")


# Singleton instance
_orchestrator = None

def get_orchestrator() -> MasterOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = MasterOrchestrator()
    return _orchestrator


if __name__ == "__main__":
    print("Starting Multi-Agent System...")
    orc = get_orchestrator()
    results = orc.run_all()

    print(f"\n{'='*50}")
    print("📊 FINAL REPORT")
    print(f"{'='*50}")
    print(f"Critical Alerts: {results['critical_count']}")
    print(f"High Alerts: {results['high_count']}")
    print(f"\nTop Actions:")
    for i, action in enumerate(results['top_actions'], 1):
        print(f"{i}. [{action['priority']}] {action['action']}")
    print(f"\n🧠 AI Summary:\n{results['ai_summary']}")