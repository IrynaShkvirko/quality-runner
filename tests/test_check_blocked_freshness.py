"""check-blocked-freshness.py: a blocked live verdict names a stand passport that still matches the build manifests."""
import json

from helpers import DATA, replaced, run_script, write

SCRIPT = "check-blocked-freshness.py"
RUN = (DATA / "check-blocked-freshness" / "run.md").read_text()


def manifests(android: tuple[str, str], ios: tuple[str, str]) -> dict:
    return {"dev-android.json": {"gitSha": android[0], "builtAt": android[1]},
            "dev-ios.json": {"gitSha": ios[0], "builtAt": ios[1]}}


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out


def test_pass(blocked_project):
    root = blocked_project(manifests=manifests(("abc", "20261102-100000"), ("abc", "20261102-100500")))
    code, out, err = run_script(SCRIPT, [], cwd=root)

    assert code == 0, err
    assert json.loads(out)["live_runs"] == 1


def test_rebuilt_stand_is_violation(blocked_project):
    root = blocked_project(manifests=manifests(("def", "20261103-090000"), ("def", "20261103-090500")))
    code, _, err = run_script(SCRIPT, [], cwd=root)

    assert code == 2
    assert "claims build 20261102-100000" in err


def test_inconsistent_platforms_is_violation(blocked_project):
    root = blocked_project(manifests=manifests(("abc", "20261102-100000"), ("zzz", "20261102-100500")))
    code, _, err = run_script(SCRIPT, [], cwd=root)

    assert code == 2
    assert "inconsistent" in err


def test_blocked_without_passport_is_violation(blocked_project):
    root = blocked_project(
        replaced(RUN, ("stand: android/dev · gitSha abc · builtAt 20261102-100000", "keyboard missing"))
    )
    code, _, err = run_script(SCRIPT, [], cwd=root)

    assert code == 2
    assert "without a stand passport" in err


def test_missing_runs_dir_is_input_error(root):
    code, _, err = run_script(SCRIPT, [], cwd=root)

    assert code == 4
    assert "qa.runs" in err


def test_missing_artifacts_dir_is_input_error(root):
    write(root / "qa-work/quality-runner/runs/a.md", RUN)
    code, _, err = run_script(SCRIPT, [], cwd=root)

    assert code == 4
    assert "channels.mobile.build_manifest" in err
