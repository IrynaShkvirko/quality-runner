"""blocked-claim-gate.py: a 'blocked/unavailable' claim without a named attempt does not end the turn."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from helpers import FIXTURES, run_script, write  # noqa: E402

SCRIPT = "blocked-claim-gate.py"
CLAIM = "iOS is unavailable right now: xcrun simctl fails, so I will verify on Android only."


def turn_end(text="", **kw):
    return {"kind": "turn.end", "session_id": "s1", "cwd": tempfile.gettempdir(), "text": text, **kw}


class BlockedClaimGate(unittest.TestCase):
    def test_help_lists_exit_codes(self):
        code, out, _ = run_script(SCRIPT, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_claim_without_attempt_is_a_violation(self):
        code, out, err = run_script(SCRIPT, stdin=turn_end(CLAIM))
        self.assertEqual(code, 2)
        self.assertIn("attempt:", err)
        self.assertEqual(json.loads(out)["status"], "violation")

    def test_claim_with_attempt_passes(self):
        text = CLAIM + "\nattempt: `check-platform ios` -> simctl: not found"
        code, out, _ = run_script(SCRIPT, stdin=turn_end(text))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["status"], "pass")

    def test_legacy_ukrainian_claim_and_evidence(self):
        code, _, _ = run_script(SCRIPT, stdin=turn_end("Дедуп проти трекера неможливий: MCP не авторизований."))
        self.assertEqual(code, 2)
        code, _, _ = run_script(SCRIPT, stdin=turn_end("iOS недоступний.\nспроба: `x` → не знайдено"))
        self.assertEqual(code, 0)

    def test_continuation_stop_passes(self):
        code, out, _ = run_script(SCRIPT, stdin=turn_end(CLAIM, continuation=True))
        self.assertEqual(code, 0)
        self.assertIn("continuation", out)

    def test_fixtures_file(self):
        code, out, _ = run_script(SCRIPT, ["--fixtures", str(FIXTURES / "blocked_claims.txt")])
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["mismatches"], 0)

    def test_fixtures_mismatch_is_a_violation(self):
        with tempfile.TemporaryDirectory() as d:
            f = write(os.path.join(d, "f.txt"), "N|" + CLAIM + "\n")
            code, out, _ = run_script(SCRIPT, ["--fixtures", str(f)])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["mismatches"], 1)

    def test_text_mode(self):
        code, out, _ = run_script(SCRIPT, ["--text", CLAIM])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["caught"])

    def test_journal_is_the_text_source_when_event_has_none(self):
        with tempfile.TemporaryDirectory() as d:
            j = write(os.path.join(d, "run.md"), "# run\n## Card 1\nfine\n## Card 2\n" + CLAIM + "\n")
            code, out, _ = run_script(SCRIPT, ["--journal", str(j)], stdin=turn_end(""))
            self.assertEqual(code, 2)
            self.assertIn("journal", json.loads(out)["source"])
            ok = write(os.path.join(d, "ok.md"), "## Card 1\n" + CLAIM + "\n## Card 2\nall good\n")
            code, _, _ = run_script(SCRIPT, ["--journal", str(ok)], stdin=turn_end(""))
            self.assertEqual(code, 0)       # only the LAST entry is judged

    def test_event_text_wins_over_journal(self):
        with tempfile.TemporaryDirectory() as d:
            j = write(os.path.join(d, "run.md"), "## x\n" + CLAIM + "\n")
            code, _, _ = run_script(SCRIPT, ["--journal", str(j)], stdin=turn_end("All cards done."))
        self.assertEqual(code, 0)

    def test_transcript_is_an_optional_source(self):
        with tempfile.TemporaryDirectory() as d:
            rec = {"type": "assistant", "message": {"content": [{"type": "text", "text": CLAIM}]}}
            t = write(os.path.join(d, "t.jsonl"), json.dumps(rec) + "\n")
            code, _, _ = run_script(SCRIPT, stdin=turn_end("", transcript_path=str(t)))
        self.assertEqual(code, 2)

    def test_missing_inputs_are_errors_not_passes(self):
        self.assertEqual(run_script(SCRIPT, stdin="")[0], 4)                       # empty stdin
        self.assertEqual(run_script(SCRIPT, stdin="not json")[0], 4)
        self.assertEqual(run_script(SCRIPT, stdin=turn_end(""))[0], 4)             # no text anywhere
        self.assertEqual(run_script(SCRIPT, stdin={"kind": "prompt"})[0], 4)       # wrong event kind
        self.assertEqual(run_script(SCRIPT, ["--journal", "/nonexistent/j.md"], stdin=turn_end(""))[0], 4)
        self.assertEqual(run_script(SCRIPT, ["--fixtures", "/nonexistent/f.txt"])[0], 4)
        self.assertEqual(run_script(SCRIPT, stdin=turn_end("x", transcript_path="/nonexistent/t.jsonl") | {"text": ""})[0], 4)

    def test_usage_error_is_64(self):
        self.assertEqual(run_script(SCRIPT, ["--bogus"])[0], 64)

    def test_config_channel_words_extend_the_vocabulary(self):
        from helpers import TempProject
        with TempProject('\n[channels.web]\ntool = "zorvex"\n') as p:
            text = "The zorvex session is unavailable today."
            code, _, _ = run_script(SCRIPT, stdin=turn_end(text, cwd=str(p.root)), cwd=p.root)
            self.assertEqual(code, 2)
        code, _, _ = run_script(SCRIPT, stdin=turn_end(text))        # no config: word is unknown
        self.assertEqual(code, 0)

    def test_inline_code_of_a_channel_command_gives_no_channel_words(self):
        from helpers import TempProject
        api = ("python3 -c \\\"import os,sys; e=dict(l.split('=',1) for l in open('.env'))\\\" {VAR} h"
               " && curl -s -H @h http://127.0.0.1:8765/api/")
        extra = f'\n[channels.api]\ntool = "{api}"\n[channels.state]\ntool = "python3 tools/zorquery.py"\n'
        with TempProject(extra) as p:
            # the product statement of a real run: "split" came from `.split(` in the API sender
            product = "*I recommend yes: a split-second race cannot be clicked.*"
            code, _, err = run_script(SCRIPT, stdin=turn_end(product, cwd=str(p.root)), cwd=p.root)
            self.assertEqual(code, 0, err)
            # the script name of a wrapper command is still a channel word (positive control)
            claim = "The zorquery reader is unavailable today."
            self.assertEqual(run_script(SCRIPT, stdin=turn_end(claim, cwd=str(p.root)), cwd=p.root)[0], 2)

    def test_explicit_missing_config_is_an_error(self):
        self.assertEqual(run_script(SCRIPT, ["--config", "/nonexistent/feature-flow.toml"], stdin=turn_end(CLAIM))[0], 3)


if __name__ == "__main__":
    unittest.main()
