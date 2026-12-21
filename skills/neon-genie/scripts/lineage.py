#!/usr/bin/env python3
"""Stable IDs and content hashes for Neon Genie artifacts (stdlib only)."""

from __future__ import annotations

import re
import sys
import uuid
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from ng.io_utils import (  # noqa: E402
    sha256_bytes as _raw_sha256_bytes,
    sha256_file as _raw_sha256_file,
    sha256_json as _raw_sha256_json,
    utc_now,
)


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + _raw_sha256_bytes(data)


def sha256_file(path: Path) -> str:
    return "sha256:" + _raw_sha256_file(path)


def sha256_json(data: Any) -> str:
    return "sha256:" + _raw_sha256_json(data)


def new_id(prefix: str) -> str:
    """Compact stable-looking id: prefix + 12 hex chars."""
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def run_id() -> str:
    return new_id("ng_run")


def artifact_id(kind: str) -> str:
    safe = re.sub(r"[^a-z0-9]+", "_", kind.lower()).strip("_") or "artifact"
    return new_id(f"ng_{safe}")


def request_id() -> str:
    return new_id("ng_req")


def skill_version(root: Path) -> str:
    for rel in ("VERSION", "references/VERSION"):
        p = root / rel
        if p.is_file():
            return p.read_text(encoding="utf-8").strip()
    return "0.0.0"


# Heuristic: filename → artifact type for packaging outputs
PATH_TYPE_HINTS: list[tuple[str, str]] = [
    ("run-envelope", "run_envelope"),
    ("run-receipt", "run_receipt"),
    ("recipe-summary", "recipe_summary"),
    ("profile-route", "profile_route"),
    ("data-request", "data_request"),
    ("wayfinder", "wayfinder_execution_packet"),
    ("product-packet", "product_packet"),
    ("opportunity", "opportunity_packet"),
    ("zero-option", "zero_option_packet"),
    ("fragmentation", "fragmentation_packet"),
    ("commercial", "commercial_simulation"),
    ("agentic", "agentic_service_graph"),
    ("memetic", "memetic_pressure_packet"),
    ("audit", "audit_delivery_packet"),
    ("evidence", "evidence_intelligence_packet"),
]


def guess_artifact_type(path: Path) -> str:
    name = path.name.lower()
    for needle, kind in PATH_TYPE_HINTS:
        if needle in name:
            return kind
    if name.endswith(".json"):
        return "json_artifact"
    return "file"


PRIMARY_PREFERENCE = (
    "product_packet",
    "opportunity_packet",
    "zero_option_packet",
    "fragmentation_packet",
    "commercial_simulation",
    "agentic_service_graph",
    "audit_delivery_packet",
    "evidence_intelligence_packet",
    "memetic_pressure_packet",
    "wayfinder_execution_packet",
    "run_receipt",
)
