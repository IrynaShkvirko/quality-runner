"""Guards: a test run never writes to (or reads config from) the real home directory."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

import helpers
from helpers import FAKE_HOME, REAL_HOME, make_project, run_script, write


class StateIsolation(unittest.TestCase):
    def test_home_is_a_throwaway_directory(self):
        self.assertNotEqual(os.path.realpath(REAL_HOME), os.path.realpath(FAKE_HOME))
        self.assertEqual(os.path.realpath(os.path.expanduser("~")), os.path.realpath(FAKE_HOME))
        out = subprocess.run([sys.executable, "-c", "from pathlib import Path; print(Path.home())"],
                             capture_output=True, text=True, env=dict(os.environ)).stdout.strip()
        self.assertEqual(os.path.realpath(out), os.path.realpath(FAKE_HOME))
        self.assertTrue(os.environ["QA_FEATURE_FLOW_HOME"].startswith(FAKE_HOME))
        for v in ("QA_STOP_GATE_STATE", "QA_SKEPTIC_DIR", "QA_RUN_EVENTS_DIR", "QA_HYGIENE_STATE", "CLAUDE_PLUGIN_ROOT"):
            self.assertNotIn(v, os.environ)

    def test_default_state_dirs_land_in_the_fake_home_not_the_real_one(self):
        sid = "iso-" + uuid.uuid4().hex
        with tempfile.TemporaryDirectory() as td:
            root = make_project(Path(td).resolve())
            write(root / "qa-work/feature-flow/runs/r.md",
                  f"---\nstatus: in-progress\nphases: [P5]\n---\n<!-- P5-PLAN session={sid} cards=2 -->\n")
            # live-stop-gate: reminder counter (continuation stop writes it)
            c, _, _ = run_script("live-stop-gate.py", [], cwd=root,
                                 stdin={"kind": "turn.end", "session_id": sid, "cwd": str(root), "continuation": True})
            self.assertEqual(c, 2)
            # run-events: machine buffer
            c, _, err = run_script("run-events.py", ["hook"], cwd=root,
                                   stdin={"kind": "session.start", "session_id": sid, "cwd": str(root),
                                          "data": {"source": "startup"}})
            self.assertEqual(c, 0, err)
        fake = Path(FAKE_HOME) / ".qa-feature-flow"
        self.assertTrue((fake / "stop-gate" / f"{sid}.json").is_file(), list(fake.rglob("*")))
        self.assertTrue((fake / "run-events" / f"{sid}.jsonl").is_file())
        real = Path(REAL_HOME) / ".qa-feature-flow"
        self.assertEqual(list(real.rglob(f"*{sid}*")) if real.is_dir() else [], [])

    def test_test_session_files_in_the_real_home_are_untouched(self):
        # Earlier, unisolated runs left files such as sess-1.json in the real ~/.qa-feature-flow; whatever is there
        # must not be created or modified by this run.
        self.assertEqual(helpers.real_state_files(), helpers.REAL_STATE_AT_START)


if __name__ == "__main__":
    unittest.main()
