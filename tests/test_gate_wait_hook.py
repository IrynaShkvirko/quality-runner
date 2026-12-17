import json
import tempfile
import unittest
from pathlib import Path

from helpers import make_project, run_script, write

SID = "sess-aaaa-1111"


def tool_event(kind, inp, cwd, sid=SID):
    return {"kind": "tool.before", "session_id": sid, "cwd": str(cwd), "actor": "main",
            "tool": {"name": "x", "kind": kind, "input": inp}}


def json_lines(*rows):
    return "".join(json.dumps(row) + "\n" for row in rows)


class GateWait(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self._td.name).resolve())
        self.runs = self.root / "qa-work/quality-runner/runs"
        self.note = str(self.root / "qa-work/feature-notes/orders/report.md")
        self.case_file = str(self.root / "qa-work/test-cases/orders/functional-v1.0.md")

    def tearDown(self):
        self._td.cleanup()

    def code(self, event):
        return run_script("gate-wait-hook.py", ["hook"], stdin=event, cwd=self.root)[0]

    def test_open_gate_in_event_file_blocks_note_and_tc_writes(self):
        write(self.runs / "r.events.jsonl", json_lines({"ts": "2026-10-26T10:00:00Z", "sid": SID, "ev": "gate",
                                                "via": "wrap_up", "ask": "OK?"}))
        self.assertEqual(self.code(tool_event("write", {"path": self.note}, self.root)), 2)
        self.assertEqual(self.code(tool_event("edit", {"path": self.case_file}, self.root)), 2)

    def test_answer_closes_gate(self):
        write(self.runs / "r.events.jsonl", json_lines(
            {"ts": "2026-10-26T10:00:00Z", "sid": SID, "ev": "gate", "via": "wrap_up"},
            {"ts": "2026-10-26T10:05:00Z", "sid": SID, "ev": "prompt", "kind": "click", "label": "OK"}))
        self.assertEqual(self.code(tool_event("write", {"path": self.note}, self.root)), 0)

    def test_system_or_agent_prompt_does_not_close_gate(self):
        write(self.runs / "r.events.jsonl", json_lines(
            {"ts": "2026-10-26T10:00:00Z", "sid": SID, "ev": "gate", "via": "wrap_up"},
            {"ts": "2026-10-26T10:01:00Z", "sid": SID, "ev": "prompt", "kind": "system"}))
        self.assertEqual(self.code(tool_event("write", {"path": self.note}, self.root)), 2)

    def test_ask_with_answer_is_closed(self):
        write(self.runs / "r.events.jsonl", json_lines({"ts": "2026-10-26T10:00:00Z", "sid": SID, "ev": "gate",
                                                "via": "ask", "answer": "yes"}))
        self.assertEqual(self.code(tool_event("write", {"path": self.note}, self.root)), 0)

    def test_journal_markers(self):
        write(self.runs / "r.md", f"status: in-progress\n<!-- GATE-OPEN session={SID} -->\n")
        self.assertEqual(self.code(tool_event("write", {"path": self.note}, self.root)), 2)
        write(self.runs / "r.md", f"status: in-progress\n<!-- GATE-OPEN session={SID} -->\n"
                                   f"<!-- GATE-CLOSED session={SID} -->\n")
        self.assertEqual(self.code(tool_event("write", {"path": self.note}, self.root)), 0)

    # -- text gates (I-2): a turn recorded with gate_form opens the gate until the human's next prompt ----------
    def test_text_gate_turn_blocks_until_human_prompt(self):
        gate_turn = {"ts": "2026-10-26T10:00:00Z", "sid": SID, "ev": "turn", "q": True, "gate_form": True,
                     "tail": "**Your answer:** OK on the set, or tell me what to change."}
        write(self.runs / "r.events.jsonl", json_lines(gate_turn))
        self.assertEqual(self.code(tool_event("write", {"path": self.note}, self.root)), 2)
        # a continuation turn (a stop hook sent the turn back) and a system prompt do not answer the gate
        write(self.runs / "r.events.jsonl", json_lines(
            gate_turn,
            {"ts": "2026-10-26T10:00:05Z", "sid": SID, "ev": "turn", "cont": True, "tail": "addendum"},
            {"ts": "2026-10-26T10:00:06Z", "sid": SID, "ev": "prompt", "kind": "system"}))
        self.assertEqual(self.code(tool_event("edit", {"path": self.case_file}, self.root)), 2)
        write(self.runs / "r.events.jsonl", json_lines(
            gate_turn, {"ts": "2026-10-26T10:05:00Z", "sid": SID, "ev": "prompt", "kind": "human", "text": "OK"}))
        self.assertEqual(self.code(tool_event("write", {"path": self.note}, self.root)), 0)

    def test_text_gate_is_not_closed_by_a_forged_marker(self):
        write(self.runs / "r.events.jsonl", json_lines({"ts": "2026-10-26T10:00:00Z", "sid": SID, "ev": "turn", "q": True,
                                         "gate_form": True}))
        write(self.runs / "r.md", f"<!-- GATE-OPEN session={SID} -->\n<!-- GATE-CLOSED session={SID} -->\n")
        self.assertEqual(self.code(tool_event("write", {"path": self.note}, self.root)), 2)

    def test_ordinary_turn_is_not_a_gate(self):
        # negative control: a turn that only ends with a question, and a plain turn, open nothing
        write(self.runs / "r.events.jsonl", json_lines(
            {"ts": "2026-10-26T10:00:00Z", "sid": SID, "ev": "turn", "q": True, "tail": "Card 1 done. Continue?"},
            {"ts": "2026-10-26T10:01:00Z", "sid": SID, "ev": "turn", "tail": "Verdicts written."}))
        self.assertEqual(self.code(tool_event("write", {"path": self.note}, self.root)), 0)

    def test_marker_opens_after_an_earlier_closed_gate(self):
        # a closed gate in the event file does not hide a fresh GATE-OPEN of the same session
        write(self.runs / "r.events.jsonl", json_lines(
            {"ts": "2026-10-26T10:00:00Z", "sid": SID, "ev": "turn", "q": True, "gate_form": True},
            {"ts": "2026-10-26T10:05:00Z", "sid": SID, "ev": "prompt", "kind": "human", "text": "OK"}))
        write(self.runs / "r.md", f"<!-- GATE-OPEN session={SID} -->\n<!-- GATE-CLOSED session={SID} -->\n"
                                   f"<!-- GATE-OPEN session={SID} -->\n")
        code, _, err = run_script("gate-wait-hook.py", ["hook"], stdin=tool_event("write", {"path": self.note}, self.root),
                               cwd=self.root)
        self.assertEqual(code, 2)
        self.assertIn("GATE-CLOSED", err)

    def test_other_session_gate_ignored(self):
        write(self.runs / "r.md", "<!-- GATE-OPEN session=other -->\n")
        self.assertEqual(self.code(tool_event("write", {"path": self.note}, self.root)), 0)

    def test_journal_and_other_paths_are_never_guarded(self):
        write(self.runs / "r.md", f"<!-- GATE-OPEN session={SID} -->\n")
        self.assertEqual(self.code(tool_event("write", {"path": str(self.runs / "r.md")}, self.root)), 0)
        self.assertEqual(self.code(tool_event("write", {"path": str(self.root / "src/a.py")}, self.root)), 0)

    def test_shell_writes(self):
        write(self.runs / "r.md", f"<!-- GATE-OPEN session={SID} -->\n")
        blocked = [f"cp /tmp/draft.md {self.note}", "cat x > qa-work/feature-notes/o/x.md",
                   "sed -i 's/a/b/' qa-work/test-cases/o/f.md", "tee qa-work/test-cases/o/f.md < x"]
        for cmd in blocked:
            self.assertEqual(self.code(tool_event("shell", {"command": cmd}, self.root)), 2, cmd)
        for cmd in ["cat qa-work/feature-notes/o/x.md", "git status",
                    "cat >> qa-work/quality-runner/runs/r.md <<'EOF'\nsee qa-work/feature-notes/o/x.md\nEOF"]:
            self.assertEqual(self.code(tool_event("shell", {"command": cmd}, self.root)), 0, cmd)

    def test_transcript_fallback(self):
        transcript = write(self.root / "t.jsonl", json_lines(
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "x_wrap_up",
                                                           "input": {"ask": "OK?", "actions": [{"label": "a"}]}}]}}))
        code, _, _ = run_script("gate-wait-hook.py", ["hook", "--transcript", str(transcript)], cwd=self.root,
                             stdin=tool_event("write", {"path": self.note}, self.root))
        self.assertEqual(code, 2)

    def test_missing_transcript_is_input_error(self):
        code, _, err = run_script("gate-wait-hook.py", ["hook", "--transcript", str(self.root / "none.jsonl")],
                               cwd=self.root, stdin=tool_event("write", {"path": self.note}, self.root))
        self.assertEqual(code, 4)
        self.assertIn("does not exist", err)

    def test_errors(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            code, _, err = run_script("gate-wait-hook.py", ["hook"], cwd=tmp_dir, stdin=tool_event("write", {"path": "a"}, tmp_dir))
            self.assertEqual(code, 3)
        self.assertEqual(run_script("gate-wait-hook.py", ["hook"], stdin="{", cwd=self.root)[0], 4)
        self.assertEqual(run_script("gate-wait-hook.py", ["--bogus"], cwd=self.root)[0], 64)
        code, out, _ = run_script("gate-wait-hook.py", ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)


if __name__ == "__main__":
    unittest.main()
