"""What a text written for people outside the run must not contain - shared by check-gate-report.py (gate reports)
and run-report.py (the shareable report's written sections).

  FILE_LINE  a code address (`file.ext:NN`)
  JARGON     method labels (static-pass, needs-runtime, R-XXX-NN, …)
"""
from __future__ import annotations

import re

FILE_LINE = re.compile(r"[\w./-]+\.(?:tsx?|jsx?|py|sql|ya?ml|json|md|sh|go):\d+")
JARGON = re.compile(r"static-pass|static-fail|needs-runtime|manual-run|live-confirmed|"
                    r"blocked-(?:env|precondition|infra)|\bR-[A-Z]{2,}-\d+")
