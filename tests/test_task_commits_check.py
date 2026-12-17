import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, make_project, run_script

FIXTURE_DIR = FIXTURES / "task-commits-check"
EXTRA = """
[tracker]
prefix = "PROJ"

[[repos.list]]
name = "web"
path = "web"
role = "frontend"

[[repos.list]]
name = "api"
path = "api"
role = "backend"
"""


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, files, msg):
    for rel, body in files.items():
        path = Path(repo) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)
    return git(repo, "rev-parse", "HEAD")


class TaskCommits(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self._td.name).resolve(), EXTRA)
        for name in ("web", "api"):
            (self.root / name).mkdir()
            git(self.root / name, "init", "-q")
        commit(self.root / "web", {"README": "x"}, "initial")
        self.base = git(self.root / "web", "rev-parse", "HEAD")
        self.sha = commit(self.root / "web", {
            "src/orders/OrderForm.tsx": "a", "src/orders/api.ts": "b", "src/orders/legacy.ts": "c",
            "src/orders/OrderForm.test.tsx": "t", "src/invoices/InvoiceTable.tsx": "i"}, "PROJ-12 order form")
        self.sha2 = commit(self.root / "web", {"src/orders/extra/Unlisted.tsx": "u"}, "PROJ-120 other task")
        commit(self.root / "api", {"README": "x"}, "initial")
        self.api_sha = commit(self.root / "api", {"orders/service/create.js": "s"}, "PROJ-12 service")

    def tearDown(self):
        self._td.cleanup()

    def run_it(self, note, *extra):
        code, out, err = run_script("task-commits-check.py", ["--note", str(FIXTURE_DIR / note), *extra], cwd=self.root)
        return code, (json.loads(out) if out.strip() else {}), err

    def test_mentioned_files_pass(self):
        code, result, err = self.run_it("note-covered.md", "--ticket", "PROJ-12", "--commit", f"web:{self.sha}")
        # only src/orders/OrderForm.tsx, api.ts mentioned; legacy.ts and InvoiceTable.tsx are not -> violation
        self.assertEqual(code, 2, err)
        miss = {violation.split(": ", 1)[1] for violation in result["violations"]}
        self.assertEqual(miss, {"web/src/orders/legacy.ts", "web/src/invoices/InvoiceTable.tsx"})
        self.assertNotIn("PROJ-120", json.dumps(result["commits"]))      # PROJ-12 does not match PROJ-120 commits
        self.assertEqual(result["counts"]["low_unmentioned"], 1)       # the .test. file is a separate low-risk group
        self.assertTrue(any(path["repo"] == "api" for path in result["files"]))     # the api commit was found by --ticket

    def test_clean_when_everything_is_mentioned_or_excluded(self):
        note = self.root / "note.md"
        note.write_text("`src/orders/OrderForm.tsx` `src/orders/api.ts` `src/invoices/InvoiceTable.tsx`\n"
                        "`orders/service/**`\nExcluded: `src/orders/legacy.ts` — replaced next release\n")
        code, out, err = run_script("task-commits-check.py", ["--note", str(note), "--ticket", "PROJ-12"], cwd=self.root)
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual(result["counts"]["excluded"], 1)

    def test_exclusion_without_reason_does_not_count(self):
        note = self.root / "note.md"
        note.write_text("`src/orders/OrderForm.tsx` `src/orders/api.ts` `src/invoices/InvoiceTable.tsx` "
                        "`orders/service/**`\nExcluded: `src/orders/legacy.ts`\n")
        code, out, _ = run_script("task-commits-check.py", ["--note", str(note), "--ticket", "PROJ-12"], cwd=self.root)
        self.assertEqual(code, 2)
        self.assertIn("legacy.ts", out)

    def test_range_takes_the_commits_of_a_pull_request(self):
        code, result, err = self.run_it("note-covered.md", "--range", f"web:{self.base}..{self.sha}")
        self.assertEqual(code, 2, err)
        self.assertEqual([item[1] for item in result["commits"]], [self.sha])         # base excluded, later commit excluded
        self.assertNotIn("Unlisted", json.dumps(result["files"]))
        code, _, err = self.run_it("note-covered.md", "--range", "web:nope..alsonope")
        self.assertEqual(code, 4)
        self.assertIn("fetch the PR first", err)
        self.assertEqual(self.run_it("note-covered.md", "--range", "web:abc")[0], 64)

    def test_slice_moves_later_commits_aside(self):
        code, result, err = self.run_it("note-gap.md", "--commit", f"web:{self.sha}", "--commit", f"web:{self.sha2}",
                                "--slice", f"web:{self.sha}")
        self.assertEqual([item[1] for item in result["off_slice"]], [self.sha2])
        self.assertNotIn("Unlisted", json.dumps(result["violations"]))

    def test_scope_boundary_conflict(self):
        code, result, err = self.run_it("note-scope.md", "--commit", f"web:{self.sha}")
        self.assertEqual(code, 2)
        self.assertTrue(any(violation.startswith("scope boundary conflict") for violation in result["violations"]), result["violations"])

    def shallow_project(self, history):
        """A run folder whose `web` is a depth-1 clone of the full `web` repo (only the PROJ-120 commit is visible)."""
        run_dir = self.root / "shallow-run"
        run_dir.mkdir()
        subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{self.root / 'web'}", str(run_dir / "web")],
                       check=True, capture_output=True)
        subprocess.run(["git", "clone", "-q", f"file://{self.root / 'api'}", str(run_dir / "api")], check=True,
                       capture_output=True)
        make_project(run_dir, EXTRA.replace('role = "frontend"', f'role = "frontend"\nhistory = "{history}"'))
        return run_dir

    def run_in(self, root, note, *extra):
        code, out, err = run_script("task-commits-check.py", ["--note", str(FIXTURE_DIR / note), *extra], cwd=root)
        return code, (json.loads(out) if out.strip() else {}), err

    def test_shallow_history_is_said_in_the_output(self):
        run_dir = self.shallow_project("shallow")
        code, result, err = self.run_in(run_dir, "note-gap.md", "--ticket", "PROJ-12")
        # web's PROJ-12 commit lies beyond the cut; api still has one, so there is a verdict — with the limit said
        self.assertIn(code, (0, 2), err)
        self.assertEqual([item[0] for item in result["commits"]], ["api"])
        self.assertEqual(len(result["history_limits"]), 1)
        self.assertIn("web: shallow clone, history cut at", result["history_limits"][0])
        self.assertIn("history: web: shallow clone", err)

    def test_shallow_clone_declared_full_is_reported(self):
        run_dir = self.shallow_project("full")
        code, result, err = self.run_in(run_dir, "note-gap.md", "--ticket", "PROJ-12")
        self.assertIn("history = full in the config, but the clone is SHALLOW", err)
        # no commits at all: the "no verdict" error names the limit too
        code, _, err = self.run_in(run_dir, "note-gap.md", "--ticket", "PROJ-999")
        self.assertEqual(code, 4)
        self.assertIn("history limits: web:", err)

    def test_snapshot_repository_is_skipped_with_a_line(self):
        run_dir = self.root / "snap-run"
        (run_dir / "web").mkdir(parents=True)                        # no .git at all: a snapshot
        subprocess.run(["git", "clone", "-q", f"file://{self.root / 'api'}", str(run_dir / "api")], check=True,
                       capture_output=True)
        make_project(run_dir, EXTRA.replace('role = "frontend"', 'role = "frontend"\nhistory = "snapshot"'))
        code, result, err = self.run_in(run_dir, "note-gap.md", "--ticket", "PROJ-12")
        self.assertIn(code, (0, 2), err)
        self.assertEqual([item[0] for item in result["commits"]], ["api"])
        self.assertIn("web: history = snapshot", err)

    def test_unknown_history_value_is_a_config_error(self):
        run_dir = self.root / "bad-run"
        run_dir.mkdir()
        make_project(run_dir, EXTRA.replace('role = "frontend"', 'role = "frontend"\nhistory = "partial"'))
        code, _, err = self.run_in(run_dir, "note-gap.md", "--ticket", "PROJ-12")
        self.assertEqual(code, 3)
        self.assertIn("full, shallow, snapshot", err)

    def test_no_commits_is_input_error_not_pass(self):
        code, _, err = self.run_it("note-gap.md", "--ticket", "PROJ-999")
        self.assertEqual(code, 4)
        self.assertIn("no task commits", err)

    def test_missing_note_and_bad_git(self):
        code, _, err = run_script("task-commits-check.py", ["--note", str(FIXTURE_DIR / "none.md"), "--commit", f"web:{self.sha}"],
                               cwd=self.root)
        self.assertEqual(code, 4)
        code, _, err = self.run_it("note-gap.md", "--commit", "web:deadbeef00")
        self.assertEqual(code, 4)

    def test_config_errors(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            code, _, _ = run_script("task-commits-check.py", ["--note", str(FIXTURE_DIR / "note-gap.md"), "--ticket", "PROJ-1"], cwd=tmp_dir)
            self.assertEqual(code, 3)
        with tempfile.TemporaryDirectory() as tmp_dir:
            make_project(tmp_dir)
            code, _, err = run_script("task-commits-check.py", ["--note", str(FIXTURE_DIR / "note-gap.md"), "--ticket", "PROJ-1"], cwd=tmp_dir)
            self.assertEqual(code, 3)
            self.assertIn("repos.list", err)
        code, _, err = self.run_it("note-gap.md", "--commit", f"nosuch:{self.sha}")
        self.assertEqual(code, 3)
        self.assertIn("unknown repository", err)

    def test_usage_errors(self):
        self.assertEqual(self.run_it("note-gap.md")[0], 64)                              # no ticket/commit
        self.assertEqual(self.run_it("note-gap.md", "--commit", "web")[0], 64)           # bad REPO:SHA
        victim = self.root / "victim.txt"
        victim.write_text("precious")
        for opt in ("--commit", "--range", "--slice"):                                  # an option never reaches git
            self.assertEqual(self.run_it("note-gap.md", "--commit", f"web:{self.sha}", opt, f"web:--output={victim}")[0], 64)
        self.assertEqual(victim.read_text(), "precious")
        code, _, err = self.run_it("note-gap.md", "--ticket", "XX-1")
        self.assertEqual(code, 64)                                                          # wrong tracker prefix
        code, out, _ = run_script("task-commits-check.py", ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)


if __name__ == "__main__":
    unittest.main()
