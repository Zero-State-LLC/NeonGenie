#!/usr/bin/env python3
"""Compatibility facade for packet composition (implementation in ``scripts/ng/compose/``).

Decomposed into single-responsibility modules:
  - ``ng.compose.constants``     — schema versions, budgets, regexes, primitives
  - ``ng.compose.note_scanner``  — input-note contradiction & arithmetic scanner
  - ``ng.compose.kill_math``     — kill-threshold recomputation & quote support
  - ``ng.compose.page_budget``   — 450-word prose budget, appendix, research sidecar
  - ``ng.compose.validators``    — NG-KILL / NG-HANDOFF / NG-INPUT / NG-PAGE / NG-LABEL checks
  - ``ng.compose.assemble``      — attach_v12, attach_offline, synthetic example packet
"""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from ng.compose import (  # noqa: E402, F401
    BAKEOFF_VERSION,
    CHAR_BUDGET,
    FIXTURE_SOURCE,
    SCHEMA_VERSION,
    SEAT_OPTION_NOTES,
    WORD_BUDGET,
    apply_page_budget,
    attach_offline,
    attach_v12,
    date_is_placeholder,
    declared_cost_inputs,
    identity_derivation,
    ignored_cost_inputs,
    packaging_errors,
    prose_main,
    quote_support,
    recompute_kill_threshold,
    render_research_markdown,
    research_sidecar_path,
    scan_input_notes,
    seat_option_example_packet,
    unreviewed_research,
    write_packet,
)

__all__ = [
    "BAKEOFF_VERSION",
    "CHAR_BUDGET",
    "FIXTURE_SOURCE",
    "SCHEMA_VERSION",
    "SEAT_OPTION_NOTES",
    "WORD_BUDGET",
    "apply_page_budget",
    "attach_offline",
    "attach_v12",
    "date_is_placeholder",
    "declared_cost_inputs",
    "identity_derivation",
    "ignored_cost_inputs",
    "packaging_errors",
    "prose_main",
    "quote_support",
    "recompute_kill_threshold",
    "render_research_markdown",
    "research_sidecar_path",
    "scan_input_notes",
    "seat_option_example_packet",
    "unreviewed_research",
    "write_packet",
]
