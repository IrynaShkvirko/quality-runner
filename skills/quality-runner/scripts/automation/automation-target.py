#!/usr/bin/env python3
"""Print where generated tests go: the repository, the folder in it and the language (``[automation]``).

  automation-target.py                      the target by the project's settings (JSON on stdout)
  automation-target.py --repo R --lang L    the same, with a setting overridden for this run

``status`` is ``pass``, or ``ask`` with ``candidates`` when more than one repository or test folder fits: the human
chooses, then the script runs again with the choice. Nothing is written.
"""
from __future__ import annotations

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _automation
import _config

GATE = "automation-target"


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("automation-target.py", __doc__,
                                 usage="automation-target.py [-h] [--config FILE] [--repo REPO] [--lang LANG]")
    parser.add_argument("--repo", help='"product", a name from repos.list, or a path')
    parser.add_argument("--lang", choices=_automation.LANGUAGES, help="language of the tests")
    args = parser.parse_args(argv)
    result = _automation.resolve(_config.load(cfg_arg), repo=args.repo, language=args.lang)
    if result["status"] == "ask":
        _common.info(f"{GATE}: {result['question']}")
    _common.emit({"gate": GATE, **result})
    return _common.EXIT_OK


if __name__ == "__main__":
    _common.run(main)
