"""Projects for the check-*.py commands: sample notes, run journals and matrices in place."""
from __future__ import annotations

import json
import shutil
import sys

import pytest
from factories.qa_files import RUNS, run_journal
from helpers import DATA, data_text, run_script, write
from support.run_report import ReportProject

FEATURE_NOTES = "qa-work/feature-notes/orders"


@pytest.fixture
def notes_project(project):
    """Factory: a project with the named sample notes (tests/data/check-decision-list/) in its feature-notes folder."""
    def build(*names: str, extra: str = ""):
        root = project(extra)
        for name in names:
            write(root / FEATURE_NOTES / name, (DATA / "check-decision-list" / name).read_text())
        return root
    return build


@pytest.fixture
def run_project(project):
    """Factory: a project with one run journal (runs/r1.md, keywords go to its front matter) and the given matrices."""
    def build(extra: str = "", matrices: tuple = (), **journal):
        root = project(extra)
        write(root / RUNS / "r1.md", run_journal(**journal))
        for path in matrices:
            write(root / path, "# m\n")
        return root
    return build


@pytest.fixture
def tags_project(project):
    """Factory: a project with the tag dictionary (_TAGS.md) and the named sample case files under test-cases/orders/."""
    def build(*names: str, extra: str = ""):
        root = project(extra)
        cases = root / "qa-work" / "test-cases"
        write(cases / "_TAGS.md", (DATA / "check-tc-tags" / "_TAGS.md").read_text())
        for name in names:
            write(cases / "orders" / name, (DATA / "check-tc-tags" / name).read_text())
        return root
    return build


@pytest.fixture
def coverage_project(project):
    """Factory: a project with the named sample case files under test-cases/orders/ and the orders feature note."""
    def build(*names: str):
        root = project()
        for name in names:
            write(root / "qa-work/test-cases/orders" / name, (DATA / "check-coverage-map" / name).read_text())
        write(root / "qa-work/feature-notes/orders/orders.md", (DATA / "check-coverage-map" / "note.md").read_text())
        return root
    return build


@pytest.fixture
def cases_file(tmp_path):
    """A writable copy of tests/data/insert-static-verdicts/cases.md."""
    target = tmp_path / "cases.md"
    shutil.copy(DATA / "insert-static-verdicts" / "cases.md", target)
    return target


@pytest.fixture
def blocked_project(project):
    """Factory: a project with a mobile run journal (default: tests/data/check-blocked-freshness/run.md) and the given
    build manifests in qa-work/mobile/artifacts/."""
    def build(run_text: str | None = None, manifests: dict | None = None):
        root = project()
        write(root / RUNS / "2026-11-02-orders-mobile.md", run_text or (DATA / "check-blocked-freshness" / "run.md").read_text())
        artifacts = root / "qa-work/mobile/artifacts"
        artifacts.mkdir(parents=True, exist_ok=True)
        for name, manifest in (manifests or {}).items():
            write(artifacts / name, json.dumps(manifest))
        return root
    return build


@pytest.fixture
def tc_cases_file(tmp_path):
    """A writable copy of tests/data/tc/cases.md."""
    target = tmp_path / "cases.md"
    shutil.copy(DATA / "tc" / "cases.md", target)
    return target


class KnowledgeProject:
    """A project with qa-work/knowledge/ and a feature note; `check()` writes the files and runs check-knowledge.py."""

    def __init__(self, root):
        self.root = root
        self.knowledge = root / "qa-work" / "knowledge"
        self.knowledge.mkdir(parents=True)
        self.note = root / "note.md"
        self.invariants = data_text("check-knowledge/invariants.md")
        self.permissions = data_text("check-knowledge/permissions.md")
        self.note_text = data_text("check-knowledge/note.md")

    def check(self, invariants: str | None = None, permissions: str | None = None, note: str | None = None):
        """Run the check with these file texts (the samples where None); the note only when given."""
        write(self.knowledge / "invariants.md", self.invariants if invariants is None else invariants)
        write(self.knowledge / "permissions.md", self.permissions if permissions is None else permissions)
        args = []
        if note is not None:
            write(self.note, note)
            args = ["--note", str(self.note), "--feature", "PROJ-12"]
        return run_script("check-knowledge.py", args, cwd=self.root)


@pytest.fixture
def knowledge(project):
    return KnowledgeProject(project())


@pytest.fixture
def writes_project(project):
    """Factory: a project (tracker PROJ + extra config) whose writes file for PROJ-12 is `text`; returns the root.
    `writes_sample` is the passing sample, tests/data/check-writes/PROJ-12.md."""
    def build(text: str, extra: str = ""):
        root = project('\n[tracker]\nprefix = "PROJ"\n' + extra)
        write(root / "qa-work" / "writes" / "PROJ-12.md", text)
        return root
    return build


@pytest.fixture(scope="session")
def writes_sample() -> str:
    return data_text("check-writes/PROJ-12.md")


@pytest.fixture
def report_project(project):
    """A ReportProject: tracker PROJ, publish target `store` (a local pub.py that prints the URL), the PROJ-12 test
    cases and tracker writes from tests/data/run-report/."""
    publish = f'\n[[reports.publish]]\nname = "store"\nkind = "command"\ncommand = "{sys.executable} pub.py {{key}} {{md}}"\n'
    root = project('\n[tracker]\nprefix = "PROJ"\n' + publish)
    write(root / "pub.py", "import sys\nprint('uploading', sys.argv[2])\nprint('https://store.test/' + sys.argv[1])\n")
    write(root / "tc.md", data_text("run-report/test-cases.md"))
    write(root / "qa-work" / "writes" / "PROJ-12.md", data_text("run-report/writes.md"))
    return ReportProject(root)


@pytest.fixture
def export_cases(project):
    """Factory: a project (with this extra config) holding the regression case file
    qa-work/test-cases/orders/regression-v1.0.md (tests/data/tc-export); returns (root, case file)."""
    def build(extra: str = ""):
        root = project(extra)
        path = write(root / "qa-work" / "test-cases" / "orders" / "regression-v1.0.md", data_text("tc-export/regression-v1.0.md"))
        return root, path
    return build
