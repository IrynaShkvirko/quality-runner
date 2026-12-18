"""Guard steps: capture what `_guard.answer` prints, and two small rules for chain tests."""
from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout

import _guard


def answered(verdict) -> tuple[int, dict, str]:
    """(exit code, JSON printed on stdout, stderr) of `_guard.answer` for one verdict."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = _guard.answer("g", verdict)
    return code, json.loads(out.getvalue()), err.getvalue()


class RefusesA(_guard.Rule):
    """Refuses `a`."""
    name = "a"

    def check(self, ctx, event):
        ctx.append(self.name)
        return "A says no" if event == "a" else None


class RefusesAll(_guard.Rule):
    """Refuses everything."""
    name = "b"

    def check(self, ctx, event):
        ctx.append(self.name)
        return "B says no"
