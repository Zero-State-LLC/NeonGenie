#!/usr/bin/env python3
"""Scan operator markdown notes for contradictions, arithmetic errors, and secrets.

Deterministic, offline, advisory-only packaging CLI job (`do scan`).

Usage:
  python scripts/neon_genie.py do scan --notes path/to/notes.md
  python scripts/neon_genie.py do scan --notes path/to/notes.md --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ng.compose import scan_input_notes  # noqa: E402
from ng.secrets import scan_preflight  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scan operator notes for contradictions, arithmetic errors, and secrets"
    )
    parser.add_argument("--notes", required=True, type=Path, help="Path to markdown/text notes")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser.add_argument(
        "--fail-on-secrets",
        action="store_true",
        help="Exit non-zero (2) if secret-like patterns are found in notes",
    )
    parser.add_argument(
        "--fixture-compat",
        action="store_true",
        help="Include legacy v3.29 bake-off fixture replay (off by default)",
    )
    args = parser.parse_args(argv)

    if not args.notes.is_file():
        print(f"FAIL: notes file not found: {args.notes}", file=sys.stderr)
        return 1

    text = args.notes.read_text(encoding="utf-8")
    scan = scan_input_notes(text, include_fixture_replay=args.fixture_compat)
    privacy = scan_preflight(text)

    report = {
        "notes_path": str(args.notes),
        "scanner_mode": "fixture_compat" if args.fixture_compat else "general",
        "authority": "advisory_only",
        "grants_execution": False,
        "checked": scan["checked"],
        "finding_count": len(scan["findings"]),
        "unverified_count": len(scan["unverified_notes"]),
        "findings": scan["findings"],
        "unverified_notes": scan["unverified_notes"],
        "privacy_preflight": {
            "safe_for_egress": privacy["safe_for_egress"],
            "blocked_categories": privacy["blocked_categories"],
            "finding_count": len(privacy["findings"]),
        },
    }

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"Scan: {args.notes}")
        print(
            f"  findings: {report['finding_count']}  "
            f"unverified: {report['unverified_count']}  "
            f"egress_safe: {privacy['safe_for_egress']}"
        )
        if not privacy["safe_for_egress"]:
            print(
                f"  WARNING (privacy): blocked categories = {', '.join(privacy['blocked_categories'])}"
            )
        for row in scan["findings"]:
            print(f"  - [{row.get('finding_id')}] ({row.get('kind')}) {row.get('summary')}")
        if not scan["findings"]:
            print("  - No confirmed contradictions or arithmetic errors detected.")
        if scan["unverified_notes"]:
            print("  Unverified scanner notes (needs human review):")
            for row in scan["unverified_notes"]:
                print(f"  - [{row.get('note_id')}] {row.get('summary')}")

    if args.fail_on_secrets and not privacy["safe_for_egress"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
