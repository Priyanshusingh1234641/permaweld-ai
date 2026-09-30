"""
Permaweld Smart Tender Loader
One-time AI learning → Saves mapping → Always fast after that
"""
import pandas as pd
import os, glob, json
import anthropic

TENDER_DIR    = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk2_tender"
MAPPING_FILE  = r"C:\Users\rajpu\Desktop\permaweld_ai\data\tender_mapping.json"
_cache        = {}


# ════════════════════════════════════════════════════
# STEP 1: AI LEARNS STRUCTURE (only once)
# ════════════════════════════════════════════════════
def ai_learn_structure(force: bool = False) -> dict:
    """AI reads Excel ONCE → saves mapping to JSON"""
    
    # If mapping exists and not forced, use it
    if os.path.exists(MAPPING_FILE) and not force:
        with open(MAPPING_FILE) as f:
            mapping = json.load(f)
        print(f"✅ Loaded saved mapping ({len(mapping)} sheets)")
        return mapping

    print("🤖 AI learning Excel structure (first time only)...")
    
    files   = _get_files()
    mapping = {}
    client  = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    for filepath in files:
        year = _get_year(filepath)
        xl   = pd.ExcelFile(filepath)
        
        for sheet in xl.sheet_names:
            sl = sheet.strip().lower()
            if any(k in sl for k in ["month wise","summary","overview","total","dashboard"]):
                continue
            
            try:
                raw    = xl.parse(sheet, header=None, nrows=8)
                sample = raw.to_string()
                
                response = client.messages.create(
                    model="claude-sonnet-4-6",
                    max_tokens=400,
                    messages=[{"role": "user", "content": f"""Excel sheet from Permaweld tender register.
Sheet: {sheet}, Year: {year}

Raw data:
{sample}

Find header row and map columns to standard names.
Standard names: client_name, date, ref_no, product, quantity, tender_value,
po_status, po_number, po_date, invoice_no, invoice_amount, invoice_date,
payment_status, employee, no_of_days, state, remarks

Return ONLY JSON:
{{"header_row": 0, "col_map": {{"Actual Col Name": "standard_name"}}}}"""}]
                )
                
                raw_txt = response.content[0].text.strip()
                if "```" in raw_txt:
                    raw_txt = raw_txt.split("```")[1].split("```")[0]
                    if raw_txt.startswith("json"):
                        raw_txt = raw_txt[4:]
                
                info = json.loads(raw_txt.strip())
                key  = f"{os.path.basename(filepath)}::{sheet}"
                mapping[key] = {
                    "header_row": info.get("header_row", 1),
                    "col_map":    info.get("col_map", {}),
                    "year":       year,
                    "file":       filepath
                }
                print(f"  ✅ Learned: {sheet} → header_row={info.get('header_row',1)}")
                
            except Exception as e:
                print(f"  ⚠️ {sheet}: {e} — using defaults")
                key = f"{os.path.basename(filepath)}::{sheet}"
                mapping[key] = {"header_row": 1, "col_map": {}, "year": year, "file": filepath}

    # Save mapping permanently
    with open(MAPPING_FILE, "w") as f:
        json.dump(mapping, f, indent=2)
    print(f"\n✅ Mapping saved to {MAPPING_FILE}")
    print("💡 Next time will load instantly — no AI call needed!")
    return mapping


# ════════════════════════════════════════════════════
# STEP 2: FAST LOAD USING SAVED MAPPING
# ════════════════════════════════════════════════════
def _load_sheet_with_mapping(filepath, sheet, info) -> pd.DataFrame:
    """Load sheet using saved mapping — fast, no API"""
    try:
        hr      = info.get("header_row", 1)
        col_map = info.get("col_map", {})
        
        df = pd.read_excel(filepath, sheet_name=sheet, header=hr)
        df.columns = [str(c).strip() for c in df.columns]
        df.dropna(how="all", inplace=True)
        df.reset_index(drop=True, inplace=True)
        
        # Apply saved column mapping
        df.rename(columns=col_map, inplace=True)
        
        # Auto-detect remaining key columns
        for col in df.columns:
            cl = col.lower().replace(" ","").replace(".","")
            if "client_name" not in df.columns and any(k in cl for k in ["customer","client","party","company"]):
                df.rename(columns={col: "client_name"}, inplace=True)
            elif "tender_value" not in df.columns and any(k in cl for k in ["totalprice","totalamount","value","amount"]):
                df.rename(columns={col: "tender_value"}, inplace=True)
            elif "po_status" not in df.columns and "postatus" in cl:
                df.rename(columns={col: "po_status"}, inplace=True)
            elif "po_number" not in df.columns and "pono" in cl:
                df.rename(columns={col: "po_number"}, inplace=True)
            elif "invoice_no" not in df.columns and "invoiceno" in cl:
                df.rename(columns={col: "invoice_no"}, inplace=True)
            elif "invoice_amount" not in df.columns and "invoiceamt" in cl:
                df.rename(columns={col: "invoice_amount"}, inplace=True)
            elif "product" not in df.columns and any(k in cl for k in ["product","service","item"]):
                df.rename(columns={col: "product"}, inplace=True)
        
        # Numeric columns
        for col in ["tender_value","quantity","invoice_amount","no_of_days"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

        # Date columns — convert to string
        for col in ["date","po_date","invoice_date","from_date","to_date"]:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce").dt.strftime("%Y-%m-%d").fillna("")

        # ALL columns — force string for object types to fix Arrow errors
        for col in df.columns:
            if col not in ["tender_value","quantity","invoice_amount","no_of_days"]:
                df[col] = df[col].astype(str).str.strip().replace("nan","").replace("None","").replace("NaT","")
        
        # Remove junk rows
        if "client_name" in df.columns:
            df = df[df["client_name"].str.len() > 2]
            df = df[~df["client_name"].str.lower().str.contains(
                "^nan$|^none$|^customer$|^client$|^name$|total|grand", na=False, regex=True
            )]
        
        # Sheet type
        sl         = sheet.strip().lower()
        sheet_type = ("PMS"       if "pms"   in sl else
                      "CTRL"      if "ctrl"  in sl else
                      "Refinery"  if "refin" in sl else
                      "Quotation" if "qtn"   in sl or "quot" in sl else
                      "Awarded"   if "award" in sl else
                      sheet.strip())
        
        df["sheet_name"]  = sheet_type
        df["year"]        = info.get("year", "2024-25")
        df["source_file"] = os.path.basename(filepath)
        
        return df.reset_index(drop=True)
        
    except Exception as e:
        print(f"  ❌ Load error {sheet}: {e}")
        return pd.DataFrame()


# ════════════════════════════════════════════════════
# MAIN LOAD FUNCTION
# ════════════════════════════════════════════════════
def load_tender_data(year: str = None, force_relearn: bool = False) -> dict:
    global _cache
    cache_key = year or "all"
    
    if cache_key in _cache and not force_relearn:
        return _cache[cache_key]
    
    # Get/learn mapping
    mapping = ai_learn_structure(force=force_relearn)
    result  = {}
    
    for key, info in mapping.items():
        try:
            fname, sheet = key.split("::", 1)
            filepath     = info.get("file","")
            file_year    = info.get("year","2024-25")
            
            if year and year != file_year:
                continue
            if not os.path.exists(filepath):
                continue
            
            df = _load_sheet_with_mapping(filepath, sheet, info)
            
            if not df.empty and len(df) > 0:
                result_key = f"{sheet.strip()}_{file_year}"
                if result_key in result:
                    result_key = f"{result_key}_{fname[:8]}"
                result[result_key] = df
                print(f"  ✅ {sheet} [{file_year}]: {len(df)} rows")
                
        except Exception as e:
            print(f"  ❌ {key}: {e}")
    
    _cache[cache_key] = result
    return result


# ════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ════════════════════════════════════════════════════
def _get_files():
    files = []
    for pattern in ["tender_data*.xlsx","Qtn*.xlsx","qtn*.xlsx"]:
        files += glob.glob(os.path.join(TENDER_DIR, pattern))
    return sorted(list(set(files)))

def _get_year(filepath):
    fname = os.path.basename(filepath).lower()
    for yr in ["2026-27","2025-26","2024-25","2023-24","2022-23"]:
        if yr in fname: return yr
    # tender_data.xlsx without year = current year 2025-26
    if fname == "tender_data.xlsx":
        return "2025-26"
    return "2025-26"

def reset_cache(relearn: bool = False):
    global _cache
    _cache = {}
    if relearn and os.path.exists(MAPPING_FILE):
        os.remove(MAPPING_FILE)
        print("Mapping deleted — will re-learn on next load")

def get_available_tender_years():
    return sorted(list(set([_get_year(f) for f in _get_files()])))

def get_combined_tender_df(year: str = None, sheet_type: str = None) -> pd.DataFrame:
    data = load_tender_data(year=year)
    dfs  = []
    for k, df in data.items():
        if sheet_type and "sheet_name" in df.columns:
            if sheet_type.lower() not in df["sheet_name"].iloc[0].lower():
                continue
        if not df.empty:
            dfs.append(df)
    return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()

def get_tender_summary(year: str = None) -> dict:
    df = get_combined_tender_df(year=year)
    if df.empty:
        return {"total_tenders":0,"total_value":0,"po_received":0,"top_client":"N/A","win_rate":0}
    total = len(df)
    value = float(df["tender_value"].sum()) if "tender_value" in df.columns else 0
    po_r  = len(df[df["po_status"].astype(str).str.lower().str.contains(
        "received|yes|order|won|awarded|po", na=False
    )]) if "po_status" in df.columns else 0
    top_c = df["client_name"].value_counts().idxmax() if "client_name" in df.columns and len(df) > 0 else "N/A"
    return {"total_tenders":total,"total_value":value,"po_received":po_r,
            "top_client":str(top_c)[:20],"win_rate":round(po_r/total*100,1) if total>0 else 0}


if __name__ == "__main__":
    print("=== Smart Tender Loader ===\n")
    data = load_tender_data()
    print(f"\nTotal sheets loaded: {len(data)}")
    for k, df in data.items():
        if not df.empty:
            print(f"\n{k}: {len(df)} rows")
            if "tender_value" in df.columns:
                print(f"  Value: Rs {df['tender_value'].sum():,.0f}")
            if "client_name" in df.columns:
                print(f"  Sample: {df['client_name'].head(3).tolist()}")