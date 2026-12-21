"""Shared deterministic I/O, hashing, semver, and minimal YAML utilities.

Stdlib Python 3 only. Single canonical implementation used across Neon Genie
packaging scripts so hashing, timestamps, JSON, and YAML subset parsing never
drift across modules.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    """Return canonical ISO-8601 UTC timestamp (`YYYY-MM-DDTHH:MM:SSZ`)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    """Return lowercase hex SHA-256 digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    """Return lowercase hex SHA-256 digest of UTF-8 text."""
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: Path) -> str:
    """Stream-hash a file to lowercase hex SHA-256."""
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_json(obj: Any) -> str:
    """Return canonical SHA-256 of sorted-key compact JSON."""
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256_text(raw)


def load_json(path: Path) -> Any:
    """Read and parse UTF-8 JSON file."""
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    """Write formatted UTF-8 JSON with trailing newline, creating parent dirs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def semver_parts(version: Any) -> tuple[int, int, int] | None:
    """Parse ``major.minor.patch`` into a 3-tuple of ints, else ``None``."""
    if not isinstance(version, str):
        return None
    bits = version.strip().split(".")
    if len(bits) != 3:
        return None
    try:
        return int(bits[0]), int(bits[1]), int(bits[2])
    except ValueError:
        return None


def semver_ge(version: Any, minimum: str) -> bool:
    """True if ``version`` is a semver string >= ``minimum``."""
    if not isinstance(version, str):
        return False
    left = semver_parts(version)
    right = semver_parts(minimum)
    if left is None or right is None:
        return version == minimum
    return left >= right


def strip_yaml_scalar(raw: str) -> Any:
    """Parse a scalar value from the Neon Genie constrained YAML subset."""
    s = raw.strip()
    if not s or s.startswith("#"):
        return None
    if "#" in s and not (s.startswith('"') or s.startswith("'")):
        # Strip inline comment only when preceded by whitespace or at start
        in_sq = False
        in_dq = False
        for idx, ch in enumerate(s):
            if ch == "'" and not in_dq:
                in_sq = not in_sq
            elif ch == '"' and not in_sq:
                in_dq = not in_dq
            elif ch == "#" and not in_sq and not in_dq and (idx == 0 or s[idx - 1].isspace()):
                s = s[:idx].rstrip()
                break
    if not s:
        return None
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [strip_yaml_scalar(part) for part in inner.split(",")]
    if s == "{}":
        return {}
    low = s.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in {"null", "~", "none"}:
        return None
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    return s


def parse_simple_yaml(text: str, *, strict: bool = True) -> dict[str, Any]:
    """Parse a constrained YAML subset: nested maps + lists of scalars/maps.

    Supports indentation-nested dicts, lists of scalars, lists of dicts,
    inline lists ``[a, b]``, quoted strings, booleans, ints, nulls, and
    ``#`` comments. When ``strict=True``, raises ``ValueError`` on malformed
    lines; when ``strict=False``, skips unrecognized prose lines (useful for
    loose brief YAML).
    """
    lines = text.splitlines()
    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]

    def current_container(indent: int) -> Any:
        while len(stack) > 1 and stack[-1][0] >= indent:
            stack.pop()
        return stack[-1][1]

    def peek_next(start: int) -> tuple[int, str] | None:
        j = start
        while j < len(lines):
            raw_line = lines[j]
            if raw_line.strip() and not raw_line.lstrip().startswith("#"):
                return len(raw_line) - len(raw_line.lstrip(" ")), raw_line.strip()
            j += 1
        return None

    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        indent = len(line) - len(line.lstrip(" "))
        content = line.strip()
        cont = current_container(indent)

        if content.startswith("- "):
            item_raw = content[2:].strip()
            if isinstance(cont, list):
                if ":" in item_raw and not item_raw.startswith(("{", "[", '"', "'")):
                    key, _, val = item_raw.partition(":")
                    k = key.strip()
                    v = val.strip()
                    obj: dict[str, Any] = {}
                    if v == "":
                        nxt = peek_next(i + 1)
                        if nxt and nxt[0] > indent and nxt[1].startswith("- "):
                            child_list: list[Any] = []
                            obj[k] = child_list
                            cont.append(obj)
                            stack.append((indent, obj))
                            stack.append((indent + 1, child_list))
                        elif nxt and nxt[0] > indent:
                            child_map: dict[str, Any] = {}
                            obj[k] = child_map
                            cont.append(obj)
                            stack.append((indent, obj))
                            stack.append((indent + 1, child_map))
                        else:
                            obj[k] = None
                            cont.append(obj)
                            stack.append((indent, obj))
                    else:
                        obj[k] = strip_yaml_scalar(v)
                        cont.append(obj)
                        stack.append((indent, obj))
                else:
                    cont.append(strip_yaml_scalar(item_raw))
            elif strict:
                raise ValueError(f"list item under non-list at line {i + 1}: {line}")
            i += 1
            continue

        if ":" in content:
            key, _, val = content.partition(":")
            key = key.strip().strip('"').strip("'")
            val = val.strip()
            if not isinstance(cont, dict):
                if stack and isinstance(stack[-1][1], dict) and stack[-1][0] == indent:
                    cont = stack[-1][1]
                elif strict:
                    raise ValueError(f"map key under non-map at line {i + 1}: {line}")
                else:
                    i += 1
                    continue
            if val == "" or val.startswith("#"):
                nxt = peek_next(i + 1)
                if nxt and nxt[0] > indent and nxt[1].startswith("- "):
                    child_l: list[Any] = []
                    cont[key] = child_l
                    stack.append((indent, child_l))
                elif nxt and nxt[0] > indent:
                    child_m: dict[str, Any] = {}
                    cont[key] = child_m
                    stack.append((indent, child_m))
                else:
                    cont[key] = {}
            else:
                cont[key] = strip_yaml_scalar(val)
            i += 1
            continue

        if strict:
            raise ValueError(f"unparsed YAML line {i + 1}: {line}")
        i += 1
    return root
