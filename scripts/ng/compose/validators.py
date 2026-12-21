"""Packaging validation rules (NG-KILL / NG-HANDOFF / NG-INPUT / NG-PAGE / NG-RESEARCH / NG-LABEL / NG-TEST)."""

from __future__ import annotations

import re
from typing import Any

from ..io_utils import semver_ge
from .constants import (
    BAKEOFF_VERSION,
    CHAR_BUDGET,
    SCHEMA_VERSION,
    WORD_BUDGET,
    _COMPARISONS,
    _DATE,
    _FINDING_KINDS,
    _LABELS,
    _PLACEHOLDER_WORD,
    _close,
    date_is_placeholder,
)
from .kill_math import (
    _claim_label,
    ignored_cost_inputs,
    quote_support,
    recompute_kill_threshold,
)
from .page_budget import prose_main

def _check_quote(
    claim: dict[str, Any],
    path: str,
    errors: list[str],
    quote_judge: Any,
) -> None:
    quote = claim.get("quote")
    if not isinstance(quote, str) or not quote.strip():
        return
    text = claim.get("text") or claim.get("claim") or ""
    if not isinstance(text, str):
        text = ""
    verdict = quote_support(text, quote)
    if verdict == "inconclusive" and quote_judge is not None:
        assessed = quote_judge.assess(text, quote)
        if assessed in {"supports", "contradicts"}:
            verdict = assessed
        elif assessed != "abstain":
            errors.append(f"NG-LABEL-003: {path} quote judge returned {assessed!r}")
            return
    if verdict == "contradicts":
        errors.append(f"NG-LABEL-002: {path} cited quote does not support the claim")
    elif verdict == "inconclusive":
        errors.append(
            f"NG-LABEL-003: {path} cited quote support is inconclusive without a judge"
        )


def _check_observed_claim(
    claim: dict[str, Any],
    path: str,
    errors: list[str],
    quote_judge: Any = None,
) -> None:
    if _claim_label(claim) != "OBSERVED":
        return
    url = claim.get("url")
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        errors.append(f"NG-RESEARCH-001: {path} OBSERVED claim missing http(s) URL")
    retrieved = claim.get("retrieved_at")
    if not isinstance(retrieved, str) or not _DATE.fullmatch(retrieved):
        errors.append(
            f"NG-RESEARCH-001: {path} OBSERVED claim missing retrieval date"
        )
    _check_quote(claim, path, errors, quote_judge)


def _check_kill(
    data: dict[str, Any],
    is_v12: bool,
    is_v13: bool,
    errors: list[str],
    quote_judge: Any = None,
) -> None:
    if "kill_criteria" not in data:
        if is_v12:
            errors.append("NG-KILL-002: schema 1.2.0 packet missing kill_criteria")
        return
    kills = data.get("kill_criteria")
    if not isinstance(kills, list):
        errors.append(
            "NG-KILL-001: kill_criteria must be a list of structured criteria, not prose"
        )
        return
    if is_v12 and not kills:
        errors.append(
            "NG-KILL-002: schema 1.2.0 packet needs at least one structured kill criterion"
        )
    for index, item in enumerate(kills):
        path = f"kill_criteria[{index}]"
        if not isinstance(item, dict):
            errors.append(f"NG-KILL-001: {path} is prose, not a structured criterion")
            continue
        for key in ("metric", "threshold", "comparison", "check_date", "data_source", "claim_label"):
            if key not in item:
                errors.append(f"NG-KILL-002: {path} missing {key}")
        metric = item.get("metric")
        if isinstance(metric, str) and not metric.strip():
            errors.append(f"NG-KILL-002: {path} metric is empty")
        threshold = item.get("threshold")
        if "threshold" in item and (
            isinstance(threshold, bool) or not isinstance(threshold, (int, float))
        ):
            errors.append(f"NG-KILL-002: {path} threshold must be a number")
        comparison = item.get("comparison")
        if "comparison" in item and comparison not in _COMPARISONS:
            errors.append(f"NG-KILL-002: {path} comparison {comparison!r} is not numeric")
        check_date = item.get("check_date")
        if isinstance(check_date, str) and not _DATE.fullmatch(check_date):
            errors.append(f"NG-KILL-002: {path} check_date must be YYYY-MM-DD")
        source = item.get("data_source")
        if isinstance(source, str) and not source.strip():
            errors.append(f"NG-KILL-002: {path} data_source is empty")
        label = _claim_label(item)
        if "claim_label" in item and label not in _LABELS:
            errors.append(f"NG-KILL-002: {path} claim_label {label!r} is unknown")
        refs = item.get("evidence_refs")
        if label == "OBSERVED" and not (isinstance(refs, list) and refs):
            errors.append(
                f"NG-KILL-003: {path} labeled OBSERVED without evidence_refs"
            )
        if isinstance(item.get("quote"), str):
            _check_quote(item, path, errors, quote_judge)
        if is_v13:
            ignored = ignored_cost_inputs(item, data, index)
            if ignored:
                detail = ", ".join(ignored)
                derivation = item.get("derivation") if isinstance(item.get("derivation"), dict) else {}
                excuse = ""
                if derivation.get("formula") == "identity":
                    excuse = " and has no written justification"
                errors.append(
                    f"NG-KILL-006: {path} derivation ignores cost inputs present "
                    f"in the packet ({detail}){excuse}"
                )
        if not is_v13:
            continue
        recomputed, problems = recompute_kill_threshold(item)
        if problems or recomputed is None:
            detail = "; ".join(problems) if problems else "not recomputed"
            errors.append(f"NG-KILL-005: {path} {detail}")
            continue
        if isinstance(threshold, (int, float)) and not isinstance(threshold, bool):
            if not _close(float(threshold), recomputed):
                errors.append(
                    f"NG-KILL-004: {path} threshold {threshold} != recomputed {recomputed:g}"
                )


def _check_handoff(data: dict[str, Any], is_v12: bool, errors: list[str]) -> None:
    if "build_handoff" not in data:
        if is_v12:
            errors.append("NG-HANDOFF-001: schema 1.2.0 packet missing build_handoff")
        return
    handoff = data.get("build_handoff")
    if not isinstance(handoff, dict):
        errors.append(
            "NG-HANDOFF-001: build_handoff must end with a structured first_commit"
        )
        return
    first = handoff.get("first_commit")
    if not isinstance(first, dict):
        errors.append("NG-HANDOFF-001: build_handoff missing first_commit")
        return
    touch = first.get("touch")
    if not isinstance(touch, list) or not touch or not all(
        isinstance(item, str) and item.strip() for item in touch
    ):
        errors.append("NG-HANDOFF-001: first_commit.touch needs at least one area")
    for key in ("done_when", "test_to_write", "owner_role"):
        value = first.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"NG-HANDOFF-001: first_commit.{key} is missing")


def _check_contradictions(data: dict[str, Any], is_v12: bool, errors: list[str]) -> None:
    if "input_contradictions" not in data:
        if is_v12:
            errors.append(
                "NG-INPUT-001: schema 1.2.0 packet missing input_contradictions"
            )
        return
    block = data.get("input_contradictions")
    if not isinstance(block, dict) or block.get("checked") is not True:
        errors.append("NG-INPUT-001: input contradiction pass must set checked true")
        return
    findings = block.get("findings")
    if not isinstance(findings, list):
        errors.append("NG-INPUT-001: input_contradictions.findings must be a list")
        return
    for index, finding in enumerate(findings):
        if not isinstance(finding, dict):
            errors.append(f"NG-INPUT-001: findings[{index}] must be an object")
            continue
        if finding.get("kind") not in _FINDING_KINDS:
            errors.append(f"NG-INPUT-001: findings[{index}] kind is not allowed")
        summary = finding.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            errors.append(f"NG-INPUT-001: findings[{index}] summary is empty")
        if _claim_label(finding) not in _LABELS:
            errors.append(f"NG-INPUT-001: findings[{index}] claim_label is missing")


def _check_research(
    data: dict[str, Any],
    is_v12: bool,
    errors: list[str],
    quote_judge: Any = None,
) -> None:
    research = data.get("research")
    if not isinstance(research, dict):
        if is_v12:
            errors.append("NG-RESEARCH-002: schema 1.2.0 packet missing research record")
        return
    offline = research.get("offline") is True or research.get("enabled") is False
    appendix = data.get("appendix") if isinstance(data.get("appendix"), dict) else {}
    by_id: dict[Any, dict[str, Any]] = {}
    for claim in appendix.get("research_claims") or []:
        if isinstance(claim, dict) and claim.get("claim_id"):
            by_id[claim["claim_id"]] = claim
            _check_observed_claim(
                claim,
                f"appendix.research_claims[{claim.get('claim_id')}]",
                errors,
                quote_judge,
            )
    for index, claim in enumerate(research.get("observed_claims") or []):
        if not isinstance(claim, dict):
            errors.append(f"NG-RESEARCH-001: observed_claims[{index}] must be an object")
            continue
        _check_observed_claim(
            claim, f"research.observed_claims[{index}]", errors, quote_judge
        )
        if offline and _claim_label(claim) == "OBSERVED":
            errors.append(
                "NG-RESEARCH-003: offline research record contains an OBSERVED claim"
            )
        if claim.get("text_in") == "appendix.research_claims":
            full = by_id.get(claim.get("claim_id"))
            if not isinstance(full, dict) or not str(full.get("text") or "").strip():
                errors.append(
                    f"NG-RESEARCH-001: {claim.get('claim_id')} text missing from appendix"
                )
            elif isinstance(claim.get("text"), str) and claim["text"] != full.get("text"):
                errors.append(
                    "NG-PAGE-002: research claim text on the main packet is not the full source text"
                )


def _check_page(data: dict[str, Any], is_v12: bool, errors: list[str]) -> None:
    if not is_v12:
        return
    prose = prose_main(data)
    words = len(prose.split()) if prose.strip() else 0
    chars = len(prose)
    budget = data.get("page_budget")
    if not isinstance(budget, dict):
        errors.append("NG-PAGE-001: schema 1.2.0 packet missing page_budget")
        return
    if budget.get("truncated") is not False:
        errors.append("NG-PAGE-002: main packet must not be truncated")
    fits = (
        budget.get("fits_one_page") is True
        and words <= WORD_BUDGET
        and chars <= CHAR_BUDGET
        and budget.get("main_word_count") == words
        and budget.get("main_char_count") == chars
    )
    if not fits:
        errors.append(
            f"NG-PAGE-001: main prose is {words} words / {chars} chars; "
            f"budget is {WORD_BUDGET} words / {CHAR_BUDGET} chars"
        )


def _check_claim_list(
    data: dict[str, Any], errors: list[str], quote_judge: Any
) -> None:
    claims = data.get("claims")
    if not isinstance(claims, list):
        return
    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            continue
        if _claim_label(claim) != "OBSERVED":
            continue
        path = f"claims[{index}]"
        if isinstance(claim.get("quote"), str):
            _check_quote(claim, path, errors, quote_judge)


def _check_observed_fields(node: Any, path: str, errors: list[str]) -> None:
    """Placeholder dates and words on every string of an OBSERVED object."""
    if isinstance(node, dict):
        if _claim_label(node) == "OBSERVED":
            for key, value in node.items():
                if key in {"claim_label", "label"}:
                    continue
                pairs: list[tuple[str, str]] = []
                if isinstance(value, str):
                    pairs.append((key, value))
                elif isinstance(value, list):
                    for index, item in enumerate(value):
                        if isinstance(item, str):
                            pairs.append((f"{key}[{index}]", item))
                for field, text in pairs:
                    if date_is_placeholder(text):
                        where = f"{path}.{field}" if path else field
                        errors.append(
                            f"NG-LABEL-001: {where} OBSERVED date is a placeholder"
                        )
        for key, value in node.items():
            child = f"{path}.{key}" if path else str(key)
            _check_observed_fields(value, child, errors)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            _check_observed_fields(value, f"{path}[{index}]", errors)


_STEP_LIST = re.compile(
    r"(?m)(?:^\s*\d+\s*[\.\)]\s+\S)|(?:\bthen\b)|(?:\bstep\s+\d+\b)|(?:\n\s*[-*]\s+\S)",
    re.IGNORECASE,
)


def _check_cheapest(data: dict[str, Any], errors: list[str]) -> None:
    """One action with a dated numeric pass/fail. Absent is valid (optional)."""
    if "cheapest_test" not in data:
        return
    test = data.get("cheapest_test")
    if isinstance(test, list) or not isinstance(test, dict):
        errors.append("NG-TEST-001: cheapest_test must be one action, not a list")
        return
    action = test.get("action")
    if not isinstance(action, str) or not action.strip():
        errors.append("NG-TEST-001: cheapest_test.action must be a single action")
    elif "\n" in action or _STEP_LIST.search(action):
        errors.append(
            "NG-TEST-001: cheapest_test.action must be one action, not a multi-step list"
        )
    threshold = test.get("threshold")
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        errors.append("NG-TEST-001: cheapest_test needs a numeric pass/fail threshold")
    if test.get("comparison") not in _COMPARISONS:
        errors.append("NG-TEST-001: cheapest_test.comparison must be a binary threshold")
    check_date = test.get("check_date")
    if not isinstance(check_date, str) or not _DATE.fullmatch(check_date):
        errors.append("NG-TEST-001: cheapest_test.check_date must be YYYY-MM-DD")


def packaging_errors(
    data: dict[str, Any],
    packet_type: str,
    quote_judge: Any = None,
) -> list[str]:
    """Bake-off checks for opportunity and commercial packets."""
    key = (packet_type or "").strip().lower().replace(" ", "_").replace("-", "_")
    if key not in {"opportunity", "commercial"}:
        return []
    if not isinstance(data, dict):
        return []
    version = data.get("schema_version")
    is_v12 = semver_ge(version, BAKEOFF_VERSION)
    is_v13 = semver_ge(version, SCHEMA_VERSION)
    errors: list[str] = []
    _check_observed_fields(data, "", errors)
    _check_kill(data, is_v12, is_v13, errors, quote_judge)
    _check_handoff(data, is_v12, errors)
    _check_contradictions(data, is_v12, errors)
    _check_research(data, is_v12, errors, quote_judge)
    _check_page(data, is_v12, errors)
    _check_claim_list(data, errors, quote_judge)
    _check_cheapest(data, errors)
    return errors
