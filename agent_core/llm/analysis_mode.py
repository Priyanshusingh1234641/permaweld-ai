"""Deterministic detection of an ANALYSIS question — PermaBot analyst mode,
2026-12-13.

Owner goal: "For 'why/how/compare/trend/improve' questions, PermaBot must do
multi-step analysis."

A plain lookup ("what were our sales in FY 2025-26?") is one query and one
figure. An analysis question ("why did sales drop versus last year and how
can we increase it?") is a different job: compare the right periods, break
the change down by customer/product/month, check the related signals
(overdue, pending quotations, stock-outs), and only then suggest
something. That needs more tool calls and different answer guidance.

Deciding WHICH of the two a question is must not itself be an LLM call —
that would cost a round trip, be nondeterministic, and be untestable. So
this module is plain, hermetic, case-insensitive phrase matching over the
user's own words, in the three languages this assistant actually gets
asked in (English, Devanagari Hindi, Romanized Hinglish).

What the classification is allowed to change, and nothing else:
  * a larger tool-call budget for THIS turn (see agent_core/llm/config.py's
    analysis_max_tool_calls) plus a wall-clock deadline, and
  * one additional system-prompt section (system_prompt.py's
    ANALYSIS_MODE_NOTE) describing the method and the answer shape.

It never changes the tool allowlist, the RBAC gate, the masking rules, or
the SQL guard. An analysis turn can reach exactly the same read-only data
a normal turn can; it is simply given room to look at more of it. That
matters for the worst case: a false positive here costs some extra
read-only queries and a longer answer, never a new capability.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# The trigger vocabulary. Matched as whole words/phrases (see _contains()),
# never as bare substrings — so "however" does not match "how" and
# "incompare" (were it a word) would not match "compare".
# ---------------------------------------------------------------------------

# "Why / what caused it" — a question about a REASON. These are the
# strongest single signal: a reason cannot be answered by one aggregate.
_WHY = (
    # English
    "why", "reason", "reasons", "root cause", "what caused", "what's causing",
    "what is causing", "what drove", "explain the drop", "explain the fall",
    # Hindi (Devanagari)
    "क्यों", "क्यूँ", "कारण", "वजह",
    # Hinglish (Roman)
    "kyun", "kyu", "kyon", "kyoon", "kaaran", "karan", "wajah", "wajeh",
)

# "How do we improve / increase / fix it" — a question asking for a
# recommendation, which must be grounded in data rather than invented.
_IMPROVE = (
    # English
    "how can we", "how do we", "how should we", "how to improve", "how do i",
    "how can i", "improve", "increase", "grow", "boost", "recover", "fix",
    "what should we do", "what can we do", "suggest", "suggestions",
    "recommend", "recommendation", "recommendations", "action plan",
    # Hindi (Devanagari)
    "कैसे बढ़ाएं", "कैसे सुधारें", "सुझाव", "क्या करें",
    # Hinglish (Roman)
    "kaise badhaye", "kaise badhayen", "kaise badhaen", "kaise badhao",
    "kaise sudhare", "kaise sudharen", "badhane ke liye", "sudhar",
    "kya karna chahiye", "kya karein", "kya kare", "sujhav", "suggestion",
)

# "Compare / versus" — an explicit two-period or two-entity comparison.
_COMPARE = (
    # English
    "compare", "comparison", "compared to", "compared with", "versus", " vs ",
    " vs.", "against last", "better or worse", "difference between",
    "year on year", "year over year", "yoy", "like for like",
    # Hindi (Devanagari)
    "तुलना", "मुकाबले",
    # Hinglish (Roman)
    "tulna", "muqable", "mukable", "ke muqable", "compare karo", "compare karke",
)

# "Trend / pattern over time" — more than one period by construction.
_TREND = (
    # English
    "trend", "trends", "trending", "trajectory", "over time", "month on month",
    "month over month", "momentum", "pattern over", "growth rate", "declining",
    "growing", "slowing",
    # Hindi (Devanagari)
    "रुझान", "रुख",
    # Hinglish (Roman)
    "rujhan", "trend kya",
)

# Movement words — "sales dropped", "collections fell". On their own these
# are NOT analysis (a question may simply report a known fact), so they
# only count toward analysis when paired with a reason/compare/improve
# signal, or when the question is explicitly about the movement itself.
_MOVEMENT = (
    # English
    "drop", "dropped", "dropping", "decline", "declined", "fall", "fell",
    "falling", "down", "decrease", "decreased", "reduced", "reduction",
    "lost", "losing", "slipped", "worse", "gap", "shortfall", "risk",
    # Hindi (Devanagari)
    "गिरावट", "कम", "घट", "नुकसान",
    # Hinglish (Roman)
    "kam hui", "kam ho", "kam hua", "girawat", "ghat gaya", "ghat gayi",
    "nuksan", "kho diya", "chhut gaya",
)

# A breakdown request — "which customers", "break it down by product".
# Analysis on its own: answering it honestly means attributing a total to
# its contributors, not reading one figure.
_BREAKDOWN = (
    # English
    "break down", "breakdown", "break it down", "contributed", "contributors",
    "contribution", "attribut", "which customers", "which products",
    "who stopped", "who reduced", "lost customers", "customers we lost",
    "new customers", "churn", "deep dive", "analyse", "analyze", "analysis",
    # Hindi (Devanagari)
    "विश्लेषण", "कौन से ग्राहक",
    # Hinglish (Roman)
    "vishleshan", "breakdown karo", "kaun se customer", "kaun kaun",
)

_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("why", _WHY),
    ("improve", _IMPROVE),
    ("compare", _COMPARE),
    ("trend", _TREND),
    ("breakdown", _BREAKDOWN),
)

# Devanagari has no ASCII word boundary, and Hinglish phrases are
# multi-word, so a single \b-anchored regex per trigger is built once and
# reused. For a trigger that is already padded with spaces in the list
# above (" vs ") the padding IS the boundary and must not be doubled.
_WORD_CHARS = re.compile(r"[A-Za-z0-9]")


def _pattern_for(trigger: str) -> re.Pattern[str]:
    escaped = re.escape(trigger.strip())
    # Only ASCII-alphanumeric triggers get \b anchors — \b is meaningless
    # between two Devanagari characters and would never match.
    if _WORD_CHARS.search(trigger):
        return re.compile(rf"\b{escaped}\b", re.IGNORECASE)
    return re.compile(escaped, re.IGNORECASE)


_COMPILED: dict[str, tuple[re.Pattern[str], ...]] = {
    name: tuple(_pattern_for(t) for t in triggers) for name, triggers in _GROUPS
}
_COMPILED_MOVEMENT: tuple[re.Pattern[str], ...] = tuple(_pattern_for(t) for t in _MOVEMENT)


def _normalize(text: str) -> str:
    """Collapses whitespace and strips the punctuation that would break a
    whole-word match, while KEEPING Devanagari and the characters that
    carry meaning for this decision."""
    return re.sub(r"\s+", " ", (text or "").replace("?", " ? ")).strip()


def _matched_groups(text: str) -> list[str]:
    normalized = _normalize(text)
    if not normalized:
        return []
    return [name for name, patterns in _COMPILED.items() if any(p.search(normalized) for p in patterns)]


def _has_movement(text: str) -> bool:
    normalized = _normalize(text)
    return any(p.search(normalized) for p in _COMPILED_MOVEMENT)


def classify_analysis_question(message: str) -> tuple[bool, list[str]]:
    """Returns (is_analysis, the signal names that fired).

    The signal list is returned, not just the boolean, because it is what
    the system-prompt note and the tests both read — "this fired because
    of 'why' and 'improve'" is checkable in a way a bare True is not. It
    is never shown to the user and never sent to Claude as instructions;
    only the fixed ANALYSIS_MODE_NOTE text is.
    """
    groups = _matched_groups(message)
    if groups:
        return True, groups
    # A movement word alone is analysis only when the sentence is asking
    # about the movement rather than stating it — i.e. it is a question.
    # "Sales are down" is a statement; "are sales down?" wants the
    # comparison that proves it.
    if _has_movement(message) and "?" in (message or ""):
        return True, ["movement"]
    return False, []


def is_analysis_question(message: str) -> bool:
    """Convenience wrapper for the callers that only need the boolean."""
    return classify_analysis_question(message)[0]
