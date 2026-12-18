"""Small git repositories for the commit checks."""
from __future__ import annotations

import subprocess
from pathlib import Path


def git(repo, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, files: dict[str, str], message: str) -> str:
    """Write the files, commit them all, return the new HEAD sha."""
    for relative, body in files.items():
        path = Path(repo) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def clone(source, target, depth: int | None = None) -> None:
    subprocess.run(["git", "clone", "-q", *(["--depth", str(depth)] if depth else []), f"file://{source}", str(target)],
                   check=True, capture_output=True)
