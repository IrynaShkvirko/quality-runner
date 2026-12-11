"""examples/demo-app/make-history.sh: the run-folder mode and the workspace-template mode."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from helpers import REPO  # noqa: E402

SCRIPT = REPO / "examples" / "demo-app" / "make-history.sh"


def run(*args):
    p = subprocess.run(["bash", str(SCRIPT), *map(str, args)], capture_output=True, text=True, timeout=120)
    return p.returncode, p.stdout, p.stderr


def git_log(repo):
    return subprocess.run(["git", "-C", str(repo), "log", "--format=%s"], capture_output=True, text=True,
                          check=True).stdout.splitlines()


@unittest.skipIf(shutil.which("bash") is None or shutil.which("git") is None, "needs bash and git")
class MakeHistory(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="qaff-demo-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def template_clone(self):
        ws = self.tmp / "ws"
        (ws / "repos").mkdir(parents=True)
        (ws / "repos" / "README.md").write_text("# repos/\n")
        (ws / "AGENTS.md").write_text("# workspace\n")
        (ws / "qa-work").mkdir()
        return ws

    def test_run_folder_mode(self):
        target = self.tmp / "run"
        code, out, err = run(target)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(git_log(target / "orders-api")), 4)
        self.assertTrue((target / "feature-flow.toml").is_file())
        self.assertTrue((target / "qa" / "test-cases" / "_TAGS.md").is_file())
        self.assertTrue((target / ".env").is_file())
        self.assertNotIn("<skill>", (target / "feature-flow.toml").read_text())

    def test_workspace_mode_places_app_ticket_env_only(self):
        ws = self.template_clone()
        code, out, err = run("--workspace", ws)
        self.assertEqual(code, 0, err)
        log = git_log(ws / "repos" / "orders-api")
        self.assertEqual(len(log), 4)
        self.assertTrue(any(s.startswith("DEMO-12:") for s in log))
        self.assertTrue((ws / "tickets" / "DEMO-12.md").is_file())
        self.assertIn("DEMO_VIEWER_NORTH_TOKEN=", (ws / ".env").read_text())
        # setup writes these; the script must not
        self.assertFalse((ws / "feature-flow.toml").exists())
        self.assertFalse((ws / "qa").exists())
        self.assertFalse((ws / "orders-api").exists())
        self.assertFalse((ws / ".git").exists())     # the template clone's own git is left alone
        self.assertIn("setup", out)

    def test_workspace_mode_refuses_a_folder_that_is_not_the_template(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        code, _, err = run("--workspace", plain)
        self.assertEqual(code, 2)
        self.assertIn("not a clone of the workspace template", err)

    def test_workspace_mode_refuses_a_second_run(self):
        ws = self.template_clone()
        self.assertEqual(run("--workspace", ws)[0], 0)
        code, _, err = run("--workspace", ws)
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)

    def test_run_folder_mode_refuses_non_empty_folder(self):
        target = self.tmp / "busy"
        target.mkdir()
        (target / "x").write_text("x")
        code, _, err = run(target)
        self.assertEqual(code, 2)
        self.assertIn("not empty", err)


if __name__ == "__main__":
    unittest.main()
