"""live-stop-gate.py: a session may not stop in the middle of its own live Phase 5."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from helpers import TempProject, run_script, write  # noqa: E402

SCRIPT = "live-stop-gate.py"
SID = "sess-aaaa-1111"
PLAN = f"<!-- P5-PLAN session={SID} cards=3 -->"


def card(n, sid=SID):
    return f"<!-- P5-CARD session={sid} n={n} -->"


def journal(markers, status="in-progress", phases="[P1, P5]"):
    return f"---\nstatus: {status}\nphases: {phases}\n---\n\n## Phase 5\n\n" + "\n".join(markers) + "\n"


class LiveStopGate(unittest.TestCase):
    def setUp(self):
        self.proj = TempProject()
        self.p = self.proj.__enter__()
        self.addCleanup(self.proj.__exit__)
        self.state = tempfile.mkdtemp()
        self.j = self.p.root / "qa-work/feature-flow/runs/2026-11-01-demo-web.md"

    def put(self, text):
        write(self.j, text)

    def stop(self, cont=False, sid=SID):
        ev = {"kind": "turn.end", "session_id": sid, "cwd": str(self.p.root), "text": "done", "continuation": cont}
        return run_script(SCRIPT, stdin=ev, cwd=self.p.root, env={"QA_STOP_GATE_STATE": self.state})

    def test_help(self):
        code, out, _ = run_script(SCRIPT, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_open_phase_blocks_with_reminder(self):
        self.put(journal([PLAN, card(1)]))
        code, out, err = self.stop()
        self.assertEqual(code, 2)
        self.assertIn("Reminder 1 of 3", err)
        self.assertIn("left: 2, 3", err)
        self.assertEqual(json.loads(out)["status"], "violation")

    def test_three_reminders_then_released_with_reason(self):
        self.put(journal([PLAN, card(1)]))
        self.assertEqual(self.stop()[0], 2)
        self.assertEqual(self.stop(True)[0], 2)
        self.assertEqual(self.stop(True)[0], 2)
        code, out, err = self.stop(True)
        self.assertEqual(code, 0)
        d = json.loads(out)
        self.assertEqual(d["status"], "released")
        self.assertIn("not finished", d["reason"])
        self.assertIn("not finished", err)
        self.assertEqual(self.stop()[0], 2)          # a new turn starts a new chain

    def test_output_names_the_journal_path_not_an_object(self):
        self.put(journal([PLAN, card(1)]))
        code, out, _ = self.stop()
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["journals"], [str(self.j)])
        self.stop(True)
        self.stop(True)
        code, out, _ = self.stop(True)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["journals"], [str(self.j)])
        self.assertNotIn("object at 0x", out)

    def test_reminder_states_the_closed_vs_aborted_rule(self):
        self.put(journal([PLAN, card(1)]))
        _, _, err = self.stop()
        self.assertIn("complete: every card reported", err)
        self.assertIn("human: ...", err)

    def test_progress_between_reminders_restarts_the_chain(self):
        self.put(journal([PLAN, card(1)]))
        self.stop()
        self.stop(True)
        self.put(journal([PLAN, card(1), card(2)]))
        code, _, err = self.stop(True)
        self.assertEqual(code, 2)
        self.assertIn("Reminder 1 of 3", err)

    def test_aborted_closed_and_complete_runs_pass(self):
        for markers in ([PLAN, card(1), f'<!-- P5-ABORTED session={SID} reason="package boundary" -->'],
                        [PLAN, card(1), f"<!-- P5-CLOSED session={SID} -->"],
                        [PLAN, card(1), card(2), card(3)]):
            self.put(journal(markers))
            self.assertEqual(self.stop()[0], 0, markers)

    def test_status_not_in_progress_passes(self):
        self.put(journal([PLAN, card(1)], status="closed"))
        self.assertEqual(self.stop()[0], 0)

    def test_foreign_session_and_step3_gate_pass(self):
        self.put(journal([PLAN, card(1)]))
        self.assertEqual(self.stop(sid="other")[0], 0)
        self.put("---\nstatus: in-progress\nphases: [P5]\n---\n\nCARD-1 done\n")   # no marker of mine yet
        self.assertEqual(self.stop()[0], 0)

    def test_no_plan_marker_but_own_marker_blocks(self):
        self.put(journal([card(1)]))
        code, _, err = self.stop()
        self.assertEqual(code, 2)
        self.assertIn("no `P5-PLAN` marker", err)

    def test_legacy_markers_are_recognised(self):
        self.put(f"---\nstatus: in-progress\nphases: [Ф0, Ф3]\n---\n<!-- Ф3-ПЛАН session={SID} карток=3 -->\n"
                 f"<!-- Ф3-КАРТКА session={SID} n=1 -->\n")
        self.assertEqual(self.stop()[0], 2)
        self.put(f"---\nstatus: in-progress\nphases: [Ф3]\n---\n<!-- Ф3-ПЛАН session={SID} карток=1 -->\n"
                 f"<!-- Ф3-ЗАКРИТО session={SID} -->\n")
        self.assertEqual(self.stop()[0], 0)

    def test_no_journals_passes_and_reports_it(self):
        code, out, _ = self.stop()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["open_runs"], 0)


ZONES = """
[[guards.stop_gate_zones]]
dir = "qa-work/regression/runs"
prefix = "REG"
live = ['^\\|\\s*\\**CELL-\\d+']
unit = "cell"
rule = "skills/regression: stop conditions"

[[guards.stop_gate_zones]]
dir = "qa-work/verification-flow"
glob = "verify-run-*.md"
prefix = "VER"
unit = "ticket"
"""


class StopGateZones(unittest.TestCase):
    """`[[guards.stop_gate_zones]]`: the project's own multi-unit runs are guarded like Phase 5."""

    def setUp(self):
        self.proj = TempProject(ZONES)
        self.p = self.proj.__enter__()
        self.addCleanup(self.proj.__exit__)
        self.state = tempfile.mkdtemp()
        self.reg = self.p.root / "qa-work/regression/runs/2026-11-01-matrix.md"
        self.ver = self.p.root / "qa-work/verification-flow/verify-run-2026-11-02.md"

    def stop(self, cont=False, sid=SID):
        ev = {"kind": "turn.end", "session_id": sid, "cwd": str(self.p.root), "text": "done", "continuation": cont}
        return run_script(SCRIPT, stdin=ev, cwd=self.p.root, env={"QA_STOP_GATE_STATE": self.state})

    @staticmethod
    def run_md(prefix, markers, status="in-progress", body=""):
        return f"---\nstatus: {status}\n---\n\n{body}\n" + "\n".join(markers) + "\n"

    def test_zone_run_blocks_with_its_own_vocabulary(self):
        write(self.reg, self.run_md("REG", [f"<!-- REG-PLAN session={SID} units=3 -->",
                                            f"<!-- REG-UNIT session={SID} n=1 -->"]))
        code, out, err = self.stop()
        self.assertEqual(code, 2, err)
        self.assertIn("cells per the plan: 3 | reported: 1 | left: 2, 3", err)
        self.assertIn("<!-- REG-CLOSED session=<id> -->", err)
        self.assertIn("skills/regression: stop conditions", err)
        self.assertIn("The REG run is NOT FINISHED", err)
        self.assertNotIn("Phase 5", err)

    def test_live_regex_and_ukrainian_markers_count(self):
        # the run shows life by a cell row (no PLAN marker); the old Ukrainian markers are recognised
        write(self.reg, self.run_md("REG", [f"<!-- REG-ОДИНИЦЯ session={SID} n=1 -->"], body="| CELL-1 | ok |"))
        code, _, err = self.stop()
        self.assertEqual(code, 2, err)
        self.assertIn("no `REG-PLAN` marker", err)
        write(self.reg, self.run_md("REG", [f"<!-- REG-ПЛАН session={SID} одиниць=1 -->",
                                            f"<!-- REG-ОДИНИЦЯ session={SID} n=1 -->"]))
        self.assertEqual(self.stop()[0], 0)                            # every planned unit is reported

    def test_closed_foreign_and_not_live_pass(self):
        plan = f"<!-- VER-PLAN session={SID} units=2 -->"
        write(self.ver, self.run_md("VER", [plan, f"<!-- VER-CLOSED session={SID} -->"]))
        self.assertEqual(self.stop()[0], 0)
        write(self.ver, self.run_md("VER", [plan.replace(SID, "other-session")]))
        self.assertEqual(self.stop()[0], 0)
        write(self.ver, self.run_md("VER", [plan], status="closed"))
        self.assertEqual(self.stop()[0], 0)
        write(self.ver, self.run_md("VER", [plan]))                       # a live run owned by this session blocks
        self.assertEqual(self.stop()[0], 2)
        write(self.reg.parent / "other.txt", "x")                         # glob `*.md` only
        write(self.p.root / "qa-work/verification-flow/notes.md", self.run_md("VER", [plan]))
        write(self.ver, self.run_md("VER", [], status="closed"))
        self.assertEqual(self.stop()[0], 0)                               # `notes.md` does not match verify-run-*.md

    def test_one_counter_for_all_zones_and_release(self):
        write(self.reg, self.run_md("REG", [f"<!-- REG-PLAN session={SID} units=3 -->"]))
        write(self.ver, self.run_md("VER", [f"<!-- VER-PLAN session={SID} units=2 -->"]))
        code, _, err = self.stop()
        self.assertEqual(code, 2)
        self.assertIn("2 | reported: 0", err)
        self.assertIn("3 | reported: 0", err)
        self.assertEqual(self.stop(True)[0], 2)
        self.assertEqual(self.stop(True)[0], 2)
        code, out, err = self.stop(True)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["status"], "released")
        self.assertIn("cells left", err)
        self.assertIn("tickets left", err)

    def test_bad_zone_config_is_exit_3(self):
        bad = TempProject('[[guards.stop_gate_zones]]\ndir = "x"\n')            # no prefix
        with bad as b:
            ev = {"kind": "turn.end", "session_id": SID, "cwd": str(b.root)}
            code, _, err = run_script(SCRIPT, stdin=ev, cwd=b.root, env={"QA_STOP_GATE_STATE": self.state})
        self.assertEqual(code, 3)
        self.assertIn("stop_gate_zones[1]", err)


class LiveStopGateInputErrors(unittest.TestCase):
    def test_missing_config_is_exit_3(self):
        with tempfile.TemporaryDirectory() as d:
            ev = {"kind": "turn.end", "session_id": SID, "cwd": os.path.realpath(d)}
            self.assertEqual(run_script(SCRIPT, stdin=ev, cwd=d)[0], 3)

    def test_bad_events_are_exit_4(self):
        with TempProject() as p:
            for stdin in ("", "nope", {"kind": "turn.end", "cwd": str(p.root)}, {"kind": "prompt", "session_id": "x"}):
                self.assertEqual(run_script(SCRIPT, stdin=stdin, cwd=p.root)[0], 4, stdin)

    def test_usage_error_is_64(self):
        self.assertEqual(run_script(SCRIPT, ["--bogus"])[0], 64)


if __name__ == "__main__":
    unittest.main()
