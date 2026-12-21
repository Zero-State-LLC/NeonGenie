"""Stdlib-only JSON Schema validator for Neon Genie packets.

Supports:
  - type (scalar or union list)
  - required, properties, additionalProperties (bool or subschema)
  - items, minItems, maxItems, uniqueItems
  - enum, const
  - pattern, minLength, maxLength
  - minimum, maximum
  - local $ref (`#/$defs/...` or `#/definitions/...`)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int) and not isinstance(value, bool):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def type_matches(value: Any, expected: str) -> bool:
    actual = type_name(value)
    if expected == "number":
        return actual in {"number", "integer"}
    if expected == "integer":
        return actual == "integer"
    return actual == expected


def _resolve_ref(
    ref: str,
    root_schema: dict[str, Any],
    schema_dir: Path | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    if not isinstance(ref, str) or not ref:
        return None, root_schema
    if ref.startswith("#/"):
        node: Any = root_schema
        for part in ref[2:].split("/"):
            key = part.replace("~1", "/").replace("~0", "~")
            if isinstance(node, dict) and key in node:
                node = node[key]
            else:
                return None, root_schema
        return (node if isinstance(node, dict) else None), root_schema
    # Relative sibling file ref (e.g. "privacy-context.schema.json" or "foo.json#/$defs/bar")
    if schema_dir is not None and not ref.startswith(("http://", "https://")):
        file_part, _, frag = ref.partition("#")
        target = (schema_dir / file_part).resolve()
        if target.is_file():
            try:
                loaded = json.loads(target.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                return None, root_schema
            if not isinstance(loaded, dict):
                return None, root_schema
            if frag:
                sub, new_root = _resolve_ref("#" + frag, loaded, target.parent)
                return sub, new_root
            return loaded, loaded
    return None, root_schema


def validate_schema(
    instance: Any,
    schema: dict[str, Any],
    path: str = "$",
    *,
    root_schema: dict[str, Any] | None = None,
    schema_dir: Path | None = None,
) -> list[str]:
    """Validate ``instance`` against ``schema`` and return a list of errors."""
    errors: list[str] = []
    if not isinstance(schema, dict):
        return [f"{path}: schema must be object"]

    root = schema if root_schema is None else root_schema
    if "$ref" in schema:
        resolved, new_root = _resolve_ref(str(schema["$ref"]), root, schema_dir=schema_dir)
        if resolved is None:
            # Skip unresolvable external refs only when no schema_dir was supplied
            if schema_dir is None and not str(schema["$ref"]).startswith("#/"):
                return errors
            return [f"{path}: unresolvable $ref {schema['$ref']!r}"]
        merged = {**resolved, **{k: v for k, v in schema.items() if k != "$ref"}}
        schema = merged
        root = new_root

    expected_type = schema.get("type")
    if isinstance(expected_type, str):
        if not type_matches(instance, expected_type):
            errors.append(
                f"{path}: expected type {expected_type}, got {type_name(instance)}"
            )
            return errors
    elif isinstance(expected_type, list):
        if not any(type_matches(instance, t) for t in expected_type if isinstance(t, str)):
            errors.append(
                f"{path}: expected one of {expected_type}, got {type_name(instance)}"
            )
            return errors

    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value {instance!r} not in enum {schema['enum']}")

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {instance!r}")

    if isinstance(instance, str):
        if "pattern" in schema and not re.search(str(schema["pattern"]), instance):
            errors.append(f"{path}: string does not match pattern {schema['pattern']}")
        if "minLength" in schema and len(instance) < int(schema["minLength"]):
            errors.append(f"{path}: string shorter than minLength {schema['minLength']}")
        if "maxLength" in schema and len(instance) > int(schema["maxLength"]):
            errors.append(f"{path}: string longer than maxLength {schema['maxLength']}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: value {instance} below minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: value {instance} above maximum {schema['maximum']}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < int(schema["minItems"]):
            errors.append(f"{path}: array shorter than minItems {schema['minItems']}")
        if "maxItems" in schema and len(instance) > int(schema["maxItems"]):
            errors.append(f"{path}: array longer than maxItems {schema['maxItems']}")
        if schema.get("uniqueItems") is True:
            seen_items: set[str] = set()
            for idx, item in enumerate(instance):
                token = json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                if token in seen_items:
                    errors.append(f"{path}[{idx}]: duplicate item violates uniqueItems")
                seen_items.add(token)

    if isinstance(instance, dict) and schema.get("type", "object") in ("object", None, ["object"]):
        required = schema.get("required") or []
        for key in required:
            if key not in instance:
                errors.append(f"{path}: missing required property: {key}")
        props = schema.get("properties") or {}
        for key, subschema in props.items():
            if key in instance and isinstance(subschema, dict) and subschema:
                if any(
                    k in subschema
                    for k in (
                        "type",
                        "required",
                        "properties",
                        "items",
                        "enum",
                        "const",
                        "pattern",
                        "minLength",
                        "maxLength",
                        "minItems",
                        "maxItems",
                        "minimum",
                        "maximum",
                        "additionalProperties",
                        "$ref",
                    )
                ):
                    errors.extend(
                        validate_schema(
                            instance[key],
                            subschema,
                            f"{path}.{key}",
                            root_schema=root,
                            schema_dir=schema_dir,
                        )
                    )
        addl = schema.get("additionalProperties")
        if addl is False:
            for key in instance:
                if key not in props:
                    errors.append(f"{path}: unexpected additional property: {key}")
        elif isinstance(addl, dict) and addl:
            for key, val in instance.items():
                if key not in props:
                    errors.extend(
                        validate_schema(
                            val,
                            addl,
                            f"{path}.{key}",
                            root_schema=root,
                            schema_dir=schema_dir,
                        )
                    )

    if isinstance(instance, list) and isinstance(schema.get("items"), dict):
        item_schema = schema["items"]
        if item_schema:
            for i, item in enumerate(instance):
                errors.extend(
                    validate_schema(
                        item,
                        item_schema,
                        f"{path}[{i}]",
                        root_schema=root,
                        schema_dir=schema_dir,
                    )
                )

    return errors
