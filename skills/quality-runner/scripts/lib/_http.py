"""One HTTP call for every script that talks to a network host (stdlib only). Only scripts the user opted into call
it: the telemetry export (`[observability]`), `preflight.py` and `api-call.py` (the hosts of `envs.list`).

  request(method, url, body=None, headers=None, timeout=30) -> Response(status, body)
      An HTTP error status is a Response, not an exception (the server answered). A host that cannot be reached
      raises Unreachable, with a short reason.
      Redirects are not followed: a 3xx is the Response. urllib would resend every header, Authorization included,
      to whatever host the redirect names.
  send_json(url, obj, headers, timeout)   POST a JSON body; raises HttpError on a status >= 300
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import NamedTuple

USER_AGENT = "quality-runner"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None                           # urllib then raises HTTPError with the 3xx: returned as a Response


_OPENER = urllib.request.build_opener(_NoRedirect)


class Response(NamedTuple):
    status: int
    body: bytes


class Unreachable(Exception):
    """No HTTP answer: DNS, connection refused, timeout, TLS."""


class HttpError(Exception):
    """An HTTP answer with an error status where the caller needs success."""

    def __init__(self, url: str, status: int, body: bytes = b""):
        super().__init__(f"HTTP {status} from {url}")
        self.status, self.body = status, body


def request(method: str, url: str, body: bytes | None = None, headers: dict | None = None,
            timeout: float = 30) -> Response:
    req = urllib.request.Request(url, data=body, method=method,
                                 headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with _OPENER.open(req, timeout=timeout) as resp:      # noqa: S310 - a host the user configured
            return Response(resp.status, resp.read())
    except urllib.error.HTTPError as error:
        return Response(error.code, error.read() or b"")
    except Exception as error:  # noqa: BLE001 - URLError, socket timeout, TLS, ... all mean "no answer"
        raise Unreachable(f"{type(error).__name__}: {str(getattr(error, 'reason', error))[:80]}") from error


def send_json(url: str, obj, headers: dict | None = None, timeout: float = 30) -> Response:
    response = request("POST", url, json.dumps(obj, ensure_ascii=False).encode(),
                {"Content-Type": "application/json", **(headers or {})}, timeout)
    if response.status >= 300:
        raise HttpError(url, response.status, response.body)
    return response
