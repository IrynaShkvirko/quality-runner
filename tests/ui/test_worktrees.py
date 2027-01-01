"""Runs that write their files in a worktree of their own are shown like the others."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ui"))

import _checks
import _config
import _runs

JOURNAL = "# Run\n\nfeature: PROJ-1\nstatus: open\n"
NAME = "2026-01-02-blog-web"


def write(root: Path, name: str, text: str, age: float = 0) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    stamp = path.stat().st_mtime - age
    os.utime(path, (stamp, stamp))
    return path


def configured(project, worktrees: str):
    cfg = _config.load(start=project())
    cfg.data.setdefault("git", {})["worktree_per_session"] = worktrees
    return cfg


def test_a_run_in_a_worktree_is_listed_and_its_documents_shown(project):
    cfg = configured(project, "yes")
    tree = cfg.root / ".claude" / "worktrees" / "blog"
    write(tree, f"qa-work/quality-runner/runs/{NAME}.md", JOURNAL)
    note = write(tree, "qa-work/feature-notes/blog.md", "# Blog\n")

    assert [run["id"] for run in _runs.list_runs(cfg)] == [NAME]
    assert _runs.home(cfg, NAME).root == tree
    assert _runs.get_document(cfg, cfg.rel(cfg.root / note.relative_to(tree)))["content"] == "# Blog\n"


def test_a_worktrees_older_copy_does_not_hide_the_project_folder(project):
    cfg = configured(project, "yes")
    journal = f"qa-work/quality-runner/runs/{NAME}.md"
    write(cfg.root, journal, JOURNAL.replace("open", "closed"))
    write(cfg.root / ".claude" / "worktrees" / "other", journal, JOURNAL, age=60)

    assert [run["status"] for run in _runs.list_runs(cfg)] == ["closed"]
    assert _runs.home(cfg, NAME).root == cfg.root


def test_worktrees_are_not_read_when_runs_do_not_use_them(project):
    cfg = configured(project, "no")
    write(cfg.root / ".claude" / "worktrees" / "blog", f"qa-work/quality-runner/runs/{NAME}.md", JOURNAL)

    assert _runs.list_runs(cfg) == []


def test_the_checks_of_a_worktree_run_use_its_own_config(project):
    cfg = configured(project, "yes")
    tree = cfg.root / ".claude" / "worktrees" / "blog"
    write(tree, f"qa-work/quality-runner/runs/{NAME}.md", JOURNAL)

    assert _checks.run(cfg, NAME)[0]["detail"].startswith(f"{cfg.file.name} is not in this run's worktree")

    write(tree, str(cfg.file.relative_to(cfg.root)), cfg.file.read_text(encoding="utf-8"))

    assert _runs.home(cfg, NAME).file == tree / cfg.file.relative_to(cfg.root)
