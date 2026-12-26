"""What the UI reads from a project's QA root: run journals, their event files, and the documents the runs produced.

Read-only. A request never becomes a path: a run or a document is served only when it is in the list built here.
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import _config
import _events
import _journal
import _phases
import _usage_view

MAX_BYTES = 2 * 1024 * 1024
HEADER_TEXT = ("date", "status", "platform", "env", "build")
HEADER_LISTS = ("modules", "phases")
# kind -> the config key whose folder holds it
DOCUMENTS = {"context": "context.file", "note": "qa.feature_notes", "test_cases": "qa.test_cases",
             "report": "reports.dir"}
SUFFIXES = (".md", ".json")


class TooLarge(Exception):
    pass


def _read(path: Path) -> str:
    with open(path, "rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise TooLarge(path.name)
    return data.decode("utf-8", errors="replace")


def _modified(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(timespec="seconds")


def _journals(cfg: _config.Config) -> dict[str, Path]:
    if cfg.is_none("qa.runs"):
        return {}
    return {path.stem: path for path in _journal.list_journals(cfg.abs(cfg.get("qa.runs")))}


def _events_file(journal: Path) -> Path:
    return Path(_events.event_file(str(journal)))


def _summary(run: str, journal: Path) -> dict:
    text = journal.read_text(encoding="utf-8", errors="replace")
    summary: dict = {"id": run, "modified": _modified(journal), "has_events": _events_file(journal).is_file()}
    for key in HEADER_TEXT:
        summary[key] = _journal.header_field(text, key) or ""
    for key in HEADER_LISTS:
        items = (_journal.header_field(text, key) or "").strip("[]").split(",")
        summary[key] = [item.strip() for item in items if item.strip()]
    return summary


def list_runs(cfg: _config.Config) -> list[dict]:
    """Newest first: a run file is named `{date}-{module}-{platform}.md`."""
    return [_summary(run, path) for run, path in sorted(_journals(cfg).items(), reverse=True)]


def _stamp(path: Path) -> tuple[int, int] | None:
    try:
        found = path.stat()
    except OSError:
        return None
    return found.st_mtime_ns, found.st_size


def stamps(cfg: _config.Config) -> dict[tuple[str, str], object]:
    """What the live feed compares: a run is its journal and its event file."""
    found: dict[tuple[str, str], object] = {("run", run): (_stamp(path), _stamp(_events_file(path)))
                                            for run, path in _journals(cfg).items()}
    found.update({("document", name): _stamp(path) for name, (_, path) in _documents(cfg).items()})
    return found


def usage(cfg: _config.Config) -> dict:
    return _usage_view.table(cfg, [(_summary(run, path), path, _events_file(path))
                                   for run, path in sorted(_journals(cfg).items(), reverse=True)])


def get_run(cfg: _config.Config, run: str) -> dict | None:
    journal = _journals(cfg).get(run)
    if journal is None:
        return None
    summary, text = _summary(run, journal), _read(journal)
    path = _events_file(journal)
    events = _events.read_events(str(path)) if path.is_file() else []
    return {**summary, "journal": text,
            "timeline": _phases.timeline(text, events, summary["status"], summary["phases"])}


def get_events(cfg: _config.Config, run: str) -> list[dict] | None:
    """The rows of the run's event file, [] when it has none yet, None for an unknown run."""
    journal = _journals(cfg).get(run)
    if journal is None:
        return None
    path = _events_file(journal)
    return _events.read_events(str(path)) if path.is_file() else []


def next_phase_blocker(cfg: _config.Config, session: str) -> str:
    """Why the run that ``session`` worked on cannot go on to another phase, or ''."""
    for run, journal in _journals(cfg).items():
        path = _events_file(journal)
        events = _events.read_events(str(path)) if path.is_file() else []
        if not any(row.get("sid") == session for row in events):
            continue
        if _summary(run, journal)["status"] in ("closed", "provisional"):
            return "this run is finished"
        if _phases.gate_open(_read(journal), events):
            return "its gate is still open: answer it first"
        return ""
    return "this session left no run journal, so there is no next phase"


def _documents(cfg: _config.Config) -> dict[str, tuple[str, Path]]:
    """Project-relative path -> (kind, file)."""
    found: dict[str, tuple[str, Path]] = {}
    for kind, key in DOCUMENTS.items():
        if cfg.is_none(key):
            continue
        folder = cfg.base_dir(key)
        for path in sorted(folder.rglob("*")):
            inside = path.resolve().is_relative_to(folder.resolve())    # a link must not lead out of the folder
            hidden = any(part.startswith(".") for part in path.relative_to(folder).parts)
            if inside and not hidden and path.suffix in SUFFIXES and path.is_file():
                found.setdefault(cfg.rel(path), (kind, path))
    return found


def list_documents(cfg: _config.Config) -> list[dict]:
    return [{"path": name, "kind": kind, "modified": _modified(path)}
            for name, (kind, path) in _documents(cfg).items()]


def get_document(cfg: _config.Config, name: str) -> dict | None:
    found = _documents(cfg).get(name)
    return None if found is None else {"path": name, "kind": found[0], "content": _read(found[1])}
