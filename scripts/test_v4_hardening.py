#!/usr/bin/env python3
"""v4.0.0 hardening, decoupling, security, and operator-workflow tests (stdlib only)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import jev_client  # noqa: E402
import privacy_preflight  # noqa: E402
import privacy_runtime  # noqa: E402
import research_mode  # noqa: E402
from ng.gate_engine import evaluate_packet  # noqa: E402
from ng.net_guard import validate_public_url  # noqa: E402
from ng.schema_validator import validate_schema  # noqa: E402


class V4HardeningTests(unittest.TestCase):
    def test_preflight_never_leaks_raw_secret_substrings(self) -> None:
        # Constructed at runtime to avoid triggering repo secret scanners.
        openai_like = "sk-" + "9876543210abcdefghijKLMNOPQRST"
        gh_like = "ghp_" + "ABCDEF1234567890abcdef123456"
        stripe_like = "sk_live_" + "1234567890abcdefGHIJKL"
        aws_like = "AKIA" + "IOSFODNN7EXAMPLE"
        for secret in (openai_like, gh_like, stripe_like, aws_like):
            res = privacy_preflight.preflight(f"please check {secret} for launch")
            self.assertFalse(res["safe_for_egress"], f"expected block for {secret[:6]}...")
            serialized = json.dumps(res)
            self.assertNotIn(secret, serialized)
            self.assertNotIn(secret[4:16], serialized)
            # Runtime findings must also catch every unified secret class
            rt = privacy_runtime.privacy_findings(f"please check {secret} for launch")
            self.assertTrue(any(f["action"] == "block_egress" for f in rt))

    def test_unix_millisecond_timestamp_not_flagged_as_payment_card(self) -> None:
        text = "Event timestamp 1766275200000 and request 1700000000123 succeeded."
        self.assertTrue(privacy_preflight.preflight(text)["safe_for_egress"])
        rt = privacy_runtime.privacy_findings(text)
        self.assertEqual([f for f in rt if f["category"] == "payment_card"], [])

    def test_ssrf_blocks_private_loopback_and_metadata_hosts(self) -> None:
        blocked_urls = [
            "http://127.0.0.1:11434/api/tags",
            "http://localhost/admin",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.5/internal",
            "http://192.168.1.1/",
            "http://[::1]/",
            "https://metadata.google.internal/computeMetadata/v1/",
            "http://service.internal/secret",
            "file:///etc/passwd",
        ]
        for url in blocked_urls:
            ok, reason = validate_public_url(url, resolve_dns=False)
            self.assertFalse(ok, f"expected SSRF block for {url}")
            self.assertTrue(reason)
            fetched = research_mode.fetch_url(url)
            self.assertFalse(fetched["complete"])
            self.assertIn(fetched["reason"], {"blocked_private_host", "unsupported_scheme"})

    def test_jev_blocks_secret_payload_before_network(self) -> None:
        import os

        old = os.environ.get(jev_client.ENV_KEY)
        os.environ[jev_client.ENV_KEY] = "dummy_test_key_never_sent"
        try:
            secret = "ghp_" + "ZZZ1234567890abcdef123456789"
            with self.assertRaises(jev_client.JevError) as ctx:
                jev_client.system_one({"notes": f"token {secret}"}, {"q": {"kind": "choice"}})
            self.assertIn("privacy preflight", str(ctx.exception))
            self.assertNotIn(secret, str(ctx.exception))
            self.assertNotIn("dummy_test_key_never_sent", str(ctx.exception))
        finally:
            if old is None:
                os.environ.pop(jev_client.ENV_KEY, None)
            else:
                os.environ[jev_client.ENV_KEY] = old

    def test_schema_validator_enforces_ref_bounds_and_additional_properties(self) -> None:
        schema = {
            "type": "object",
            "required": ["score", "item"],
            "additionalProperties": False,
            "$defs": {
                "tag": {"type": "string", "minLength": 2, "maxLength": 5},
            },
            "properties": {
                "score": {"type": "number", "minimum": 0, "maximum": 10},
                "item": {"$ref": "#/$defs/tag"},
                "tags": {"type": "array", "uniqueItems": True, "items": {"$ref": "#/$defs/tag"}},
            },
        }
        self.assertEqual(validate_schema({"score": 5, "item": "ok", "tags": ["aa", "bb"]}, schema), [])
        errs = validate_schema(
            {"score": 15, "item": "toolong", "tags": ["aa", "aa"], "extra": 1},
            schema,
        )
        joined = "\n".join(errs)
        self.assertIn("above maximum", joined)
        self.assertIn("maxLength", joined)
        self.assertIn("uniqueItems", joined)
        self.assertIn("additional property", joined)

    def test_gate_engine_catches_epistemic_and_secret_violations(self) -> None:
        sample = json.loads(
            (SKILL_ROOT / "examples/packets/sample-opportunity-v13.packet.json").read_text(encoding="utf-8")
        )
        ok_report = evaluate_packet(sample, packet_type="opportunity")
        self.assertTrue(ok_report["ok"], ok_report["findings"])

        bad = json.loads(json.dumps(sample))
        bad["promotion_state"] = "TESTABLE"
        bad.pop("completion_proof", None)
        bad["opportunity_thesis"] = "Leak " + "ghp_" + "ABCDEF1234567890abcdef123456"
        bad_report = evaluate_packet(bad, packet_type="opportunity")
        self.assertFalse(bad_report["ok"])
        self.assertIn("G", bad_report["failed_gates"])
        self.assertIn("U", bad_report["failed_gates"])

    def test_cli_scan_compose_and_gate_workflows(self) -> None:
        cli = [sys.executable, str(SCRIPT_DIR / "neon_genie.py")]
        notes = (
            "# Launch notes\n"
            "The sketch says 10 x 5 = 100.\n"
            "03: Option A is locked.\n"
            "11: Option B is locked.\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            notes_path = Path(tmp) / "notes.md"
            notes_path.write_text(notes, encoding="utf-8")
            out_dir = Path(tmp) / "work"

            scan_proc = subprocess.run(
                [*cli, "do", "scan", "--notes", str(notes_path), "--json"],
                cwd=SKILL_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(scan_proc.returncode, 0, scan_proc.stderr)
            scan_data = json.loads(scan_proc.stdout)
            self.assertTrue(scan_data["checked"])
            self.assertGreaterEqual(scan_data["finding_count"], 1)
            self.assertTrue(scan_data["privacy_preflight"]["safe_for_egress"])

            comp_proc = subprocess.run(
                [*cli, "do", "compose", "--notes", str(notes_path), "--out", str(out_dir), "--json"],
                cwd=SKILL_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(comp_proc.returncode, 0, comp_proc.stderr + comp_proc.stdout)
            comp_data = json.loads(comp_proc.stdout)
            self.assertTrue(comp_data["gate_ok"])
            self.assertEqual(comp_data["authority"], "advisory_only")
            self.assertFalse(comp_data["grants_execution"])
            self.assertTrue((out_dir / "opportunity.packet.json").is_file())
            self.assertTrue((out_dir / "run-envelope.json").is_file())
            self.assertTrue((out_dir / "gate-report.json").is_file())

            gate_proc = subprocess.run(
                [*cli, "do", "gate", "--packet", str(out_dir / "opportunity.packet.json"), "--type", "opportunity", "--json"],
                cwd=SKILL_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(gate_proc.returncode, 0, gate_proc.stderr + gate_proc.stdout)
            gate_data = json.loads(gate_proc.stdout)
            self.assertTrue(gate_data["ok"])

    def test_v41_generalized_clause_analyzer_without_fixture_replay(self) -> None:
        from ng.compose.note_scanner import scan_input_notes

        novel_notes = (
            "The free onboarding tool proposes a paid checkout link funnel for solo users.\n"
            "Marketplace rules state upsells and checkout links are not allowed.\n"
            "The SDK promises coverage across all four platforms simultaneously.\n"
            "Compliance mandates a single runtime for deployment.\n"
            "High-risk invoices must use `manual_hold`.\n"
            "Support ops default to `auto_skip`, not `manual_hold`.\n"
        )
        result = scan_input_notes(novel_notes, include_fixture_replay=False)
        summaries = " ".join(row["summary"] for row in result["findings"]).lower()
        self.assertGreaterEqual(len(result["findings"]), 3, result["findings"])
        self.assertIn("conflicts with an explicit ban", summaries)
        self.assertIn("all four platforms", summaries)
        self.assertIn("manual_hold", summaries)

    def test_v41_declarative_recipes_all_execute(self) -> None:
        import recipe_run

        self.assertGreaterEqual(len(recipe_run.RECIPES), 11)
        for name in ("product-audit", "zero-option-executable", "opportunity", "commercial"):
            with tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(recipe_run.RECIPES[name](Path(tmp)), 0)

    def test_v41_learning_ledger_feedback_surfaces_advisory_warnings(self) -> None:
        cli = [sys.executable, str(SCRIPT_DIR / "neon_genie.py")]
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "learning-ledger.jsonl"
            learn_proc = subprocess.run(
                [
                    *cli,
                    "do",
                    "learn",
                    "--class",
                    "buyer_failure",
                    "--summary",
                    "Warm network diagnostic failed when economic buyer and seat pricing were unverified.",
                    "--profiles",
                    "opportunity_mining,commercial",
                    "--ledger",
                    str(ledger),
                ],
                cwd=SKILL_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(learn_proc.returncode, 0, learn_proc.stderr + learn_proc.stdout)

            sample_path = SKILL_ROOT / "examples/packets/sample-opportunity-v13.packet.json"
            gate_proc = subprocess.run(
                [
                    *cli,
                    "do",
                    "gate",
                    "--packet",
                    str(sample_path),
                    "--type",
                    "opportunity",
                    "--ledger",
                    str(ledger),
                    "--json",
                ],
                cwd=SKILL_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(gate_proc.returncode, 0, gate_proc.stderr + gate_proc.stdout)
            report = json.loads(gate_proc.stdout)
            self.assertTrue(report["ok"])
            self.assertGreaterEqual(report["learning_warning_count"], 1)
            warn = report["learning_warnings"][0]
            self.assertEqual(warn["observation_class"], "buyer_failure")
            self.assertEqual(warn["canon_status"], "PROPOSED")
            self.assertTrue(warn["auto_apply_forbidden"])

    def test_v41_cross_harness_portable_export(self) -> None:
        cli = [sys.executable, str(SCRIPT_DIR / "neon_genie.py")]
        for target, expected_adapter in (
            ("antigravity", "README_HARNESS.md"),
            ("claude", "CLAUDE.md"),
            ("cursor", ".cursor/rules/neon-genie.mdc"),
        ):
            with tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / f"bundle-{target}"
                proc = subprocess.run(
                    [*cli, "do", "export-harness", "--target", target, "--out", str(dest), "--json"],
                    cwd=SKILL_ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
                data = json.loads(proc.stdout)
                self.assertTrue(data["ok"])
                self.assertTrue(data["verified"])
                self.assertTrue((dest / expected_adapter).is_file())
                self.assertTrue((dest / "HARNESS.json").is_file())
                self.assertEqual(list((dest / "scripts").glob("test_*.py")), [])


if __name__ == "__main__":
    unittest.main()
