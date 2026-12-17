"""check-writes.py: the Phase 6 duplicate searches and tracker writes."""
import json
import tempfile
import unittest

from helpers import make_project, run_script

SCRIPT = "check-writes.py"
GOOD = """# Tracker writes — PROJ-12

## Duplicate search

| Finding | Query | Results | Opened | Decision |
|---|---|---|---|---|
| BUG-1 | project = PROJ AND issuetype = Bug AND text ~ "rename duplicate" AND created >= -180d ORDER BY updated DESC | 4 | PROJ-88, PROJ-91 | new-bug |
| BUG-2 | project = PROJ AND issuetype = Bug AND text ~ "viewer rename" AND created >= -180d | 1 | PROJ-77 | duplicate of PROJ-77 |
| BUG-3 | not searched: the Jira connection failed (fallback: human) | — | — | new-bug |

## Bugs

| Finding | Title | Ticket |
|---|---|---|
| BUG-1 | Two orders can get the same name | PROJ-130 |
| BUG-3 | Long name breaks the list | human: PROJ-131 |

## Writes

| Time | Kind | Target | Finding | Result |
|---|---|---|---|---|
| 2026-12-11T19:00Z | bug | PROJ | BUG-1 | PROJ-130 |
| 2026-12-11T19:00Z | link | PROJ-130 → PROJ-12 (relates to) | BUG-1 | ok |
| 2026-12-11T19:05Z | comment | PROJ-12 | summary | https://acme.atlassian.net/browse/PROJ-12?focusedCommentId=1 |
"""


class CheckWrites(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make_project(self.tmp.name, '\n[tracker]\nprefix = "PROJ"\n')
        self.writes_file = self.root / "qa-work" / "writes" / "PROJ-12.md"
        self.writes_file.parent.mkdir(parents=True)

    def run_on(self, text):
        self.writes_file.write_text(text, encoding="utf-8")
        return run_script(SCRIPT, ["--feature", "PROJ-12"], cwd=self.root)

    def test_good_file_passes_and_counts(self):
        code, out, err = self.run_on(GOOD)
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual((result["findings"], result["searched"], result["not_searched"], result["new_bugs"], result["filed"],
                          result["filed_by_human"], result["summary_comment"]), (3, 2, 1, 2, 1, 1, 1))

    def test_query_needs_project_and_window(self):
        code, _, err = self.run_on(GOOD.replace(" AND created >= -180d ORDER BY", " ORDER BY"))
        self.assertEqual(code, 2)
        self.assertIn("BUG-1 query has no window `created >= -180d`", err)
        code, _, err = self.run_on(GOOD.replace("project = PROJ AND issuetype = Bug AND text ~ \"viewer", "issuetype = Bug AND text ~ \"viewer"))
        self.assertEqual(code, 2)
        self.assertIn("BUG-2 query does not name the project PROJ", err)

    def test_opened_capped_and_results_numeric(self):
        code, _, err = self.run_on(GOOD.replace("| 4 | PROJ-88, PROJ-91 |", "| many | PROJ-88, PROJ-91, PROJ-92, PROJ-93 |"))
        self.assertEqual(code, 2)
        self.assertIn("opened 4 candidates > tracker.dedup_open = 3", err)
        self.assertIn("Results `many` is not a number", err)

    def test_every_new_bug_is_accounted_for(self):
        code, _, err = self.run_on(GOOD.replace("| BUG-3 | Long name breaks the list | human: PROJ-131 |\n", ""))
        self.assertEqual(code, 2)
        self.assertIn("BUG-3 is a new-bug with no row", err)
        ok = GOOD.replace("human: PROJ-131", "not-filed: the PM asked to wait for the redesign")
        self.assertEqual(self.run_on(ok)[0], 0)

    def test_double_write_and_missing_write(self):
        dup = GOOD.replace("| 2026-12-11T19:00Z | link |", "| 2026-12-11T19:30Z | bug | PROJ | BUG-1 | PROJ-140 |\n| 2026-12-11T19:00Z | link |")
        code, _, err = self.run_on(dup)
        self.assertEqual(code, 2)
        self.assertIn("BUG-1 was created twice (PROJ-130, PROJ-140)", err)
        code, _, err = self.run_on(GOOD.replace("| 2026-12-11T19:00Z | bug | PROJ | BUG-1 | PROJ-130 |\n", ""))
        self.assertEqual(code, 2)
        self.assertIn("BUG-1 → PROJ-130 has no `bug` write", err)

    def test_failed_write_cannot_claim_a_ticket_and_summary_once(self):
        code, _, err = self.run_on(GOOD.replace("| BUG-1 | PROJ-130 |", "| BUG-1 | failed: 400 Bad Request |"))
        self.assertEqual(code, 2)
        self.assertIn("only failed writes, but Bugs says it was created as PROJ-130", err)
        twice = GOOD + "| 2026-12-11T19:06Z | comment | PROJ-12 | summary | https://x/2 |\n"
        code, _, err = self.run_on(twice)
        self.assertEqual(code, 2)
        self.assertIn("summary comment was posted 2 times", err)

    def test_filed_duplicate_and_bad_decision(self):
        code, _, err = self.run_on(GOOD.replace("| BUG-3 | Long name breaks the list | human: PROJ-131 |",
                                                "| BUG-3 | Long name breaks the list | human: PROJ-131 |\n| BUG-2 | Viewer rename | human: PROJ-132 |"))
        self.assertEqual(code, 2)
        self.assertIn("BUG-2 is filed, but its duplicate-search decision is `duplicate of PROJ-77`", err)
        code, _, err = self.run_on(GOOD.replace("| PROJ-77 | duplicate of PROJ-77 |", "| PROJ-77 | maybe |"))
        self.assertEqual(code, 2)
        self.assertIn("decision `maybe`", err)

    def test_window_none_and_missing_file(self):
        root2 = make_project(tempfile.mkdtemp(dir=self.tmp.name), '\n[tracker]\nprefix = "PROJ"\ndedup_window = "none"\n')
        path = root2 / "qa-work" / "writes" / "PROJ-12.md"
        path.parent.mkdir(parents=True)
        path.write_text(GOOD.replace(" AND created >= -180d", ""), encoding="utf-8")
        self.assertEqual(run_script(SCRIPT, ["--feature", "PROJ-12"], cwd=root2)[0], 0)
        self.assertEqual(run_script(SCRIPT, ["--feature", "NOPE-1"], cwd=self.root)[0], 4)
        self.assertEqual(run_script(SCRIPT, [], cwd=self.root)[0], 64)


if __name__ == "__main__":
    unittest.main()
