"""MASTER TASK v3 (Stock Manager daily Excel), STEP 1 — read-only sample
analysis. Never writes to the samples; only reads. Run directly:
    python scripts/analyze_stock_manager_samples.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import openpyxl

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "data" / "incoming" / "stock_manager"


def _is_header_row(vals: list) -> bool:
    first = vals[0]
    if first is None or isinstance(first, (int, float)):
        return False
    rest = vals[1:]
    return all(v is None or (isinstance(v, str) and v.strip() == "") for v in rest)


def parse_stock_sheet(path: Path) -> list[dict]:
    """Returns one row per real (non-header) product line across all 3
    visual blocks, each with the group label active at that point,
    forward-filled product code, and the real qty/dispatch/bal columns."""
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Stock"]
    blocks = [
        ("A-F", (1, 2, 3, 4, 5, 6), "pack"),
        ("G-L", (7, 8, 9, 10, 11, 12), "pack"),
        ("M-Q", (13, 14, 15, 16, 17), "size"),
    ]
    out = []
    for block_name, cols, second_col_kind in blocks:
        top_group = None  # the row4 header for this block — never overwritten again
        sub_group = None  # a later header row within the same block (sub-category)
        last_code = None
        for r in range(4, ws.max_row + 1):
            vals = [ws.cell(row=r, column=c).value for c in cols]
            if _is_header_row(vals):
                label = str(vals[0]).strip()
                if top_group is None:
                    top_group = label
                else:
                    sub_group = label
                last_code = None
                continue
            code = vals[0]
            if code is None:
                code = last_code  # forward-fill (same code, new pack/size row)
            else:
                last_code = code
            if code is None:
                continue
            pack_or_size, qty, dispatch, bal = vals[1], vals[2], vals[3], vals[4]
            if block_name != "M-Q":
                grade = vals[2]
                qty, dispatch, bal = vals[3], vals[4], vals[5]
                pack_or_size = (vals[1], grade)
            if qty is None and dispatch is None and bal is None:
                continue  # a genuinely empty row, not a product
            out.append({
                "block": block_name,
                "top_group": top_group,
                "sub_group": sub_group,
                "code": code,
                "pack_or_size": pack_or_size,
                "qty": qty,
                "dispatch": dispatch,
                "bal_qty": bal,
            })
    return out


def normalize(name: str) -> str:
    name = name.upper()
    name = re.sub(r"[^A-Z0-9]+", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def squash(name: str) -> str:
    """All-alphanumeric, no separators at all — catches 'F 46 - 15' vs
    'F46_15' style drift that a space-preserving normalize() can't."""
    return re.sub(r"[^A-Z0-9]+", "", name.upper())


def real_tally_item_names() -> list[str]:
    sys.path.insert(0, str(REPO_ROOT))
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    items = store.list_all("stock_item_master")
    return sorted({(r.get("data") or {}).get("name") for r in items if (r.get("data") or {}).get("name")})


def main() -> None:
    files = sorted(SAMPLES_DIR.glob("*.xlsx"))
    print(f"Found {len(files)} sample file(s):")
    for f in files:
        print(" -", f.name)

    for f in files:
        rows = parse_stock_sheet(f)
        print(f"\n=== {f.name}: {len(rows)} real stock rows parsed ===")
        groups = {}
        for row in rows:
            key = (row["top_group"], row["sub_group"])
            groups.setdefault(key, 0)
            groups[key] += 1
        for g, n in sorted(groups.items(), key=lambda kv: -kv[1]):
            print(f"   {g!r}: {n} rows")

    tally_names = real_tally_item_names()
    tally_norm = {normalize(n): n for n in tally_names}
    tally_squash = {squash(n): n for n in tally_names}
    print(f"\nReal Tally stock_item_master: {len(tally_names)} items")

    # Coverage check against the most recent sample.
    latest = files[-1]
    rows = parse_stock_sheet(latest)
    matched, unmatched = [], []
    for row in rows:
        pack = row["pack_or_size"]
        if isinstance(pack, tuple):
            pack_str = " ".join(str(p) for p in pack if p)
        else:
            pack_str = str(pack) if pack else ""
        candidates = []
        for group in (row["sub_group"], row["top_group"]):
            if group:
                candidates.append(f"{group} {row['code']} {pack_str}".strip())
                candidates.append(f"{group} {row['code']}".strip())
        candidates.append(f"{row['code']} {pack_str}".strip())

        found = None
        for candidate in candidates:
            norm = normalize(candidate)
            if norm in tally_norm:
                found = tally_norm[norm]
                break
        if not found:
            for candidate in candidates:
                sq = squash(candidate)
                if sq and sq in tally_squash:
                    found = tally_squash[sq]
                    break
        if not found:
            for candidate in candidates:
                norm = normalize(candidate)
                if not norm:
                    continue
                for tn, orig in tally_norm.items():
                    if norm in tn or tn in norm:
                        found = orig
                        break
                if found:
                    break
        if not found:
            # last resort: squashed substring (catches 'F4615' inside a
            # longer squashed Tally name like 'F4615ASMESWCONNECTER')
            for candidate in candidates:
                sq = squash(candidate)
                if not sq or len(sq) < 4:
                    continue
                for ts, orig in tally_squash.items():
                    if sq in ts:
                        found = orig
                        break
                if found:
                    break
        label = candidates[0] if candidates else str(row["code"])
        if found:
            matched.append((label, found))
        else:
            unmatched.append(label)

    print(f"\n=== Coverage check against {latest.name} ===")
    print(f"Matched (exact-normalized or substring): {len(matched)}/{len(rows)} = {100*len(matched)/len(rows):.1f}%")
    print(f"Unmatched: {len(unmatched)}")
    for u in unmatched:
        print("  UNMATCHED:", u)


if __name__ == "__main__":
    main()
