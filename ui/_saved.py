"""The started runs of a project, kept on this machine so that a restart of the server shows them again: their cards,
questions and conversations. One file per project under the package's state folder, outside the repository,
readable by you alone. Secrets are masked before anything is written.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from pathlib import Path

import _config
import _paths

VERSION = 2
SHAPE = {"state": dict, "arguments": str, "extra": list, "thread": list}


def file(cfg: _config.Config) -> Path:
    return _paths.state("web") / f"{hashlib.sha256(str(cfg.root.resolve()).encode()).hexdigest()[:16]}.json"


def masked(value: object, mask: Callable[[str], str]) -> object:
    if isinstance(value, dict):
        return {key: masked(item, mask) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [masked(item, mask) for item in value]
    return mask(value) if isinstance(value, str) else value


def write(path: Path, runs: list[dict]) -> None:
    """Whole or not at all. A disk that refuses costs the history, never the run."""
    part = path.with_suffix(".part")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as out:
            json.dump({"version": VERSION, "runs": runs}, out)
        os.replace(part, path)
    except OSError:
        return


def read(path: Path) -> list[dict]:
    """The saved runs, oldest first. None without a file, and for one that cannot be read or has another form."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(saved, dict):
        return []
    # version 1 held one run
    runs = [saved] if saved.get("version") == 1 else saved.get("runs") if saved.get("version") == VERSION else []
    return [run for run in runs if isinstance(run, dict)
            and all(isinstance(run.get(key), kind) for key, kind in SHAPE.items())] if isinstance(runs, list) else []
