"""Canonical secret and PII detection + redaction (zero raw secret leakage).

Unifies the previously divergent pattern sets in ``privacy_preflight.py`` and
``privacy_runtime.py`` so every outbound check (research, Firecrawl, Jev,
privacy runtime, CLI preflight) applies the exact same rules and **never**
echoes raw secret substrings in findings, logs, or errors.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

# (runtime_category, preflight_category, redact_token, regex)
SECRET_RULES: tuple[tuple[str, str, str, re.Pattern[str]], ...] = (
    (
        "private_key",
        "secrets",
        "PRIVATE_KEY",
        re.compile(
            r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----(?:[\s\S]*?-----END (?:[A-Z0-9 ]+ )?PRIVATE KEY-----)?",
            re.IGNORECASE,
        ),
    ),
    (
        "github_token",
        "credentials",
        "GITHUB_TOKEN",
        re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}\b"),
    ),
    (
        "api_key",
        "credentials",
        "API_KEY",
        re.compile(r"\b(?:sk-[A-Za-z0-9_-]{20,}|(?:sk|pk)_(?:live|test|[A-Za-z0-9]{2,})_[A-Za-z0-9]{12,}|(?:sk|pk)_[A-Za-z0-9]{20,})\b"),
    ),
    (
        "aws_key",
        "credentials",
        "AWS_KEY",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    ),
    (
        "api_key_assignment",
        "credentials",
        "API_KEY",
        re.compile(
            r"\b(?:api[_-]?key|apikey|access[_-]?token|secret[_-]?key)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}['\"]?",
            re.IGNORECASE,
        ),
    ),
    (
        "bearer_token",
        "credentials",
        "BEARER",
        re.compile(r"\bBearer\s+[A-Za-z0-9\-._~+/]{16,}=*", re.IGNORECASE),
    ),
    (
        "connection_string",
        "passwords_connection",
        "CONNECTION",
        re.compile(
            r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^\s]+",
            re.IGNORECASE,
        ),
    ),
    (
        "password_assignment",
        "passwords_connection",
        "PASSWORD",
        re.compile(r"\bpassword\s*[:=]\s*\S+", re.IGNORECASE),
    ),
)

_CARD_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_CARD_PREFIXES = re.compile(r"^(?:4\d{12}(?:\d{3})?|5[1-5]\d{14}|2(?:22[1-9]|2[3-9]\d|[3-6]\d{2}|7[01]\d|720)\d{12}|3[47]\d{13}|6(?:011|5\d{2})\d{12})$")
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_CUSTOMER_LIST_RE = re.compile(r"\b(customer\s+list|crm\s+export|mailing\s+list)\b", re.IGNORECASE)


def luhn_valid(digits: str) -> bool:
    """Return True when ``digits`` passes the Luhn check."""
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    parity = len(digits) % 2
    for idx, ch in enumerate(digits):
        d = int(ch)
        if idx % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def find_card_spans(text: str) -> list[tuple[int, int]]:
    """Find payment-card-like spans validated by issuer prefix or strict Luhn.

    Avoids false positives on 13-digit Unix millisecond timestamps and plain IDs
    while still catching standard Visa/Mastercard/Amex/Discover patterns (both
    real Luhn-valid cards and standard test card prefixes like 4xxx/5xxx/37xx).
    """
    spans: list[tuple[int, int]] = []
    for m in _CARD_CANDIDATE.finditer(text):
        raw = m.group(0).strip(" -")
        digits = re.sub(r"[ -]", "", raw)
        if not (13 <= len(digits) <= 19):
            continue
        # Reject obvious Unix millisecond timestamps (13 digits starting 16/17/18/19)
        if len(digits) == 13 and digits[:2] in {"15", "16", "17", "18", "19"} and " " not in raw and "-" not in raw:
            continue
        if _CARD_PREFIXES.match(digits) or ((" " in raw or "-" in raw) and luhn_valid(digits)):
            spans.append((m.start(), m.end()))
    return spans


def scan_runtime_findings(payload: str) -> list[dict[str, str]]:
    """Return privacy_runtime-shaped findings with zero raw secret substrings."""
    if not payload:
        return []
    findings: list[dict[str, str]] = []
    for rt_cat, _pf_cat, _tok, pattern in SECRET_RULES:
        for match in pattern.finditer(payload):
            findings.append(
                {
                    "category": rt_cat,
                    "confidence": "high",
                    "action": "block_egress",
                    "location": f"character:{match.start()}-{match.end()}",
                }
            )
    for start, end in find_card_spans(payload):
        findings.append(
            {
                "category": "payment_card",
                "confidence": "high",
                "action": "block_egress",
                "location": f"character:{start}-{end}",
            }
        )
    emails = list(_EMAIL_RE.finditer(payload))
    if len(emails) >= 3:
        findings.append(
            {
                "category": "private_email_list",
                "confidence": "high",
                "action": "request_consent",
                "location": "multiple_email_addresses",
            }
        )
    elif emails:
        findings.append(
            {
                "category": "email_address",
                "confidence": "medium",
                "action": "redact",
                "location": f"character:{emails[0].start()}-{emails[-1].end()}",
            }
        )
    if _CUSTOMER_LIST_RE.search(payload):
        findings.append(
            {
                "category": "private_customer_list",
                "confidence": "high",
                "action": "request_consent",
                "location": "customer_list_marker",
            }
        )
    return findings


def scan_preflight(text: str) -> dict[str, Any]:
    """Deterministic secret preflight before external egress.

    Never echoes matched secret substrings into ``findings`` — only category,
    character offsets, severity, and a safe redaction tag.
    """
    if not text:
        return {
            "findings": [],
            "blocked_categories": [],
            "safe_for_egress": True,
            "redacted_text": text or "",
        }
    findings: list[dict[str, str]] = []
    blocked: set[str] = set()
    redacted = text
    for rt_cat, pf_cat, _tok, pattern in SECRET_RULES:
        for match in pattern.finditer(text):
            findings.append(
                {
                    "category": pf_cat,
                    "rule": rt_cat,
                    "location": f"character:{match.start()}-{match.end()}",
                    "span_hint": f"[REDACTED:{pf_cat}]",
                    "severity": "block",
                }
            )
            blocked.add(pf_cat)
        redacted = pattern.sub(f"[REDACTED:{pf_cat}]", redacted)

    card_spans = find_card_spans(text)
    if card_spans:
        for start, end in card_spans:
            findings.append(
                {
                    "category": "financial",
                    "rule": "payment_card",
                    "location": f"character:{start}-{end}",
                    "span_hint": "[REDACTED:financial]",
                    "severity": "block",
                }
            )
        blocked.add("financial")
        # Redact card spans on the working redacted string
        for start, end in reversed(find_card_spans(redacted)):
            redacted = redacted[:start] + "[REDACTED:financial]" + redacted[end:]

    return {
        "findings": findings,
        "blocked_categories": sorted(blocked),
        "safe_for_egress": len(blocked) == 0,
        "redacted_text": redacted,
    }


def redact_text(payload: str) -> dict[str, Any]:
    """Strip secrets and private identifiers without persisting raw content."""
    text = payload
    categories: list[str] = []
    for _rt_cat, _pf_cat, tok, pattern in SECRET_RULES:
        if pattern.search(text):
            categories.append(tok.lower())
            text = pattern.sub(f"[{tok}_REDACTED]", text)
    card_spans = find_card_spans(text)
    if card_spans:
        categories.append("card")
        for start, end in reversed(card_spans):
            text = text[:start] + "[CARD_REDACTED]" + text[end:]
    if _EMAIL_RE.search(text):
        categories.append("email")
        text = _EMAIL_RE.sub("[EMAIL_REDACTED]", text)
    minimized = re.sub(r"\s+", " ", text).strip()
    return {
        "safe_query": minimized,
        "redaction_applied": bool(categories),
        "redacted_categories": sorted(set(categories)),
        "content_fingerprint": "sha256:"
        + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16],
        "private_source_persisted": False,
    }
