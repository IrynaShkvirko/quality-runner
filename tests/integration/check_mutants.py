"""Mutation check for the integration tests: each test must fail when the thing it guards is broken.

A test that passes on correct code proves little on its own - it may pass on broken code too. mutants.json lists, for
every integration test, at least one mutant: an edit to the code, the method text or the harness that breaks exactly
what the test is meant to catch (or, for the agent checks, a flaw given to the scripted stand-in agent). For each
mutant this script:
  1. copies the repository to a temporary folder (the working tree is never touched),
  2. runs the test there unchanged - it must pass,
  3. applies the mutant - the `old` text must occur exactly once - and runs the test again: it must FAIL, and the
     failure output must contain the mutant's `expect` text (the assertion meant for it), so a crash or an unrelated
     assertion does not count as a catch.
A mutant that survives (the test still passes) is a test that does not check what it claims.

    python3 tests/integration/check_mutants.py            # all mutants
    python3 tests/integration/check_mutants.py M03 M11    # some
Exit 0 when every mutant is killed, 2 when one survives, 4 on a broken manifest.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
MANIFEST = HERE / "mutants.json"
IGNORE = shutil.ignore_patterns(".git", "__pycache__", ".ruff_cache", "Claude outputs", "*.tgz")


def load() -> list[dict]:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def run_test(root: Path, test_id: str, env: dict | None = None) -> tuple[str, str]:
    """('pass' | 'fail' | 'skip', output) for one test id."""
    completed = subprocess.run([sys.executable, "-W", "ignore", "-m", "unittest", test_id], cwd=root / "tests",
                               capture_output=True, text=True, timeout=600,
                               env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})})
    output = completed.stdout + completed.stderr
    last = output.strip().splitlines()[-1] if output.strip() else ""
    if completed.returncode != 0:
        return "fail", output
    return ("skip" if "skipped" in last or "Ran 0 tests" in output else "pass"), output


def apply(root: Path, mutant: dict) -> None:
    path = root / mutant["file"]
    text = path.read_text(encoding="utf-8")
    count = text.count(mutant["old"])
    if count != 1:
        raise ValueError(f"{mutant['id']}: `old` occurs {count} times in {mutant['file']} (must be exactly once)")
    path.write_text(text.replace(mutant["old"], mutant["new"]), encoding="utf-8")


def check(mutant: dict, base: Path) -> tuple[str, str]:
    """('killed' | 'survived' | 'wrong-reason' | 'baseline-fails', detail)."""
    with tempfile.TemporaryDirectory(prefix=f"qr-{mutant['id']}-") as tmp_dir:
        root = Path(tmp_dir) / "repo"
        shutil.copytree(base, root, ignore=IGNORE)
        result, output = run_test(root, mutant["test"])
        if result != "pass":
            return "baseline-fails", output[-1500:]
        if "file" in mutant:
            apply(root, mutant)
        result, output = run_test(root, mutant["test"], mutant.get("env"))
        if result != "fail":
            return "survived", output[-800:]
        if mutant["expect"] not in output:                   # failed, but not on the assertion meant for this mutant
            return "wrong-reason", output[-1500:]
        return "killed", ""


def main(argv: list[str]) -> int:
    mutants = load()
    wanted = set(argv)
    unknown = wanted - {mutant["id"] for mutant in mutants}
    if unknown:
        print(f"unknown mutant ids: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 4
    survived = 0
    for mutant in mutants:
        if wanted and mutant["id"] not in wanted:
            continue
        try:
            outcome, detail = check(mutant, REPO)
        except ValueError as error:
            print(f"{mutant['id']}  BROKEN    {error}")
            return 4
        survived += outcome != "killed"
        print(f"{mutant['id']}  {outcome.upper():<9} {mutant['test'].split('.', 1)[1]} - {mutant['why']}")
        if detail:
            print("    " + detail.replace("\n", "\n    "))
    print(f"{survived} of {len(wanted or mutants)} mutants not killed" if survived else "every mutant killed")
    return 2 if survived else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
