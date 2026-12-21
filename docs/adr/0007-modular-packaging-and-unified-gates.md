# ADR 0007 — Modular stdlib packaging core and unified Gate Engine

## Status

Accepted

## Context

Between v3.28 and v3.36, Neon Genie's packaging layer accumulated severe
structural entropy:

- `scripts/packet_compose.py` grew to 3,093 lines / 108 functions across six
  distinct domains.
- Three divergent hand-rolled YAML parsers and two divergent secret-detection
  lists drifted apart (allowing `privacy_preflight.py` to leak raw secret
  prefixes into `span_hint` while missing `ghp_`/`sk_` tokens).
- `research_mode.py` and `jev_client.py` lacked SSRF, redirect, and body-cap
  guards.
- Gate logic was split between synthetic eval scripts and ad-hoc validators,
  leaving real operator notes without a first-class CLI intake or unified gate
  audit.
- Twelve test suites in `scripts/test_*.py` were unexecuted by CI or `doctor`.

## Decision

1. Introduce a stdlib-only internal package under `scripts/ng/` with a strict
   acyclic dependency graph:
   - `ng/io_utils.py`: single canonical hashing, UTC timestamps, semver, JSON,
     and constrained YAML subset parser.
   - `ng/secrets.py`: unified secret/PII scanner & redactor with zero raw
     secret echo and Luhn/issuer-validated card detection.
   - `ng/net_guard.py`: public-URL SSRF validator, redirect handlers, and
     bounded response reads.
   - `ng/schema_validator.py`: stdlib JSON Schema validator enforcing `$ref`
     (local and sibling-file), numeric/string bounds, `uniqueItems`, and
     `additionalProperties`.
   - `ng/compose/`: six focused modules (`constants`, `note_scanner`,
     `kill_math`, `page_budget`, `validators`, `assemble`) behind a thin
     backward-compatible `scripts/packet_compose.py` facade.
   - `ng/gate_engine.py`: unified fail-closed Gate Engine runnable on any real
     packet (`do gate`).
2. Expose first-class advisory-only operator workflows (`do scan`, `do compose`,
   `do gate`, `do test`) while keeping product judgment in `SKILL.md` (ADR 0002)
   and preserving `authority: advisory_only` / `grants_execution: false`
   (ADR 0001).
3. Exclude `scripts/test_*.py` from the Hermes Hub package while enforcing full
   test discovery (`do test`) in CI.

## Consequences

- Every existing CLI flag and Python import path remains backward compatible.
- Hub installs ship `scripts/ng/**/*.py` via `distribution.yaml` parity globs
  without shipping unit test files.
- Future domain features plug into clean single-responsibility modules without
  re-creating god scripts.
