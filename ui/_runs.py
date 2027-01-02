"""What the UI reads from a project's QA root: run journals, their event files, and the documents the runs produced.

With ``git.worktree_per_session`` a run writes its files in a worktree of its own, so those are read as well
(``checkouts``). Only ``delete_run`` writes. A request never becomes a path: a run or a document is served only when it is in the list
built here.
"""
from __future__ import annotations

import copy
import filecmp
import re
from datetime import UTC, datetime
from pathlib import Path

import _config
import _events
import _journal
import _phases
import _repo
import _usage_view

MAX_BYTES = 2 * 1024 * 1024
HEADER_TEXT = ("date", "status", "platform", "env", "build")
HEADER_LISTS = ("modules", "phases")
# kind -> the config key whose folder holds it
DOCUMENTS = {"context": "context.file", "note": "qa.feature_notes", "plan": "qa.test_plans", "test_cases": "qa.test_cases",
             "report": "reports.dir", "writes": "tracker.write_log"}
SUFFIXES = (".md", ".json")
WORKTREES = ".claude/worktrees"
TICKET_KEY = re.compile(r"\b[A-Z][A-Z0-9_]+-\d+\b")
# the line of a test-case file that names the note it was designed from
NOTE_LINK = re.compile(r"^- Feature note:[ \t]*`([^`]+)`", re.M)
TITLE = re.compile(r"^- \*\*Title:\*\*[ \t]*(.+?)[ \t]*$", re.M)
MAX_TITLE = 120
# what the list of features counts: the heading of a test case, and a bug where a note or its drafts name it
CASE_HEAD = re.compile(r"^#{3,4} (TC-[0-9A-Z]+\.\d+[a-z]?)\b", re.M)
BUG_HEAD = re.compile(r"^(?:- \[[ xX]\] \**|> \*\*|## )(BUG-\d+)\b", re.M)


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


def uses_worktrees(cfg: _config.Config) -> bool:
    return str(cfg.get("git.worktree_per_session")).lower() in ("yes", "true")


def checkout(cfg: _config.Config, folder: Path) -> _config.Config:
    """The project's config as it reads the files of the worktree in ``folder``."""
    other = copy.copy(cfg)
    other.root = folder
    if cfg.file and cfg.file.is_relative_to(cfg.root):    # the scripts find the root from the file
        own = folder / cfg.file.relative_to(cfg.root)
        other.file = own if own.is_file() else cfg.file
    return other


def checkouts(cfg: _config.Config) -> list[_config.Config]:
    """The project folder's config, then the same config for each of its worktrees when runs use them."""
    found = [cfg]
    if uses_worktrees(cfg):
        found += [checkout(cfg, folder) for folder in sorted((cfg.root / WORKTREES).glob("*"))
                  if folder.is_dir() and not folder.is_symlink()]
    return found


def _replaces(files: tuple[Path, ...], others: tuple[Path, ...]) -> bool:
    """Whether another checkout's ``files`` are shown instead of ``others``: they differ and were written later. A
    worktree starts with a copy of every committed file, which must not hide what the project folder has since."""
    def written(paths: tuple[Path, ...]) -> float:
        return max((path.stat().st_mtime for path in paths if path.is_file()), default=0.0)

    def same(one: Path, two: Path) -> bool:
        if not (one.is_file() and two.is_file()):
            return one.is_file() == two.is_file()
        return filecmp.cmp(one, two, shallow=False)

    return written(files) > written(others) and not all(map(same, files, others))


def _journals(cfg: _config.Config) -> dict[str, tuple[Path, _config.Config]]:
    """Run -> (its journal, the config of the checkout that has it)."""
    found: dict[str, tuple[Path, _config.Config]] = {}
    for checkout in checkouts(cfg):
        if checkout.is_none("qa.runs"):
            continue
        for path in _journal.list_journals(checkout.abs(checkout.get("qa.runs"))):
            held = found.get(path.stem)
            if not held or _replaces((path, _events_file(path)), (held[0], _events_file(held[0]))):
                found[path.stem] = (path, checkout)
    return found


def journal_written(cfg: _config.Config, run: str) -> float | None:
    """When the run's journal or events were last written; None when there is no such run."""
    if run not in (found := _journals(cfg)):
        return None
    journal = found[run][0]
    return max(path.stat().st_mtime for path in (journal, _events_file(journal)) if path.is_file())


def delete_run(cfg: _config.Config, run: str) -> None:
    """Remove the run's journal and events from every checkout that has them. Its documents stay."""
    for other in checkouts(cfg):
        if other.is_none("qa.runs"):
            continue
        for journal in _journal.list_journals(other.abs(other.get("qa.runs"))):
            if journal.stem == run:
                _events_file(journal).unlink(missing_ok=True)
                journal.unlink(missing_ok=True)


def home(cfg: _config.Config, run: str) -> _config.Config:
    """The config of the checkout the run's files are in: the project's own for one that has no journal yet."""
    found = _journals(cfg).get(run)
    return found[1] if found else cfg


def _events_file(journal: Path) -> Path:
    return Path(_events.event_file(str(journal)))


def ticket_title(cfg: _config.Config, key: str) -> str:
    """The tracker's title of the ticket, as the run wrote it into the context file, or ''."""
    if cfg.is_none("context.file"):
        return ""
    for checkout in checkouts(cfg):
        try:
            text = _read(checkout.path("context.file", feature=key))
        except (OSError, TooLarge, _config.ConfigError):
            continue
        for item in re.split(r"^### ", text, flags=re.M)[1:]:
            heading = item.split("\n", 1)[0]
            found = TITLE.search(item)
            if "· ticket ·" in heading and heading.rstrip().endswith(key) and found:
                return found.group(1)[:MAX_TITLE]
    return ""


def launch_name(cfg: _config.Config, arguments: str) -> str:
    """What a started run is called: ``KEY · title``, the key alone until the title is known, or ''."""
    found = TICKET_KEY.search(arguments)
    if not found:
        return ""
    title = ticket_title(cfg, found.group(0))
    return f"{found.group(0)} · {title}" if title else found.group(0)


def _run_key(text: str, journal: Path) -> str:
    """The ticket of a run: the journal's ``feature:``, else the one in the command that started a session of it."""
    found = TICKET_KEY.search(_journal.header_field(text, "feature") or "")
    path = _events_file(journal)
    if not found and path.is_file():
        rows = _events.read_events(str(path))
        found = next((key for row in rows if row.get("kind") == "command" or row.get("ev") == "skill"
                      if (key := TICKET_KEY.search(str(row.get("args") or "")))), None)
    return found.group(0) if found else ""


def _summary(run: str, journal: Path, cfg: _config.Config) -> dict:
    text = journal.read_text(encoding="utf-8", errors="replace")
    summary: dict = {"id": run, "modified": _modified(journal), "has_events": _events_file(journal).is_file()}
    for key in HEADER_TEXT:
        summary[key] = _journal.header_field(text, key) or ""
    for key in HEADER_LISTS:
        items = (_journal.header_field(text, key) or "").strip("[]").split(",")
        summary[key] = [item.strip() for item in items if item.strip()]
    key = _run_key(text, journal)
    title = ticket_title(cfg, key) if key else ""
    summary["name"] = f"{key} · {title}" if title else ""
    path = _events_file(journal)
    events = _events.read_events(str(path)) if path.is_file() else []
    summary["waiting"], summary["stage"] = _stage(text, events, summary)
    summary["sessions"] = len({row["sid"] for row in events if row.get("sid")})
    # the branch the run was last seen on, and when anything was last written to it
    summary["branch"] = next((str(row["branch"]) for row in reversed(events) if row.get("branch")), "")
    summary["active"] = max(_modified(found) for found in (journal, path) if found.is_file())
    return summary


def _stage(text: str, events: list[dict], summary: dict) -> tuple[bool, str]:
    """``(a gate is open, "Design 3/6")``; a run that is over has no stage."""
    found = _phases.timeline(text, events, summary["status"], summary["phases"])
    total = len(found["phases"])
    stage = next((f"{phase['name']} {number}/{total}" for number, phase in enumerate(found["phases"], 1)
                  if phase["state"] in ("waiting", "running")), "")
    return found["waiting"], stage


def run_of(cfg: _config.Config, session: str) -> str:
    """The run whose event file has the session, or ''."""
    for run, (journal, _) in _journals(cfg).items():
        path = _events_file(journal)
        if path.is_file() and any(row.get("sid") == session for row in _events.read_events(str(path))):
            return run
    return ""


def list_runs(cfg: _config.Config) -> list[dict]:
    """Newest first: a run file is named `{date}-{module}-{platform}.md`."""
    repo = _repo.label(cfg)
    return [{**_summary(run, path, checkout), "repo": repo}
            for run, (path, checkout) in sorted(_journals(cfg).items(), reverse=True)]


def _stamp(path: Path) -> tuple[int, int] | None:
    try:
        found = path.stat()
    except OSError:
        return None
    return found.st_mtime_ns, found.st_size


def stamps(cfg: _config.Config) -> dict[tuple[str, str], object]:
    """What the live feed compares: a run is its journal and its event file."""
    found: dict[tuple[str, str], object] = {("run", run): (_stamp(path), _stamp(_events_file(path)))
                                            for run, (path, _) in _journals(cfg).items()}
    found.update({("document", name): _stamp(path) for name, (_, path) in _documents(cfg).items()})
    return found


def each_run(cfg: _config.Config) -> list[tuple[dict, Path, Path]]:
    """``(summary, journal, event file)`` of every run, newest first."""
    return [(_summary(run, path, checkout), path, _events_file(path))
            for run, (path, checkout) in sorted(_journals(cfg).items(), reverse=True)]


def usage(cfg: _config.Config) -> dict:
    return _usage_view.table(cfg, each_run(cfg))


def get_run(cfg: _config.Config, run: str) -> dict | None:
    if run not in (found := _journals(cfg)):
        return None
    journal, checkout = found[run]
    summary, text = _summary(run, journal, checkout), _read(journal)
    path = _events_file(journal)
    events = _events.read_events(str(path)) if path.is_file() else []
    return {**summary, "journal": text,
            "timeline": _phases.timeline(text, events, summary["status"], summary["phases"])}


def get_events(cfg: _config.Config, run: str) -> list[dict] | None:
    """The rows of the run's event file, [] when it has none yet, None for an unknown run."""
    if run not in (found := _journals(cfg)):
        return None
    path = _events_file(found[run][0])
    return _events.read_events(str(path)) if path.is_file() else []


def next_phase_blocker(cfg: _config.Config, session: str) -> str:
    """Why the run that ``session`` worked on cannot go on to another phase, or ''."""
    for run, (journal, checkout) in _journals(cfg).items():
        path = _events_file(journal)
        events = _events.read_events(str(path)) if path.is_file() else []
        if not any(row.get("sid") == session for row in events):
            continue
        if _summary(run, journal, checkout)["status"] in ("closed", "provisional"):
            return "this run is finished"
        if _phases.gate_open(_read(journal), events):
            return "its gate is still open: answer it first"
        return ""
    return "this session left no run journal, so there is no next phase"


def _documents(cfg: _config.Config) -> dict[str, tuple[str, Path]]:
    """Project-relative path -> (kind, file)."""
    found: dict[str, tuple[str, Path]] = {}
    for checkout in checkouts(cfg):
        for kind, key in DOCUMENTS.items():
            if checkout.is_none(key):
                continue
            folder = checkout.base_dir(key)
            for path in sorted(folder.rglob("*")):
                inside = path.resolve().is_relative_to(folder.resolve())    # a link must not lead out of the folder
                hidden = any(part.startswith(".") for part in path.relative_to(folder).parts)
                if inside and not hidden and path.suffix in SUFFIXES and path.is_file():
                    name = checkout.rel(path)
                    if name not in found or _replaces((path,), (found[name][1],)):
                        found[name] = (kind, path)
    return found


def _features(cfg: _config.Config, kind: str, path: Path) -> list[str]:
    """The features a document is about: by its name, by the note a test-case file links, or by the folder that
    ``reports.key`` gives the feature. [] for a file of no one feature, such as the tag dictionary."""
    if kind == "test_cases":
        try:
            text = _read(path)
        except (OSError, TooLarge):
            return []
        return sorted({Path(note).name.split(".")[0] for note in NOTE_LINK.findall(text)})
    if kind == "report":
        key = str(cfg.get("reports.key")).split("/")
        if "{feature}" not in key:
            return []
        parts = path.with_suffix("").parts
        index = len(parts) - len(key) + key.index("{feature}")
        return [parts[index]] if index >= 0 else []
    return [path.name.split(".")[0]]


def _counted(kind: str, path: Path) -> dict:
    """``cases`` of a test-case file or ``bugs`` of a note, by id: two files may name the same one."""
    name, found = {"test_cases": ("cases", CASE_HEAD), "note": ("bugs", BUG_HEAD)}.get(kind, ("", None))
    if found is None:
        return {}
    try:
        ids = sorted(set(found.findall(_read(path))))
    except (OSError, TooLarge):
        return {}
    return {name: ids} if ids else {}


def list_documents(cfg: _config.Config) -> list[dict]:
    titles: dict[str, str] = {}
    listed = []
    for name, (kind, path) in _documents(cfg).items():
        features = _features(cfg, kind, path)
        entry = {"path": name, "kind": kind, "modified": _modified(path), "features": features, **_counted(kind, path)}
        for feature in features:
            if feature not in titles:
                titles[feature] = ticket_title(cfg, feature) if TICKET_KEY.fullmatch(feature) else ""
        if found := {feature: titles[feature] for feature in features if titles[feature]}:
            entry["titles"] = found
        listed.append(entry)
    return listed


def get_document(cfg: _config.Config, name: str) -> dict | None:
    found = _documents(cfg).get(name)
    return None if found is None else {"path": name, "kind": found[0], "content": _read(found[1])}
