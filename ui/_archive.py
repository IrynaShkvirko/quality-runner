"""The runs put out of the lists, by key or journal name. One file per project, beside the saved runs."""
from __future__ import annotations

import json
import os
from pathlib import Path

import _config
import _saved


def file(cfg: _config.Config) -> Path:
    return _saved.file(cfg).with_suffix(".archived.json")


def read(cfg: _config.Config) -> set[str]:
    try:
        found = json.loads(file(cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {name for name in found if isinstance(name, str)} if isinstance(found, list) else set()


def write(cfg: _config.Config, names: set[str]) -> None:
    """Whole or not at all, as the saved runs are."""
    path = file(cfg)
    part = path.with_suffix(".part")
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as out:
        json.dump(sorted(names), out)
    os.replace(part, path)
