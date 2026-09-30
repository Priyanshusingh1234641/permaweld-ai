import sys
from rag.rag_manager            import RAGManager
from agents.orchestrator        import OrchestratorAgent
from agents.sales_agent         import SalesAgent
from agents.tender_agent        import TenderAgent
from agents.accounts_agent      import AccountsAgent
from agents.data_analysis_agent import DataAnalysisAgent
 
 
def setup_rag():
    """Set up RAG knowledge base — only needed once"""
    print("\nSetting up RAG knowledge base...")
    rag = RAGManager()
    rag.ingest_all()
    print("RAG setup complete!\n")
 
 
def run_full_report():
    """Run full system — all three desks + analysis"""
    print("\n" + "="*60)
    print("   PERMAWELD AI SYSTEM — FULL REPORT")
    print("="*60)
 
    orchestrator = OrchestratorAgent()
    orchestrator.run_all_agents()
 
 
def run_specific_desk(desk_num: int):
    """Run a specific desk"""
    if desk_num == 1:
        SalesAgent().run()
    elif desk_num == 2:
        TenderAgent().run()
    elif desk_num == 3:
        AccountsAgent().run()
    else:
        print(f"Invalid desk number: {desk_num}. Use 1, 2, or 3.")
 
 
def run_query(query: str):
    """Route a specific query through the orchestrator"""
    print(f"\nQuery: {query}")
    orchestrator = OrchestratorAgent()
    orchestrator.route(query)
 
 
def main():
    args = sys.argv[1:]
 
    if "--setup" in args:
        setup_rag()
 
    elif "--query" in args:
        idx   = args.index("--query")
        query = args[idx + 1] if idx + 1 < len(args) else ""
        if query:
            run_query(query)
        else:
            print("Query missing! Example: python main.py --query 'stock status batao'")
 
    elif "--desk" in args:
        idx      = args.index("--desk")
        desk_num = int(args[idx + 1]) if idx + 1 < len(args) else 0
        run_specific_desk(desk_num)
 
    else:
        run_full_report()
 
 
if __name__ == "__main__":
    main()