"""Python version guard (scripts/lib/_pyguard.py): an interpreter older than 3.12 never ends in a traceback.

Covers the Claude Code adapter. Outside a quality-runner project every hook entry point stays silent
(exit 0) on any Python; inside one a hook says once per session that Python is too old (stderr, exit 1),
SessionStart puts the same text into the model's context, and a direct script run prints one line and exits 3.

Two layers:
  * ``Simulated`` raises the required version to 99.0 inside the current interpreter, so the guard paths run on any
    machine;
  * ``RealOldPython`` runs the same checks under a real old interpreter: ``$QA_OLD_PYTHON``, ``/usr/bin/python3`` (3.9 on
    stock macOS) or ``python3.8`` / ``python3.9`` / ``python3.10`` on PATH. Skipped when none is found.
"""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import LIB, REPO, commands, make_project  # noqa: E402

ADAPTER = REPO / "adapters" / "claude-code"
NORMALIZE = ADAPTER / "normalize.py"

# Hook entry points as hooks/hooks.json calls them (script path, args), plus the gates `normalize.py pre` runs, which
# also stay valid entry points of their own.
HOOKS = [
    (NORMALIZE, ["session-id"]),
    (NORMALIZE, ["pre"]),
    (NORMALIZE, ["run", "run-events.py", "hook"]),
    (NORMALIZE, ["run", "--scan", "run-events.py", "hook"]),
    (NORMALIZE, ["run", "gate-wait-hook.py", "hook"]),
    (NORMALIZE, ["run", "live-executor-guard.py", "hook"]),
    (NORMALIZE, ["run", "live-stop-gate.py"]),
    (NORMALIZE, ["run", "blocked-claim-gate.py"]),
    (ADAPTER / "agent-model-guard.py", ["hook"]),
    (ADAPTER / "output-hygiene.py", ["pre"]),
    (ADAPTER / "output-hygiene.py", ["post"]),
]

# Hooks that put text into the model's context: (script, args, event, how the text is wrapped).
CONTEXT_HOOKS = [
    (NORMALIZE, ["session-id"], "SessionStart", None),
]

DIRECT = commands() + [ADAPTER / "transcript.py"]

# Run a script with the required version raised out of reach: the guard sees "too old" on any interpreter.
SIMULATE = r"""
import runpy, sys
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import _pyguard
_pyguard.MIN_VERSION = (99, 0)
target = sys.argv[3]
sys.argv = sys.argv[3:]
sys.path.insert(0, target.rsplit("/", 1)[0])
runpy.run_path(target, run_name="__main__")
"""


def payload(cwd, sid="sess-pyguard", event="PreToolUse", **extra):
    return {"hook_event_name": event, "session_id": sid, "cwd": str(cwd), "tool_name": "Read",
            "tool_input": {"file_path": "x"}, **extra}


def env_for(home):
    env = dict(os.environ)
    for key in ("QUALITY_RUNNER_CONFIG", "CLAUDE_PLUGIN_ROOT", "PLUGIN_ROOT", "QUALITY_RUNNER_ROOT", "PYTHONPATH",
              "PYTHONHOME"):
        env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["QUALITY_RUNNER_HOME"] = str(home)
    return env


class GuardChecks:
    """Shared assertions; ``run(script, args, stdin, cwd)`` is supplied by the concrete class."""
    version = ""          # "X.Y" the message must name

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="qaff-pyguard-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.outside = Path(self.tmp) / "plain"
        self.outside.mkdir()
        (Path(self.tmp) / "proj").mkdir()
        self.project = make_project(Path(self.tmp) / "proj")
        self.home = Path(self.tmp) / "home"

    def assert_message(self, text):
        self.assertIn("quality-runner needs Python", text)
        self.assertIn(f"found {self.version} at ", text)
        self.assertIn("brew install python@3.12", text)
        self.assertNotIn("Traceback", text)

    def test_outside_project_every_hook_is_silent(self):
        for script, args in HOOKS:
            with self.subTest(script=script.name, args=args):
                code, out, err = self.run_py(script, args, payload(self.outside), self.outside)
                self.assertEqual((code, out, err), (0, "", ""))

    def test_context_hooks_of_every_agent_carry_the_message(self):
        for i, (script, args, event, key) in enumerate(CONTEXT_HOOKS):
            with self.subTest(agent=script.parent.name, args=args):
                hook_payload = payload(self.project, sid=f"sess-pyguard-c{i}", event=event)
                code, out, err = self.run_py(script, args, hook_payload, self.project)
                self.assertEqual((code, err), (0, ""))
                text = json.loads(out)[key] if key else out
                self.assert_message(text)
                self.assertIn("Tell the human", text)
                self.assertNotIn("session id:", text)

    def test_inside_project_hook_says_once_per_session(self):
        for i, (script, args) in enumerate(hook for hook in HOOKS if hook[1] != ["session-id"]):
            with self.subTest(script=script.name, args=args):
                hook_payload = payload(self.project, sid=f"sess-pyguard-{i}")
                code, out, err = self.run_py(script, args, hook_payload, self.project)
                self.assertEqual((code, out), (1, ""))
                self.assert_message(err)
                again = self.run_py(script, args, hook_payload, self.project)
                self.assertEqual(again, (0, "", ""), "second hook call in the same session must stay quiet")

    def test_explicit_config_env_counts_as_project(self):
        hook_payload = payload(self.outside, sid="sess-pyguard-env")
        code, out, err = self.run_py(NORMALIZE, ["run", "gate-wait-hook.py", "hook"], hook_payload, self.outside,
                                     {"QUALITY_RUNNER_CONFIG": str(self.project / "quality-runner.toml")})
        self.assertEqual(code, 1)
        self.assert_message(err)

    def test_session_start_puts_message_into_context(self):
        for source in ("startup", "compact"):
            with self.subTest(source=source):
                hook_payload = payload(self.project, event="SessionStart", source=source)
                code, out, err = self.run_py(NORMALIZE, ["session-id"], hook_payload, self.project)
                self.assertEqual((code, err), (0, ""))
                self.assert_message(out)
                self.assertIn("Tell the human", out)
        sub = payload(self.project, event="SessionStart", agent_id="a1")
        self.assertEqual(self.run_py(NORMALIZE, ["session-id"], sub, self.project), (0, "", ""))

    def test_direct_script_run_exits_3_with_one_line(self):
        for script in DIRECT:
            with self.subTest(script=script.name):
                code, out, err = self.run_py(script, ["--help"], "", self.project)
                self.assertEqual((code, out), (3, ""))
                self.assert_message(err)
                self.assertEqual(len(err.strip().splitlines()), 1, err)


class Simulated(GuardChecks, unittest.TestCase):
    version = f"{sys.version_info[0]}.{sys.version_info[1]}"

    def run_py(self, script, args, stdin, cwd, extra_env=None):
        env = env_for(self.home)
        env.update(extra_env or {})
        completed = subprocess.run([sys.executable, "-c", SIMULATE, str(LIB), str(ADAPTER), str(script), *args],
                           input=stdin if isinstance(stdin, str) else json.dumps(stdin), capture_output=True,
                           text=True, cwd=str(cwd), env=env, timeout=60)
        return completed.returncode, completed.stdout, completed.stderr


def find_old_python():
    cands = [os.environ.get("QA_OLD_PYTHON"), "/usr/bin/python3"]
    cands += [shutil.which(f"python3.{minor}") for minor in (8, 9, 10, 11)]
    for candidate in cands:
        if not candidate or not os.path.isfile(candidate):
            continue
        try:
            version = subprocess.run([candidate, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"], capture_output=True,
                               text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            continue
        if version and tuple(int(item) for item in version.split(".")) < (3, 12):
            return candidate, version
    return None, None


OLD_PY, OLD_VERSION = find_old_python()


@unittest.skipUnless(OLD_PY, "no Python older than 3.12 found ($QA_OLD_PYTHON, /usr/bin/python3, python3.8-3.11)")
class RealOldPython(GuardChecks, unittest.TestCase):
    version = OLD_VERSION or ""

    def run_py(self, script, args, stdin, cwd, extra_env=None):
        env = env_for(self.home)
        env.update(extra_env or {})
        completed = subprocess.run([OLD_PY, str(script), *args], input=stdin if isinstance(stdin, str) else json.dumps(stdin),
                           capture_output=True, text=True, cwd=str(cwd), env=env, timeout=60)
        return completed.returncode, completed.stdout, completed.stderr


class Static(unittest.TestCase):
    """The guard is only as good as what runs before it."""

    BEFORE_GUARD = [LIB / "_pyguard.py", LIB / "_config.py", LIB / "_common.py", ADAPTER / "_claude.py",
                    NORMALIZE, ADAPTER / "agent-model-guard.py", ADAPTER / "output-hygiene.py"]

    def test_modules_before_the_guard_parse_as_python_3_8(self):
        for path in self.BEFORE_GUARD:
            with self.subTest(file=path.name):
                ast.parse(path.read_text(encoding="utf-8"), str(path), feature_version=(3, 8))

    def test_config_search_does_not_need_tomllib(self):
        tree = ast.parse((LIB / "_config.py").read_text(encoding="utf-8"))
        top = [alias.name for node in tree.body if isinstance(node, ast.Import) for alias in node.names]
        top += [node.module for node in tree.body if isinstance(node, ast.ImportFrom)]
        self.assertNotIn("tomllib", top, "_config.py must import tomllib inside load() only")

    def test_every_script_imports_common_first(self):
        local = {path.stem for path in LIB.glob("*.py")}
        for path in DIRECT:
            with self.subTest(script=path.name):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                mods = [alias.name for node in tree.body if isinstance(node, ast.Import) for alias in node.names]
                mods += [node.module for node in tree.body if isinstance(node, ast.ImportFrom) and node.module != "__future__"]
                first_local = next(module for module in mods if module in local or module in ("normalize", "_claude"))
                if path.parent == ADAPTER:
                    self.assertIn("_common", mods)
                else:
                    self.assertEqual(first_local, "_common")

    def test_current_python_passes(self):
        sys.path.insert(0, str(LIB))
        import _pyguard
        self.assertTrue(_pyguard.ok())


if __name__ == "__main__":
    unittest.main()
