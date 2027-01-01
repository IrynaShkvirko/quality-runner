"""Product projects for [automation]: repositories with the files that mark a Playwright setup."""
from __future__ import annotations

import pytest


@pytest.fixture
def product(project):
    """Factory: a project with [[repos.list]] rows. `repositories` maps a name to (role, {relative path: content}).

    product({"web": ("frontend", {"e2e/playwright.config.ts": ""})}, '[automation]\\nrepeat = 5\\n')
    """
    def build(repositories: dict[str, tuple[str, dict[str, str]]], extra: str = ""):
        rows = "".join(f'\n[[repos.list]]\nname = "{name}"\npath = "./{name}"\nrole = "{role}"\n'
                       for name, (role, _) in repositories.items())
        root = project(rows + extra)
        for name, (_, files) in repositories.items():
            (root / name).mkdir()
            for relative, content in files.items():
                (root / name / relative).parent.mkdir(parents=True, exist_ok=True)
                (root / name / relative).write_text(content, encoding="utf-8")
        return root
    return build
