"""Unified deterministic fail-closed Gate Engine for Neon Genie packets.

Combines JSON Schema validation, advisory authority boundaries (ADR 0001),
privacy provenance & secret-leak checks (ADR 0006), commercial unit-econ
provenance, packaging/bake-off rules, and epistemic promotion gates into one
inspectable verdict. Stdlib Python 3 only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parents[1]
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import paths as ng_paths  # noqa: E402
import validate_packet as vp  # noqa: E402
from ng.compose.validators import packaging_errors  # noqa: E402
from ng.learning_memory import load_ledger, match_learning_warnings  # noqa: E402
from ng.schema_validator import validate_schema  # noqa: E402
from ng.secrets import scan_preflight  # noqa: E402

_PROMOTION_ORDER = {
    "RAW_SIGNAL": 0,
    "MAPPED": 1,
    "CONCEPTUAL": 2,
    "TESTABLE": 3,
    "SERVICE_FIRST": 4,
    "SERVICE_PROVEN": 5,
    "SPEC_COMPLETE": 6,
    "WAYFINDER_READY": 7,
    "BUILD_READY": 8,
    "CANON_CANDIDATE": 9,
}

_SCHEMA_TO_TYPE = {
    "opportunity-packet.schema.json": "opportunity",
    "product-packet.schema.json": "product",
    "fragmentation-packet.schema.json": "fragmentation",
    "zero-option-packet.schema.json": "zero_option",
    "agentic-service-graph.schema.json": "agentic",
    "commercial-simulation.schema.json": "commercial",
    "evidence-intelligence-packet.schema.json": "evidence",
    "memetic-pressure-packet.schema.json": "memetic",
    "audit-delivery-packet.schema.json": "audit",
    "wayfinder-execution-packet.schema.json": "wayfinder",
    "capital-sprint-packet.schema.json": "capital_sprint",
    "run-receipt.schema.json": "receipt",
    "run-envelope.schema.json": "envelope",
    "privacy-context.schema.json": "privacy",
}


def resolve_schema_and_type(
    packet_type: str | None = None,
    schema_path: Path | None = None,
) -> tuple[Path, str]:
    """Resolve canonical schema path and normalized packet type."""
    if schema_path is not None:
        resolved = schema_path if schema_path.is_absolute() else ng_paths.SKILL_ROOT / schema_path
        if not resolved.is_file():
            alt = str(schema_path).replace("\\", "/")
            if alt.startswith("schemas/"):
                resolved = ng_paths.schema_file(Path(alt).name)
        inferred = packet_type or _SCHEMA_TO_TYPE.get(resolved.name.lower(), "unknown")
        return resolved, inferred.strip().lower().replace("-", "_").replace(" ", "_")

    if not packet_type:
        raise ValueError("provide packet_type or schema_path")
    key = packet_type.strip().lower().replace(" ", "_")
    name = vp.PACKET_TYPE_TO_SCHEMA.get(key)
    if not name:
        raise ValueError(f"unknown packet type: {packet_type!r}")
    return ng_paths.schema_file(name), key.replace("-", "_")


def _epistemic_checks(data: dict[str, Any], packet_type: str) -> list[dict[str, str]]:
    """Run deterministic CLEAR epistemic checks on real packets."""
    issues: list[dict[str, str]] = []
    promo = str(data.get("promotion_state") or "").upper()
    promo_rank = _PROMOTION_ORDER.get(promo, -1)

    # Gate G / Completion proof required at TESTABLE+ for opportunity/product/zero_option
    if packet_type in {"opportunity", "product", "zero_option"} and promo_rank >= 3:
        proof = data.get("completion_proof")
        if not proof or (isinstance(proof, str) and not proof.strip()):
            issues.append(
                {
                    "gate": "G",
                    "code": "NG-EPISTEMIC-001",
                    "message": f"{promo} packet requires non-empty completion_proof",
                }
            )

    # Gate LEDGER: unresolved Contradict/Invalidate blocks >= TESTABLE
    ledger = data.get("evidence_ledger")
    if isinstance(ledger, dict) and promo_rank >= 3:
        for idx, edge in enumerate(ledger.get("relations") or ledger.get("edges") or []):
            if not isinstance(edge, dict):
                continue
            rel = str(edge.get("relation") or edge.get("type") or "").strip().lower()
            status = str(edge.get("status") or "open").strip().lower()
            if rel in {"contradict", "invalidate"} and status not in {"resolved", "waived", "closed"}:
                issues.append(
                    {
                        "gate": "LEDGER",
                        "code": "NG-LEDGER-001",
                        "message": f"evidence_ledger edge[{idx}] has unresolved {rel} at {promo}",
                    }
                )

    # Gate STAGE: scale stage requires test evidence
    stage = str(data.get("stage") or "").strip().lower()
    if stage == "scale" and promo_rank >= 3:
        if not (data.get("test_evidence") or data.get("completion_proof") or data.get("proof_path")):
            issues.append(
                {
                    "gate": "STAGE",
                    "code": "NG-STAGE-001",
                    "message": "stage='scale' requires test evidence or completion_proof",
                }
            )

    # Gate ISO: irreversible agentic graph requires validation_isolation
    if packet_type == "agentic" and data.get("irreversible") is True:
        if not data.get("validation_isolation"):
            issues.append(
                {
                    "gate": "ISO",
                    "code": "NG-ISO-001",
                    "message": "irreversible agentic graph requires validation_isolation",
                }
            )

    # Gate U (artifact secret hygiene): serialized packet must not embed raw credentials
    blob = json.dumps(data, ensure_ascii=False)
    pf = scan_preflight(blob)
    if not pf["safe_for_egress"]:
        issues.append(
            {
                "gate": "U",
                "code": "NG-PRIV-006",
                "message": f"packet contains secret-like material: {', '.join(pf['blocked_categories'])}",
            }
        )

    return issues


def evaluate_packet(
    packet: dict[str, Any],
    *,
    packet_type: str | None = None,
    schema_path: Path | None = None,
    strict_authority: bool = True,
    ledger_path: Path | None = None,
    profiles: list[str] | None = None,
) -> dict[str, Any]:
    """Run all deterministic gates on ``packet`` and return structured audit verdict."""
    resolved_schema, norm_type = resolve_schema_and_type(packet_type, schema_path)
    schema = json.loads(resolved_schema.read_text(encoding="utf-8"))

    findings: list[dict[str, str]] = []
    checks_run = [
        "schema",
        "authority",
        "privacy",
        "commercial",
        "packaging",
        "epistemic",
    ]
    learning_warnings: list[dict[str, Any]] = []
    if ledger_path is not None:
        checks_run.append("learning_memory")
        entries = load_ledger(ledger_path)
        learning_warnings = match_learning_warnings(
            packet,
            entries,
            packet_type=norm_type,
            profiles=profiles,
        )

    for err in validate_schema(packet, schema, schema_dir=resolved_schema.parent):
        findings.append({"gate": "SCHEMA", "code": "NG-SCHEMA", "message": err})

    if strict_authority:
        for err in vp.authority_checks(packet):
            findings.append({"gate": "AUTHORITY", "code": "NG-AUTH", "message": err})

    for err in vp.check_privacy_rules(packet, norm_type):
        code = err.split(":", 1)[0] if ":" in err else "NG-PRIV"
        findings.append({"gate": "PRIVACY", "code": code, "message": err})

    for err in vp.check_commercial_rules(packet, norm_type):
        code = err.split(":", 1)[0] if ":" in err else "NG-COMM"
        findings.append({"gate": "B", "code": code, "message": err})

    for err in packaging_errors(packet, norm_type):
        code = err.split(":", 1)[0] if ":" in err else "NG-PKG"
        findings.append({"gate": "PACKAGING", "code": code, "message": err})

    findings.extend(_epistemic_checks(packet, norm_type))

    failed_gates = sorted({item["gate"] for item in findings})
    return {
        "ok": len(findings) == 0,
        "packet_type": norm_type,
        "schema": resolved_schema.name,
        "promotion_state": packet.get("promotion_state"),
        "authority": "advisory_only",
        "grants_execution": False,
        "checks_run": checks_run,
        "failed_gates": failed_gates,
        "finding_count": len(findings),
        "findings": findings,
        "learning_warning_count": len(learning_warnings),
        "learning_warnings": learning_warnings,
    }
