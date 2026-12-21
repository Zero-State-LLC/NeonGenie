#!/usr/bin/env python3
"""Data-driven multi-recipe packaging runner for Neon Genie (stdlib only).

Loads declarative recipe manifests from ``templates/recipes/*.recipe.json``.
Adding a new packaging recipe requires only a new JSON manifest — no Python
boilerplate. Strictly advisory_only (grants_execution: false).

Usage:
  python scripts/recipe_run.py --list
  python scripts/recipe_run.py --name product-audit
  python scripts/recipe_run.py --name zero-option --out out/neon-genie/zero-option
  python scripts/recipe_run.py --name fragmentation
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any, Callable

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import packet_compose  # noqa: E402
import recipe_common as rc  # noqa: E402

SKILL_ROOT = rc.SKILL_ROOT
RECIPES_DIR = SKILL_ROOT / "templates" / "recipes"

RecipeFn = Callable[[Path], int]


def load_recipe_specs(recipes_dir: Path = RECIPES_DIR) -> dict[str, dict[str, Any]]:
    """Discover and parse all declarative ``*.recipe.json`` manifests."""
    specs: dict[str, dict[str, Any]] = {}
    if not recipes_dir.is_dir():
        return specs
    for path in sorted(recipes_dir.glob("*.recipe.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        name = str(data.get("name") or path.name.removesuffix(".recipe.json")).strip()
        if name:
            specs[name] = data
    return specs


def execute_recipe(spec: dict[str, Any], out: Path) -> int:
    """Execute one declarative recipe manifest into ``out``."""
    out.mkdir(parents=True, exist_ok=True)
    name = str(spec["name"])
    brief = SKILL_ROOT / str(spec["brief"])
    route = rc.route_request(brief)
    rc.write_json(out / "profile-route.json", route)
    profiles = list(route.get("selected") or spec.get("default_profiles") or ["core"])

    artifacts: list[Path] = [out / "profile-route.json"]
    packets_for_receipt: list[Path] = []

    handoff_stub = spec.get("handoff_stub")
    handoff_path: Path | None = None
    if isinstance(handoff_stub, dict):
        payload = copy.deepcopy(handoff_stub.get("payload") or {})
        payload["profiles_loaded"] = profiles
        payload["brief"] = rc.rel(brief)
        handoff_path = out / str(handoff_stub["filename"])
        rc.write_json(handoff_path, payload)

    packet = copy.deepcopy(spec["packet"])
    attach_cfg = spec.get("attach_offline")
    if isinstance(attach_cfg, dict):
        packet = packet_compose.attach_offline(
            packet,
            notes=brief.read_text(encoding="utf-8"),
            schema_id=str(attach_cfg["schema_id"]),
            handoff=copy.deepcopy(attach_cfg.get("handoff") or {}),
            kill_criteria=copy.deepcopy(attach_cfg.get("kill_criteria") or []),
        )

    packet_path = out / str(spec["packet_filename"])
    packet_compose.write_packet(packet_path, packet)
    packet_type = spec.get("packet_type")
    if packet_type:
        rc.validate_packet(packet_path, str(packet_type))

    packets_for_receipt.append(packet_path)
    artifacts.append(packet_path)
    if handoff_path is not None:
        packets_for_receipt.append(handoff_path)
        artifacts.append(handoff_path)

    data_requests = copy.deepcopy(spec.get("data_requests"))
    if isinstance(data_requests, list) and data_requests:
        dr_path = out / "data-requests.json"
        rc.write_json(dr_path, data_requests)
        artifacts.append(dr_path)
    else:
        data_requests = None

    receipt_cfg = spec.get("receipt") or {}
    receipt_path = out / "run-receipt.json"
    rc.build_receipt(
        receipt_path,
        profiles,
        status=str(receipt_cfg.get("status") or "PROPOSED"),
        promotion_state=str(receipt_cfg.get("promotion_state") or "CONCEPTUAL"),
        not_computable=receipt_cfg.get("not_computable"),
        packets=packets_for_receipt,
        data_requests=data_requests,
        brief=brief,
    )
    artifacts.append(receipt_path)
    artifacts.append(out / "recipe-summary.json")

    return rc.finish(
        recipe=name,
        brief=brief,
        out=out,
        route=route,
        artifacts=artifacts,
        extra=copy.deepcopy(spec.get("extra")),
    )


def _make_recipe_runner(spec: dict[str, Any]) -> RecipeFn:
    def _runner(out: Path) -> int:
        return execute_recipe(spec, out)

    _runner.__name__ = "recipe_" + str(spec["name"]).replace("-", "_")
    return _runner


RECIPE_SPECS: dict[str, dict[str, Any]] = load_recipe_specs()
RECIPES: dict[str, RecipeFn] = {
    name: _make_recipe_runner(spec) for name, spec in RECIPE_SPECS.items()
}

# Export backward-compatible recipe_<slug> callables (e.g. recipe_product_audit).
for _recipe_name, _recipe_fn in RECIPES.items():
    globals()["recipe_" + _recipe_name.replace("-", "_")] = _recipe_fn


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Neon Genie packaging recipes")
    parser.add_argument("--list", action="store_true", help="List recipe names")
    parser.add_argument(
        "--name",
        default="product-audit",
        help=f"Recipe name (default product-audit). Known: {', '.join(sorted(RECIPES))}",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output directory (default out/neon-genie/<name>)",
    )
    args, _unknown = parser.parse_known_args(argv)

    if args.list:
        for name in sorted(RECIPES):
            print(name)
        return 0

    name = args.name
    if name not in RECIPES:
        print(f"FAIL: unknown recipe {name!r}", file=sys.stderr)
        print(f"  known: {', '.join(sorted(RECIPES))}", file=sys.stderr)
        return 1

    out = args.out or (SKILL_ROOT / "out" / "neon-genie" / name)
    out.mkdir(parents=True, exist_ok=True)
    try:
        return RECIPES[name](out)
    except RuntimeError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
