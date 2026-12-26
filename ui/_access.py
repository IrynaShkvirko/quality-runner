"""Who may call the UI server. Adapted from jarvis-agent, ``engine/src/presentation/http/owner-guard.ts`` at commit
741cd75, Copyright (c) 2026 Ivan Lapa, MIT License; the secret token and the host check are new here.

The agent runs on the same machine, and the security guard lets it reach localhost, so "local" proves nothing: without
a secret it could answer its own gate. Every request therefore carries the token the server made at start-up.
"""
from __future__ import annotations

import hmac
from collections.abc import Mapping

SAFE_METHODS = ("GET", "HEAD")


def _hosts(port: int) -> tuple[str, str]:
    return f"127.0.0.1:{port}", f"localhost:{port}"


def host_refusal(headers: Mapping[str, str], port: int) -> tuple[int, str] | None:
    """The part of ``refusal`` that also guards what is served without the token."""
    # A web page can point its own domain at 127.0.0.1 (DNS rebinding); its requests carry that domain as Host.
    if headers.get("Host") not in _hosts(port):
        return 403, "unknown host"
    return None


def refusal(method: str, headers: Mapping[str, str], token: str, port: int) -> tuple[int, str] | None:
    """``(status, reason)`` for a request to refuse, None for one to serve."""
    refused = host_refusal(headers, port)
    if refused:
        return refused
    hosts = _hosts(port)
    origin = headers.get("Origin")
    if method not in SAFE_METHODS and origin is not None and origin not in [f"http://{host}" for host in hosts]:
        return 403, "cross-origin request"
    scheme, _, given = (headers.get("Authorization") or "").partition(" ")
    if scheme != "Bearer" or not hmac.compare_digest(given.encode(), token.encode()):
        return 401, "missing or wrong token"
    return None
