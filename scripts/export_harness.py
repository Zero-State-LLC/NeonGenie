#!/usr/bin/env python3
"""Export a self-contained, verified Neon Genie skill bundle for any agent harness.

Usage:
  python scripts/neon_genie.py do export-harness --target antigravity --out out/neon-genie/export-antigravity
  python scripts/neon_genie.py do export-harness --target claude --out /path/to/skill --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ng.harness_export import SUPPORTED_TARGETS, export_bundle  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export a portable Neon Genie bundle for a target agent harness"
    )
    parser.add_argument(
        "--target",
        required=True,
        choices=list(SUPPORTED_TARGETS),
        help="Target harness",
    )
    parser.add_argument("--out", required=True, type=Path, help="Output bundle directory")
    parser.add_argument("--no-verify", action="store_true", help="Skip post-export do check")
    parser.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = parser.parse_args(argv)

    out = args.out if args.out.is_absolute() else SKILL_ROOT / args.out
    result = export_bundle(SKILL_ROOT, target=args.target, out_dir=out, verify=not args.no_verify)

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        if result["ok"]:
            print(f"PASS: exported Neon Genie v{result['version']} for {result['target']}")
            print(f"  out: {result['out']}")
            print(f"  scripts: {result['scripts_copied']}  adapters: {', '.join(result['adapters'])}")
            print(f"  verified: {result['verified']}")
        else:
            print(
                f"FAIL: export verification failed for {result['target']}: {result['verify_error']}",
                file=sys.stderr,
            )

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
