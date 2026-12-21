#!/usr/bin/env python3
"""Compose a validated schema 1.3.0 Neon Genie packet workspace from real notes.

Offline by default, strictly advisory_only (grants_execution: false).
Never invents buyers, capital, revenue, or OBSERVED claims — missing private
facts are surfaced as open DataRequests.

Usage:
  python scripts/neon_genie.py do compose --notes notes.md --out out/neon-genie/my-idea
  python scripts/neon_genie.py do compose --notes notes.md --title "My Idea" --out out/neon-genie/my-idea --redact
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import build_envelope as be  # noqa: E402
import recipe_common as rc  # noqa: E402
import run_job  # noqa: E402
from ng.compose import (  # noqa: E402
    SCHEMA_VERSION,
    attach_offline,
    identity_derivation,
    write_packet,
)
from ng.gate_engine import evaluate_packet  # noqa: E402
from ng.io_utils import load_json, write_json  # noqa: E402
from ng.secrets import redact_text, scan_preflight  # noqa: E402


def _default_draft_packet(title: str, packet_type: str, check_date: str) -> dict[str, Any]:
    """Build an honest, schema-valid, non-inventing draft packet scaffold."""
    first_commit = {
        "touch": ["docs/problem-brief.md", "tests/test_smoke.py"],
        "done_when": "Minimal vertical slice demonstrates the core transition locally.",
        "test_to_write": "Verify smoke test exits 0 without external spend or side effects.",
        "owner_role": "solo_builder",
    }
    kill_criteria = [
        {
            "metric": "confirmed_prepaid_pilot_count",
            "threshold": 1,
            "comparison": "lt",
            "check_date": check_date,
            "data_source": "operator pilot ledger",
            "claim_label": "SPECULATIVE",
            "derivation": {
                **identity_derivation(1),
                "justification": "One confirmed prepaid pilot is the minimum non-zero demand test.",
            },
        }
    ]
    if packet_type == "commercial":
        return {
            "schema_id": "neon-genie/commercial-simulation",
            "schema_version": SCHEMA_VERSION,
            "title": title,
            "authority": "advisory_only",
            "grants_execution": False,
            "promotion_state": "CONCEPTUAL",
            "buyer_map": {
                "economic_buyer": "NOT_COMPUTABLE_until_declared",
                "beneficiary": "NOT_COMPUTABLE_until_declared",
                "user": "NOT_COMPUTABLE_until_declared",
                "payer": "NOT_COMPUTABLE_until_declared",
                "authorizer": "NOT_COMPUTABLE_until_declared",
                "risk_bearer": "NOT_COMPUTABLE_until_declared",
                "evidence_refs": [],
                "note": "Gate C: do not collapse buyer and beneficiary without evidence",
            },
            "pricing_model": {
                "model_type": "not_computable",
                "assumptions": "No cited public price or operator invoice supplied yet.",
                "claim_label": "NOT_COMPUTABLE",
                "evidence_refs": [],
                "firm_price": "NOT_COMPUTABLE",
            },
            "cost_scenarios": {
                "conservative": "NOT_COMPUTABLE",
                "balanced": "NOT_COMPUTABLE",
                "aggressive": "NOT_COMPUTABLE",
            },
            "revenue_scenarios": {
                "conservative": "NOT_COMPUTABLE",
                "balanced": "NOT_COMPUTABLE",
                "aggressive": "NOT_COMPUTABLE",
            },
            "distribution": {
                "primary": "NOT_COMPUTABLE_until_declared",
                "claim_label": "NOT_COMPUTABLE",
            },
            "risks": [
                "buyer/beneficiary conflation",
                "unverified willingness to pay",
            ],
            "kill_criteria": kill_criteria,
            "build_handoff": {"first_commit": first_commit},
        }

    return {
        "schema_id": "neon-genie/opportunity-packet",
        "schema_version": SCHEMA_VERSION,
        "title": title,
        "authority": "advisory_only",
        "grants_execution": False,
        "logic_label": "effectual",
        "promotion_state": "CONCEPTUAL",
        "blocked_transition": {
            "from": f"unreconciled operator notes for {title}",
            "to": "verified problem boundary and externally testable first step",
        },
        "outcome_model": {
            "success": "operator resolves open DataRequests and validates one real transition",
            "failure": "build from unverified assumptions or invented buyers",
        },
        "system_topology": {
            "actors": ["operator"],
            "systems": ["operator notes"],
        },
        "opportunity_thesis": (
            f"Draft opportunity packet for '{title}' composed from operator notes. "
            "No buyer, capital, or market price invented; resolve open DataRequests before promotion."
        ),
        "affected_user": "NOT_COMPUTABLE_until_declared",
        "economic_buyer": "NOT_COMPUTABLE_until_declared",
        "validation_path": [
            "review input_contradictions findings",
            "answer open DataRequests with private facts",
            "run cheapest externally checkable test",
        ],
        "completion_proof": (
            "Operator resolves open DataRequests, reconciles any input contradictions, "
            "and re-runs `do gate` with zero blocking findings."
        ),
        "scorecard": {
            "evidence_density": 0.25,
            "outcome_clarity": 0.5,
        },
        "kill_criteria": kill_criteria,
        "build_handoff": {"first_commit": first_commit},
        "data_requests": [
            {
                "field": "target_buyer_and_budget",
                "why_decision_critical": "Required to separate affected user from paying buyer before TESTABLE.",
                "sensitivity": "private",
                "suggested_source": "operator customer interviews or prior invoices",
                "blocks_promotion": True,
                "status": "open",
            }
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compose a validated schema 1.3.0 Neon Genie workspace from notes"
    )
    parser.add_argument("--notes", required=True, type=Path, help="Operator markdown/text notes")
    parser.add_argument("--out", required=True, type=Path, help="Output workspace directory")
    parser.add_argument("--title", default=None, help="Packet title (defaults to notes filename)")
    parser.add_argument(
        "--type",
        dest="packet_type",
        choices=["opportunity", "commercial"],
        default="opportunity",
        help="Packet type to compose (default: opportunity)",
    )
    parser.add_argument("--brief", type=Path, default=None, help="Optional brief YAML for routing & privacy")
    parser.add_argument("--packet", type=Path, default=None, help="Optional draft packet JSON to enrich")
    parser.add_argument(
        "--check-date",
        default="2027-01-31",
        help="ISO date (YYYY-MM-DD) for default kill criterion when drafting",
    )
    parser.add_argument(
        "--redact",
        action="store_true",
        help="Redact secret-like patterns in notes instead of failing closed",
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        default=None,
        help="Optional local learning-ledger.jsonl for advisory failure-mode warnings",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = parser.parse_args(argv)

    if not args.notes.is_file():
        print(f"FAIL: notes file not found: {args.notes}", file=sys.stderr)
        return 1

    notes_text = args.notes.read_text(encoding="utf-8")
    pf = scan_preflight(notes_text)
    if not pf["safe_for_egress"]:
        if not args.redact:
            print(
                f"FAIL: NG-PRIV-006: notes contain secret-like material "
                f"({', '.join(pf['blocked_categories'])}); remove secrets or pass --redact",
                file=sys.stderr,
            )
            return 2
        notes_text = redact_text(notes_text)["safe_query"]

    out = args.out if args.out.is_absolute() else SKILL_ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)

    title = args.title or args.notes.stem.replace("-", " ").replace("_", " ").strip().title()
    if args.packet is not None:
        if not args.packet.is_file():
            print(f"FAIL: draft packet not found: {args.packet}", file=sys.stderr)
            return 1
        base = load_json(args.packet)
    else:
        base = _default_draft_packet(title, args.packet_type, args.check_date)

    schema_id = (
        "neon-genie/opportunity-packet"
        if args.packet_type == "opportunity"
        else "neon-genie/commercial-simulation"
    )
    bh = base.get("build_handoff") if isinstance(base.get("build_handoff"), dict) else {}
    handoff = bh if "first_commit" in bh else {"first_commit": bh}
    composed = attach_offline(
        base,
        notes=notes_text,
        schema_id=schema_id,
        handoff=handoff,
        kill_criteria=list(base.get("kill_criteria") or []),
        include_fixture_replay=False,
    )
    packet_name = f"{args.packet_type}.packet.json"
    packet_path = out / packet_name
    written = write_packet(packet_path, composed)

    profiles = ["core", "privacy", "opportunity_mining" if args.packet_type == "opportunity" else "commercial"]
    gate_report = evaluate_packet(
        written,
        packet_type=args.packet_type,
        strict_authority=True,
        ledger_path=args.ledger,
        profiles=profiles,
    )
    write_json(out / "gate-report.json", gate_report)
    route = {"selected": profiles, "source": "compose"}
    write_json(out / "profile-route.json", route)

    receipt_path = out / "run-receipt.json"
    brief_path = args.brief if (args.brief is None or args.brief.is_absolute()) else SKILL_ROOT / args.brief
    rc.build_receipt(
        receipt_path,
        profiles,
        status="PROPOSED",
        promotion_state=str(written.get("promotion_state") or "CONCEPTUAL"),
        packets=[packet_path],
        brief=brief_path,
    )
    env_path = be.write_envelope(
        out,
        recipe=None,
        brief=brief_path,
        route=route,
        request_summary=f"compose:{args.notes.name}",
    )
    run_job.write_hermes_next(out, profiles=profiles, recipe=None)

    summary = {
        "ok": gate_report["ok"],
        "out": str(out),
        "packet": str(packet_path),
        "research_sidecar": written.get("research_sidecar"),
        "envelope": str(env_path),
        "contradictions_main": len((written.get("input_contradictions") or {}).get("findings") or []),
        "page_words": (written.get("page_budget") or {}).get("main_word_count"),
        "gate_ok": gate_report["ok"],
        "failed_gates": gate_report["failed_gates"],
        "learning_warning_count": gate_report.get("learning_warning_count", 0),
        "learning_warnings": gate_report.get("learning_warnings", []),
        "authority": "advisory_only",
        "grants_execution": False,
    }

    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        status_word = "PASS" if gate_report["ok"] else "WARN"
        print(f"{status_word}: composed {args.packet_type} packet workspace")
        print(f"  out: {out}")
        print(f"  packet: {packet_path.name} (words={summary['page_words']}, findings={summary['contradictions_main']})")
        if summary["research_sidecar"]:
            print(f"  sidecar: {summary['research_sidecar']}")
        print(f"  gates: {'all passed' if gate_report['ok'] else ', '.join(gate_report['failed_gates'])}")
        print(f"  envelope: {env_path.name}")

    return 0 if gate_report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
