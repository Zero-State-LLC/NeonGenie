"""Constants, regex patterns, and tiny parsing primitives for packet composition."""

from __future__ import annotations

import re
from typing import Any

SCHEMA_VERSION = "1.3.0"
BAKEOFF_VERSION = "1.2.0"
WORD_BUDGET = 450
CHAR_BUDGET = 3200
_RESEARCH_APPENDIX_LABEL = "Research (unreviewed, needs a person's review)"
_RESEARCH_HOLD = "_research_unreviewed"
_SOURCE_REVIEWED = "reviewed"
_SOURCE_V329 = "v329"
_SOURCE_SCANNER = "scanner"
_REVIEWED_SOURCES = frozenset({_SOURCE_REVIEWED, _SOURCE_V329})

_COMPARISONS = frozenset({"lt", "lte", "gt", "gte", "eq", "neq"})
_LABELS = frozenset({"OBSERVED", "INFERRED", "SPECULATIVE", "NOT_COMPUTABLE"})
_FINDING_KINDS = frozenset(
    {"contradiction", "arithmetic_error", "inconsistent_figure"}
)
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_EQ = re.compile(
    r"(?P<a>\d[\d,]*(?:\.\d+)?)(?:\s*(?P<asuf>k|m|b))?\s*(?:seats?)?\s*(?:×|x|\*)\s*"
    r"\$?(?P<b>\d[\d,]*(?:\.\d+)?)(?:\s*(?P<bsuf>k|m|b))?\s*=\s*"
    r"\$?(?P<c>\d[\d,]*(?:\.\d+)?)(?:\s*(?P<csuf>k|m|b))?",
    re.IGNORECASE,
)
_SEAT = re.compile(
    r"N\s*=\s*(?P<n>\d+)[^.\n]{0,80}?(?P<seats>one|two|three|four|\d+)\s+seats?\b",
    re.IGNORECASE,
)
_OPTION_AFTER = re.compile(
    r"option\s+([A-Z])\b[^.\n]{0,80}?\b(locked|selected|chosen)\b",
    re.IGNORECASE,
)
_OPTION_BEFORE = re.compile(
    r"\b(locked|selected|chosen)\b[^.\n]{0,60}?\boption\s+(?:is\s+)?([A-Z])\b",
    re.IGNORECASE,
)
_RATIONALE = re.compile(
    r"rationale for locked\s+([A-Z])\b[^.\n]{0,80}?describes\s+([A-Z])(?:'s)?\b",
    re.IGNORECASE,
)
_RENT_MO = re.compile(
    r"\$(\d+(?:\.\d+)?)\s*/\s*sf\s*/\s*mo",
    re.IGNORECASE,
)
_RENT_YR = re.compile(
    r"\$(\d+(?:\.\d+)?)\s*(?:/\s*sf\s*/\s*(?:yr|year)|per\s+sf\s+per\s+year)",
    re.IGNORECASE,
)
_LABELED_NUM = re.compile(
    r"(?P<label>[a-z][a-z]+(?:\s+[a-z][a-z]+){0,4})"
    r"\s*[:=]\s*\$?(?P<num>\d[\d,]*(?:\.\d+)?)"
    r"(?:\s*(?P<suffix>k|m|b|thousand|million|billion))?",
    re.IGNORECASE,
)
_QTY_LABEL = re.compile(
    r"\b(price|floor|users|deposit|fee|cost|rate|rent|seats|tokens|count)\b",
    re.IGNORECASE,
)
_FEE_ABS = re.compile(
    r"subtotal\s+\$?(?P<base>\d[\d,]*(?:\.\d+)?)\b"
    r"[^.\n]{0,120}?\bfee\s+\$?(?P<fee>\d[\d,]*(?:\.\d+)?)\b"
    r"[^.\n]{0,80}?\b(?:total|equals)\s+\$?(?P<total>\d[\d,]*(?:\.\d+)?)",
    re.IGNORECASE,
)
_FEE_PCT = re.compile(
    r"\$?(?P<base>\d[\d,]*(?:\.\d+)?)\b[^.\n]{0,40}?\bplus\s+(?:a\s+)?"
    r"(?P<pct>\d+(?:\.\d+)?)%\s+fee(?:\s+and\s+\$?(?P<fixed>\d+(?:\.\d+)?))?"
    r"\s+equals\s+\$?(?P<total>\d[\d,]*(?:\.\d+)?)",
    re.IGNORECASE,
)
_PER_UNIT = re.compile(
    r"N\s*=\s*(?P<n>\d+)[^.\n]{0,60}?per-unit floor\s+\$?(?P<amt>\d[\d,]*(?:\.\d+)?)",
    re.IGNORECASE,
)
_PER_SEAT_N = re.compile(
    r"N\s*=\s*(?P<n>\d+)[^.\n]{0,40}?per[- ]seat\s+\$?(?P<amt>\d[\d,]*(?:\.\d+)?)",
    re.IGNORECASE,
)
_INCLUDED_AT_N = re.compile(
    r"(?P<item>(?:[A-Za-z]+(?:-[A-Za-z]+)?\s+){1,6})at\s+N\s*=\s*(?P<yes>\d+)\b"
    r"[^.\n]{0,80}?\bnot\s+at\s+N\s*=\s*(?P<rest>\d+(?:\s+or\s+N\s*=\s*\d+)*)",
    re.IGNORECASE,
)
_ALL_COUNT = re.compile(
    r"\ball\s+(?P<n>two|three|four|five|six|seven|eight|nine|ten|\d+)\b",
    re.IGNORECASE,
)
_NOT_COUNT = re.compile(
    r"\bnot\s+(?P<n>two|three|four|five|six|seven|eight|nine|ten|\d+)\b",
    re.IGNORECASE,
)
_MONTHLY_AMOUNT = re.compile(
    r"\$?(?P<num>\d+(?:\.\d+)?)\s+(?:monthly|per month|a month)\b",
    re.IGNORECASE,
)
_YEARLY_AMOUNT = re.compile(
    r"\$?(?P<num>\d+(?:\.\d+)?)\s+(?:yearly|per year|a year)\b",
    re.IGNORECASE,
)
_OPTION_RECOMMENDED = re.compile(
    r"\boption\s+([A-Z])\b[^.\n]{0,40}?\b(?:recommended|default)\b"
    r"|\b(?:recommended|default)\b[^.\n]{0,40}?\boption\s+([A-Z])\b",
    re.IGNORECASE,
)
_OPTION_DEF = re.compile(
    r"option\s+([A-Z])\s*:\s*(?P<body>[^.\n]+)",
    re.IGNORECASE,
)
_OPTION_WHY = re.compile(
    r"rationale for (?:locking\s+)?option\s+([A-Z])\s*:\s*(?P<body>[^.\n]+)",
    re.IGNORECASE,
)
_AMOUNT = re.compile(
    r"(?<![A-Za-z0-9_])\$?(?P<num>\d[\d,]*(?:\.\d+)?)"
    r"(?:\s*(?P<suffix>k|m|b|thousand|million|billion))?\b",
    re.IGNORECASE,
)
_SUFFIX_VALUE = {
    "": 1.0,
    "k": 1_000.0,
    "thousand": 1_000.0,
    "m": 1_000_000.0,
    "million": 1_000_000.0,
    "b": 1_000_000_000.0,
    "billion": 1_000_000_000.0,
}
_STOP = frozenset(
    "the a an of to for and or is are was were with that this stays stay "
    "into from by on as at be it its".split()
)
_PLACEHOLDER_DATES = frozenset(
    {"0000-00-00", "0001-01-01", "1900-01-01", "1970-01-01", "9999-12-31"}
)
_PLACEHOLDER_WORD = re.compile(
    r"\b(placeholder|tbd|todo|unspecified|unknown)\b",
    re.IGNORECASE,
)
_QUOTE_POLARITY = {
    "negative": "neg",
    "fail": "neg",
    "failed": "neg",
    "failure": "neg",
    "failures": "neg",
    "reject": "neg",
    "rejected": "neg",
    "banned": "neg",
    "absent": "neg",
    "positive": "pos",
    "pass": "pos",
    "passed": "pos",
    "passes": "pos",
    "allowed": "pos",
    "succeed": "pos",
    "succeeded": "pos",
}
_QUOTE_NEGATORS = frozenset({"not", "no", "never", "without"})
_QUOTE_TOKEN = re.compile(r"[a-z]+n't|[a-z]+|[.!?]")
_FORMULA_REQUIRES = {
    "identity": ("value",),
    "sum": ("values",),
    "min": ("values",),
    "product": ("values",),
    "net_of_percent_and_fixed": ("amount", "percent", "fixed"),
    "min_tier_net_of_fee": ("tiers", "percent", "fixed"),
}
_DEPENDS_INPUT = {
    "value": "value",
    "values": "values",
    "amount": "amount",
    "percent": "percent",
    "fixed": "fixed",
    "tiers": "tiers",
    "stripe_percent": "percent",
    "stripe_fee": "percent",
    "stripe_fixed": "fixed",
    "every_tier": "tiers",
}
_MIN_TIER_DEPENDS = ("every_tier", "stripe_percent", "stripe_fixed")
_WORD_NUM = {"one": 1, "two": 2, "three": 3, "four": 4}

SEAT_OPTION_NOTES = """\
# Fixture notes — metered seat floor (synthetic)

These notes are fixture data for the contradiction pass. They are not a customer record.

## Seat floor
The Heavy floor table mixes seat assumptions.
N=1 $636 counts two seats.
N=10 counts one seat.
N=50 counts one seat.

| tenants | seats | per_seat | stated_floor |
| --- | --- | --- | --- |
| 1 | 2 | 318 | 636 |
| 10 | 1 | 318 | 3180 |
| 50 | 1 | 318 | 15900 |

## Option lock
03: Option A is locked.
11: Option B leftovers remain the locked plan.
19: The locked option is B.
28: The rationale for locked A describes B's leftover inventory.

## Arithmetic
The sketch says 10 × 5 = 100.
"""

FIXTURE_SOURCE = {
    "url": "https://example.test/fixtures/seat-floor",
    "retrieved_at": "2026-10-01",
    "complete": True,
    "kind": "web_page",
    "title": "Fixture seat-floor note",
    "query": "seat floor",
    "text": (
        "Fixture page: the Heavy floor table is operator-supplied "
        "and is not a market price."
    ),
}


def _num(token: str) -> float:
    return float(token.replace(",", "").replace("$", ""))


def _scaled(number: str, suffix: str | None) -> float:
    key = (suffix or "").lower()
    return _num(number) * _SUFFIX_VALUE[key]


def _tokens(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9]+", text.lower())
        if tok not in _STOP and len(tok) > 2
    }


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.])\s+|\n+", text) if part.strip()]


def _magnitudes(text: str) -> list[float]:
    found: list[float] = []
    for match in _AMOUNT.finditer(text):
        found.append(_scaled(match.group("num"), match.group("suffix")))
    return found


def date_is_placeholder(value: Any) -> bool:
    """True when a date string is a sentinel or says it is not a real date."""
    if not isinstance(value, str):
        return False
    text = value.strip().lower()
    if text in _PLACEHOLDER_DATES:
        return True
    return _PLACEHOLDER_WORD.search(text) is not None


def _close(left: float, right: float) -> bool:
    scale = max(1.0, abs(left), abs(right))
    return abs(left - right) <= 1e-6 * scale
