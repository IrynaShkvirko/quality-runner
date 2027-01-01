#!/usr/bin/env python3
"""Sub-agent models per role, and the recommended main-session model per phase (`[models]` in quality-runner.toml).

WHY. Without an explicit model the agent environment picks one, and the same role got the smallest model one time and
the largest another. The tiers of the method ("fast" for reading and executing, "strong" for independent judgment)
were measured with particular models; a project must be able to change them without editing the package, and the
dispatcher must get the same answer every time.

  models.py resolve ROLE     the model (and effort, if set) to pass when starting the sub-agent of ROLE
  models.py phase P<N>       the recommended main-session model for phase N (`model: null` when none)
  models.py list             every role with its model and effort

Roles: context-collector, code-mapper, rules-skeptic, static-verifier, live-verifier,
work-reviewer, test-writer, test-reviewer (and any role a project adds to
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
    parser = _common.make_parser("models.py", __doc__, "models.py resolve ROLE | models.py phase P<N> | models.py list")
    parser.add_argument("mode", choices=["resolve", "phase", "list"])
    parser.add_argument("arg", nargs="?")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    if args.mode == "list":
        out = {"roles": [resolve(cfg, role) for role in sorted(roles(cfg))]}
        for role in out["roles"]:
            _common.info(f"{role['role']}: {role['model']}" + (f" ({role['tier']})" if role["tier"] else "")
                         + (f" · effort {role['effort']}" if role["effort"] else ""))
        _common.emit(out)
        return _common.EXIT_OK
    if not args.arg:
        raise _common.UsageError(f"{args.mode} needs an argument")
    out = resolve(cfg, args.arg) if args.mode == "resolve" else phase(cfg, args.arg)
    _common.info(f"{args.arg}: {out['model'] or 'no recommendation'}" + (f" · effort {out['effort']}" if out.get("effort") else ""))
    _common.emit(out)
    return _common.EXIT_OK


if __name__ == "__main__":
    _common.run(main)
