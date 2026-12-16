#!/usr/bin/env python3
"""Phase 5 live-verification close-out: every case of a test-case file must carry a live verdict, by name.

A case is closed when its section contains `**Live verdict:`, a `Deferred reason` (reference stubs that
Phase 4 does not run live), or `**Static verdict:** ✅` (Phase 4 closed it statically). The output lists the
NAMES of cases without a verdict, because a bare number invites trust in the number.

  check-tc-verdicts.py [--ios] FILE [FILE ...]

  --ios   iOS delta: a live case without a second `**Live verdict (iOS):**` line also counts as "no verdict".

Cases are the `### TC-…` (or `#### TC-…`) sections of the file.
"""
from __future__ import annotations

import re

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common


def analyse(text: str, ios: bool) -> dict:
    blocks = re.split(r"\n#{3,4} (TC-[0-9A-Z]+\.[0-9]+[a-z]?)\b", "\n" + text)
    sec = {blocks[i]: blocks[i + 1] for i in range(1, len(blocks), 2)}
    live = {t for t, b in sec.items()
            if re.search(r"\*\*Live verdict:", b) and (not ios or "**Live verdict (iOS):" in b)}
    deferred = {t for t, b in sec.items() if t not in live and "Deferred reason" in b}
    static = {t for t, b in sec.items() if t not in live | deferred and "**Static verdict:** ✅" in b}
    return {"total": len(sec), "live": len(live), "static": len(static), "deferred": len(deferred),
            "missing": sorted(set(sec) - live - deferred - static)}


def main(argv: list[str]) -> int:
    argv = _common.split_config_arg(argv)[1]    # --config accepted for uniformity; no project paths needed here
    p = _common.make_parser("check-tc-verdicts.py", __doc__)
    p.add_argument("--ios", action="store_true", help="iOS delta mode (see above)")
    p.add_argument("files", nargs="+", metavar="FILE", help="test-case file(s) to check")
    a = p.parse_args(argv)

    violations, results, input_err = [], [], False
    for f in a.files:
        try:
            text = _common.read_text(f, "test-case file")
        except _common.InputError as e:
            _common.info(f"❌ {e}")
            results.append({"file": f, "error": str(e)})
            input_err = True
            continue
        r = analyse(text, a.ios)
        r["file"] = f
        results.append(r)
        if not r["total"]:
            violations.append(f"{f}: no `### TC-…` cases found — no verdict possible (file format?)")
            continue
        _common.info(f"{'✅' if not r['missing'] else '❌'} {f}: cases {r['total']} · live {r['live']} · "
                     f"closed statically in Phase 4 {r['static']} · deferred {r['deferred']} · "
                     f"without verdict {len(r['missing'])}" + (" (--ios: iOS line required too)" if a.ios else ""))
        if r["missing"]:
            violations.append(f"{f}: no verdict: {', '.join(r['missing'])}")
    _common.info("source: `### TC-…` sections; markers `**Live verdict` / `Deferred reason:` / `**Static verdict:** ✅`")
    code = _common.verdict("check-tc-verdicts", violations, results=results)
    return _common.EXIT_INPUT if input_err else code


if __name__ == "__main__":
    _common.run(main)
