"""Payment Chaser — MASTER TASK v4, Phase 2. Extends the existing
Collections Agent (agent_core.collection_intelligence.followup_draft)
with tiered, bilingual, multi-channel reminder drafts.

Pure functions only — no I/O, no send. Every figure here is already-real,
already-validated (passed in by the caller from `collection_priority`,
the same list `OutstandingAgent` already computes) — this module only
renders text for each tier/language/channel combination, never computes
a risk or amount itself.

DRAFT MODE ONLY: nothing here sends anything. Queuing a draft (see
payment_chaser_service.py) only ever writes to the local TEST MODE
outbox (agent_core/notifications/test_mode_outbox.py) — the same
structural guarantee the existing Collections Agent draft flow has.
"""
from __future__ import annotations

from typing import Any, Literal

Tier = Literal[1, 2, 3]
Language = Literal["en", "hi"]
Channel = Literal["email", "whatsapp"]

# Escalation bands by days overdue — not a new risk calculation (that
# stays OutstandingAgent's collection_priority/risk field); this only
# decides how firm the reminder LANGUAGE should be for an
# already-identified priority customer.
TIER_1_MAX_DAYS = 30
TIER_2_MAX_DAYS = 60


def determine_tier(overdue_days: int | None) -> Tier:
    """None/0/negative -> tier 1 (never assume overdue when the source
    data doesn't say so)."""
    days = overdue_days or 0
    if days <= TIER_1_MAX_DAYS:
        return 1
    if days <= TIER_2_MAX_DAYS:
        return 2
    return 3


def _overdue_clause(overdue_days: int | None, language: Language) -> str:
    if not overdue_days:
        return ""
    # Real source data (customer_intelligence.py) carries this as a float
    # (e.g. 72.0) — shown as a whole number whenever it is one, never a
    # fabricated/rounded value when it genuinely isn't.
    days = int(overdue_days) if float(overdue_days).is_integer() else overdue_days
    if language == "hi":
        return f" ({days} din se bakaya)"
    return f", overdue by {days} day(s)"


def _render_email(client_name: str, amount_str: str, overdue_days: int | None, tier: Tier, language: Language) -> dict[str, str]:
    clause = _overdue_clause(overdue_days, language)
    if language == "hi":
        subject = f"Bhugtan Reminder — {client_name}"
        if tier == 1:
            body = (
                f"Priya {client_name},\n\n"
                f"Yeh ek sadar reminder hai ki {amount_str} ka bhugtan hamare paas abhi bakaya hai{clause}.\n\n"
                "Kripya jald se jald bhugtan ki vyavastha karein. Kisi bhi sawaal ya khaata vivaran ke liye sampark karein.\n\n"
                "Dhanyavaad,\nPermaweld"
            )
        elif tier == 2:
            body = (
                f"Priya {client_name},\n\n"
                f"Humne pehle bhi {amount_str} ke bakaya bhugtan ke baare mein sampark kiya tha{clause}. Yeh abhi bhi hamare records mein bakaya hai.\n\n"
                "Hum anurodh karte hain ki is bhugtan ko jald se jald nipataya jaaye taaki hum aapko bina kisi rukawat ke seva dete rahein.\n\n"
                "Dhanyavaad,\nPermaweld"
            )
        else:
            body = (
                f"Priya {client_name},\n\n"
                f"{amount_str} ka bhugtan ab kaafi samay se bakaya hai{clause}, aur hum ismein turant samadhan ki ummeed karte hain.\n\n"
                "Kripya is mamle ko sarvochch prathamikta dekar jald se jald bhugtan karein, taaki future orders mein koi rukawat na aaye. "
                "Agar kisi vivaad ya samasya ki vajah se bhugtan ruka hai, toh kripya hamein turant sampark karein.\n\n"
                "Dhanyavaad,\nPermaweld"
            )
        return {"subject": subject, "body": body}

    subject = f"Payment Reminder — {client_name}"
    if tier == 1:
        body = (
            f"Dear {client_name},\n\n"
            f"This is a reminder that a payment of {amount_str} is currently outstanding with us{clause}.\n\n"
            "Kindly arrange payment at the earliest convenience. Please reach out if you have any questions "
            "or would like a statement of account.\n\n"
            "Thank you,\nPermaweld"
        )
    elif tier == 2:
        body = (
            f"Dear {client_name},\n\n"
            f"We had previously reached out regarding a payment of {amount_str}{clause}, which still remains "
            "outstanding on our records.\n\n"
            "We would appreciate it if this could be settled at the earliest so we may continue to serve you without "
            "interruption.\n\n"
            "Thank you,\nPermaweld"
        )
    else:
        body = (
            f"Dear {client_name},\n\n"
            f"A payment of {amount_str} has now been outstanding for a considerable period{clause} and we request "
            "your urgent attention to this matter.\n\n"
            "Kindly treat this as a priority and arrange payment at the earliest to avoid any impact on future orders. "
            "If there is a dispute or issue holding up this payment, please let us know right away so we can resolve it.\n\n"
            "Thank you,\nPermaweld"
        )
    return {"subject": subject, "body": body}


def _render_whatsapp(client_name: str, amount_str: str, overdue_days: int | None, tier: Tier, language: Language) -> dict[str, str]:
    clause = _overdue_clause(overdue_days, language)
    if language == "hi":
        if tier == 1:
            body = f"Namaste {client_name}, {amount_str} ka bhugtan hamare paas bakaya hai{clause}. Kripya jald bhugtan karein. - Permaweld"
        elif tier == 2:
            body = f"Namaste {client_name}, {amount_str} ka bhugtan abhi bhi bakaya hai{clause}. Kripya jald se jald nipataane ka anurodh hai. - Permaweld"
        else:
            body = f"Namaste {client_name}, {amount_str} ka bhugtan lambe samay se bakaya hai{clause}. Kripya turant bhugtan karein ya kisi samasya ke baare mein hamein bataein. - Permaweld"
        return {"body": body}

    if tier == 1:
        body = f"Hi {client_name}, a payment of {amount_str} is currently outstanding with us{clause}. Kindly arrange payment soon. - Permaweld"
    elif tier == 2:
        body = f"Hi {client_name}, a payment of {amount_str} still remains outstanding{clause}. We'd appreciate this being settled at the earliest. - Permaweld"
    else:
        body = f"Hi {client_name}, a payment of {amount_str} has been outstanding for a long period{clause}. Please treat this as urgent or let us know if there's a dispute. - Permaweld"
    return {"body": body}


def build_payment_chaser_variants(
    client_name: str, risk: str, total_outstanding: float, overdue_days: int | None = None
) -> dict[str, Any]:
    """One draft record covering all 4 (language x channel) renderings for
    one already-identified priority customer, at the tier the real
    overdue_days bands it into. Indian digit grouping reuses the same
    helper the existing Collections Agent draft already uses — never a
    second grouping implementation."""
    from agent_core.llm.system_prompt import apply_indian_number_grouping

    amount_str = apply_indian_number_grouping(f"Rs {total_outstanding:,.2f}")
    tier = determine_tier(overdue_days)
    variants = {
        "en_email": _render_email(client_name, amount_str, overdue_days, tier, "en"),
        "en_whatsapp": _render_whatsapp(client_name, amount_str, overdue_days, tier, "en"),
        "hi_email": _render_email(client_name, amount_str, overdue_days, tier, "hi"),
        "hi_whatsapp": _render_whatsapp(client_name, amount_str, overdue_days, tier, "hi"),
    }
    return {
        "client_name": client_name,
        "risk": risk,
        "total_outstanding": total_outstanding,
        "overdue_days": overdue_days,
        "tier": tier,
        "variants": variants,
    }
