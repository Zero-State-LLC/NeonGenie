#!/usr/bin/env python3
"""Run the unified fail-closed Gate Engine on any Neon Genie packet/receipt/envelope.

Usage:
  python scripts/neon_genie.py do gate --packet path.json --type opportunity
  python scripts/neon_genie.py do gate --packet path.json --type receipt --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ng.gate_engine import evaluate_packet  # noqa: E402
from ng.io_utils import load_json  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run Neon Genie unified fail-closed gate audit on a packet JSON"
    )
    parser.add_argument("--packet", required=True, type=Path, help="Path to packet JSON")
    parser.add_argument("--type", dest="packet_type", default=None, help="Packet type alias")
    parser.add_argument("--schema", type=Path, default=None, help="Explicit schema path")
    parser.add_argument(
        "--no-strict-authority",
        action="store_true",
        help="Skip strict authority check (not recommended)",
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        default=None,
        help="Optional local learning-ledger.jsonl for advisory failure-mode warnings",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON gate report")
    args = parser.parse_args(argv)

    if not args.packet.is_file():
        print(f"FAIL: packet not found: {args.packet}", file=sys.stderr)
        return 1

    try:
        data = load_json(args.packet)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"FAIL: cannot read JSON {args.packet}: {exc}", file=sys.stderr)
        return 1

    if not isinstance(data, dict):
        print("FAIL: packet root must be a JSON object", file=sys.stderr)
        return 1

    try:
        report = evaluate_packet(
            data,
            packet_type=args.packet_type,
            schema_path=args.schema,
            strict_authority=not args.no_strict_authority,
            ledger_path=args.ledger,
        )
    except (ValueError, FileNotFoundError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        if report["ok"]:
            print(
                f"PASS: gate audit ({report['packet_type']} vs {report['schema']}, "
                f"{len(report['checks_run'])} checks)"
            )
            for warn in report.get("learning_warnings") or []:
                print(
                    f"  ADVISORY [{warn.get('observation_class')}/{warn.get('entry_id')}]: "
                    f"{warn.get('summary')}"
                )
        else:
            print(
                f"FAIL: gate audit ({report['packet_type']} vs {report['schema']}, "
                f"failed gates: {', '.join(report['failed_gates'])})",
                file=sys.stderr,
            )
            for item in report["findings"]:
                print(
                    f"  - [{item['gate']}/{item['code']}] {item['message']}",
                    file=sys.stderr,
                )

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
