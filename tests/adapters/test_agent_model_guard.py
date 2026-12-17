import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from helpers import REPO, make_project, write  # noqa: E402

SCRIPT = REPO / "adapters" / "claude-code" / "agent-model-guard.py"
MODEL_GUARD_ON = '\n[guards]\nrequire_agent_model = "yes"\n'


def agent_call(**kwargs):
    return {"tool_name": "Agent", "tool_input": kwargs}


class ModelGuard(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self._td.name).resolve()
        (self.tmp_root / "p").mkdir()
        self.root = make_project(self.tmp_root / "p", MODEL_GUARD_ON)
        self.home = self.tmp_root / "home"
        (self.home / ".claude/agents").mkdir(parents=True)
        self.plugin = self.tmp_root / "plugin"
        (self.plugin / "agents").mkdir(parents=True)
        (self.plugin / "skills").symlink_to(REPO / "skills")      # scripts are found through the plugin root
        project_agents = self.root / ".claude/agents"
        write(project_agents / "Explore.md", "---\nname: Explore\nmodel: sonnet\n---\nbody\n")
        write(project_agents / "nomodel.md", "---\nname: nomodel\ndescription: x\n---\nmodel: opus in the body does not count\n")
        write(project_agents / "shadow.md", "---\nname: shadow\n---\n")
        write(self.home / ".claude/agents/shadow.md", "---\nname: shadow\nmodel: opus\n---\n")
        write(self.home / ".claude/agents/useronly.md", "---\nname: useronly\nmodel: haiku\n---\n")
        write(project_agents / "broken.md", "---\nname: broken\ndescription: Search. In the brief give\n  breadth: 'medium' - moderate\n"
                                "model: sonnet\n---\n")
        write(project_agents / "nested.md", "---\nname: nested\ndescription: Executor - `file:line`, no verdicts.\n"
                                "tools: Bash, Read\nmcpServers:\n  - browser\n  - name: x\nmodel: sonnet\n---\n")
        write(project_agents / "renamed-file.md", "---\nname: byname\nmodel: opus\n---\n")
        write(project_agents / "crlf.md", "---\r\nname: crlf\r\ndescription: a # b\r\nmodel: sonnet\r\n---\r\n")
        write(self.plugin / "agents/withmodel.md", "---\nname: withmodel\nmodel: sonnet\n---\n")
        write(self.plugin / "agents/nomodel.md", "---\nname: nomodel\ndescription: z\n---\n")
        self.old = write(self.tmp_root / "old.jsonl", "")
        old_mtime = self.old.stat().st_mtime
        os.utime(project_agents / "Explore.md", (old_mtime - 100, old_mtime - 100))
        os.utime(project_agents / "nested.md", (old_mtime + 100, old_mtime + 100))

    def tearDown(self):
        self._td.cleanup()

    def run_guard(self, payload, root=None, args=("hook",), env=None, raw=None):
        root = root or self.root
        payload = payload if raw is not None else {"cwd": str(root), **payload}
        proc_env = dict(os.environ, HOME=str(self.home), CLAUDE_PLUGIN_ROOT=str(self.plugin), CLAUDE_PROJECT_DIR=str(root))
        proc_env.pop("QUALITY_RUNNER_CONFIG", None)
        proc_env.update(env or {})
        completed = subprocess.run([sys.executable, str(SCRIPT), *args], input=raw if raw is not None else json.dumps(payload),
                           capture_output=True, text=True, cwd=str(root), env=proc_env)
        return completed.returncode, completed.stdout, completed.stderr

    def deny(self, payload, **kwargs):
        code, out, err = self.run_guard(payload, **kwargs)
        self.assertEqual(code, 0, err)
        return '"deny"' in out

    def test_fixture_cases(self):
        cases = [
            ("general-purpose without a model", agent_call(description="x", prompt="y"), True),
            ("explicit general-purpose without a model", agent_call(subagent_type="general-purpose", prompt="y"), True),
            ("Plan without a model", agent_call(subagent_type="Plan", prompt="y"), True),
            ("empty model", agent_call(subagent_type="general-purpose", model=" ", prompt="y"), True),
            ("definition without model: (model: in the body)", agent_call(subagent_type="nomodel", prompt="y"), True),
            ("project definition without model: shadows the user one", agent_call(subagent_type="shadow", prompt="y"), True),
            ("plugin agent, call without a model, definition without one", agent_call(subagent_type="plug:nomodel", prompt="y"), True),
            ("plugin agent not found", agent_call(subagent_type="plug:ghost", prompt="y"), True),
            ("Task (old name) without a model", {"tool_name": "Task", "tool_input": {"prompt": "y"}}, True),
            ("broken YAML with model:", agent_call(subagent_type="broken", prompt="y"), True),
            ("nested lists and file:line in a description", agent_call(subagent_type="nested", prompt="y"), False),
            ("general-purpose with a model", agent_call(subagent_type="general-purpose", model="sonnet", prompt="y"), False),
            ("plugin agent with a model in the call", agent_call(subagent_type="plug:helper", model="opus", prompt="y"), False),
            ("plugin agent whose definition has a model", agent_call(subagent_type="plug:withmodel", prompt="y"), False),
            ("Explore with the project definition", agent_call(subagent_type="Explore", prompt="y"), False),
            ("user definition with model:", agent_call(subagent_type="useronly", prompt="y"), False),
            ("fork", agent_call(subagent_type="fork", prompt="y"), False),
            ("definition by name:, file named otherwise", agent_call(subagent_type="byname", prompt="y"), False),
            ("CRLF and ' #' in a description", agent_call(subagent_type="crlf", prompt="y"), False),
            ("definition changed after the session start", {**agent_call(subagent_type="nested", prompt="y"),
                                                            "transcript_path": str(self.old)}, True),
            ("definition older than the session", {**agent_call(subagent_type="Explore", prompt="y"),
                                                   "transcript_path": str(self.old)}, False),
            ("no transcript - start time unknown", {**agent_call(subagent_type="Explore", prompt="y"),
                                                    "transcript_path": str(self.tmp_root / "none.jsonl")}, False),
            ("another tool", {"tool_name": "Bash", "tool_input": {"command": "ls"}}, False),
        ]
        birth = hasattr(os.stat(self.old), "st_birthtime")
        for name, hook_payload, want in cases:
            if name == "definition changed after the session start" and not birth:
                # No file birth time on this platform (Linux): the session start is unknown, so the guard cannot see
                # a definition changed after it and allows the call (documented in adapters/claude-code/README.md).
                want = False
            self.assertEqual(self.deny(hook_payload), want, name)

    def test_without_pyyaml_same_answers(self):
        # The heuristic path: block `import yaml` through a sitecustomize-free trick (a stub package that raises).
        stub = self.tmp_root / "stub"
        write(stub / "yaml.py", "raise ImportError('blocked for the test')\n")
        env = {"PYTHONPATH": str(stub)}
        self.assertTrue(self.deny(agent_call(subagent_type="broken", prompt="y"), env=env))
        self.assertFalse(self.deny(agent_call(subagent_type="nested", prompt="y"), env=env))
        self.assertFalse(self.deny(agent_call(subagent_type="crlf", prompt="y"), env=env))
        self.assertTrue(self.deny(agent_call(subagent_type="nomodel", prompt="y"), env=env))

    def test_configured_model_per_role(self):
        # live-verifier is "fast" = sonnet by default; static-verifier "strong" = opus, recognised by its description
        self.assertTrue(self.deny(agent_call(subagent_type="quality-runner:live-verifier", model="opus", prompt="y")))
        self.assertFalse(self.deny(agent_call(subagent_type="quality-runner:live-verifier", model="sonnet", prompt="y")))
        self.assertTrue(self.deny(agent_call(subagent_type="general-purpose", model="sonnet", description="static-verifier: TC-1.*", prompt="y")))
        self.assertFalse(self.deny(agent_call(subagent_type="general-purpose", model="claude-opus-5-5", description="static-verifier: TC-1.*", prompt="y")))
        self.assertFalse(self.deny(agent_call(subagent_type="general-purpose", model="haiku", description="not a role: x", prompt="y")))
        code, out, _ = self.run_guard(agent_call(subagent_type="quality-runner:live-verifier", model="opus", prompt="y"))
        self.assertIn("role `live-verifier` is configured as `sonnet`", json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"])

    def test_project_override_and_inherit(self):
        cfg = self.root / "quality-runner.toml"
        cfg.write_text(cfg.read_text() + '\n[models]\nfast = "haiku"\n\n[models.roles]\nrules-skeptic = "inherit"\n')
        self.assertFalse(self.deny(agent_call(subagent_type="quality-runner:live-verifier", model="haiku", prompt="y")))
        self.assertTrue(self.deny(agent_call(subagent_type="quality-runner:live-verifier", model="sonnet", prompt="y")))
        self.assertFalse(self.deny(agent_call(subagent_type="quality-runner:rules-skeptic", model="haiku", prompt="y")))

    def test_off_by_default(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = make_project(Path(tmp_dir).resolve())                      # require_agent_model not set
            code, out, err = self.run_guard(agent_call(prompt="y"), root=root)
            self.assertEqual((code, out.strip()), (0, ""))
            (Path(tmp_dir) / "x").mkdir()
            root2 = make_project(Path(tmp_dir).resolve() / "x", '\n[guards]\nrequire_agent_model = "no"\n')
            self.assertEqual(self.run_guard(agent_call(prompt="y"), root=root2)[1].strip(), "")

    def test_denial_is_permission_decision_json(self):
        code, out, _ = self.run_guard(agent_call(prompt="y"))
        result = json.loads(out)["hookSpecificOutput"]
        self.assertEqual((code, result["hookEventName"], result["permissionDecision"]), (0, "PreToolUse", "deny"))
        self.assertIn("without an explicit model", result["permissionDecisionReason"])

    def test_no_config_is_silent_zero(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            code, out, err = self.run_guard(agent_call(prompt="y"), root=Path(tmp_dir).resolve())
            self.assertEqual((code, out, err), (0, "", ""))

    def test_bad_config_is_loud(self):
        write(self.root / "quality-runner.toml", "= = nope")
        code, _, err = self.run_guard(agent_call(prompt="y"))
        self.assertEqual(code, 3)

    def test_unreadable_payload_is_error(self):
        code, _, err = self.run_guard({}, raw="{nope")
        self.assertEqual(code, 1)
        self.assertIn("not a JSON", err)

    def test_help_and_usage(self):
        code, out, _ = self.run_guard({}, args=("--help",), raw="")
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)
        self.assertEqual(self.run_guard({}, args=("bogus",), raw="")[0], 64)


if __name__ == "__main__":
    unittest.main()
