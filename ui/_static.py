"""The built web app, ``ui/web/dist``. It is served without the token because it holds no project data: the page asks
for the token and sends it with its API calls.
"""
from __future__ import annotations

from pathlib import Path

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".woff2": "font/woff2"}
# The page loads only its own files and talks only to this server, whatever a document it shows contains.
POLICY = "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; object-src 'none'"


def find(root: Path, target: str) -> tuple[bytes, str] | None:
    """``(body, content type)`` for a request path, None when the build has no such file."""
    path = target.split("?", 1)[0]
    wanted = "index.html" if path == "/" else path.removeprefix("/")
    # Served only when it is in the listing, so a request cannot name a path outside the build.
    for file in root.rglob("*"):
        kind = TYPES.get(file.suffix)
        if kind and file.is_file() and file.relative_to(root).as_posix() == wanted:
            return file.read_bytes(), kind
    return None
