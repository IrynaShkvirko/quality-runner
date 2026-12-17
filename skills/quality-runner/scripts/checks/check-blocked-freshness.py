#!/usr/bin/env python3
"""Gate: a "cannot be verified" verdict must not silently go stale. OPTIONAL - mobile runs only.

`blocked-*` writes off a whole area of coverage ("this condition cannot be set up on this platform"). But the
verdict is taken on a CONCRETE build, and the stand gets rebuilt. After a rebuild the statement may become false and
nothing shows it: the verdict looks exactly like yesterday's. Then it migrates into the flows as a platform branch
and breaks navigation while people hunt a product defect.

Two different checks:

  1. **Stand rebuilt under a live run.** The `build:` header of a run is a claim "I measure on this build". A mismatch
     with the build manifests means every verdict taken so far lost its footing, `blocked-*` first. Only LIVE runs
     (`status: in-progress` / `provisional`) that have reached Phase 5 are checked. The CODE (`gitSha`) is compared,
     not the time: a two-platform run has different `builtAt` by construction.
  2. **`⚪ blocked-*` without a stand passport.** Every such verdict (a row of the RESULT table with the `⚪` mark)
     carries a `stand: … gitSha … builtAt …` line, otherwise it cannot be re-checked. Runs dated before
     `guards.blocked_passport_since` are exempt (unset = all runs are checked).

Deliberately narrow (a false flag costs more than a missing one): tags `[blocked-infra]` in headings and mentions in
prose are not verdicts; web runs and runs without `build:` are skipped (no build manifest = no freshness verdict).

Inputs: run journals under `qa.runs`; build manifests `{env}-{os}.json` (fields `gitSha`, `builtAt`) under
`channels.mobile.build_manifest` (default: `qa.mobile_artifacts`, file name pattern `qa.mobile_manifest_pattern`). The script exits 4 if either directory is
missing - a project without mobile runs should not call it.

  check-blocked-freshness.py

Journal header fields read: `status`, `date`, `build`, `env`, `os`, `phases`.
"""
from __future__ import annotations

import json
import re

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config

LIVE = ("in-progress", "provisional")
# Phase 5 (live verification) reached?
P5_REACHED = re.compile(r"\bP5\b")
# `stand:` passport token.
PASSPORT = ("stand:",)


def head(text: str) -> dict:
    match = re.match(r"---\n(.*?)\n---", text, re.S)
    if not match:
        return {}
    out = {}
    for line in match.group(1).split("\n"):
        key, sep, value = line.partition(":")
        if sep:
            out[key.strip()] = value.split("#")[0].strip()
    return out


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-blocked-freshness.py", __doc__)
    parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    runs = cfg.path("qa.runs")
    # channels.mobile.build_manifest: path pattern with {env} and {os} ({root} = qa.root); default = qa.mobile_artifacts
    pattern = cfg.get("channels.mobile.build_manifest")
    if pattern in (None, "", "none"):
        pattern = str(cfg.get("qa.mobile_artifacts")).rstrip("/") + "/" + (cfg.get("qa.mobile_manifest_pattern")
                                                                          or "{env}-{os}.json")
    art = cfg.abs(pattern).parent
    pattern = cfg.abs(pattern).name
    if not runs.is_dir():
        raise _common.InputError(f"run journal directory {runs} (qa.runs) does not exist")
    if not art.is_dir():
        raise _common.InputError(f"build manifest directory {art} (channels.mobile.build_manifest) does not exist - "
                                 "this optional check is for projects with mobile runs")
    since = cfg.date_floor("guards.blocked_passport_since")

    problems: list[str] = []
    live_runs = 0
    for path in sorted(runs.glob("*.md")):
        if path.name == "README.md":
            continue
        text = _common.read_text(path, "run journal")
        front_matter = head(text)
        if front_matter.get("status", "") not in LIVE:
            continue
        live_runs += 1

        # -- 1. stand rebuilt under a live run (only if there is something to go stale) -----------
        claimed, env = front_matter.get("build", ""), front_matter.get("env", "")
        oses = re.findall(r"[a-z]+", front_matter.get("os", ""))
        if claimed and env and P5_REACHED.search(front_matter.get("phases", "")):
            mans = {}
            for os_ in oses:
                man = art / pattern.format(env=env, os=os_)
                if not man.exists():
                    continue
                try:
                    mans[os_] = json.loads(man.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
            shas = {manifest.get("gitSha", "") for manifest in mans.values() if manifest.get("gitSha")}
            builts = {origin: manifest.get("builtAt", "") for origin, manifest in mans.items() if manifest.get("builtAt")}
            if len(shas) > 1:
                pairs = " · ".join(f"{origin}={manifest.get('gitSha', '?')}" for origin, manifest in sorted(mans.items()))
                problems.append(f"{path.name}: stand inconsistent between platforms — {pairs}. Verdicts of different "
                                "OSes were taken on different code and cannot be compared")
            elif builts and claimed not in builts.values():
                pairs = " · ".join(f"{origin}={built}" for origin, built in sorted(builts.items()))
                problems.append(f"{path.name}: the live run claims build {claimed}, but stand {env} has {pairs}. "
                                "Verdicts taken before the rebuild have no footing — `blocked-*` first")

        # -- 2. `⚪ blocked-*` without a stand passport (from the rule date) ----------------------
        if front_matter.get("date", "") < since:
            continue
        for i, line in enumerate(text.split("\n"), 1):
            if "⚪" not in line or "blocked-" not in line or not line.lstrip().startswith("|"):
                continue
            if any(marker in line for marker in PASSPORT):
                continue
            kind = re.search(r"blocked-[a-z]+", line)
            problems.append(f"{path.name}:{i}: verdict `{kind.group(0) if kind else 'blocked-*'}` without a stand "
                            "passport — add `stand: {os}/{env} · gitSha … · builtAt …`, otherwise it cannot be "
                            "re-checked after a rebuild")

    if problems:
        _common.info(f"❌ PROBLEMS ({len(problems)}):")
    else:
        _common.info("✅ blocked-* verdicts have footing")
    return _common.verdict("check-blocked-freshness", problems, live_runs=live_runs)


if __name__ == "__main__":
    _common.run(main)
