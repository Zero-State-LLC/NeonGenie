# Cross-Harness Portability Guide

Neon Genie is a stdlib-only Python 3 skill (`SKILL.md` + `scripts/ng/`). Although
authored natively for **Hermes Agent**, its contract, privacy spine, declarative
recipes, and Gate Engine run unchanged across major coding and general agent
harnesses.

## Export a Portable Bundle

```bash
python3 scripts/neon_genie.py do export-harness --target <harness> --out <dest>
```

Supported `--target` values:

| Target | Generated Adapter | Typical Install Path |
|---|---|---|
| `antigravity` | `README_HARNESS.md`, `HARNESS.json` | `~/.agents/skills/neon-genie/` |
| `claude` | `CLAUDE.md`, `HARNESS.json` | `~/.claude/skills/neon-genie/` |
| `codex` | `AGENTS.md`, `HARNESS.json` | `~/.codex/skills/neon-genie/` |
| `cursor` | `.cursor/rules/neon-genie.mdc`, `HARNESS.json` | `.cursor/` or workspace skills dir |
| `openclaw` | `README_HARNESS.md`, `HARNESS.json` | OpenClaw skills directory |
| `generic` | `README_HARNESS.md`, `HARNESS.json` | Any agent skill folder |

Every exported bundle:

- Ships **zero unit-test bloat** (`scripts/test_*.py` excluded).
- Requires **zero `pip` installs** and **zero API keys** to load or run offline.
- Preserves `authority: advisory_only`, `grants_execution: false`, and `PRIVACY.md` (`local_only` default).
- Self-verifies via `python3 scripts/neon_genie.py do check` immediately after export.

## Core Commands Inside Any Exported Bundle

```bash
python3 scripts/neon_genie.py do check
python3 scripts/neon_genie.py do scan --notes notes.md
python3 scripts/neon_genie.py do compose --notes notes.md --out out/neon-genie/idea
python3 scripts/neon_genie.py do gate --packet out/neon-genie/idea/opportunity.packet.json --type opportunity
```
