"""Projects with git repositories (task-commits-check) and a code slice (anchors-check)."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import DATA, data_text, make_project, replaced
from support.git_repos import clone, commit, git

TASK_CONFIG = data_text("task-commits-check/project.toml")


@dataclass
class TaskRepos:
    root: Path
    base: str        # web: the initial commit
    sha: str         # web: PROJ-12 (orders files, a test file, an invoices file)
    sha2: str        # web: PROJ-120 (one more orders file)
    api_sha: str     # api: PROJ-12


@pytest.fixture
def task_repos(project):
    """A project with two git repos: web (initial, PROJ-12, PROJ-120 commits) and api (initial, PROJ-12)."""
    root = project(TASK_CONFIG)
    for name in ("web", "api"):
        (root / name).mkdir()
        git(root / name, "init", "-q")
    commit(root / "web", {"README": "x"}, "initial")
    base = git(root / "web", "rev-parse", "HEAD")
    sha = commit(root / "web", {"src/orders/OrderForm.tsx": "a", "src/orders/api.ts": "b", "src/orders/legacy.ts": "c",
                                "src/orders/OrderForm.test.tsx": "t", "src/invoices/InvoiceTable.tsx": "i"},
                 "PROJ-12 order form")
    sha2 = commit(root / "web", {"src/orders/extra/Unlisted.tsx": "u"}, "PROJ-120 other task")
    commit(root / "api", {"README": "x"}, "initial")
    api_sha = commit(root / "api", {"orders/service/create.js": "s"}, "PROJ-12 service")
    return TaskRepos(root, base, sha, sha2, api_sha)


@pytest.fixture
def run_folder(task_repos):
    """Factory: a run folder inside the project whose `web` is shallow (depth 1), a snapshot (no .git) or absent, and
    whose web repo row says `history = <history>`; api is a full clone."""
    def build(name: str, history: str, web: str = "shallow"):
        run_dir = task_repos.root / name
        run_dir.mkdir()
        if web == "shallow":
            clone(task_repos.root / "web", run_dir / "web", depth=1)
        elif web == "snapshot":
            (run_dir / "web").mkdir()
        if web != "none":
            clone(task_repos.root / "api", run_dir / "api")
        make_project(run_dir, replaced(TASK_CONFIG, ('role = "frontend"', f'role = "frontend"\nhistory = "{history}"')))
        return run_dir
    return build


ANCHORS = DATA / "anchors-check"


class CodeSlice:
    """A project (repo `api` at ./backend) and a code slice: backend/migrations + backend/src from the sample."""

    def __init__(self, root: Path):
        self.root = root
        self.code = root / "slice"
        shutil.copytree(ANCHORS / "backend", self.code / "backend")

    def use_python_routers(self) -> None:
        """Swap the JS routers of the sample backend for the Python ones (decorator routes)."""
        shutil.rmtree(self.code / "backend" / "src")
        shutil.copytree(ANCHORS / "py-src", self.code / "backend" / "src")

    def use_alembic(self) -> None:
        shutil.rmtree(self.code / "backend" / "migrations")
        shutil.copytree(ANCHORS / "alembic", self.code / "backend" / "migrations")


@pytest.fixture
def code_slice(project):
    return CodeSlice(project(data_text("anchors-check/project.toml")))
