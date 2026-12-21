"""Decomposed packet composition modules (formerly monolithic packet_compose.py)."""

from __future__ import annotations

from .assemble import attach_offline, attach_v12, seat_option_example_packet
from .constants import (
    BAKEOFF_VERSION,
    CHAR_BUDGET,
    FIXTURE_SOURCE,
    SCHEMA_VERSION,
    SEAT_OPTION_NOTES,
    WORD_BUDGET,
    date_is_placeholder,
)
from .kill_math import (
    declared_cost_inputs,
    identity_derivation,
    ignored_cost_inputs,
    quote_support,
    recompute_kill_threshold,
)
from .note_scanner import scan_input_notes
from .page_budget import (
    apply_page_budget,
    prose_main,
    render_research_markdown,
    research_sidecar_path,
    unreviewed_research,
    write_packet,
)
from .validators import packaging_errors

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
