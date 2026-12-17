"""Script layout: commands in scripts/{run,guards,checks,cases}, shared modules in scripts/lib, nothing at the top of
scripts/, every import resolvable, every documented script path real."""
import ast
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from helpers import COMMAND_DIRS, LIB, REPO, SCRIPTS, commands, script  # noqa: E402

ADAPTER = REPO / "adapters" / "claude-code"
STDLIB = set(sys.stdlib_module_names)
OPTIONAL = {"yaml"}             # agent-model-guard reads agent front matter with PyYAML when present, else by hand


def imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            out.add(n.module.split(".")[0])
    return out - {"__future__"}


class Layout(unittest.TestCase):
    def test_names_are_unique_and_lib_is_modules_only(self):
        names = [p.name for p in commands()]
        self.assertEqual(len(names), len(set(names)), "a command name exists in two groups")
        self.assertTrue(all(p.name.startswith("_") for p in LIB.glob("*.py")))
        self.assertFalse([p.name for p in commands() if p.name.startswith("_")])

    def test_every_import_resolves(self):
        local = {p.stem for p in LIB.glob("*.py")} | {p.stem for p in ADAPTER.glob("_*.py")} | {"normalize"}
        files = commands() + sorted(LIB.glob("*.py")) + sorted(ADAPTER.glob("*.py"))
        for f in files:
            with self.subTest(file=str(f.relative_to(REPO))):
                unknown = imports(f) - STDLIB - local - OPTIONAL
                self.assertEqual(unknown, set())

    def test_every_command_and_module_loads(self):
        """Import each lib module and run each command's --help in a fresh interpreter: a missing path breaks here."""
        for m in sorted(LIB.glob("_*.py")):
            with self.subTest(module=m.name):
                p = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(LIB)!r}); import {m.stem}"],
                                   capture_output=True, text=True, timeout=60)
                self.assertEqual(p.returncode, 0, p.stderr)
        for c in commands():
            with self.subTest(command=c.name):
                p = subprocess.run([sys.executable, str(c), "--help"], capture_output=True, text=True, timeout=60,
                                   cwd=str(REPO.parent))
                self.assertEqual(p.returncode, 0, p.stderr[-400:])

    def test_nothing_at_the_top_of_scripts(self):
        """Every script lives in a group folder or lib/; a file directly in scripts/ is a leftover (the old paths)."""
        self.assertEqual(sorted(p.name for p in SCRIPTS.glob("*.py")), [])

    def test_security_guard_refuses_the_old_top_level_path(self):
        sys.path.insert(0, str(LIB))
        import importlib.util
        spec = importlib.util.spec_from_file_location("sg", script("security-guard.py"))
        sg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sg)
        self.assertNotIn(SCRIPTS.resolve(), sg.COMMAND_DIRS)
        self.assertIn((SCRIPTS / "run").resolve(), sg.COMMAND_DIRS)

    def test_documented_script_paths_exist(self):
        pat = re.compile(r"scripts/((?:" + "|".join(COMMAND_DIRS) + r"|lib)/[\w-]+\.py)")
        bad = []
        for root in (REPO / "skills", REPO / "agents", REPO / "adapters", REPO / "examples", REPO / "docs"):
            for p in root.rglob("*"):
                if p.suffix in (".md", ".py", ".json", ".yml") and "IMPROVEMENTS" not in p.name:
                    for m in pat.finditer(p.read_text(encoding="utf-8", errors="replace")):
                        if not (SCRIPTS / m.group(1)).is_file():
                            bad.append(f"{p.relative_to(REPO)}: scripts/{m.group(1)}")
        for f in ("README.md", "CONTRIBUTING.md"):
            for m in pat.finditer((REPO / f).read_text(encoding="utf-8")):
                if not (SCRIPTS / m.group(1)).is_file():
                    bad.append(f"{f}: scripts/{m.group(1)}")
        self.assertEqual(bad, [])

    def test_adapter_finds_hook_scripts_by_name(self):
        sys.path.insert(0, str(ADAPTER))
        import _claude
        for name in ("run-events.py", "security-guard.py", "gate-wait-hook.py", "live-stop-gate.py"):
            self.assertEqual(_claude.script_path(name), script(name))


if __name__ == "__main__":
    unittest.main()
