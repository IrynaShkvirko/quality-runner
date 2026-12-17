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
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.add(node.module.split(".")[0])
    return out - {"__future__"}


class Layout(unittest.TestCase):
    def test_names_are_unique_and_lib_is_modules_only(self):
        names = [path.name for path in commands()]
        self.assertEqual(len(names), len(set(names)), "a command name exists in two groups")
        self.assertTrue(all(path.name.startswith("_") for path in LIB.glob("*.py")))
        self.assertFalse([path.name for path in commands() if path.name.startswith("_")])

    def test_every_import_resolves(self):
        local = {path.stem for path in LIB.glob("*.py")} | {path.stem for path in ADAPTER.glob("_*.py")} | {"normalize"}
        files = commands() + sorted(LIB.glob("*.py")) + sorted(ADAPTER.glob("*.py"))
        for path in files:
            with self.subTest(file=str(path.relative_to(REPO))):
                unknown = imports(path) - STDLIB - local - OPTIONAL
                self.assertEqual(unknown, set())

    def test_every_command_and_module_loads(self):
        """Import each lib module and run each command's --help in a fresh interpreter: a missing path breaks here."""
        for module in sorted(LIB.glob("_*.py")):
            with self.subTest(module=module.name):
                completed = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(LIB)!r}); import {module.stem}"],
                                   capture_output=True, text=True, timeout=60)
                self.assertEqual(completed.returncode, 0, completed.stderr)
        for command in commands():
            with self.subTest(command=command.name):
                completed = subprocess.run([sys.executable, str(command), "--help"], capture_output=True, text=True, timeout=60,
                                   cwd=str(REPO.parent))
                self.assertEqual(completed.returncode, 0, completed.stderr[-400:])

    def test_nothing_at_the_top_of_scripts(self):
        """Every script lives in a group folder or lib/; a file directly in scripts/ is a leftover (the old paths)."""
        self.assertEqual(sorted(path.name for path in SCRIPTS.glob("*.py")), [])

    def test_security_guard_refuses_the_old_top_level_path(self):
        sys.path.insert(0, str(LIB))
        import importlib.util
        spec = importlib.util.spec_from_file_location("sg", script("security-guard.py"))
        guard_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard_module)
        self.assertNotIn(SCRIPTS.resolve(), guard_module.COMMAND_DIRS)
        self.assertIn((SCRIPTS / "run").resolve(), guard_module.COMMAND_DIRS)

    def test_documented_script_paths_exist(self):
        pat = re.compile(r"scripts/((?:" + "|".join(COMMAND_DIRS) + r"|lib)/[\w-]+\.py)")
        bad = []
        for root in (REPO / "skills", REPO / "agents", REPO / "adapters", REPO / "examples", REPO / "docs"):
            for path in root.rglob("*"):
                if path.suffix in (".md", ".py", ".json", ".yml") and "IMPROVEMENTS" not in path.name:
                    for match in pat.finditer(path.read_text(encoding="utf-8", errors="replace")):
                        if not (SCRIPTS / match.group(1)).is_file():
                            bad.append(f"{path.relative_to(REPO)}: scripts/{match.group(1)}")
        for file_name in ("README.md", "CONTRIBUTING.md"):
            for match in pat.finditer((REPO / file_name).read_text(encoding="utf-8")):
                if not (SCRIPTS / match.group(1)).is_file():
                    bad.append(f"{file_name}: scripts/{match.group(1)}")
        self.assertEqual(bad, [])

    def test_adapter_finds_hook_scripts_by_name(self):
        sys.path.insert(0, str(ADAPTER))
        import _claude
        for name in ("run-events.py", "security-guard.py", "gate-wait-hook.py", "live-stop-gate.py"):
            self.assertEqual(_claude.script_path(name), script(name))


if __name__ == "__main__":
    unittest.main()
