"""Kill-criteria threshold recomputation, cost-input audits, and quote support."""

from __future__ import annotations

import json
import re
from typing import Any

from .constants import (
    _DEPENDS_INPUT,
    _FORMULA_REQUIRES,
    _MIN_TIER_DEPENDS,
    _QUOTE_NEGATORS,
    _QUOTE_POLARITY,
    _QUOTE_TOKEN,
    _close,
    _magnitudes,
    _num,
)

def _claim_label(obj: dict[str, Any]) -> str:
    raw = obj.get("claim_label") or obj.get("label")
    return str(raw).upper() if raw is not None else ""


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _as_floats(value: Any) -> list[float] | None:
    if not isinstance(value, list) or not value:
        return None
    out: list[float] = []
    for item in value:
        number = _as_float(item)
        if number is None:
            return None
        out.append(number)
    return out


def _flip_polarity(label: str) -> str:
    return "pos" if label == "neg" else "neg"


def _polarity(text: str) -> set[str]:
    """Polarity words, with not/no/never/without/n't flipping the next one.

    Negation lasts for a few tokens and dies at sentence punctuation, so a
    later sentence is not flipped by an earlier "not".
    """
    found: set[str] = set()
    pending = 0
    for token in _QUOTE_TOKEN.findall(text.lower()):
        if token in ".!?":
            pending = 0
            continue
        if token.endswith("n't") or token in _QUOTE_NEGATORS:
            pending = 6
            continue
        if token in _QUOTE_POLARITY:
            label = _QUOTE_POLARITY[token]
            if pending:
                label = _flip_polarity(label)
                pending = 0
            found.add(label)
            continue
        if pending:
            pending -= 1
    return found


def quote_support(claim: str, quote: str) -> str:
    """Return supports, contradicts, or inconclusive. Deterministic only."""
    if not isinstance(claim, str) or not isinstance(quote, str):
        return "inconclusive"
    if not claim.strip() or not quote.strip():
        return "inconclusive"
    claim_nums = _magnitudes(claim)
    quote_nums = _magnitudes(quote)
    for number in claim_nums:
        if not any(_close(number, other) for other in quote_nums):
            return "contradicts"
    claim_pol = _polarity(claim)
    quote_pol = _polarity(quote)
    if claim_pol and not quote_pol:
        return "contradicts"
    if claim_pol and quote_pol and claim_pol.isdisjoint(quote_pol):
        return "contradicts"
    if claim_pol and claim_pol <= quote_pol:
        return "supports"
    if claim_nums and not claim_pol:
        return "supports"
    return "inconclusive"


def recompute_kill_threshold(item: dict[str, Any]) -> tuple[float | None, list[str]]:
    """Recompute a kill threshold from derivation inputs. Missing inputs fail closed."""
    derivation = item.get("derivation")
    if not isinstance(derivation, dict):
        return None, ["missing derivation"]
    formula = derivation.get("formula")
    inputs = derivation.get("inputs")
    if formula not in _FORMULA_REQUIRES:
        return None, [f"unknown formula {formula!r}"]
    if not isinstance(inputs, dict):
        return None, ["missing inputs"]
    problems: list[str] = []
    depends = derivation.get("depends_on")
    if not isinstance(depends, list) or not depends:
        problems.append("missing depends_on")
        depends = []
    needed = list(_FORMULA_REQUIRES[str(formula)])
    for name in depends:
        key = _DEPENDS_INPUT.get(str(name))
        if key is None:
            problems.append(f"unknown dependency {name}")
            continue
        if key not in needed:
            needed.append(key)
        if inputs.get(key) is None:
            problems.append(f"missing input for {name}")
    for key in _FORMULA_REQUIRES[str(formula)]:
        if inputs.get(key) is None:
            problems.append(f"missing input {key}")
    if formula == "min_tier_net_of_fee":
        declared = {str(name) for name in depends}
        for name in _MIN_TIER_DEPENDS:
            if name not in declared:
                problems.append(f"missing depends_on {name}")
    if problems:
        return None, problems
    if formula == "identity":
        value = _as_float(inputs.get("value"))
        if value is None:
            return None, ["value must be numeric"]
        return value, []
    if formula in {"sum", "min", "product"}:
        values = _as_floats(inputs.get("values"))
        if values is None:
            return None, ["values must be a non-empty numeric list"]
        if formula == "sum":
            return sum(values), []
        if formula == "min":
            return min(values), []
        product = 1.0
        for number in values:
            product *= number
        return product, []
    if formula == "net_of_percent_and_fixed":
        amount = _as_float(inputs.get("amount"))
        percent = _as_float(inputs.get("percent"))
        fixed = _as_float(inputs.get("fixed"))
        if amount is None or percent is None or fixed is None:
            return None, ["amount, percent, and fixed must be numeric"]
        return amount * (1.0 - percent) - fixed, []
    tiers = _as_floats(inputs.get("tiers"))
    percent = _as_float(inputs.get("percent"))
    fixed = _as_float(inputs.get("fixed"))
    if tiers is None or percent is None or fixed is None:
        return None, ["tiers, percent, and fixed must be numeric"]
    tier_count = inputs.get("tier_count", derivation.get("tier_count"))
    if isinstance(tier_count, bool) or not isinstance(tier_count, (int, float)):
        return None, ["tier_count is required so every tier is present"]
    if len(tiers) != int(tier_count):
        return None, [f"tiers has {len(tiers)} values; tier_count is {int(tier_count)}"]
    return min(tiers) * (1.0 - percent) - fixed, []


def identity_derivation(value: int | float) -> dict[str, Any]:
    """Threshold that is exactly the stated test count. Not an observed price."""
    return {
        "formula": "identity",
        "inputs": {"value": value},
        "depends_on": ["value"],
    }


_COST_METRIC = re.compile(r"cost|price|usd|fee|rent|subsidy|tier", re.IGNORECASE)
_TIER_PAIR = re.compile(
    r"\$?(?P<a>\d{2,7}(?:\.\d+)?)\s+and\s+\$?(?P<b>\d{2,7}(?:\.\d+)?)\s+tiers?\b",
    re.IGNORECASE,
)
_COST_WORD = r"(?:stripe|card|fee)"
_COST_FEE_PCT = re.compile(
    rf"\b{_COST_WORD}\b[^.\n]{{0,48}}?(?P<pct>\d+(?:\.\d+)?)\s*%"
    rf"|(?P<pct2>\d+(?:\.\d+)?)\s*%[^.\n]{{0,48}}?\b{_COST_WORD}\b",
    re.IGNORECASE,
)
_COST_FEE_FIXED = re.compile(
    rf"\b{_COST_WORD}\b[^.\n]{{0,48}}?\$?(?P<fixed>\d+\.\d{{2}})"
    rf"|\$?(?P<fixed2>\d+\.\d{{2}})[^.\n]{{0,24}}?\b{_COST_WORD}\b",
    re.IGNORECASE,
)


def _cost_bearing(item: dict[str, Any]) -> bool:
    metric = str(item.get("metric") or "")
    if _COST_METRIC.search(metric):
        return True
    derivation = item.get("derivation")
    formula = derivation.get("formula") if isinstance(derivation, dict) else None
    return formula in {"min_tier_net_of_fee", "net_of_percent_and_fixed"}


def _as_percent(raw: str) -> float:
    value = float(raw)
    if value > 1:
        return value / 100.0
    return value


def declared_cost_inputs(text: str) -> dict[str, list[float]]:
    """Price tiers and card fees stated in packet text. Not a price invention."""
    tiers: list[float] = []
    percents: list[float] = []
    fixed: list[float] = []

    def add(bucket: list[float], value: float) -> None:
        if any(_close(value, seen) for seen in bucket):
            return
        bucket.append(value)

    for match in _TIER_PAIR.finditer(text):
        add(tiers, _num(match.group("a")))
        add(tiers, _num(match.group("b")))
    for match in _COST_FEE_PCT.finditer(text):
        raw = match.group("pct") or match.group("pct2")
        if raw:
            add(percents, _as_percent(raw))
    for match in _COST_FEE_FIXED.finditer(text):
        raw = match.group("fixed") or match.group("fixed2")
        if raw:
            add(fixed, _num(raw))
    return {"tiers": tiers, "percents": percents, "fixed": fixed}


def _packet_text_without_derivation(packet: dict[str, Any], index: int) -> str:
    clone = json.loads(json.dumps(packet))
    kills = clone.get("kill_criteria")
    if isinstance(kills, list) and 0 <= index < len(kills) and isinstance(kills[index], dict):
        kills[index].pop("derivation", None)
    return json.dumps(clone)


def _input_has(inputs: dict[str, Any], key: str, value: float) -> bool:
    raw = inputs.get(key)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return False
    return _close(float(raw), value)


def _tiers_have(inputs: dict[str, Any], value: float) -> bool:
    tiers = inputs.get("tiers")
    if not isinstance(tiers, list):
        return False
    for item in tiers:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            continue
        if _close(float(item), value):
            return True
    return False


def ignored_cost_inputs(item: dict[str, Any], packet: dict[str, Any], index: int) -> list[str]:
    """Cost inputs stated elsewhere in the packet and absent from this derivation."""
    if not _cost_bearing(item):
        return []
    derivation = item.get("derivation")
    if not isinstance(derivation, dict):
        return []
    formula = derivation.get("formula")
    inputs = derivation.get("inputs")
    if not isinstance(inputs, dict):
        inputs = {}
    if formula == "identity":
        justification = derivation.get("justification")
        if isinstance(justification, str) and justification.strip():
            return []
    registry = declared_cost_inputs(_packet_text_without_derivation(packet, index))
    missing: list[str] = []
    for tier in registry["tiers"]:
        if not _tiers_have(inputs, tier):
            missing.append(f"tier {tier:g}")
    for percent in registry["percents"]:
        if not _input_has(inputs, "percent", percent):
            missing.append(f"percent {percent:g}")
    for fee in registry["fixed"]:
        if not _input_has(inputs, "fixed", fee):
            missing.append(f"fixed {fee:g}")
    return missing
