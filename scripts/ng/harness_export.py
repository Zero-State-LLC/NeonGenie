"""Cross-harness portable skill exporter for Neon Genie (stdlib only).

Packages Neon Genie's stdlib runtime (`scripts/ng/`, `scripts/*.py` excluding
unit tests), `SKILL.md`, schemas, profiles, templates, and privacy contract
into a clean standalone directory tailored for a target agent harness:
  - antigravity
  - claude
  - codex
  - cursor
  - openclaw
  - generic

Zero duplication of domain logic: only thin harness-specific adapter pointers
are generated alongside the canonical skill contract.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .io_utils import utc_now

SUPPORTED_TARGETS = ("antigravity", "claude", "codex", "cursor", "openclaw", "generic")

_COPY_DIRS = ("references", "templates", "examples")
_COPY_FILES = ("SKILL.md", "VERSION", "manifest.json", "PRIVACY.md", "QUICKSTART.md")


def _copy_runtime_scripts(src_scripts: Path, dst_scripts: Path) -> int:
    count = 0
    dst_scripts.mkdir(parents=True, exist_ok=True)
    for path in sorted(src_scripts.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        rel = path.relative_to(src_scripts)
        if rel.name.startswith("test_") or rel.name == "sync_skill_package.sh":
            continue
        target = dst_scripts / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        count += 1
    return count


def _write_harness_adapter(target: str, dest: Path, version: str) -> list[str]:
    """Emit thin harness-specific adapter file(s) pointing to canonical SKILL.md."""
    written: list[str] = []
    if target == "claude":
        p = dest / "CLAUDE.md"
        p.write_text(
            "# Neon Genie (Claude Code Adapter)\n\n"
            "Read and follow `SKILL.md` in this directory as the authoritative product & "
            "opportunity intelligence contract.\n\n"
            "- Authority: `advisory_only` (`grants_execution: false`)\n"
            "- Privacy: `PRIVACY.md` (`local_only` default, telemetry disabled)\n"
            "- Packaging CLI (stdlib Python 3): `python3 scripts/neon_genie.py do <job>`\n"
            "  - `do scan --notes notes.md`\n"
            "  - `do compose --notes notes.md --out out/neon-genie/idea`\n"
            "  - `do gate --packet path.json --type opportunity`\n",
            encoding="utf-8",
        )
        written.append("CLAUDE.md")
    elif target == "codex":
        p = dest / "AGENTS.md"
        p.write_text(
            "# Neon Genie (Codex / OpenAI Agents Adapter)\n\n"
            "Follow `SKILL.md` as the authoritative skill contract. Advisory only "
            "(`authority: advisory_only`, `grants_execution: false`).\n\n"
            "Run deterministic packaging and gate checks with stdlib Python 3:\n\n"
            "```bash\n"
            "python3 scripts/neon_genie.py do check\n"
            "python3 scripts/neon_genie.py do scan --notes notes.md\n"
            "python3 scripts/neon_genie.py do compose --notes notes.md --out out/neon-genie/idea\n"
            "python3 scripts/neon_genie.py do gate --packet out/neon-genie/idea/opportunity.packet.json --type opportunity\n"
            "```\n",
            encoding="utf-8",
        )
        written.append("AGENTS.md")
    elif target == "cursor":
        rules_dir = dest / ".cursor" / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        p = rules_dir / "neon-genie.mdc"
        p.write_text(
            "---\n"
            "description: Neon Genie evidence-bound product and opportunity intelligence (advisory only)\n"
            "alwaysApply: false\n"
            "---\n\n"
            "Load `SKILL.md` in this bundle for the full Neon Genie contract.\n"
            "- Strictly `advisory_only` (`grants_execution: false`).\n"
            "- Label every material claim: `OBSERVED` / `INFERRED` / `SPECULATIVE` / `NOT_COMPUTABLE`.\n"
            "- Use `python3 scripts/neon_genie.py do scan|compose|gate` for deterministic packaging.\n",
            encoding="utf-8",
        )
        written.append(".cursor/rules/neon-genie.mdc")
    elif target in {"antigravity", "openclaw", "generic"}:
        p = dest / "README_HARNESS.md"
        p.write_text(
            f"# Neon Genie Portable Bundle ({target}, v{version})\n\n"
            "Canonical contract: `SKILL.md`. Privacy boundary: `PRIVACY.md`.\n\n"
            "```bash\n"
            "python3 scripts/neon_genie.py do check\n"
            "python3 scripts/neon_genie.py do scan --notes notes.md\n"
            "python3 scripts/neon_genie.py do compose --notes notes.md --out out/neon-genie/idea\n"
            "python3 scripts/neon_genie.py do gate --packet out/neon-genie/idea/opportunity.packet.json --type opportunity\n"
            "```\n",
            encoding="utf-8",
        )
        written.append("README_HARNESS.md")

    meta = {
        "skill": "neon-genie",
        "version": version,
        "target_harness": target,
        "exported_at": utc_now(),
        "authority": "advisory_only",
        "grants_execution": False,
        "stdlib_only": True,
        "entrypoint_contract": "SKILL.md",
        "entrypoint_cli": "scripts/neon_genie.py",
        "adapters": written,
    }
    (dest / "HARNESS.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    written.append("HARNESS.json")
    return written


def export_bundle(
    skill_root: Path,
    *,
    target: str,
    out_dir: Path,
    verify: bool = True,
) -> dict[str, Any]:
    """Build and optionally self-verify a portable Neon Genie bundle for ``target``."""
    norm = target.strip().lower()
    if norm not in SUPPORTED_TARGETS:
        raise ValueError(f"unsupported harness target {target!r}; choose from {', '.join(SUPPORTED_TARGETS)}")

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for rel in _COPY_FILES:
        src = skill_root / rel
        if src.is_file():
            shutil.copy2(src, out_dir / rel)

    for rel_dir in _COPY_DIRS:
        src = skill_root / rel_dir
        if src.is_dir():
            shutil.copytree(
                src,
                out_dir / rel_dir,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )

    script_count = _copy_runtime_scripts(skill_root / "scripts", out_dir / "scripts")
    version_file = out_dir / "VERSION"
    version = version_file.read_text(encoding="utf-8").strip() if version_file.is_file() else "0.0.0"
    adapters = _write_harness_adapter(norm, out_dir, version)

    verified = False
    verify_error = ""
    if verify:
        proc = subprocess.run(
            [sys.executable, str(out_dir / "scripts" / "neon_genie.py"), "do", "check"],
            cwd=out_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        verified = proc.returncode == 0
        if not verified:
            verify_error = (proc.stderr or proc.stdout or "").strip()

    return {
        "ok": (not verify) or verified,
        "target": norm,
        "version": version,
        "out": str(out_dir),
        "scripts_copied": script_count,
        "adapters": adapters,
        "verified": verified,
        "verify_error": verify_error,
        "authority": "advisory_only",
        "grants_execution": False,
    }
