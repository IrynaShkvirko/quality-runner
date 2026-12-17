"""Mutation check for the integration tests: each test must fail when the thing it guards is broken.

A test that passes on correct code proves little on its own - it may pass on broken code too. mutants.json lists, for
every integration test, at least one mutant: an edit to the code, the method text or the harness that breaks exactly
what the test is meant to catch (or, for the agent tests, a flaw given to the scripted stand-in agent). For each
mutant this script:
  1. copies the repository to a temporary folder (the working tree is never touched),
  2. runs the test there (a pytest node id) unchanged - it must pass,
  3. applies the mutant - the `old` text must occur exactly once - and runs the test again: it must FAIL, and the
     failure output must contain the mutant's `expect` text - or every text, when `expect` is a list (the failing
     case and the assertion meant for it) - so a crash or an unrelated assertion does not count as a catch.
A mutant that survives (the test still passes) is a test that does not check what it claims.

    python3 tests/integration/check_mutants.py            # all mutants
    python3 tests/integration/check_mutants.py M03 M11    # some
Exit 0 when every mutant is killed, 2 when one is not, 4 on a broken manifest.
"""
from __future__ import annotations

import ast
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
MANIFEST = HERE / "mutants.json"
IGNORE = shutil.ignore_patterns(".git", "__pycache__", ".ruff_cache", ".pytest_cache", "Claude outputs", "*.tgz")
log = logging.getLogger("qr.mutants")


def load() -> list[dict]:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def function_id(node_id: str) -> str:
    """The test function a node id names, without its parameters: `file.py::test_x[case]` -> `file.py::test_x`."""
    return node_id.split("[", 1)[0]


def integration_tests() -> set[str]:
    """`tests/integration/<file>::<test function>` for every test function in the integration test files."""
    found = set()
    for path in sorted(HERE.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found |= {f"{path.relative_to(REPO).as_posix()}::{node.name}" for node in tree.body
                  if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")}
    return found


def run_test(root: Path, node_id: str, env: dict | None = None) -> tuple[str, str]:
    """('pass' | 'fail' | 'skip' | 'error', output) for one pytest node id."""
    completed = subprocess.run([sys.executable, "-W", "ignore", "-m", "pytest", "-q", "-p", "no:cacheprovider", node_id],
                               cwd=root, capture_output=True, text=True, timeout=600,
                               env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})})
    output = completed.stdout + completed.stderr
    summary = output.strip().splitlines()[-1] if output.strip() else ""
    if completed.returncode == 1:
        return "fail", output
    if completed.returncode != 0:
        return "error", output                    # collection error, usage error, no tests collected
    return ("pass" if re.search(r"\b\d+ passed", summary) else "skip"), output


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
        if result in ("pass", "skip"):
            return "survived", output[-800:]
        expected = mutant["expect"] if isinstance(mutant["expect"], list) else [mutant["expect"]]
        if result != "fail" or not all(text in output for text in expected):   # not the assertion meant for it
            return "wrong-reason", output[-1500:]
        return "killed", ""


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    mutants = load()
    wanted = set(argv)
    unknown = wanted - {mutant["id"] for mutant in mutants}
    if unknown:
        log.error("unknown mutant ids: %s", ", ".join(sorted(unknown)))
        return 4
    selected = [mutant for mutant in mutants if not wanted or mutant["id"] in wanted]
    not_killed = 0
    started = time.monotonic()
    for mutant in selected:
        try:
            outcome, detail = check(mutant, REPO)
        except ValueError as error:
            log.error("%s  BROKEN       %s", mutant["id"], error)
            return 4
        not_killed += outcome != "killed"
        log.info("%s  %-12s %s - %s", mutant["id"], outcome.upper(), mutant["test"].split("::", 1)[1], mutant["why"])
        if detail:
            log.info("    %s", detail.replace("\n", "\n    "))
    elapsed = time.monotonic() - started
    if not_killed:
        log.error("%d of %d mutants not killed (%.0fs)", not_killed, len(selected), elapsed)
        return 2
    log.info("every mutant killed: %d in %.0fs", len(selected), elapsed)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
