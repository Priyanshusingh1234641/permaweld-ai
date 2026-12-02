"""Indian states and union territories with their GST state codes.

The single source of truth. Before this, the same 37-entry list was
duplicated verbatim in `modules_data.INDIAN_STATES` and
`fastapi_service/routers/tender.py INDIAN_STATES`, and neither carried the
GST state code — so "State Code" was a box the user had to fill in by
hand (Mani's 21 May email asks for it to be automatic).

Codes are the official GST/GSTIN state codes: the first two digits of a
GSTIN are the supplier's state code, which is exactly what makes
`state_code_for()` useful for validating a customer's GSTIN against the
state they were entered under.
"""
from __future__ import annotations

# code -> canonical name. Ordered by code so the UI dropdown can present
# either this order or an alphabetical one without a second list.
GST_STATE_CODES: dict[str, str] = {
    "01": "Jammu and Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "26": "Dadra and Nagar Haveli and Daman and Diu",
    "27": "Maharashtra",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman and Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
    "97": "Other Territory",
}

# Our own place of supply. Karnataka billing => CGST + SGST, anywhere
# else => IGST (Mani's 21 May email, Sales module).
HOME_STATE = "Karnataka"
HOME_STATE_CODE = "29"

# Names the stored data already uses that are not the canonical name
# above. `data/tenders.json` and the older quotation entries were entered
# against the pre-2020 list, which had "Dadra and Nagar Haveli" and
# "Daman and Diu" as two separate UTs (they merged in 2020, code 26) and
# spelled a few states differently. Read-side only — no stored record is
# rewritten.
_ALIASES: dict[str, str] = {
    "dadra and nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "dadra & nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "pondicherry": "Puducherry",
    "orissa": "Odisha",
    "uttaranchal": "Uttarakhand",
    "new delhi": "Delhi",
    "nct of delhi": "Delhi",
    "jammu & kashmir": "Jammu and Kashmir",
    "andaman & nicobar islands": "Andaman and Nicobar Islands",
}

# Alphabetical, for the dropdown.
INDIAN_STATES: list[str] = sorted(GST_STATE_CODES.values())

_NAME_TO_CODE: dict[str, str] = {name.lower(): code for code, name in GST_STATE_CODES.items()}


def canonical_state(state: str) -> str | None:
    """The canonical state name for whatever the user or an old record
    gives us, or None if it is not a recognised state."""
    key = " ".join((state or "").strip().lower().split())
    if not key:
        return None
    if key in _NAME_TO_CODE:
        return GST_STATE_CODES[_NAME_TO_CODE[key]]
    alias = _ALIASES.get(key)
    return alias if alias else None


def state_code_for(state: str) -> str:
    """GST state code for a state name — "" when unrecognised, never a
    guess. Callers show this read-only next to the state dropdown."""
    canon = canonical_state(state)
    return _NAME_TO_CODE.get(canon.lower(), "") if canon else ""


def is_home_state(state: str) -> bool:
    """True => CGST + SGST, False => IGST. An unrecognised state is NOT
    treated as home: billing outside Karnataka is IGST, and defaulting an
    unknown value to "Karnataka" would silently under-charge tax."""
    return canonical_state(state) == HOME_STATE
