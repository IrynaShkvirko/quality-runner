"""L1 command-line forms of the hook scripts, and config discovery."""
import os
import tempfile
import unittest
from pathlib import Path

from helpers import LIB, make_project, run_script, write

SID = "sess-1"
PLAN = f"<!-- P5-PLAN session={SID} cards=3 -->\n"
HEAD = "---\nstatus: in-progress\nphases: [P1, P5]\n---\n"


class L1Forms(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self._td.name).resolve())
        write(self.root / "qa-work/quality-runner/runs/r.md", HEAD + PLAN)

    def tearDown(self):
        self._td.cleanup()

    def test_stop_gate_session_form(self):
        c, out, err = run_script("live-stop-gate.py", ["--session", SID], cwd=self.root)
        self.assertEqual(c, 2)
        self.assertIn("P5", err)
        c, _, _ = run_script("live-stop-gate.py", ["--session", "other"], cwd=self.root)
        self.assertEqual(c, 0)

    def test_stop_gate_closed_run_passes(self):
        write(self.root / "qa-work/quality-runner/runs/r.md", HEAD + PLAN + f"<!-- P5-CLOSED session={SID} -->\n")
        self.assertEqual(run_script("live-stop-gate.py", ["--session", SID], cwd=self.root)[0], 0)

    def test_executor_brief_form(self):
        bad = write(self.root / "brief-bad.md", "CARD-1\nSteps: open\nExpected result: 403\n")
        good = write(self.root / "brief-good.md", "CARD-1\nSteps: open\nObserve: the total\n")
        self.assertEqual(run_script("live-executor-guard.py", ["brief", str(bad), "--session", SID], cwd=self.root)[0], 2)
        self.assertEqual(run_script("live-executor-guard.py", ["brief", str(good), "--session", SID], cwd=self.root)[0], 0)
        self.assertEqual(run_script("live-executor-guard.py", ["brief", str(self.root / "no.md"), "--session", SID],
                                    cwd=self.root)[0], 4)
        self.assertEqual(run_script("live-executor-guard.py", ["brief"], cwd=self.root)[0], 64)

    def test_blocked_claim_last_message_form(self):
        bad = write(self.root / "m1.txt", "Playwright is unavailable, so I cannot verify this on stage.")
        ok = write(self.root / "m2.txt", "Playwright is unavailable.\nattempt: npx playwright --version → command not found")
        self.assertEqual(run_script("blocked-claim-gate.py", ["--check-last-message", str(bad)], cwd=self.root)[0], 2)
        self.assertEqual(run_script("blocked-claim-gate.py", ["--check-last-message", str(ok)], cwd=self.root)[0], 0)
        self.assertEqual(run_script("blocked-claim-gate.py", ["--check-last-message", str(self.root / "no")],
                                    cwd=self.root)[0], 4)


class ConfigDiscovery(unittest.TestCase):
    def run_cfg(self, cwd, args=(), env=None):
        return run_script("_config.py", list(args), cwd=cwd, env=env)

    def test_search_order(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d).resolve()
            deep = d / "a" / "b"
            deep.mkdir(parents=True)
            self.assertEqual(self.run_cfg(deep)[0], 3)               # nothing anywhere: error, not defaults
            write(d / "qa-work/quality-runner.toml", '[project]\nname="inqa"\n')
            c, out, _ = self.run_cfg(deep)                           # {qa.root}/quality-runner.toml of a parent
            self.assertEqual(c, 0)
            self.assertIn('"name": "inqa"', out)
            self.assertIn(f'"root": "{d}"', out)                     # project root is one level above qa-work
            write(d / "quality-runner.toml", '[project]\nname="top"\n')
            self.assertIn('"name": "top"', self.run_cfg(deep)[1])    # run-folder root beats qa-work
            other = write(d / "x.toml", '[project]\nname="explicit"\n')
            self.assertIn('"name": "explicit"', self.run_cfg(deep, [str(other)])[1])
            env = {"QUALITY_RUNNER_CONFIG": str(other)}
            self.assertIn('"name": "explicit"', self.run_cfg(deep, env=env)[1])
            self.assertEqual(self.run_cfg(deep, env={"QUALITY_RUNNER_CONFIG": str(d / "gone.toml")})[0], 3)

    def test_found_below_cwd(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d).resolve()
            write(d / "proj/sub/quality-runner.toml", '[project]\nname="below"\n')
            c, out, _ = self.run_cfg(d)
            self.assertEqual(c, 0)
            self.assertIn('"name": "below"', out)

    def test_unreadable_dir_below_is_skipped(self):
        # A directory without permissions below the start (root-owned folders in /tmp on Linux) must not crash the
        # downward search: is_file() raises PermissionError there.
        import os
        import stat
        import sys
        import tempfile
        if os.geteuid() == 0:
            self.skipTest("root ignores directory permissions")
        sys.path.insert(0, str(LIB))
        import _config
        with tempfile.TemporaryDirectory() as d:
            locked = Path(d) / "a-locked"
            locked.mkdir()
            (Path(d) / "b-run").mkdir()
            (Path(d) / "b-run" / "quality-runner.toml").write_text('[project]\nname = "x"\n', encoding="utf-8")
            locked.chmod(0)
            try:
                self.assertEqual(_config.find_config(None, d).name, "quality-runner.toml")
            finally:
                locked.chmod(stat.S_IRWXU)

    def test_bad_toml_is_config_error(self):
        with tempfile.TemporaryDirectory() as d:
            write(Path(d) / "quality-runner.toml", "this is = = not toml")
            self.assertEqual(self.run_cfg(d)[0], 3)

    def test_root_placeholder_forms(self):
        import importlib.util, sys
        sys.path.insert(0, str(LIB))
        import _config
        c = _config.Config({"qa": {"root": "w", "runs": "{root}/r/", "tags": "<root>/t.md"}}, None)
        self.assertEqual(c.get("qa.runs"), "w/r/")
        self.assertEqual(c.get("qa.tags"), "w/t.md")


if __name__ == "__main__":
    unittest.main()
