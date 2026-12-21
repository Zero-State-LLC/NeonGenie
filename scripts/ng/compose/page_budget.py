"""One-page prose budget, lossless appendix compaction, and research sidecar I/O."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .constants import (
    CHAR_BUDGET,
    WORD_BUDGET,
    _RESEARCH_APPENDIX_LABEL,
    _RESEARCH_HOLD,
)
from .note_scanner import (
    _as_unverified,
    _dedupe_main,
    _drop_restated,
    _keep_main,
)

def _not_observed(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    if out.get("label") == "OBSERVED":
        out["label"] = "NOT_COMPUTABLE"
    if out.get("claim_label") == "OBSERVED":
        out["claim_label"] = "NOT_COMPUTABLE"
    return out


def _research_key(bucket: str, row: dict[str, Any]) -> str:
    if bucket == "search_hits":
        return "hit:" + str(row.get("url") or row.get("text") or "")
    if bucket == "reconcile":
        return "jev:" + str(row.get("sentence") or row.get("verdict") or "")
    return "note:" + " ".join(str(row.get("summary") or "").split())


def _merge_research_rows(
    bucket: str, *groups: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for group in groups:
        for row in group:
            if not isinstance(row, dict):
                continue
            cleaned = _not_observed(row)
            key = _research_key(bucket, cleaned)
            if key in seen:
                continue
            seen.add(key)
            out.append(cleaned)
    return out


def _research_doc(
    notes: list[dict[str, Any]],
    hits: list[dict[str, Any]],
    reconcile: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not notes and not hits and not reconcile:
        return None
    return {
        "label": _RESEARCH_APPENDIX_LABEL,
        "statement": "Unreviewed. Not labeled OBSERVED. Needs a person's review.",
        "scanner_notes": notes,
        "search_hits": hits,
        "reconcile": reconcile,
    }


def unreviewed_research(packet: dict[str, Any]) -> dict[str, Any] | None:
    """In-memory research body. `write_packet` moves it to the sidecar file."""
    doc = packet.get(_RESEARCH_HOLD)
    return doc if isinstance(doc, dict) else None


def render_research_markdown(doc: dict[str, Any]) -> str:
    """Sidecar next to the packet. Nothing in it is labeled OBSERVED."""
    lines = [
        f"# {_RESEARCH_APPENDIX_LABEL}",
        "",
        str(doc.get("statement") or "Unreviewed. Not labeled OBSERVED. Needs a person's review."),
        "",
    ]

    def section(title: str, rows: list[dict[str, Any]]) -> None:
        lines.append(f"## {title}")
        lines.append("")
        if not rows:
            lines.append("(none)")
            lines.append("")
            return
        for row in rows:
            summary = str(row.get("summary") or row.get("sentence") or row.get("text") or "").strip()
            url = str(row.get("url") or "").strip()
            if url and summary:
                lines.append(f"- {url}")
                lines.append(f"  {summary}")
            elif url:
                lines.append(f"- {url}")
            elif summary:
                lines.append(f"- {summary}")
        lines.append("")

    section("Scanner notes", list(doc.get("scanner_notes") or []))
    section("Search hits", list(doc.get("search_hits") or []))
    section("Reconcile", list(doc.get("reconcile") or []))
    return "\n".join(lines).rstrip() + "\n"


def research_sidecar_path(packet_path: Path) -> Path:
    return Path(str(packet_path) + ".research.md")


def write_packet(path: Path, packet: dict[str, Any]) -> dict[str, Any]:
    """Write the packet JSON. Research body goes to `<packet>.research.md`."""
    out = dict(packet)
    doc = out.pop(_RESEARCH_HOLD, None)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(doc, dict) and (
        doc.get("scanner_notes") or doc.get("search_hits") or doc.get("reconcile")
    ):
        side = research_sidecar_path(path)
        side.write_text(render_research_markdown(doc), encoding="utf-8")
        out["research_sidecar"] = side.name
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return out


def prose_main(packet: dict[str, Any]) -> str:
    """Decision prose that must fit one page. Appendix bodies are excluded."""
    lines: list[str] = []

    def add(value: Any) -> None:
        if isinstance(value, str) and value.strip():
            lines.append(value.strip())

    for key in (
        "opportunity_thesis",
        "completion_proof",
        "service_first_wedge",
        "affected_user",
        "economic_buyer",
        "jtbd",
        "transition_market",
        "coordination_gap",
    ):
        add(packet.get(key))
    validation = packet.get("validation_path")
    if isinstance(validation, list):
        for step in validation:
            add(step)
    buyer = packet.get("buyer_map")
    if isinstance(buyer, dict):
        for key in ("economic_buyer", "beneficiary"):
            if isinstance(buyer.get(key), str):
                lines.append(f"{key}: {buyer[key]}")
    pricing = packet.get("pricing_model")
    if isinstance(pricing, dict):
        add(pricing.get("assumptions"))
        add(pricing.get("shape"))
    risks = packet.get("risks")
    if isinstance(risks, list):
        for risk in risks:
            add(risk)
    distribution = packet.get("distribution")
    if isinstance(distribution, str):
        add(distribution)
    elif isinstance(distribution, dict):
        for value in distribution.values():
            add(value)
    handoff = packet.get("build_handoff")
    if isinstance(handoff, dict):
        add(handoff.get("summary"))
        steps = handoff.get("steps")
        if isinstance(steps, list):
            for step in steps:
                add(step)
        first = handoff.get("first_commit")
        if isinstance(first, dict):
            touch = first.get("touch")
            if isinstance(touch, list):
                for item in touch:
                    add(item)
            add(first.get("done_when"))
            add(first.get("test_to_write"))
            add(first.get("owner_role"))
    elif isinstance(handoff, str):
        add(handoff)
    cheapest = packet.get("cheapest_test")
    if isinstance(cheapest, dict):
        lines.append(
            f"{cheapest.get('action')} threshold {cheapest.get('comparison')} "
            f"{cheapest.get('threshold')} by {cheapest.get('check_date')}"
        )
    kills = packet.get("kill_criteria")
    if isinstance(kills, list):
        for item in kills:
            if isinstance(item, str):
                add(item)
            elif isinstance(item, dict):
                lines.append(
                    f"{item.get('metric')} {item.get('comparison')} {item.get('threshold')} "
                    f"by {item.get('check_date')} from {item.get('data_source')}"
                )
    contradictions = packet.get("input_contradictions")
    if isinstance(contradictions, dict):
        for finding in contradictions.get("findings") or []:
            if isinstance(finding, dict):
                add(finding.get("summary"))
    return "\n".join(lines)


def _appendix_words(appendix: dict[str, Any]) -> int:
    chunks: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, str):
            chunks.append(node)
        elif isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(appendix)
    text = "\n".join(chunks)
    return len(text.split()) if text.strip() else 0


def apply_page_budget(packet: dict[str, Any]) -> dict[str, Any]:
    """Move evidence bodies into the appendix whole. Never slice strings."""
    out = dict(packet)
    appendix = dict(out.get("appendix") or {})
    research = dict(out.get("research") or {})
    claims = research.get("observed_claims") or []
    appendix_claims = [
        dict(claim)
        for claim in (appendix.get("research_claims") or [])
        if isinstance(claim, dict)
    ]
    known = {claim.get("claim_id") for claim in appendix_claims}
    slim_claims: list[dict[str, Any]] = []
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        text = claim.get("text")
        if isinstance(text, str) and text:
            full = dict(claim)
            if full.get("claim_id") not in known:
                appendix_claims.append(full)
                known.add(full.get("claim_id"))
            slim = {key: value for key, value in claim.items() if key != "text"}
            slim["text_in"] = "appendix.research_claims"
            slim_claims.append(slim)
        else:
            slim_claims.append(dict(claim))
    research["observed_claims"] = slim_claims
    out["research"] = research

    contradictions = dict(out.get("input_contradictions") or {})
    evidence_rows = [
        dict(row)
        for row in (appendix.get("contradiction_evidence") or [])
        if isinstance(row, dict)
    ]
    known_findings = {row.get("finding_id") for row in evidence_rows}
    slim_findings: list[dict[str, Any]] = []
    relocated: list[dict[str, Any]] = []
    if contradictions:
        for finding in contradictions.get("findings") or []:
            if not isinstance(finding, dict):
                continue
            if not _keep_main(finding):
                relocated.append(_as_unverified(finding))
                continue
            evidence = finding.get("evidence")
            if isinstance(evidence, str) and evidence:
                if finding.get("finding_id") not in known_findings:
                    evidence_rows.append(
                        {
                            "finding_id": finding.get("finding_id"),
                            "evidence": evidence,
                        }
                    )
                    known_findings.add(finding.get("finding_id"))
                slim_findings.append(
                    {key: value for key, value in finding.items() if key != "evidence"}
                )
            else:
                slim_findings.append(dict(finding))
        contradictions["findings"] = _dedupe_main(_drop_restated(slim_findings))
        relocated.extend(
            dict(row)
            for row in (contradictions.get("unverified_notes") or [])
            if isinstance(row, dict)
        )
        contradictions.pop("unverified_notes", None)
        out["input_contradictions"] = contradictions

    hits: list[dict[str, Any]] = []
    reconcile_rows: list[dict[str, Any]] = []
    if isinstance(research, dict):
        hits = [
            dict(row)
            for row in (research.get("unverified_hits") or [])
            if isinstance(row, dict)
        ]
        reconcile = research.get("reconcile")
        if isinstance(reconcile, dict):
            reconcile_rows = [
                dict(row)
                for row in (reconcile.get("items") or [])
                if isinstance(row, dict)
            ]
    prior_doc = out.get(_RESEARCH_HOLD) if isinstance(out.get(_RESEARCH_HOLD), dict) else {}
    old_doc = appendix.get("research_unreviewed")
    if not isinstance(old_doc, dict):
        old_doc = {}
    notes_out = _merge_research_rows(
        "scanner_notes",
        list(prior_doc.get("scanner_notes") or []),
        list(old_doc.get("scanner_notes") or []),
        relocated,
    )
    hits_out = _merge_research_rows(
        "search_hits",
        list(prior_doc.get("search_hits") or []),
        list(old_doc.get("search_hits") or []),
        hits,
    )
    reconcile_out = _merge_research_rows(
        "reconcile",
        list(prior_doc.get("reconcile") or []),
        list(old_doc.get("reconcile") or []),
        reconcile_rows,
    )
    appendix.pop("research_unreviewed", None)
    appendix.pop("unverified_scanner_notes", None)
    appendix.pop("search_hits_not_used", None)
    appendix.pop("fact_reconcile", None)
    research.pop("unverified_hits", None)
    research.pop("reconcile", None)
    out["research"] = research
    doc = _research_doc(notes_out, hits_out, reconcile_out)
    if doc is not None:
        out[_RESEARCH_HOLD] = doc
        out["research_sidecar"] = "<packet>.research.md"
    else:
        out.pop(_RESEARCH_HOLD, None)

    appendix["research_claims"] = appendix_claims
    appendix["contradiction_evidence"] = evidence_rows
    out["appendix"] = appendix

    prose = prose_main(out)
    words = len(prose.split()) if prose.strip() else 0
    chars = len(prose)
    out["page_budget"] = {
        "word_budget": WORD_BUDGET,
        "char_budget": CHAR_BUDGET,
        "main_word_count": words,
        "main_char_count": chars,
        "appendix_word_count": _appendix_words(appendix),
        "fits_one_page": words <= WORD_BUDGET and chars <= CHAR_BUDGET,
        "truncated": False,
    }
    return out
