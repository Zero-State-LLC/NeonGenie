"""Read-only learning-ledger advisory feedback loop (PROPOSED only, never canon).

Reads an operator-selected ``learning-ledger.jsonl`` and surfaces relevant past
failure modes (buyer failures, distribution failures, brittle integrations,
anti-capture failures, failed proofs) as non-blocking advisory warnings when
auditing or composing a new packet.

Invariants (ADR 0001, ADR 0005):
  - Strictly read-only on the ledger; never auto-applies to SKILL.md or canon.
  - Warnings never fabricate OBSERVED claims and never override mandatory gates.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

CAUTION_CLASSES = frozenset(
    {
        "failed_opportunity",
        "brittle_integration",
        "buyer_failure",
        "distribution_failure",
        "anti_capture_failure",
        "proof_failed",
        "false_route",
        "false_gate",
    }
)

_TYPE_TO_PROFILES: dict[str, set[str]] = {
    "opportunity": {"opportunity_mining", "commercial", "zero_option"},
    "commercial": {"commercial", "opportunity_mining"},
    "product": {"product_architecture", "wayfinder_handoff"},
    "fragmentation": {"fragmentation", "product_architecture"},
    "zero_option": {"zero_option", "opportunity_mining"},
    "agentic": {"agentic_services", "product_architecture"},
    "memetic": {"memetic"},
    "evidence": {"evidence_intelligence"},
    "audit": {"audit_delivery"},
    "capital_sprint": {"capital_sprint", "commercial"},
}

_STOPWORDS = frozenset(
    "the a an to of in for on with and or is are was were be been by from at as "
    "that this it its not no into out over under after before without within about "
    "your our their we you they has have had will would should could can may must "
    "operator packet notes draft test check run proof".split()
)


def _meaningful_tokens(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z][a-z0-9_-]{2,}", text.lower())
        if tok not in _STOPWORDS and len(tok) >= 4
    }


def load_ledger(path: Path) -> list[dict[str, Any]]:
    """Read valid JSONL entries from ``path`` (returns empty list if missing)."""
    if not path.is_file():
        return []
    entries: list[dict[str, Any]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            entries.append(obj)
    return entries


def match_learning_warnings(
    packet: dict[str, Any],
    entries: list[dict[str, Any]],
    *,
    packet_type: str = "",
    profiles: list[str] | None = None,
    min_term_overlap: int = 2,
    max_warnings: int = 8,
) -> list[dict[str, Any]]:
    """Surface relevant past failure lessons as non-blocking PROPOSED warnings."""
    if not entries:
        return []
    packet_blob = json.dumps(packet, ensure_ascii=False)
    packet_tokens = _meaningful_tokens(packet_blob)
    active_profiles = set(profiles or [])
    if packet_type:
        active_profiles.update(_TYPE_TO_PROFILES.get(packet_type.lower().replace("-", "_"), set()))

    scored: list[tuple[int, dict[str, Any]]] = []
    for entry in entries:
        obs_class = str(entry.get("observation_class") or "").strip().lower()
        if obs_class not in CAUTION_CLASSES:
            continue
        if entry.get("canon_status") not in {None, "PROPOSED", "OBSERVATION"}:
            continue
        summary = str(entry.get("summary") or "").strip()
        if not summary:
            continue

        entry_tokens = _meaningful_tokens(summary)
        overlap = sorted(packet_tokens & entry_tokens)
        entry_profiles = set(entry.get("related_profiles") or [])
        shared_profiles = sorted(active_profiles & entry_profiles)

        score = len(overlap) * 2 + len(shared_profiles)
        if len(overlap) < min_term_overlap and not (shared_profiles and len(overlap) >= 1):
            continue

        scored.append(
            (
                score,
                {
                    "entry_id": entry.get("entry_id"),
                    "run_id": entry.get("run_id"),
                    "observed_at": entry.get("observed_at"),
                    "observation_class": obs_class,
                    "matched_terms": overlap[:6],
                    "shared_profiles": shared_profiles,
                    "summary": summary,
                    "canon_status": "PROPOSED",
                    "auto_apply_forbidden": True,
                    "advisory_note": (
                        f"Prior {obs_class} observation matches this packet — verify mitigation "
                        "before promoting (advisory only; never auto-applied)."
                    ),
                },
            )
        )

    scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("entry_id") or "")))
    return [row for _, row in scored[:max_warnings]]
