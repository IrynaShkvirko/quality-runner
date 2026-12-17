"""run-report.py: the shareable run report — numbers from the artifacts, written sections, publish targets."""
import json
import sys
import tempfile
import unittest

from helpers import make_project, run_script

SCRIPT = "run-report.py"
TEST_CASES = """# Test cases — orders

### TC-1.1 Rename an order
**Live verdict:** ✅ live-confirmed

### TC-1.2 Duplicate name
**Live verdict:** 🔴 live-fail — BUG-1

### TC-1.3 Empty name
**Static verdict:** ✅ Can be skipped in the manual run

### TC-1.4 Print sheet
Deferred reason: print is out of scope

### TC-1.5 Viewer cannot rename

### TC-1.6 CRM sync
**Live verdict:** ⚪ blocked-env — no CRM on dev
"""
WRITES = """# Tracker writes — PROJ-12

## Duplicate search

| Finding | Query | Results | Opened | Decision |
|---|---|---|---|---|
| BUG-1 | project = PROJ AND text ~ "dup" AND created >= -180d | 2 | PROJ-80 | new-bug |
| BUG-2 | project = PROJ AND text ~ "viewer" AND created >= -180d | 1 | PROJ-77 | duplicate of PROJ-77 |

## Bugs

| Finding | Title | Ticket |
|---|---|---|
| BUG-1 | Two orders can get the same name | PROJ-130 |

## Writes

| Time | Kind | Target | Finding | Result |
|---|---|---|---|---|
| 2026-12-11T19:00Z | bug | PROJ | BUG-1 | PROJ-130 |
"""
ARGS = ["--feature", "PROJ-12", "--module", "orders", "--platform", "web", "--env", "dev", "--date", "2026-12-11"]


class RunReport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        pub = f'\n[[reports.publish]]\nname = "store"\nkind = "command"\ncommand = "{sys.executable} pub.py {{key}} {{md}}"\n'
        self.root = make_project(self.tmp.name, '\n[tracker]\nprefix = "PROJ"\n' + pub)
        (self.root / "pub.py").write_text("import sys\nprint('uploading', sys.argv[2])\nprint('https://store.test/' + sys.argv[1])\n")
        self.cases_file = self.root / "tc.md"
        self.cases_file.write_text(TEST_CASES, encoding="utf-8")
        writes_path = self.root / "qa-work" / "writes" / "PROJ-12.md"
        writes_path.parent.mkdir(parents=True)
        writes_path.write_text(WRITES, encoding="utf-8")
        self.report = self.root / "qa-work" / "reports" / "demo" / "orders" / "PROJ-12" / "2026-12-11-web.md"

    def run_it(self, mode, *extra):
        return run_script(SCRIPT, [mode, *ARGS, *(["--tc", str(self.cases_file)] if mode != "publish" else []), *extra], cwd=self.root)

    def build_and_write(self):
        self.assertEqual(self.run_it("build")[0], 0)
        text = self.report.read_text(encoding="utf-8")
        text = text.replace(text[text.index("{write the summary"):text.index("}", text.index("{write the summary")) + 1],
                      "Renaming works for managers; two orders can still get the same name.")
        text = text.replace(text[text.index("{write the risks"):text.index("}", text.index("{write the risks")) + 1],
                      "The CRM sync could not be checked on dev.")
        self.report.write_text(text, encoding="utf-8")

    def test_build_counts_every_case_from_the_artifacts(self):
        code, out, err = self.run_it("build")
        self.assertEqual(code, 0, err)
        result = json.loads(self.report.with_suffix(".json").read_text())
        self.assertEqual(result["schema"], "quality-runner/run-report@1")
        self.assertEqual(result["key"], "demo/orders/PROJ-12/2026-12-11-web")
        cases = result["cases"]
        self.assertEqual((cases["total"], cases["live"]["passed"], cases["live"]["failed"], cases["live"]["blocked"],
                          cases["static_only"], cases["deferred"], cases["no_verdict"]), (6, 1, 1, 1, 1, 1, 1))
        self.assertEqual(result["bugs"], [{"finding": "BUG-1", "title": "Two orders can get the same name",
                                      "ticket": "PROJ-130", "status": "created"}])
        self.assertEqual(result["duplicates"], [{"finding": "BUG-2", "of": "PROJ-77"}])
        self.assertEqual(result["context"]["gaps"], "Context gaps: no context file")
        report_text = self.report.read_text()
        self.assertIn("No verdict: 1 (TC-1.5)", report_text)
        self.assertIn("{write the summary", report_text)

    def test_check_needs_the_written_sections(self):
        self.run_it("build")
        code, _, err = self.run_it("check")
        self.assertEqual(code, 2)
        self.assertIn("`## Summary` is not written", err)
        self.assertIn("`## Risks and open questions` is not written", err)

    def test_check_passes_and_fills_the_json(self):
        self.build_and_write()
        code, _, err = self.run_it("check")
        self.assertEqual(code, 0, err)
        result = json.loads(self.report.with_suffix(".json").read_text())
        self.assertTrue(result["summary"].startswith("Renaming works"))
        self.assertIn("CRM sync", result["risks"])

    def test_an_edited_number_or_jargon_is_refused(self):
        self.build_and_write()
        text = self.report.read_text()
        self.report.write_text(text.replace("| 6 | 1 | 1 |", "| 6 | 2 | 0 |"), encoding="utf-8")
        code, _, err = self.run_it("check")
        self.assertEqual(code, 2)
        self.assertIn("`numbers` differs from the artifacts", err)
        self.report.write_text(text.replace("Renaming works", "static-pass at src/routes.py:12, renaming works"), encoding="utf-8")
        code, _, err = self.run_it("check")
        self.assertEqual(code, 2)
        self.assertIn("code address", err)
        self.assertIn("method jargon", err)

    def test_rebuild_keeps_the_written_sections_and_refreshes_numbers(self):
        self.build_and_write()
        self.cases_file.write_text(TEST_CASES.replace("### TC-1.5 Viewer cannot rename\n", "### TC-1.5 Viewer cannot rename\n**Live verdict:** ✅ ok\n"))
        self.assertEqual(self.run_it("build")[0], 0)
        text = self.report.read_text()
        self.assertIn("Renaming works for managers", text)
        self.assertIn("No verdict: 0", text)
        self.assertEqual(self.run_it("check")[0], 0)

    def test_usage_block_from_the_event_file_and_check_recounts_the_same_rows(self):
        event = self.root / "qa-work" / "quality-runner" / "runs" / "2026-12-11-web.events.jsonl"
        event.parent.mkdir(parents=True)
        row = lambda ts, tokens: json.dumps({"ts": ts, "sid": "s1", "ev": "turn",  # noqa: E731
                                        "usage": {"claude-opus-5-5": {"in": tokens, "out": tokens, "cw": 0, "cr": 0}}}) + "\n"
        event.write_text(row("2026-12-11T10:00:00Z", 500_000) + row("2026-12-11T11:00:00Z", 500_000))
        cfg = self.root / "quality-runner.toml"
        cfg.write_text(cfg.read_text() + '\n[pricing]\nas_of = "2026-12-01"\n[pricing.models.opus]\ninput = 5\n'
                       'output = 25\ncache_write = 6.25\ncache_read = 0.5\n')
        self.build_and_write()
        result = json.loads(self.report.with_suffix(".json").read_text())
        usage = result["usage"]
        self.assertEqual((usage["tokens"]["total"], usage["api_equivalent_cost"], usage["recorded_up_to"]),
                         (2_000_000, 30.0, "2026-12-11T11:00:00Z"))
        report_text = self.report.read_text()
        self.assertIn("| 2.00M | 1.00M | 1.00M | 0 | 0 | 0 | $30.00 |", report_text)
        self.assertIn("not a bill", report_text)
        with open(event, "a") as handle:                       # the run goes on after the build: check counts the same rows
            handle.write(row("2026-12-11T12:00:00Z", 1_000_000))
        code, _, err = self.run_it("check")
        self.assertEqual(code, 0, err)

    def test_usage_not_recorded_without_an_event_file(self):
        self.run_it("build")
        self.assertIn("Tokens: not recorded — no event file", self.report.read_text())
        self.assertFalse(json.loads(self.report.with_suffix(".json").read_text())["usage"]["recorded"])

    def test_publish_runs_the_command_and_returns_the_url(self):
        self.build_and_write()
        self.run_it("check")
        code, out, err = self.run_it("publish", "--target", "store", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["dry_run"])
        code, out, err = self.run_it("publish", "--target", "store")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["url"], "https://store.test/demo/orders/PROJ-12/2026-12-11-web")
        self.assertEqual(self.run_it("publish", "--target", "nope")[0], 3)


if __name__ == "__main__":
    unittest.main()
