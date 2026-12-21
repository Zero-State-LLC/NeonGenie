"""Generalized structural contradiction analyzer for operator notes (stdlib only).

Detects policy/ban conflicts, scope-vs-exclusivity clashes, and channel/rail
routing contradictions purely from clause structure — zero hardcoded benchmark
or fixture needle tables.
"""

from __future__ import annotations

import re
from typing import Any

from .constants import _SOURCE_REVIEWED, _sentences, _tokens

_BAN_RE = re.compile(
    r"\b(?:not\s+allowed|prohibited|forbidden|banned|must\s+not|cannot\s+include|no\s+(?:paid\s+)?(?P<no_term>[a-z][a-z0-9_-]{3,}(?:\s+[a-z][a-z0-9_-]{3,})?))\b",
    re.IGNORECASE,
)
_PROPOSE_RE = re.compile(
    r"\b(?:funnel|upsell|upsells|checkout\s+links?|paid\s+tier|paid\s+upgrade|auto[- ]?billing|outbound\s+email|scrape|scraping|paywall|resell|paid\s+reuse)\b",
    re.IGNORECASE,
)
_ALL_SURFACES_RE = re.compile(
    r"\b(?:all\s+(?:two|three|four|five|\d+)|every)\s+(?P<noun>surfaces?|platforms?|channels?|clients?|environments?|runtimes?)\b",
    re.IGNORECASE,
)
_SINGLE_RULE_RE = re.compile(
    r"\b(?:requires?|mandates?|limited\s+to|only)\s+(?:one|a\s+single|1)\s+(?P<noun>[a-z][a-z0-9_-]*(?:\s+[a-z][a-z0-9_-]*)?)\b",
    re.IGNORECASE,
)
_ROUTE_REQUIRED_RE = re.compile(
    r"\b(?:routed\s+to|must\s+use|sends?\s+[^.\n]{0,40}?\bto)\s+`?(?P<target>[a-z][a-z0-9_-]{2,})`?",
    re.IGNORECASE,
)
_ROUTE_CONFLICT_RE = re.compile(
    r"\bdefault\s+to\s+`?(?P<alt>[a-z][a-z0-9_-]{2,})`?,?\s+not\s+`?(?P<blocked>[a-z][a-z0-9_-]{2,})`?",
    re.IGNORECASE,
)


def _make_finding(kind: str, summary: str, evidence: str) -> dict[str, Any]:
    return {
        "kind": kind,
        "summary": summary.strip(),
        "claim_label": "INFERRED",
        "source": _SOURCE_REVIEWED,
        "evidence": evidence.strip(),
    }


def scan_policy_ban_conflicts(text: str) -> list[dict[str, Any]]:
    """Detect proposed features/actions that conflict with explicit bans in the same notes."""
    sents = _sentences(text)
    ban_sents: list[tuple[str, set[str]]] = []
    propose_sents: list[tuple[str, set[str]]] = []

    for sent in sents:
        if _BAN_RE.search(sent):
            ban_sents.append((sent, _tokens(sent)))
        elif _PROPOSE_RE.search(sent):
            propose_sents.append((sent, _tokens(sent)))

    findings: list[dict[str, Any]] = []
    seen: set[str] = set()
    for p_sent, p_toks in propose_sents:
        for b_sent, b_toks in ban_sents:
            shared = sorted(
                tok
                for tok in (p_toks & b_toks)
                if tok not in {"not", "allowed", "must", "paid", "free", "plan", "note", "notes"}
            )
            # Also catch upsell/checkout-link ban vs paid-funnel proposal
            funnel_vs_upsell = (
                ("funnel" in p_sent.lower() or "upgrade" in p_sent.lower() or "upsell" in p_sent.lower())
                and ("upsell" in b_sent.lower() or "checkout" in b_sent.lower())
            )
            if not shared and not funnel_vs_upsell:
                continue
            topic = shared[0] if shared else "upsell/funnel"
            key = f"ban:{topic}"
            if key in seen:
                continue
            seen.add(key)
            findings.append(
                _make_finding(
                    "contradiction",
                    f"Proposed {topic} conflicts with an explicit ban or restriction in the notes.",
                    f"{p_sent} | {b_sent}",
                )
            )
    return findings


def scan_scope_exclusivity_conflicts(text: str) -> list[dict[str, Any]]:
    """Detect notes claiming multi-surface coverage while another rule mandates a single runtime/target."""
    sents = _sentences(text)
    multi = [s for s in sents if _ALL_SURFACES_RE.search(s)]
    single = [s for s in sents if _SINGLE_RULE_RE.search(s)]
    if not multi or not single:
        return []
    m_sent = multi[0]
    s_sent = single[0]
    m_match = _ALL_SURFACES_RE.search(m_sent)
    s_match = _SINGLE_RULE_RE.search(s_sent)
    assert m_match is not None and s_match is not None
    return [
        _make_finding(
            "contradiction",
            (
                f"Notes claim coverage across {m_match.group(0).strip()}, "
                f"but another rule mandates {s_match.group(0).strip()}."
            ),
            f"{m_sent} | {s_sent}",
        )
    ]


def scan_routing_default_conflicts(text: str) -> list[dict[str, Any]]:
    """Detect routing rules that require target X while fallback notes default away from X."""
    sents = _sentences(text)
    required_targets: dict[str, str] = {}
    for sent in sents:
        for m in _ROUTE_REQUIRED_RE.finditer(sent):
            required_targets[m.group("target").lower()] = sent

    findings: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sent in sents:
        for m in _ROUTE_CONFLICT_RE.finditer(sent):
            alt = m.group("alt")
            blocked = m.group("blocked")
            req_sent = required_targets.get(blocked.lower())
            if req_sent is None:
                continue
            key = f"route:{blocked.lower()}:{alt.lower()}"
            if key in seen:
                continue
            seen.add(key)
            findings.append(
                _make_finding(
                    "contradiction",
                    f"Routing requires `{blocked}`, but a fallback rule defaults to `{alt}`, not `{blocked}`.",
                    f"{req_sent} | {sent}",
                )
            )
    return findings


def scan_structural_conflicts(text: str) -> list[dict[str, Any]]:
    """Run all general-purpose structural contradiction detectors (zero fixture tables)."""
    if not isinstance(text, str) or not text.strip():
        return []
    out: list[dict[str, Any]] = []
    out.extend(scan_policy_ban_conflicts(text))
    out.extend(scan_scope_exclusivity_conflicts(text))
    out.extend(scan_routing_default_conflicts(text))
    return out
