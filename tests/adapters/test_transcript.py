"""transcript.py: extract / diff on a synthetic Claude Code transcript (tests/fixtures/claude)."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from helpers import FIXTURES, REPO, make_project  # noqa: E402

TRANSCRIPT = REPO / "adapters" / "claude-code" / "transcript.py"
SID = "aaaa1111-0000-0000-0000-000000000001"
FIX = FIXTURES / "claude"
JOURNAL = "qa-work/quality-runner/runs/2026-10-26-demo-web.md"


def run(args, cwd, env=None):
    import os
    proc_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc_env.pop("QUALITY_RUNNER_CONFIG", None)
    proc_env.update(env or {})
    completed = subprocess.run([sys.executable, str(TRANSCRIPT), *args], capture_output=True, text=True, cwd=str(cwd), env=proc_env,
                       timeout=120)
    return completed.returncode, completed.stdout, completed.stderr


class Transcript(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self._td.name).resolve())
        self.runs = self.root / "qa-work/quality-runner/runs"
        self.runs.mkdir(parents=True)
        self.fixture_copy = self.root / "t"                    # a copy of the fixture the tests can edit
        shutil.copytree(FIX, self.fixture_copy)
        self.main = self.fixture_copy / f"{SID}.jsonl"
        self.projects = self.root / "projects" / "proj"
        shutil.copytree(FIX, self.projects)
        self.env = {"QA_CLAUDE_PROJECTS": str(self.root / "projects"), "QUALITY_RUNNER_HOME": str(self.root / "home")}

    def tearDown(self):
        self._td.cleanup()

    def rows(self, text):
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    def test_extract_to_stdout(self):
        code, out, err = run(["extract", str(self.main)], self.root, self.env)
        self.assertEqual(code, 0, err)
        rows = self.rows(out)
        self.assertTrue(rows and all(row["src"] == "transcript" for row in rows))
        evs = [row["ev"] for row in rows]
        for need in ("session", "prompt", "journal", "marker", "agent", "agent-start", "agent-end", "compact", "turn"):
            self.assertIn(need, evs)
        self.assertEqual(sum(1 for row in rows if row["ev"] == "prompt" and row["kind"] == "human"), 2)
        self.assertEqual(next(row for row in rows if row["ev"] == "session")["branch"], "feature/demo")
        self.assertIn("replayed_at", rows[0])
        agent = next(row for row in rows if row["ev"] == "agent")
        self.assertEqual((agent["type"], agent["model"], agent["tokens"]), ("live-verifier", "sonnet", 4200))
        end = next(row for row in rows if row["ev"] == "agent-end")
        self.assertEqual(end["tools"], {"rest": 1})
        marker = next(row for row in rows if row["ev"] == "marker")
        self.assertEqual((marker["phase"], marker["kind"], marker["n"]), ("P5", "PLAN", 2))
        # the failed curl is counted as channel use of the main context (PostToolUseFailure)
        self.assertEqual(next(row for row in rows if row["ev"] == "turn")["tools"], {"rest": 2})

    def test_extract_by_session_prefix(self):
        code, out, err = run(["extract", SID[:8]], self.root, self.env)
        self.assertEqual(code, 0, err)
        self.assertIn('"ev": "session"', out)

    def test_extract_to_file(self):
        dst = self.root / "out.jsonl"
        code, out, err = run(["extract", str(self.main), "-o", str(dst)], self.root, self.env)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["action"], "extract")
        self.assertGreater(len(self.rows(dst.read_text())), 5)

    def test_extract_refuses_event_file_as_output(self):
        code, _, err = run(["extract", str(self.main), "-o", str(self.runs / "x.events.jsonl")], self.root, self.env)
        self.assertEqual(code, 64)
        self.assertIn("--into", err)

    def test_extract_into_is_idempotent(self):
        code, out, err = run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        self.assertEqual(code, 0, err)
        dst = self.root / JOURNAL.replace(".md", ".events.jsonl")
        first = dst.read_text()
        self.assertGreater(json.loads(out)["appended"], 5)
        code, out, err = run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["appended"], 0)
        self.assertEqual(dst.read_text(), first)

    def test_extract_into_is_idempotent_across_time(self):
        """`replayed_at` is the moment of the replay: a later second replay must not append the rows again."""
        code, out, err = run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        self.assertEqual(code, 0, err)
        dst = self.root / JOURNAL.replace(".md", ".events.jsonl")
        rows = [json.loads(line) for line in dst.read_text().splitlines()]
        replayed = [row for row in rows if row.get("replayed_at")]
        self.assertTrue(replayed)
        for row in replayed:                       # pretend the first replay happened a long time ago
            row["replayed_at"] = "2020-01-01T00:00:00Z"
        dst.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
        before = dst.read_text()
        code, out, err = run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["appended"], 0)
        self.assertEqual(dst.read_text(), before)

    def test_extract_into_other_journal_gets_nothing_before_the_switch(self):
        code, out, err = run(["extract", str(self.main), "--into", "qa-work/quality-runner/runs/2026-10-27-other-web.md"],
                          self.root, self.env)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["appended"], 0)          # the session bound to a different journal

    def test_extract_into_bad_path_is_usage_error(self):
        code, _, err = run(["extract", str(self.main), "--into", "notes/not-a-run.md"], self.root, self.env)
        self.assertEqual(code, 64)
        self.assertIn("run journal", err)

    def test_missing_transcript_is_input_error(self):
        code, _, err = run(["extract", "no-such-session"], self.root, self.env)
        self.assertEqual(code, 4)
        self.assertIn("no transcript found", err)
        code, _, err = run(["diff", str(self.runs / "none.events.jsonl"), str(self.main)], self.root, self.env)
        self.assertEqual(code, 4)

    def test_missing_config_is_config_error(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            code, _, err = run(["extract", str(self.main)], tmp_dir, self.env)
            self.assertEqual(code, 3)

    def test_diff_match_and_mismatch(self):
        run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        ev_file = self.root / JOURNAL.replace(".md", ".events.jsonl")
        code, out, err = run(["diff", str(ev_file), str(self.main)], self.root, self.env)
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual((result["status"], result["mismatches"]), ("pass", 0))
        self.assertTrue(any(row["row"] == "channel rest: main" and row["transcript"] == 2 for row in result["rows"]))
        kept = [line for line in ev_file.read_text().splitlines() if '"ev": "compact"' not in line]
        ev_file.write_text("\n".join(kept) + "\n")
        code, out, err = run(["diff", str(ev_file), str(self.main)], self.root, self.env)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["mismatches"], 1)
        self.assertIn("compactions", err)

    def test_blocked_tool_call_is_not_counted(self):
        # a tool result the PreToolUse hook blocked never ran: no event, and the direct count must agree
        lines = [json.loads(line) for line in self.main.read_text().splitlines()]
        for row in lines:
            content = (row.get("message") or {}).get("content")
            if row.get("type") == "user" and isinstance(content, list) and content[0].get("tool_use_id") == "t4":
                content[0]["content"] = "PreToolUse:Bash hook blocked this call"
        self.main.write_text("".join(json.dumps(row) + "\n" for row in lines))
        content, out, err = run(["extract", str(self.main), "--into", JOURNAL], self.root, self.env)
        self.assertEqual(content, 0, err)
        ev_file = self.root / JOURNAL.replace(".md", ".events.jsonl")
        content, out, err = run(["diff", str(ev_file), str(self.main)], self.root, self.env)
        self.assertEqual(content, 0, err)
        self.assertTrue(any(row["row"] == "channel rest: main" and row["transcript"] == 1 for row in json.loads(out)["rows"]))

    def test_help_and_usage(self):
        code, out, _ = run(["--help"], self.root)
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)
        self.assertEqual(run([], self.root)[0], 64)
        self.assertEqual(run(["extract"], self.root)[0], 64)


if __name__ == "__main__":
    unittest.main()
