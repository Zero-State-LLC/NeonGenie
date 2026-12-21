#!/usr/bin/env python3
"""Deterministic secret/PII preflight before external egress (stdlib only).

High-precision on credentials/secrets; fail closed on API keys, GitHub tokens,
AWS keys, Bearer tokens, connection strings, private keys, and payment cards.
Never echoes raw secret substrings into findings or CLI output.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ng.secrets import scan_preflight  # noqa: E402


def preflight(text: str) -> dict[str, Any]:
    """Scan ``text`` for secrets before external egress without leaking matches."""
    return scan_preflight(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Neon Genie privacy preflight")
    parser.add_argument("--text", default="")
    parser.add_argument("--file", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    text = args.text
    if args.file is not None:
        text = args.file.read_text(encoding="utf-8")
    result = preflight(text)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print("safe_for_egress:", result["safe_for_egress"])
        print("blocked_categories:", ",".join(result["blocked_categories"]) or "(none)")
        for f in result["findings"]:
            print(f"  [{f['severity']}] {f['category']} ({f['location']}): {f['span_hint']}")
    return 0 if result["safe_for_egress"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
