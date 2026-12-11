"""Run-journal reading helpers shared by the Phase 5 guards (live window, gate markers).

A run journal is a Markdown file in ``cfg.qa.runs`` with a YAML-ish header (``status: in-progress``) and HTML-comment
markers (see docs/event-schema.md). Marker keywords are English; the old Ukrainian keywords of older run journals are accepted in
the clearly marked COMPAT branches below and can be deleted once no open run uses them.
"""
from __future__ import annotations

import re
from pathlib import Path

import _config

HEAD_CHARS = 1200

# --- marker keyword alternatives ---------------------------------------------------------------------
P5 = rf"(?:P5|{_config.LEGACY_LETTER}3)"             # COMPAT: the old number of the live-verification phase
K_PLAN = r"(?:PLAN|ПЛАН)"                        # COMPAT: ПЛАН
K_CARD = r"(?:CARD|КАРТКА|UNIT|ОДИНИЦЯ)"          # COMPAT: КАРТКА / ОДИНИЦЯ
K_DISPATCHER = r"(?:DISPATCHER|ДИСПЕТЧЕР)"       # COMPAT: ДИСПЕТЧЕР
K_CLOSED = r"(?:CLOSED|ЗАКРИТО)"                 # COMPAT: ЗАКРИТО
K_ABORTED = r"(?:ABORTED|ПЕРЕРВАНО)"             # COMPAT: ПЕРЕРВАНО
A_CARDS = r"(?:cards|units|карток|одиниць)"      # COMPAT: карток / одиниць
A_REASON = r"(?:reason|причина)"                 # COMPAT: причина
REASON_OK = re.compile(r"^(?:human|flaky|unstable|людина|нестійкість)", re.I)   # COMPAT: людина / нестійкість


def status_in_progress(text: str) -> bool:
    return bool(re.search(r"^status:\s*in-progress", text[:HEAD_CHARS], re.M))


def list_journals(runs_dir: Path) -> list[Path]:
    if not runs_dir.is_dir():
        return []
    return sorted(p for p in runs_dir.glob("*.md") if p.name.lower() != "readme.md"
                  and not p.name.endswith(".events.jsonl"))


def live_window(runs_dir: Path, sid: str):
    """The Phase 5 window of this session: ``None`` or ``(journal, dispatcher_exception_active)``.

    Open = a journal with ``status: in-progress``, a P5-PLAN marker owned by ``sid`` and no CLOSED/ABORTED marker of
    that session after the plan.
    """
    if not sid:
        return None
    esc = re.escape(sid)
    for f in list_journals(runs_dir):
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if not status_in_progress(text):
            continue
        plans = list(re.finditer(rf"<!--\s*{P5}-{K_PLAN}\s+session={esc}\b[^>]*-->", text))
        if not plans:
            continue
        tail = text[plans[-1].end():]
        if re.search(rf"<!--\s*{P5}-(?:{K_CLOSED}|{K_ABORTED})\s+session={esc}\b", tail):
            continue
        last = None
        for m in re.finditer(rf"<!--\s*{P5}-({K_DISPATCHER}|{K_CARD})\s+session={esc}\b(.*?)-->", tail):
            last = m
        exc = False
        if last and re.fullmatch(K_DISPATCHER, last.group(1)):
            why = re.search(rf'{A_REASON}="([^"]*)"', last.group(2))
            exc = bool(why and REASON_OK.search(why.group(1).strip()))
        return f, exc
    return None
