"""Machine-local places of the package (outside every repository). One definition, so a guard that must keep a
role away from a place and the script that writes there agree on where it is.

  home()                 $QUALITY_RUNNER_HOME, else ~/.quality-runner
  state(leaf)            home()/leaf - gate counters, buffers, export state
  tokens()               home()/tokens - api-call.py's login cache (no role may read it)
  quarantine(cfg)        `security.quarantine_dir` (default home()/quarantine) - text kept out of the agent's context
  mentions(text, place)  True when a path or a command names `place` (as written, with ~, or expanded)
"""
from __future__ import annotations

import os
from pathlib import Path


def home() -> Path:
    return Path(os.environ.get("QUALITY_RUNNER_HOME") or os.path.join(os.path.expanduser("~"), ".quality-runner"))


def state(leaf: str) -> Path:
    return home() / leaf


def tokens() -> Path:
    return state("tokens")


def quarantine(cfg) -> Path:
    folder = cfg.value("security.quarantine_dir") if cfg is not None else None
    return Path(os.path.expanduser(str(folder))) if folder else state("quarantine")


def mentions(text: str, place: Path) -> bool:
    """True when `text` (a path, a command, a search pattern) names `place`, written out, with `~` or `$HOME`."""
    if not text:
        return False
    place_text = str(place)
    forms = {place_text}
    home_dir = os.path.expanduser("~")
    if place_text.startswith(home_dir + os.sep):
        forms.add("~" + place_text[len(home_dir):])
        forms.add("$HOME" + place_text[len(home_dir):])
    expanded = os.path.expandvars(os.path.expanduser(text))
    return any(form in text or form in expanded for form in forms)
