#!/usr/bin/env python3
"""Stdlib client for TypeSafe System One (Jev).

Jev answers Choice, Score, and Noul questions. It does not return prose.
The key is read from ``TYPESAFE_AI_API_KEY`` and is never logged or copied
into an error message. Outgoing state is checked by ``privacy_preflight``
before live network egress, redirects are refused, and response bodies are
capped at ``MAX_RESPONSE_BYTES``.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from ng.net_guard import DEFAULT_MAX_BODY_BYTES, NoRedirectHandler, read_limited  # noqa: E402
from ng.secrets import scan_preflight  # noqa: E402

ENV_KEY = "TYPESAFE_AI_API_KEY"
JEV_URL = "https://api.typesafe.ai/v1/systemone"
JEV_MODEL = "jev-latest"
MAX_RESPONSE_BYTES = DEFAULT_MAX_BODY_BYTES


class JevError(RuntimeError):
    """Jev call failed. The message never includes the API key."""


def system_one(
    state: Any,
    questions: dict[str, Any],
    *,
    transport: Callable[..., Any] | None = None,
    model: str = JEV_MODEL,
) -> dict[str, Any]:
    """POST /v1/systemone. ``transport`` replaces urllib in tests.

    ``transport`` receives the JSON body bytes and returns response bytes
    or text. The live path reads the key from the environment only, blocks
    secret-like outgoing payloads, refuses HTTP redirects, and caps body reads.
    """
    key = os.environ.get(ENV_KEY, "")
    if transport is None and (not isinstance(key, str) or not key.strip()):
        raise JevError("TYPESAFE_AI_API_KEY is not set")
    serialized_body = json.dumps({"model": model, "state": state, "questions": questions})
    if transport is None and not scan_preflight(serialized_body)["safe_for_egress"]:
        raise JevError("Jev payload blocked by privacy preflight")
    payload = serialized_body.encode("utf-8")
    if transport is not None:
        raw = transport(payload)
    else:
        req = urllib.request.Request(
            JEV_URL,
            data=payload,
            method="POST",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "User-Agent": "neon-genie-judge/4.0",
            },
        )
        opener = urllib.request.build_opener(NoRedirectHandler)
        try:
            with opener.open(req, timeout=30) as resp:
                raw = read_limited(resp, MAX_RESPONSE_BYTES)
        except urllib.error.HTTPError as exc:
            raise JevError(f"Jev HTTP {exc.code}") from None
        except urllib.error.URLError:
            raise JevError("Jev request failed") from None
        if len(raw) > MAX_RESPONSE_BYTES:
            raise JevError("Jev response exceeded body cap")
    if isinstance(raw, bytes):
        text = raw.decode("utf-8", errors="replace")
    else:
        text = str(raw)
    if key and key in text:
        text = text.replace(key, "[redacted]")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        raise JevError("Jev returned non-JSON") from None
    if not isinstance(parsed, dict):
        raise JevError("Jev returned a non-object")
    return parsed
