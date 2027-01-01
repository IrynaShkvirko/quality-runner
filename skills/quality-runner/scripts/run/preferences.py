#!/usr/bin/env python3
"""Your personal style preferences for the messages and files of a run, from ~/.quality-runner/USER.md.

WHY. Detail level and formats are a person's choice, while quality-runner.toml belongs to the project and may be
shared. A script reads the file because the skill may run its scripts without asking, while reading a file outside the
project folder asks for permission.

  preferences.py     prints {"file", "preferences", "cut"}; "preferences" is "" when there is no file

The folder is $QUALITY_RUNNER_HOME when set. At most 2000 characters are read.

Exit codes: 0 answer · 4 the file cannot be read · 64 usage · 1 internal error.
"""
from __future__ import annotations

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _paths

MAX_CHARS = 2000


def main(argv: list[str]) -> int:
    _common.make_parser("preferences.py", __doc__, "preferences.py").parse_args(argv)
    path = _paths.home() / "USER.md"
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read(MAX_CHARS + 1)
    except FileNotFoundError:
        text = ""
    except (OSError, UnicodeDecodeError) as error:
        raise _common.InputError(f"{path}: cannot read ({error})") from error
    cut = len(text) > MAX_CHARS
    _common.emit({"file": str(path), "preferences": text[:MAX_CHARS].strip(), "cut": cut})
    return _common.EXIT_OK


if __name__ == "__main__":
    _common.run(main)
