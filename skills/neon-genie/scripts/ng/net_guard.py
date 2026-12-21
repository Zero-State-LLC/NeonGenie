"""Network egress safety guards: SSRF defense, redirect control, bounded reads.

Stdlib Python 3 only. Shared across ``research_mode.py``, ``firecrawl_client.py``,
and ``jev_client.py``.
"""

from __future__ import annotations

import ipaddress
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_MAX_BODY_BYTES = 2 * 1024 * 1024

_BLOCKED_HOSTS = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "metadata",
    }
)
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")


def _ip_is_blocked(addr: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_public_url(url: str, *, resolve_dns: bool = False) -> tuple[bool, str]:
    """Fail-closed check that ``url`` targets a public http(s) host, not SSRF."""
    if not isinstance(url, str) or not url.strip():
        return False, "unsupported_scheme"
    parts = urllib.parse.urlsplit(url.strip())
    if parts.scheme not in {"http", "https"}:
        return False, "unsupported_scheme"
    host = (parts.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False, "missing_host"
    if host in _BLOCKED_HOSTS or any(host.endswith(suf) for suf in _BLOCKED_SUFFIXES):
        return False, "blocked_private_host"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if _ip_is_blocked(ip):
            return False, "blocked_private_host"
        return True, ""
    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80))
        except OSError:
            return False, "dns_failed"
        for _fam, _type, _proto, _canon, sockaddr in infos:
            try:
                resolved_ip = ipaddress.ip_address(sockaddr[0])
            except ValueError:
                continue
            if _ip_is_blocked(resolved_ip):
                return False, "blocked_private_host"
    return True, ""


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse HTTP redirects so API keys and host bindings never leak."""

    def redirect_request(
        self,
        req: Any,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        raise urllib.error.HTTPError(req.full_url, code, msg, headers, fp)


class SafePublicRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Allow redirects only when every target hop passes ``validate_public_url``."""

    def redirect_request(
        self,
        req: Any,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> Any:
        ok, reason = validate_public_url(newurl, resolve_dns=True)
        if not ok:
            raise urllib.error.HTTPError(req.full_url, code, f"blocked_redirect:{reason}", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read_limited(source: Any, max_bytes: int = DEFAULT_MAX_BODY_BYTES) -> bytes:
    """Read at most ``max_bytes + 1`` bytes so callers detect cap overflow without OOM."""
    raw = source.read(max_bytes + 1)
    if not isinstance(raw, (bytes, bytearray)):
        return b""
    return bytes(raw)
