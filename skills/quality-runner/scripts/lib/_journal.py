"""Run-journal reading helpers shared by the Phase 5 guards (live window, gate markers).

A run journal is a Markdown file in ``cfg.qa.runs`` with a YAML-ish header (``status: in-progress``) and HTML-comment
markers (see docs/event-schema.md). Marker keywords are English.
"""
from __future__ import annotations

import re
from pathlib import Path


HEAD_CHARS = 1200

# --- marker keyword alternatives ---------------------------------------------------------------------
LIVE_PHASE = r"P5"
K_PLAN = r"PLAN"
K_CARD = r"(?:CARD|UNIT)"
K_DISPATCHER = r"DISPATCHER"
K_CLOSED = r"CLOSED"
K_ABORTED = r"ABORTED"
A_CARDS = r"(?:cards|units)"
A_REASON = r"reason"
REASON_OK = re.compile(r"^(?:human|flaky|unstable)", re.I)


def header_field(text: str, key: str) -> str | None:
    """A flat `key: value` of the journal header (the run journal template's first lines), or None."""
    match = re.search(rf"^{re.escape(key)}:\s*(.+?)\s*$", text[:HEAD_CHARS], re.M)
    return match.group(1) if match else None


def header_field_of(path, key: str) -> str | None:
    try:
        return header_field(Path(path).read_text(encoding="utf-8"), key)
    except OSError:
        return None


def status_in_progress(text: str) -> bool:
    return bool(re.search(r"^status:\s*in-progress", text[:HEAD_CHARS], re.M))


def list_journals(runs_dir: Path) -> list[Path]:
    if not runs_dir.is_dir():
        return []
    return sorted(path for path in runs_dir.glob("*.md") if path.name.lower() != "readme.md"
                  and not path.name.endswith(".events.jsonl"))


def live_window(runs_dir: Path, sid: str):
    """The Phase 5 window of this session: ``None`` or ``(journal, dispatcher_exception_active)``.

    Open = a journal with ``status: in-progress``, a P5-PLAN marker owned by ``sid`` and no CLOSED/ABORTED marker of
    that session after the plan.
    """
    if not sid:
        return None
    esc = re.escape(sid)
    for journal in list_journals(runs_dir):
        try:
            text = journal.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if not status_in_progress(text):
            continue
        plans = list(re.finditer(rf"<!--\s*{LIVE_PHASE}-{K_PLAN}\s+session={esc}\b[^>]*-->", text))
        if not plans:
            continue
        tail = text[plans[-1].end():]
        if re.search(rf"<!--\s*{LIVE_PHASE}-(?:{K_CLOSED}|{K_ABORTED})\s+session={esc}\b", tail):
            continue
        last = None
        for marker in re.finditer(rf"<!--\s*{LIVE_PHASE}-({K_DISPATCHER}|{K_CARD})\s+session={esc}\b(.*?)-->", tail):
            last = marker
        exc = False
        if last and re.fullmatch(K_DISPATCHER, last.group(1)):
            why = re.search(rf'{A_REASON}="([^"]*)"', last.group(2))
            exc = bool(why and REASON_OK.search(why.group(1).strip()))
        return journal, exc
    return None
