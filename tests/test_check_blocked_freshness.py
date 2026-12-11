import json
import unittest

from helpers import TempProject, run_script, write

S = "check-blocked-freshness.py"
RUN_OK = """---
status: in-progress
date: 2026-11-02
build: 20261102-100000
env: dev
os: android ios
phases: [P1, P2, P3, P4, P5]
---
| case | verdict |
|---|---|
| TC-1 | ⚪ blocked-harness · stand: android/dev · gitSha abc · builtAt 20261102-100000 |
"""


def project(tp, run_text, manifests=None):
    write(tp.root / "qa-work/feature-flow/runs/2026-11-02-orders-mobile.md", run_text)
    art = tp.root / "qa-work/mobile/artifacts"
    art.mkdir(parents=True, exist_ok=True)
    for name, data in (manifests or {}).items():
        write(art / name, json.dumps(data))


class CheckBlockedFreshness(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(S, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_pass(self):
        with TempProject() as tp:
            project(tp, RUN_OK, {"dev-android.json": {"gitSha": "abc", "builtAt": "20261102-100000"},
                                  "dev-ios.json": {"gitSha": "abc", "builtAt": "20261102-100500"}})
            code, out, err = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["live_runs"], 1)

    def test_rebuilt_stand_is_violation(self):
        with TempProject() as tp:
            project(tp, RUN_OK, {"dev-android.json": {"gitSha": "def", "builtAt": "20261103-090000"},
                                  "dev-ios.json": {"gitSha": "def", "builtAt": "20261103-090500"}})
            code, _, err = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 2)
            self.assertIn("claims build 20261102-100000", err)

    def test_inconsistent_platforms_is_violation(self):
        with TempProject() as tp:
            project(tp, RUN_OK, {"dev-android.json": {"gitSha": "abc", "builtAt": "20261102-100000"},
                                  "dev-ios.json": {"gitSha": "zzz", "builtAt": "20261102-100500"}})
            code, _, err = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 2)
            self.assertIn("inconsistent", err)

    def test_blocked_without_passport_is_violation(self):
        with TempProject() as tp:
            project(tp, RUN_OK.replace("stand: android/dev · gitSha abc · builtAt 20261102-100000", "keyboard missing"))
            code, _, err = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 2)
            self.assertIn("without a stand passport", err)

    def test_legacy_phase_and_passport_tokens_accepted(self):
        run = RUN_OK.replace("[P1, P2, P3, P4, P5]", "[Ф0, Ф3]").replace("stand:", "стенд:")
        with TempProject() as tp:
            project(tp, run, {"dev-android.json": {"gitSha": "abc", "builtAt": "20261102-100000"},
                              "dev-ios.json": {"gitSha": "abc", "builtAt": "20261102-100500"}})
            code, _, err = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 0, err)

    def test_missing_runs_dir_is_input_error(self):
        with TempProject() as tp:
            code, _, err = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 4)
            self.assertIn("qa.runs", err)

    def test_missing_artifacts_dir_is_input_error(self):
        with TempProject() as tp:
            write(tp.root / "qa-work/feature-flow/runs/a.md", RUN_OK)
            code, _, err = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 4)
            self.assertIn("channels.mobile.build_manifest", err)


if __name__ == "__main__":
    unittest.main()
