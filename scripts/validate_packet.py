#!/usr/bin/env python3
"""Validate a JSON packet against a Neon Genie schema (stdlib only).

Supports a practical JSON Schema subset:
  - type (object/array/string/number/integer/boolean/null)
  - required
  - properties (recursive)
  - items (for arrays)
  - enum
  - minLength / minItems (when present)

Usage:
  python scripts/validate_packet.py --packet path.json --type opportunity
  python scripts/validate_packet.py --packet path.json --schema schemas/opportunity-packet.schema.json
  python scripts/validate_packet.py --packet path.json --type receipt --strict-authority
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import packet_compose  # noqa: E402
import paths as ng_paths  # noqa: E402
from ng.io_utils import semver_ge as _schema_version_ge  # noqa: E402
from ng.schema_validator import type_matches, type_name, validate_schema  # noqa: E402

PACKET_TYPE_TO_SCHEMA = {
    "opportunity": "opportunity-packet.schema.json",
    "product": "product-packet.schema.json",
    "fragmentation": "fragmentation-packet.schema.json",
    "zero_option": "zero-option-packet.schema.json",
    "zero-option": "zero-option-packet.schema.json",
    "agentic": "agentic-service-graph.schema.json",
    "agentic_service": "agentic-service-graph.schema.json",
    "commercial": "commercial-simulation.schema.json",
    "evidence": "evidence-intelligence-packet.schema.json",
    "evidence_intelligence": "evidence-intelligence-packet.schema.json",
    "memetic": "memetic-pressure-packet.schema.json",
    "audit": "audit-delivery-packet.schema.json",
    "audit_delivery": "audit-delivery-packet.schema.json",
    "wayfinder": "wayfinder-execution-packet.schema.json",
    "capital_sprint": "capital-sprint-packet.schema.json",
    "capital-sprint": "capital-sprint-packet.schema.json",
    "receipt": "run-receipt.schema.json",
    "run_receipt": "run-receipt.schema.json",
    "envelope": "run-envelope.schema.json",
    "privacy": "privacy-context.schema.json",
    "privacy_context": "privacy-context.schema.json",
}


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"FAIL: cannot read JSON {path}: {exc}") from exc


def authority_checks(instance: Any) -> list[str]:
    """Extra advisory guards when --strict-authority is set."""
    errors: list[str] = []
    if not isinstance(instance, dict):
        return errors
    if instance.get("grants_execution") is True:
        errors.append("authority: grants_execution must not be true")
    if instance.get("authority") in {"execute", "execution", "spend", "publish"}:
        errors.append(f"authority: forbidden authority value {instance.get('authority')!r}")
    auth = instance.get("authority")
    if isinstance(auth, dict):
        for k in ("execution", "spending", "publishing"):
            if auth.get(k) is True:
                errors.append(f"authority.{k} must not be true in advisory packets")
    return errors


# Required privacy provenance on SEALED receipts (privacy-runtime / #17 shape)
PRIVACY_RECEIPT_KEYS = (
    "privacy_mode",
    "external_actions",
    "artifact_paths",
    "telemetry_status",
    "retention_statement",
    "privacy_warnings",
    "deletion_instructions",
)

_LOCAL_MODES = frozenset({"LOCAL_ONLY", "local_only"})


def _action_sent(act: dict) -> bool:
    """True when an external_action records a successful outbound send."""
    if act.get("sent") is True:
        return True
    # privacy_runtime uses decision + may omit sent
    dec = str(act.get("decision") or "").upper()
    if dec in {"ALLOW", "REDACT_THEN_ALLOW"} and act.get("recorded_at"):
        return True
    return False


def check_privacy_rules(data: dict[str, Any], packet_type: str) -> list[str]:
    """Privacy gates NG-PRIV-001..005 for receipt and envelope packets."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return errors

    key = (packet_type or "").strip().lower().replace(" ", "_")
    if key in {"receipt", "run_receipt"}:
        tel = data.get("telemetry_status")
        if tel is not None and str(tel).lower() not in {"disabled"}:
            errors.append("NG-PRIV-002: telemetry_status must be 'disabled'")

        # Gate Y: SEALED receipts require privacy provenance (NG-PRIV-005)
        status = data.get("status")
        if isinstance(status, str) and status.upper() == "SEALED":
            for field in PRIVACY_RECEIPT_KEYS:
                if field not in data:
                    errors.append(
                        f"NG-PRIV-005: SEALED receipt missing required privacy field: {field}"
                    )
            if "privacy" not in data and "privacy_mode" not in data:
                errors.append("NG-PRIV-005: SEALED receipt missing privacy context")

        # Gate T: no successful external send under local_only / research disabled
        rp = data.get("research_policy") if isinstance(data.get("research_policy"), dict) else {}
        priv = data.get("privacy") if isinstance(data.get("privacy"), dict) else {}
        egress = priv.get("egress") if isinstance(priv.get("egress"), dict) else {}
        mode = data.get("privacy_mode") or priv.get("mode")
        offline_or_disabled = (
            mode in _LOCAL_MODES
            or rp.get("enabled") is False
            or rp.get("offline") is True
            or egress.get("allowed") is False
        )
        if offline_or_disabled:
            for i, act in enumerate(data.get("external_actions") or []):
                if isinstance(act, dict) and _action_sent(act):
                    errors.append(
                        f"NG-PRIV-003: external_actions[{i}] recorded send under local/offline mode"
                    )
    if key in {"envelope"}:
        priv = data.get("privacy") or {}
        # Envelope may nest privacy-context (#17) or summary object
        if isinstance(priv, dict):
            tel = priv.get("telemetry_status") or priv.get("telemetry")
            if tel is not None and str(tel).lower() not in {"disabled"}:
                errors.append("NG-PRIV-001: privacy telemetry must be 'disabled'")
        if data.get("telemetry_status") not in (None, "disabled"):
            errors.append("NG-PRIV-001: telemetry_status must be 'disabled'")
        # Require privacy block when present on envelopes that include privacy_mode top-level
        if data.get("privacy_mode") in _LOCAL_MODES or (
            isinstance(priv, dict) and priv.get("mode") in _LOCAL_MODES
        ):
            # if top-level external_actions exist with sent, fail
            for i, act in enumerate(data.get("external_actions") or []):
                if isinstance(act, dict) and _action_sent(act):
                    errors.append(
                        f"NG-PRIV-003: envelope external_actions[{i}] send under local_only"
                    )
    return errors


# Unit-econ keys that cannot be OBSERVED without evidence_refs (Gate B / NG-COMM-001).
_UNIT_ECON_KEYS = frozenset(
    {
        "cac",
        "ltv",
        "cac_usd",
        "ltv_usd",
        "customer_acquisition_cost",
        "lifetime_value",
    }
)


def _claim_label_of(obj: dict[str, Any]) -> str:
    raw = obj.get("claim_label") or obj.get("label")
    return str(raw).upper() if raw is not None else ""


def _evidence_refs_of(obj: dict[str, Any]) -> list[Any]:
    refs = obj.get("evidence_refs")
    return refs if isinstance(refs, list) else []


def _walk_unit_econ(node: Any, path: str, errors: list[str]) -> None:
    if isinstance(node, list):
        for i, item in enumerate(node):
            _walk_unit_econ(item, f"{path}[{i}]", errors)
        return
    if not isinstance(node, dict):
        return
    label = _claim_label_of(node)
    refs = _evidence_refs_of(node)
    for key, value in node.items():
        if key.lower() in _UNIT_ECON_KEYS:
            nested_label = label
            nested_refs = refs
            if isinstance(value, dict):
                nested_label = _claim_label_of(value) or nested_label
                nested_refs = _evidence_refs_of(value) or nested_refs
            if nested_label == "OBSERVED" and not nested_refs:
                errors.append(
                    f"NG-COMM-001: {path}.{key} labeled OBSERVED without evidence_refs"
                )
        if key in {"cac", "ltv"} or isinstance(value, (dict, list)):
            _walk_unit_econ(value, f"{path}.{key}", errors)


def check_commercial_rules(data: dict[str, Any], packet_type: str) -> list[str]:
    """Refuse invented CAC/LTV as OBSERVED when the packet is commercial."""
    key = (packet_type or "").strip().lower().replace(" ", "_")
    if key not in {"commercial"}:
        return []
    if not isinstance(data, dict):
        return []
    errors: list[str] = []
    _walk_unit_econ(data, "$", errors)
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Neon Genie packet JSON")
    parser.add_argument("--packet", required=True, type=Path, help="Path to packet JSON")
    parser.add_argument(
        "--type",
        dest="packet_type",
        help=f"Packet type alias: {', '.join(sorted(set(PACKET_TYPE_TO_SCHEMA)))}",
    )
    parser.add_argument("--schema", type=Path, help="Explicit schema path")
    parser.add_argument(
        "--strict-authority",
        action="store_true",
        help="Fail if packet claims execution/spend/publish authority",
    )
    args = parser.parse_args(argv)

    if not args.packet.is_file():
        print(f"FAIL: packet not found: {args.packet}", file=sys.stderr)
        return 1

    if args.schema:
        schema_path = args.schema if args.schema.is_absolute() else SKILL_ROOT / args.schema
    elif args.packet_type:
        key = args.packet_type.strip().lower().replace(" ", "_")
        name = PACKET_TYPE_TO_SCHEMA.get(key)
        if not name:
            print(f"FAIL: unknown packet type: {args.packet_type}", file=sys.stderr)
            print(f"  known: {', '.join(sorted(set(PACKET_TYPE_TO_SCHEMA)))}", file=sys.stderr)
            return 1
        try:
            schema_path = ng_paths.schema_file(name)
        except FileNotFoundError as exc:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
    else:
        print("FAIL: provide --type or --schema", file=sys.stderr)
        return 1

    # Allow --schema schemas/foo.json even on hub layout (references/schemas/)
    if args.schema and not schema_path.is_file():
        alt = str(args.schema).replace("\\", "/")
        if alt.startswith("schemas/"):
            try:
                schema_path = ng_paths.schema_file(Path(alt).name)
            except FileNotFoundError:
                pass

    if not schema_path.is_file():
        print(f"FAIL: schema not found: {schema_path}", file=sys.stderr)
        return 1

    packet = load_json(args.packet)
    schema = load_json(schema_path)
    if not isinstance(schema, dict):
        print("FAIL: schema root must be an object", file=sys.stderr)
        return 1

    errors = validate_schema(packet, schema, schema_dir=schema_path.parent)
    if args.strict_authority:
        errors.extend(authority_checks(packet))

    # Privacy gates (NG-PRIV-001..004) for receipt/envelope when type is known
    if args.packet_type and isinstance(packet, dict):
        errors.extend(check_privacy_rules(packet, args.packet_type))
        errors.extend(check_commercial_rules(packet, args.packet_type))
        errors.extend(packet_compose.packaging_errors(packet, args.packet_type))
    elif not args.packet_type and isinstance(packet, dict):
        # Infer from schema filename when --schema was used alone
        name = schema_path.name.lower()
        if name in {"run-receipt.schema.json"}:
            errors.extend(check_privacy_rules(packet, "receipt"))
        elif name in {"run-envelope.schema.json"}:
            errors.extend(check_privacy_rules(packet, "envelope"))
        elif name in {"commercial-simulation.schema.json"}:
            errors.extend(check_commercial_rules(packet, "commercial"))
            errors.extend(packet_compose.packaging_errors(packet, "commercial"))
        elif name in {"opportunity-packet.schema.json"}:
            errors.extend(packet_compose.packaging_errors(packet, "opportunity"))

    if errors:
        print(f"FAIL: {args.packet} vs {schema_path.name}", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print(f"PASS: packet validates against {schema_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
