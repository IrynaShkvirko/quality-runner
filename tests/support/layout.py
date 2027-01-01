"""Layout steps: the imports of a Python file, and every script path the docs mention."""
from __future__ import annotations

import ast
import re
from pathlib import Path

from helpers import REPO


def imports(path: Path) -> set[str]:
    """Top-level module names a file imports (absolute imports only, __future__ left out)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.add(node.module.split(".")[0])
    return out - {"__future__"}


def documented_script_paths(pattern: re.Pattern) -> list[tuple[str, str]]:
    """(where, scripts/<group>/<name>.py relative path) for every mention in skills/, agents/, adapters/, examples/,
    docs/ (.md .py .json .yml, IMPROVEMENTS left out), README.md and CONTRIBUTING.md."""
    found = []
    for root in (REPO / "skills", REPO / "agents", REPO / "adapters", REPO / "examples", REPO / "docs"):
        for path in sorted(root.rglob("*")):
            if path.suffix in (".md", ".py", ".json", ".yml") and "IMPROVEMENTS" not in path.name:
                text = path.read_text(encoding="utf-8", errors="replace")
                found += [(str(path.relative_to(REPO)), match.group(1)) for match in pattern.finditer(text)]
    for file_name in ("README.md", "CONTRIBUTING.md"):
        found += [(file_name, match.group(1)) for match in pattern.finditer((REPO / file_name).read_text(encoding="utf-8"))]
    return found
