import os
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
MODEL_NAME = "claude-sonnet-4-6"
MAX_TOKENS = 1500

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
OUTPUTS_DIR = os.path.join(BASE_DIR, "outputs")
RAG_DIR = os.path.join(BASE_DIR, "rag")

DESK1_FILE = os.path.join(DATA_DIR, "desk1_sales", "sales_data.xlsx")
DESK2_FILE = os.path.join(DATA_DIR, "desk2_tender", "tender_data.xlsx")
DESK3_FILE = os.path.join(DATA_DIR, "desk3_accounts", "accounts_data.xlsx")

CHROMA_PATH = os.path.join(RAG_DIR, "chromadb")
COLLECTION_NAME = "permaweld_knowledge"