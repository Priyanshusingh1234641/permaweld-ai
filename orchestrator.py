from agents.sales_agent         import SalesAgent
from agents.tender_agent        import TenderAgent
from agents.accounts_agent      import AccountsAgent
from agents.data_analysis_agent import DataAnalysisAgent
from rag.rag_manager            import RAGManager


class OrchestratorAgent:
    def __init__(self):
        self.sales    = SalesAgent()
        self.tender   = TenderAgent()
        self.accounts = AccountsAgent()
        self.analysis = DataAnalysisAgent()
        self.rag      = RAGManager()

    def detect_intent(self, query: str) -> str:
        q = query.lower()
        desk1_kw    = ["offer","order","stock","transit","sales","product","delivery","won","lost"]
        desk2_kw    = ["tender","po","manpower","cost","deadline","bid","estimation"]
        desk3_kw    = ["payment","receipt","outstanding","od","overdue","invoice","bank"]
        analysis_kw = ["analysis","report","summary","combined","all","trend","sabh","dashboard"]

        scores = {
            "desk1":    sum(1 for kw in desk1_kw    if kw in q),
            "desk2":    sum(1 for kw in desk2_kw    if kw in q),
            "desk3":    sum(1 for kw in desk3_kw    if kw in q),
            "analysis": sum(1 for kw in analysis_kw if kw in q),
        }
        best = max(scores, key=scores.get)
        return "analysis" if scores[best] == 0 else best

    def route(self, query: str) -> dict:
        intent = self.detect_intent(query)
        print(f"\nOrchestrator: '{intent}' agent ko bhej raha hoon...\n")
        if intent == "desk1":
            return self.sales.run(query)
        elif intent == "desk2":
            return self.tender.run(query)
        elif intent == "desk3":
            return self.accounts.run(query)
        else:
            return self.analysis.run(query)

    def run_all_agents(self) -> dict:
        print("\nOrchestrator: Sabhi agents chal rahe hain...")
        return {
            "desk1":    self.sales.run(),
            "desk2":    self.tender.run(),
            "desk3":    self.accounts.run(),
            "analysis": self.analysis.run(),
        }

    def chat(self, query: str) -> str:
        result = self.route(query)
        return result.get("insight", "No insight generated")