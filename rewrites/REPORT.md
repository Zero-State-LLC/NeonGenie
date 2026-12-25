# Neon Genie script rewrite report

Date: 2026-12-25

Python originals were left unchanged. Callers, workflows, and entry points were not switched. Nothing was deleted from the product tree, posted, spent, or merged.

The uploaded list has 46 paths: 23 unique scripts, each present under `scripts/` and again under `skills/neon-genie/scripts/`. Those two copies are byte-identical, so one port covers both paths. Hub-layout checks set `NEON_GENIE_ROOT` to a copy of `skills/neon-genie` or the full tree.

Ports live under `rewrites/`. Blood ports are `rewrites/blood/<name>.blood` plus shared helpers in that directory. The Rust port is `rewrites/rust/install_transaction.rs`.

Verification compared each port with the Python original on copied inputs. Stdout, stderr, exit code, and written files were checked. Generated timestamps, run ids, and temp paths were normalized only when the Python original itself generates a fresh value on every run.

## Counts

| Result | Unique scripts | Listed paths |
|---|---:|---:|
| Rewritten in Blood | 19 | 38 |
| Rewritten in Rust | 1 | 2 |
| Not rewritten | 3 | 6 |

## Blood

Each Blood item below is one unique script. The hub copy at `skills/neon-genie/scripts/<same name>` is covered by the same port.

### privacy_report.py
- Port: `rewrites/blood/privacy_report.blood`
- Verification: default human output and `--json` matched stdout, stderr, and exit code on the full tree. Hub `--json` matched.

### capabilities.py
- Port: `rewrites/blood/capabilities.blood`
- Verification: no-args, `--json`, and `--pretty` matched. Hub `--json` matched.

### route_profiles.py
- Port: `rewrites/blood/route_profiles.blood`
- Verification: `--text "zero capital first cash"` human and `--json` matched. `--request examples/product-audit.brief.yaml --json` matched. Missing request file: both exit 1 and the same stderr line.

### check_transcripts.py
- Port: `rewrites/blood/check_transcripts.blood`
- Verification: default suite matched, including the file list. Missing `--dir` matched exit 1. Hub default matched.

### run_fixture_invariants.py
- Port: `rewrites/blood/run_fixture_invariants.blood`
- Verification: default run matched `PASS: fixture invariants (46 cases)`.

### privacy_diagnostics.py
- Port: `rewrites/blood/privacy_diagnostics.blood`
- Verification: default human output, `--json`, `--mode external_research_allowed`, `--out`, and `--brief` for `examples/product-audit.brief.yaml` and `examples/privacy-external-research.brief.yaml` matched, including Python `repr` for dicts and lists. `--help` matched.
- Remaining difference: a missing `--brief` path exits 1 in both, but Python prints a traceback and the Blood port prints the `FileNotFoundError` line only.

### check_behavioral_invariants.py
- Port: `rewrites/blood/check_behavioral_invariants.blood`
- Verification: `--suite` matched stdout, stderr, and exit code (`PASS: behavioral suite 12/12`).

### validate_hermes_skill.py
- Port: `rewrites/blood/validate_hermes_skill.blood`
- Verification: default and hub runs matched PASS output. Unknown option matched exit 2 and stderr. The port calls `python3` only for `ast.parse`, the same syntax check the original performs.

### neon_genie.py
- Port: `rewrites/blood/neon_genie.blood`
- Verification: top-level help, `aliases`, `do capabilities --json`, `help transcripts`, and unknown command matched. The port dispatches to the unchanged Python scripts, as the original does.

### doctor.py
- Port: `rewrites/blood/doctor.blood`
- Verification: run on two copies of the tree. With `PYTHONUNBUFFERED=1`, stdout matched after normalizing generated `ng_run_*` ids and the copy root path. Both exited 0. Written recipe files differ between any two runs because receipts and envelopes contain fresh ids and timestamps.

### recipe_product_audit.py
- Port: `rewrites/blood/recipe_product_audit.blood`
- Verification: `--list`, `--help`, and `--out` on a copied tree matched after normalizing `ng_run_*`. The original is a wrapper around `recipe_run.py`; this port invokes that unchanged Python script the same way.

### wizard.py
- Port: `rewrites/blood/wizard.blood`
- Verification: `--preset product-audit --print-only --json` matched stdout, stderr, and exit code.

### build_receipt.py
- Port: `rewrites/blood/build_receipt.blood`
- Verification: `--profiles core,product_architecture` stdout matched after normalizing `generated_at`. Missing `--packet` matched exit 1 and stderr.

### record_learning.py
- Port: `rewrites/blood/record_learning.blood`
- Verification: append to a temp ledger matched stdout after normalizing `entry_id`. Ledger JSON matched after dropping `entry_id` and `observed_at`. Key order matched Python `sort_keys=True`.

### run_job.py
- Port: `rewrites/blood/run_job.blood`
- Verification: no-args usage matched exit 2. `--recipe product-audit --out ...` on copied trees matched after normalizing the copy path and `ng_run_*`.

### build_envelope.py
- Port: `rewrites/blood/build_envelope.blood`
- Verification: missing out dir matched exit 1 and `FAIL: NG-SCHEMA-001: out dir missing: ...`. Rebuilding the envelope for a completed product-audit run matched stdout after normalizing run id and path.

### run_hermes_evals.py
- Port: `rewrites/blood/run_hermes_evals.blood`
- Verification: `--case zero-option` matched. Full suite exited 0 and printed the PASS lines, but Blood also prints a stray `0` line before the case results. That extra line comes from `input-contradiction-notes.json`. Not counted as a full match.

### distribution_spine.py
- Port: `rewrites/blood/distribution_spine.blood`
- Verification: `--help` matched. `verify` did not finish inside 180 seconds. Stderr showed `sha256sum` output being executed as a shell command, so mirror hash checks are not faithful yet. Not counted as a full match.

### hermes_runtime_smoke.py
- Port: `rewrites/blood/hermes_runtime_smoke.blood`
- Verification: the Blood binary was killed before it produced the Python PASS output. Not counted as a full match.

## Rust

### install_transaction.py
- Port: `rewrites/rust/install_transaction.rs`
- Blood was not used because the script stages directories, takes an install lock, copies trees, and runs validation subprocesses.
- Verification: `rustc` built the port. `--help` did not match: Python writes usage to stdout, the Rust port writes a shorter usage line to stderr. Missing arguments both exit 2, but the stderr text differs. A full staged install against a temp target was not completed. Not counted as a full match.

## Not rewritten

### recipe_run.py
- Listed paths: `scripts/recipe_run.py` and `skills/neon-genie/scripts/recipe_run.py`
- Reason: the runner writes recipe packets through `packet_compose` and `recipe_common`. The Blood scanner port did not yet reproduce finding counts on the bakeoff raw notes, so a faithful `recipe_run` port was not finished.

### eval_note_scan.py
- Listed paths: `scripts/eval_note_scan.py` and `skills/neon-genie/scripts/eval_note_scan.py`
- Reason: the script's output is the note-scan measurement. The scanner rewrite did not match Python finding counts, and the CLI itself was not ported.

### validate_packet.py
- Listed paths: `scripts/validate_packet.py` and `skills/neon-genie/scripts/validate_packet.py`
- Reason: packet validation depends on the schema walker plus `packet_compose.packaging_errors`. That CLI was not ported in this pass.

## Notes

- `privacy_preflight.py`, `reconcile_learning.py`, `audit_release_version.py`, and `release_check.py` were outside this list and were not redone.
- Shared Blood helpers (`neon_str`, `neon_fs`, `neon_json`, `neon_privacy`, `neon_lineage`, `neon_re`, `neon_num`, `packet_scan`, `packet_ext`) are rewrite support files, not separate listed scripts.
- Blood string indexes are UTF-8 bytes. The verified packaging inputs in this pass are ASCII-heavy; a non-ASCII description length check can still diverge from Python `len()`.
