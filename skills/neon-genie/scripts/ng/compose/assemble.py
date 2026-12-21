"""Packet composition helpers (attach_v12, attach_offline, synthetic example)."""

from __future__ import annotations

import os
from typing import Any

import judge_eval
import research_mode

from .constants import (
    FIXTURE_SOURCE,
    SCHEMA_VERSION,
    SEAT_OPTION_NOTES,
    _RESEARCH_HOLD,
)
from .kill_math import identity_derivation
from .note_scanner import scan_input_notes
from .page_budget import apply_page_budget

def attach_v12(
    packet: dict[str, Any],
    *,
    notes: str,
    research_policy: dict[str, Any],
    queries: list[str],
    schema_id: str,
    handoff: dict[str, Any],
    kill_criteria: list[dict[str, Any]],
    adapter: research_mode.ResearchAdapter | None = None,
    include_fixture_replay: bool = True,
) -> dict[str, Any]:
    """Return a schema 1.3.0 packet. Does not invent buyers, revenue, or prices."""
    out = dict(packet)
    out["schema_id"] = schema_id
    out["schema_version"] = SCHEMA_VERSION
    out["input_contradictions"] = scan_input_notes(
        notes, include_fixture_replay=include_fixture_replay
    )
    research = research_mode.run_idea_research(
        research_policy, queries, adapter=adapter
    )
    paid_on = (
        research_policy.get("allow_paid") is True
        or os.environ.get(research_mode.PAID_FLAG_ENV) == "1"
    )
    facts = [
        claim
        for claim in (research.get("observed_claims") or [])
        if isinstance(claim, dict)
    ]
    for hit in research.get("unverified_hits") or []:
        if isinstance(hit, dict) and isinstance(hit.get("text"), str) and hit["text"].strip():
            facts.append(hit)
    if paid_on and facts:
        client = research_policy.get("jev_client")
        try:
            max_calls = int(research_policy.get("jev_max_calls") or judge_eval.DEFAULT_JEV_CALLS)
        except (TypeError, ValueError):
            max_calls = judge_eval.DEFAULT_JEV_CALLS
        research["reconcile"] = judge_eval.reconcile_facts(
            notes,
            facts,
            client=client if callable(client) else None,
            max_calls=max_calls,
        )
    out["research"] = research
    if research.get("research_ran"):
        out["research_search_dag"] = research_mode.research_search_dag(
            queries, research.get("observed_claims") or []
        )
    else:
        out.pop("research_search_dag", None)
    out["build_handoff"] = handoff
    out["kill_criteria"] = list(kill_criteria)
    return apply_page_budget(out)


def seat_option_example_packet() -> dict[str, Any]:
    """Synthetic seat-floor opportunity used as the 1.3.0 sample. Fixture data only."""
    base = {
        "blocked_transition": {
            "from": "pricing notes that mix seat assumptions and option locks",
            "to": "one declared seat rule and one locked option",
        },
        "outcome_model": {
            "success": "notes reconcile to one seat rule and one option",
            "failure": "ship a price from mixed tiers",
        },
        "system_topology": {
            "actors": ["operator"],
            "systems": ["pricing notes"],
        },
        "opportunity_thesis": (
            "The fixture notes disagree with themselves. Do not invent a buyer "
            "or a price to paper over the seat table or the option lock."
        ),
        "validation_path": [
            "list contradiction findings",
            "operator picks one seat rule",
            "operator picks one locked option",
        ],
        "completion_proof": (
            "A revised note with one seat assumption per tier and one locked option, "
            "checked by re-running the input pass."
        ),
        "logic_label": "mixed",
        "scorecard": {"evidence_density": 0.5, "outcome_clarity": 0.6},
        "promotion_state": "CONCEPTUAL",
        "authority": "advisory_only",
        "grants_execution": False,
        "affected_user": "operator reconciling the fixture pricing notes",
        "economic_buyer": "NOT_COMPUTABLE_until_declared",
        "transition_market": "mixed seat table and dual option lock",
        "coordination_gap": "notes assert two seat rules and two locked options",
        "service_first_wedge": "reconcile the notes before any price is proposed",
        "distribution": "operator review of the fixture notes only",
        "failure_modes": "invented buyer, invented price, or a truncated finding",
        "jtbd": "see the contradictions before deciding",
    }
    packet = attach_v12(
        base,
        notes=SEAT_OPTION_NOTES,
        research_policy={
            "enabled": True,
            "offline": False,
            "adapter": "fixture",
        },
        queries=["seat floor"],
        schema_id="neon-genie/opportunity-packet",
        adapter=research_mode.FixtureAdapter([FIXTURE_SOURCE]),
        handoff={
            "summary": "Reconcile the fixture notes before any build.",
            "steps": [
                "Read the contradiction findings.",
                "Do not add a buyer or a price that the notes do not state.",
            ],
            "first_commit": {
                "touch": ["pricing table notes", "option lock decision"],
                "done_when": (
                    "One seat assumption is declared for every tier and only one option is locked."
                ),
                "test_to_write": (
                    "Re-run the input contradiction pass and expect zero seat-assumption "
                    "and option-lock findings."
                ),
                "owner_role": "operator",
            },
        },
        kill_criteria=[
            {
                "criterion_id": "kc-seat-mix",
                "metric": "tiers_with_mixed_seat_assumption",
                "threshold": 0,
                "comparison": "gt",
                "check_date": "2026-10-15",
                "data_source": "operator pricing table in the input notes",
                "claim_label": "INFERRED",
                "evidence_refs": ["operator_notes"],
                "role": "guardrail",
                "derivation": identity_derivation(0),
            }
        ],
    )
    packet.pop(_RESEARCH_HOLD, None)
    return packet


def attach_offline(
    packet: dict[str, Any],
    *,
    notes: str,
    schema_id: str,
    handoff: dict[str, Any],
    kill_criteria: list[dict[str, Any]],
    include_fixture_replay: bool = True,
) -> dict[str, Any]:
    """Packaging-recipe path. Does not call an adapter."""
    return attach_v12(
        packet,
        notes=notes,
        research_policy={"enabled": False, "offline": True},
        queries=[],
        schema_id=schema_id,
        handoff=handoff,
        kill_criteria=kill_criteria,
        include_fixture_replay=include_fixture_replay,
    )
