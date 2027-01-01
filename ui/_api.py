"""The read-only API: a request target -> (status, JSON value).

GET /api/usage · /api/runs · /api/runs/{id} · /api/runs/{id}/events · /api/documents · /api/documents/content?path=…
"""
from __future__ import annotations

from urllib.parse import parse_qs, unquote, urlsplit

import _config
import _runs

NOT_FOUND = (404, {"error": "not found"})


def _found(key: str, value: object) -> tuple[int, dict]:
    return NOT_FOUND if value is None else (200, {key: value})


def respond(cfg: _config.Config, target: str) -> tuple[int, dict]:
    url = urlsplit(target)
    parts = [unquote(part) for part in url.path.split("/")[1:]]
    try:
        match parts:
            case ["api", "usage"]:
                return 200, _runs.usage(cfg)
            case ["api", "runs"]:
                return 200, {"runs": _runs.list_runs(cfg)}
            case ["api", "runs", run]:
                return _found("run", _runs.get_run(cfg, run))
            case ["api", "runs", run, "events"]:
                return _found("events", _runs.get_events(cfg, run))
            case ["api", "documents"]:
                return 200, {"documents": _runs.list_documents(cfg)}
            case ["api", "documents", "content"]:
                name = parse_qs(url.query).get("path", [""])[0]
                return _found("document", _runs.get_document(cfg, name))
    except _runs.TooLarge as error:
        return 413, {"error": f"{error} is too large to show"}
    except _config.ConfigError as error:
        return 500, {"error": str(error)}
    except OSError:
        return NOT_FOUND    # removed or unreadable between the listing and the read
    return NOT_FOUND
