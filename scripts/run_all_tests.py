#!/usr/bin/env python3
"""Unified test runner for Neon Genie (stdlib only).

Discovers and runs EVERY test suite in ``scripts/test_*.py`` (both unittest
modules and standalone main() scripts) plus ``tests_audit/``, so no test file
can ever silently fall out of CI or operator checks.

Usage:
  python scripts/neon_genie.py do test
  python scripts/run_all_tests.py --list
"""

from __future__ import annotations

import argparse
import ast
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
PY = sys.executable


def _is_unittest_module(path: Path) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for base in node.bases:
                text = ast.unparse(base) if hasattr(ast, "unparse") else ""
                if "TestCase" in text:
                    return True
    return False


def discover_test_scripts() -> list[tuple[Path, str]]:
    """Return sorted list of ``(path, kind)`` where kind is 'unittest' or 'script'."""
    found: list[tuple[Path, str]] = []
    for path in sorted(SCRIPT_DIR.glob("test_*.py")):
        kind = "unittest" if _is_unittest_module(path) else "script"
        found.append((path, kind))
    audit_dir = SKILL_ROOT / "tests_audit"
    if audit_dir.is_dir():
        for path in sorted(audit_dir.glob("test_*.py")):
            kind = "unittest" if _is_unittest_module(path) else "script"
            found.append((path, kind))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run all Neon Genie unit & audit tests")
    parser.add_argument("--list", action="store_true", help="List discovered test suites")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show full test output")
    args = parser.parse_args(argv)

    suites = discover_test_scripts()
    if args.list:
        for path, kind in suites:
            print(f"{path.relative_to(SKILL_ROOT)} ({kind})")
        return 0

    if not suites:
        print("SKIP: no test suites found in this install layout")
        return 0

    failures: list[str] = []
    for path, kind in suites:
        rel = path.relative_to(SKILL_ROOT).as_posix()
        if kind == "unittest":
            cmd = [PY, "-m", "unittest", "discover", "-s", str(path.parent), "-p", path.name]
        else:
            cmd = [PY, str(path)]
        proc = subprocess.run(
            cmd,
            cwd=SKILL_ROOT,
            capture_output=not args.verbose,
            text=True,
        )
        if proc.returncode != 0:
            failures.append(rel)
            print(f"FAIL: {rel} (exit {proc.returncode})", file=sys.stderr)
            if not args.verbose:
                if proc.stdout:
                    print(proc.stdout.rstrip(), file=sys.stderr)
                if proc.stderr:
                    print(proc.stderr.rstrip(), file=sys.stderr)
        else:
            print(f"PASS: {rel}")

    if failures:
        print(f"\nFAIL: {len(failures)}/{len(suites)} test suite(s) failed", file=sys.stderr)
        return 1

    print(f"\nPASS: all {len(suites)}/{len(suites)} test suites green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
