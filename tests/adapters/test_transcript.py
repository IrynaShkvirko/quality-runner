"""transcript.py: extract / diff on a synthetic Claude Code transcript (tests/fixtures/claude)."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from helpers import FIXTURES, REPO, make_project, write  # noqa: E402

TRANSCRIPT = REPO / "adapters" / "claude-code" / "transcript.py"
SID = "aaaa1111-0000-0000-0000-000000000001"
FIX = FIXTURES / "claude"
JOURNAL = "qa-work/quality-runner/runs/2026-10-26-demo-web.md"


def run(args, cwd, env=None):
    import os
    e = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    e.pop("QUALITY_RUNNER_CONFIG", None)
    e.update(env or {})
    p = subprocess.run([sys.executable, str(TRANSCRIPT), *args], capture_output=True, text=True, cwd=str(cwd), env=e,
                       timeout=120)
    return p.returncode, p.stdout, p.stderr


class Transcript(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self._td.name).resolve())
        self.runs = self.root / "qa-work/quality-runner/runs"
        self.runs.mkdir(parents=True)
        self.t = self.root / "t"                    # a copy of the fixture the tests can edit
        shutil.copytree(FIX, self.t)
        self.main = self.t / f"{SID}.jsonl"
        self.projects = self.root / "projects" / "proj"
        shutil.copytree(FIX, self.projects)
        self.env = {"QA_CLAUDE_PROJECTS": str(self.root / "projects"), "QUALITY_RUNNER_HOME": str(self.root / "home")}

    def tearDown(self):
        self._td.cleanup()

    def rows(self, text):
        return [json.loads(l) for l in text.splitlines() if l.strip()]

    def test_extract_to_stdout(self):
        c, out, err = run(["extract", str(self.main)], self.root, self.env)
        self.assertEqual(c, 0, err)
        rows = self.rows(out)
        self.assertTrue(rows and all(r["src"] == "transcript" for r in rows))
        evs = [r["ev"] for r in rows]
        for need in ("session", "prompt", "journal", "marker", "agent", "agent-start", "agent-end", "compact", "turn"):
            self.assertIn(need, evs)
        self.assertEqual(sum(1 for r in rows if r["ev"] == "prompt" and r["kind"] == "human"), 2)
        self.assertEqual(next(r for r in rows if r["ev"] == "session")["branch"], "feature/demo")
        self.assertIn("replayed_at", rows[0])
        agent = next(r for r in rows if r["ev"] == "agent")
        self.assertEqual((agent["type"], agent["model"], agent["tokens"]), ("live-verifier", "sonnet", 4200))
        end = next(r for r in rows if r["ev"] == "agent-end")
        self.assertEqual(end["tools"], {"rest": 1})
        marker = next(r for r in rows if r["ev"] == "marker")
        self.assertEqual((marker["phase"], marker["kind"], marker["n"]), ("P5", "PLAN", 2))
        # the failed curl is counted as channel use of the main context (PostToolUseFailure)
        self.assertEqual(next(r for r in rows if r["ev"] == "turn")["tools"], {"rest": 2})

    def test_extract_by_session_prefix(self):
        c, out, err = run(["extract", SID[:8]], self.root, self.env)
        self.assertEqual(c, 0, err)
        self.assertIn('"ev": "session"', out)

    def test_extract_to_file(self):
        dst = self.root / "out.jsonl"
        c, out, err = run(["extract", str(self.main), "-o", str(dst)], self.root, self.env)
        self.assertEqual(c, 0, err)
        self.assertEqual(json.loads(out)["action"], "extract")
        self.assertGreater(len(self.rows(dst.read_text())), 5)

    def test_extract_refuses_event_file_as_output(self):
        c, _, err = run(["extract", str(self.main), "-o", str(self.runs / "x.events.jsonl")], self.root, self.env)
        self.assertEqual(c, 64)
        self.assertIn("--into", err)

    def test_extract_into_is_idempotent(self):
        c, out, err = run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        self.assertEqual(c, 0, err)
        dst = self.root / JOURNAL.replace(".md", ".events.jsonl")
        first = dst.read_text()
        self.assertGreater(json.loads(out)["appended"], 5)
        c, out, err = run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        self.assertEqual(c, 0, err)
        self.assertEqual(json.loads(out)["appended"], 0)
        self.assertEqual(dst.read_text(), first)

    def test_extract_into_is_idempotent_across_time(self):
        """`replayed_at` is the moment of the replay: a later second replay must not append the rows again."""
        c, out, err = run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        self.assertEqual(c, 0, err)
        dst = self.root / JOURNAL.replace(".md", ".events.jsonl")
        rows = [json.loads(l) for l in dst.read_text().splitlines()]
        replayed = [r for r in rows if r.get("replayed_at")]
        self.assertTrue(replayed)
        for r in replayed:                       # pretend the first replay happened a long time ago
            r["replayed_at"] = "2020-01-01T00:00:00Z"
        dst.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        before = dst.read_text()
        c, out, err = run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        self.assertEqual(c, 0, err)
        self.assertEqual(json.loads(out)["appended"], 0)
        self.assertEqual(dst.read_text(), before)

    def test_extract_into_other_journal_gets_nothing_before_the_switch(self):
        c, out, err = run(["extract", str(self.main), "--into", "qa-work/quality-runner/runs/2026-10-27-other-web.md"],
                          self.root, self.env)
        self.assertEqual(c, 0, err)
        self.assertEqual(json.loads(out)["appended"], 0)          # the session bound to a different journal

    def test_extract_into_bad_path_is_usage_error(self):
        c, _, err = run(["extract", str(self.main), "--into", "notes/not-a-run.md"], self.root, self.env)
        self.assertEqual(c, 64)
        self.assertIn("run journal", err)

    def test_missing_transcript_is_input_error(self):
        c, _, err = run(["extract", "no-such-session"], self.root, self.env)
        self.assertEqual(c, 4)
        self.assertIn("no transcript found", err)
        c, _, err = run(["diff", str(self.runs / "none.events.jsonl"), str(self.main)], self.root, self.env)
        self.assertEqual(c, 4)

    def test_missing_config_is_config_error(self):
        with tempfile.TemporaryDirectory() as d:
            c, _, err = run(["extract", str(self.main)], d, self.env)
            self.assertEqual(c, 3)

    def test_diff_match_and_mismatch(self):
        run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        ev_file = self.root / JOURNAL.replace(".md", ".events.jsonl")
        c, out, err = run(["diff", str(ev_file), str(self.main)], self.root, self.env)
        self.assertEqual(c, 0, err)
        d = json.loads(out)
        self.assertEqual((d["status"], d["mismatches"]), ("pass", 0))
        self.assertTrue(any(r["row"] == "channel rest: main" and r["transcript"] == 2 for r in d["rows"]))
        kept = [l for l in ev_file.read_text().splitlines() if '"ev": "compact"' not in l]
        ev_file.write_text("\n".join(kept) + "\n")
        c, out, err = run(["diff", str(ev_file), str(self.main)], self.root, self.env)
        self.assertEqual(c, 2)
        self.assertEqual(json.loads(out)["mismatches"], 1)
        self.assertIn("compactions", err)

    def test_blocked_tool_call_is_not_counted(self):
        # a tool result the PreToolUse hook blocked never ran: no event, and the direct count must agree
        lines = [json.loads(l) for l in self.main.read_text().splitlines()]
        for r in lines:
            c = (r.get("message") or {}).get("content")
            if r.get("type") == "user" and isinstance(c, list) and c[0].get("tool_use_id") == "t4":
                c[0]["content"] = "PreToolUse:Bash hook blocked this call"
        self.main.write_text("".join(json.dumps(r) + "\n" for r in lines))
        c, out, err = run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        self.assertEqual(c, 0, err)
        ev_file = self.root / JOURNAL.replace(".md", ".events.jsonl")
        c, out, err = run(["diff", str(ev_file), str(self.main)], self.root, self.env)
        self.assertEqual(c, 0, err)
        self.assertTrue(any(r["row"] == "channel rest: main" and r["transcript"] == 1 for r in json.loads(out)["rows"]))

    def test_help_and_usage(self):
        c, out, _ = run(["--help"], self.root)
        self.assertEqual(c, 0)
        self.assertIn("exit codes", out)
        self.assertEqual(run([], self.root)[0], 64)
        self.assertEqual(run(["extract"], self.root)[0], 64)


if __name__ == "__main__":
    unittest.main()
