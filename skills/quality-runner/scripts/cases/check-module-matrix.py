#!/usr/bin/env python3
"""Check: a closed run must leave a module-level coverage matrix. OPTIONAL.

The step "update the module coverage matrix" lives in the triage phase (Phase 6). Without a machine check it was
skipped while the neighbouring step (regenerate the cross-module matrix) was always done - the only difference is
that the second is caught by a script. So this is a gate, not a reminder.

The matrix is the only place that holds sub-domain depth, lifecycle coverage and per-case detail; the next run's
discovery phase reads it as a scope compass. Without it a module risks being redone or, worse, counted `owned-deep`
where it is really `touched-shallow`.

RATCHET, NOT A STRICT GATE. Historical debt (runs closed before the check existed) does not block - it is only
VISIBLE, by name. Modules listed in `guards.matrix_debt_modules` are debt; every other closed run without a matrix is
an error.

Reads run journals under `qa.runs` (header `status: closed`, `modules: [a, b]`, `platform:`) and looks for
`qa.coverage_matrix` (web/other platforms) or `<test-cases base>/<qa.mobile_test_cases_subdir>/{module}/coverage-matrix.md`
(platform `mobile` / `both`). Exits 4 if `qa.runs` does not exist.

  check-module-matrix.py
"""
from __future__ import annotations

import re

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config


def front_matter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    fields = {}
    for line in text.split("---", 2)[1].split("\n"):
        match = re.match(r"^([a-z_]+):\s*(.+?)\s*$", line)
        if not match:
            continue
        key, value = match.group(1), match.group(2).split("  #")[0].strip()
        if value.startswith("["):
            value = [item.strip() for item in value.strip("[]").split(",") if item.strip()]
        fields[key] = value
    return fields


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-module-matrix.py", __doc__)
    parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    runs = cfg.path("qa.runs")
    if not runs.is_dir():
        raise _common.InputError(f"run journal directory {runs} (qa.runs) does not exist")
    debt = set(cfg.get("guards.matrix_debt_modules") or [])
    mobile_sub = cfg.get("qa.mobile_test_cases_subdir") or "mobile"
    tc_base = cfg.base_dir("qa.coverage_matrix")

    missing, debt_seen = [], []
    for path in sorted(runs.glob("*.md")):
        if path.name == "README.md":
            continue
        front = front_matter(_common.read_text(path, "run journal"))
        if front.get("status") != "closed" or not front.get("modules"):
            continue
        mods = front["modules"] if isinstance(front["modules"], list) else [front["modules"]]
        mobile = front.get("platform", "") in ("mobile", "both")
        for module in mods:
            matrix = (tc_base / mobile_sub / module / "coverage-matrix.md") if mobile else cfg.path("qa.coverage_matrix", module=module)
            if matrix.exists():
                continue
            (debt_seen if module in debt else missing).append((module, path.name, cfg.rel(matrix)))

    for module, run, _ in sorted(debt_seen):
        _common.info(f"⚠️  debt (not blocking): {module} — closed in {run}, no matrix")
    violations = [f"{module}: run {run} is closed but {where} does not exist" for module, run, where in sorted(missing)]
    if violations:
        _common.info("A closed run must leave the module matrix (triage phase, step 'create or update the module "
                     "coverage-matrix'; see the coverage-matrix template).")
    else:
        _common.info("✅ clean: every closed run has its module matrix" + (f" (debt: {len(debt_seen)})" if debt_seen else ""))
    return _common.verdict("check-module-matrix", violations, debt=[module for module, _, _ in sorted(debt_seen)])


if __name__ == "__main__":
    _common.run(main)
