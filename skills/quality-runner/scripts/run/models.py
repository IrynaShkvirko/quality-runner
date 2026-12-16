#!/usr/bin/env python3
"""Sub-agent models per role, and the recommended main-session model per phase (`[models]` in quality-runner.toml).

WHY. Without an explicit model the agent environment picks one, and the same role got the smallest model one time and
the largest another. The tiers of the method ("fast" for reading and executing, "strong" for independent judgment)
were measured with particular models; a project must be able to change them without editing the package, and the
dispatcher must get the same answer every time.

  models.py resolve ROLE     the model (and effort, if set) to pass when starting the sub-agent of ROLE
  models.py phase P<N>       the recommended main-session model for phase N (`model: null` when none)
  models.py list             every role with its model and effort

Roles: context-collector, code-mapper, rules-skeptic, static-verifier, live-verifier (and any role a project adds to
`models.roles`). A value is `fast`, `strong`, `inherit` (the session's model) or a model alias or id.

Exit codes: 0 answer · 3 config (unknown role, empty tier) · 64 usage · 1 internal error.
"""
from __future__ import annotations

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config

from _models import phase, resolve, roles  # noqa: E402 - the logic lives in lib/_models.py


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    p = _common.make_parser("models.py", __doc__, "models.py resolve ROLE | models.py phase P<N> | models.py list")
    p.add_argument("mode", choices=["resolve", "phase", "list"])
    p.add_argument("arg", nargs="?")
    a = p.parse_args(argv)
    cfg = _config.load(cfg_arg)
    if a.mode == "list":
        out = {"roles": [resolve(cfg, r) for r in sorted(roles(cfg))]}
        for r in out["roles"]:
            _common.info(f"{r['role']}: {r['model']}" + (f" ({r['tier']})" if r["tier"] else "")
                         + (f" · effort {r['effort']}" if r["effort"] else ""))
        _common.emit(out)
        return _common.EXIT_OK
    if not a.arg:
        raise _common.UsageError(f"{a.mode} needs an argument")
    out = resolve(cfg, a.arg) if a.mode == "resolve" else phase(cfg, a.arg)
    _common.info(f"{a.arg}: {out['model'] or 'no recommendation'}" + (f" · effort {out['effort']}" if out.get("effort") else ""))
    _common.emit(out)
    return _common.EXIT_OK


if __name__ == "__main__":
    _common.run(main)
