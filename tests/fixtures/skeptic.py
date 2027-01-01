"""skeptic-guard.py in a project with a product tree (web, mobile, shared packages, server) and a feature note."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from factories import events
from helpers import data_text, make_project, run_script, write


class SkepticProject:
    """`arm(*args)` arms the guard for the orders note x.md; `decide(kind, input)` -> "allow" / "deny" / "exit<N>"
    for a tool call of the rules-skeptic (or another actor)."""

    NOTE = "qa-work/feature-notes/orders/x.md"

    def __init__(self, root: Path, state: Path):
        self.root, self.state = root, state
        self.env = {"QA_SKEPTIC_DIR": str(state)}

    def command(self, *args: str, stdin=None):
        return run_script("skeptic-guard.py", list(args), stdin=stdin, cwd=self.root, env=self.env)

    def arm(self, *args: str, note: str | None = None):
        return self.command("arm", note or self.NOTE, *args)

    def armed(self, *args: str, note: str | None = None) -> dict:
        code, out, err = self.arm(*args, note=note)
        if code not in (0, 2):
            raise RuntimeError(f"skeptic-guard.py arm exited {code}: {err}")
        return json.loads(out)

    def decide(self, tool_kind: str, tool_input: dict, name: str | None = None, actor: str = "rules-skeptic") -> str:
        event = events.tool_before(self.root, name or tool_kind, tool_kind, tool_input, actor=actor, session_id="s")
        code, _, _ = self.command("hook", stdin=event)
        return "deny" if code == 2 else "allow" if code == 0 else f"exit{code}"

    def reconfigure(self, extra: str) -> None:
        """Replace the project's config (the tree and notes stay)."""
        make_project(self.root, extra)


@pytest.fixture
def skeptic(project, tmp_path):
    root = project(data_text("skeptic-guard/project.toml"))
    for relative in data_text("skeptic-guard/tree.txt").split():
        write(root / relative, "x\n")
    write(root / SkepticProject.NOTE, data_text("skeptic-guard/note.md"))
    write(root / "qa-work/feature-notes/orders/y.md", "# y\n")
    write(root / "qa-work/feature-notes/customers/c.md", "# c\n")
    write(root / "qa-work/quality-runner/runs/2026-10-26-x-web.md", "journal\n")
    write(root / "qa-work/quality-runner/runs/README.md", "readme\n")
    write(root / "qa-work/reference/domain-invariants.md", "inv\n")
    return SkepticProject(root, tmp_path.resolve() / "state")


@pytest.fixture
def armed_skeptic(skeptic):
    skeptic.armed()
    return skeptic


FEATURES = ("laborRates", "categories", "locations")


@pytest.fixture
def features_skeptic(skeptic):
    """Three features with the same file names (Table/index.tsx, columns.tsx, ...) and a note citing laborRates."""
    skeptic.reconfigure('[guards]\nskeptic_zones_web = ["src/features"]\n')
    for feature in FEATURES:
        for relative in ("Table/index.tsx", "Table/columns.tsx", "Header/index.tsx", "Modal.tsx"):
            write(skeptic.root / f"src/features/{feature}/{relative}", "x\n")
    write(skeptic.root / "qa-work/feature-notes/orders/lr.md",
          "## 2. Code map\n- Modal: `src/features/laborRates/Modal.tsx:10`\n"
          "- Table: `Table/index.tsx:5`, `columns.tsx:3`, `Header/index.tsx:1`\n\n"
          "## 3. Rules\n#### R-L-01 Rate\n- statement: x\n")
    return skeptic
