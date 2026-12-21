# Intent

## Problem

After the v3.28–v3.36 bake-off sprints, Neon Genie's packaging runtime accrued
high structural entropy and real security/reliability defects: a 3,093-line
monolithic `scripts/packet_compose.py`, divergent YAML/secret parsers with raw
secret leakage in `privacy_preflight.py`, missing SSRF/redirect/body-cap guards
in `research_mode.py` and `jev_client.py`, an inert `ci.yml`, a stray Noema
workflow (`deploy-worker-pin-pr.yml`), 12 unexecuted test suites, and no
first-class CLI commands to scan notes, compose validated 1.3.0 workspaces, or
run a unified gate audit on real packets.

## Proposed outcome

Ship **Neon Genie v4.0.0** (artifact schema stays **1.3.0**):

1. Decompose `scripts/packet_compose.py` into `scripts/ng/compose/` (6 acyclic
   modules) behind a thin backward-compatible facade.
2. Unify shared I/O, YAML, hashing, semver, secret detection (zero raw secret
   leakage), SSRF/redirect network guards, and `$ref`-capable JSON Schema
   validation under `scripts/ng/`.
3. Add a unified fail-closed Gate Engine (`do gate`), operator note scanner
   (`do scan`), offline workspace composer (`do compose`), and full test runner
   (`do test`).
4. Repair CI (`ci.yml`, `hermes-evals.yml`), delete stray Noema/CodeQL
   workflows and colliding templates, fix stale org links, and exclude test
   files from the Hermes Hub package.

## Affected users / systems

Hermes and multi-agent Neon Genie operators; `scripts/ng/`; `scripts/*.py`;
`distribution.yaml`; `SKILL.md`; `.github/workflows/`; `docs/adr/0007-*.md`;
`VERSION` 4.0.0.

## Constraints / non-goals

- Strictly advisory only (`authority: advisory_only`, `grants_execution: false`).
- Zero third-party Python dependencies (stdlib Python 3 only).
- Zero weakening of existing golden evals, transcripts, behavioral checks, or
  bake-off regression suites.
- Keep `SKILL.md` as the product brain (ADR 0002); Python remains deterministic
  packaging and verification.

## Author / date

- Author: Operator-authorized v4.0.0 respec & hardening pass
- Date: 2026-12-21
- Status: **ACCEPTED** 2026-12-21 (full authority granted by operator)
