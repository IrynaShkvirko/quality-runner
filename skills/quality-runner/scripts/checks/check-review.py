#!/usr/bin/env python3
"""Check that the work of a phase was reviewed by an independent sub-agent, in a `single-approval` run.

WHY. In `single-approval` a phase can pass without a person reading it, so someone other than its author has to.

  check-review.py --journal JOURNAL.md --phase P3|P5
      The journal's last `<!-- REVIEW phase=P<N> round=<k> verdict=PASS|MUST|EXHAUSTED -->` for the phase:
        PASS       passes;
        EXHAUSTED  (a Must still open after the last round) passes only when the human was asked, so there is no
                   `GATE-AUTO` marker for the phase;
        MUST, or no marker, fails.
      The run's event file must also show at least as many `work-reviewer` sub-agents as the journal has REVIEW
      markers: a marker alone is the author's word.
Exit codes: 0 passed · 2 refused · 3 config · 4 no journal · 64 usage · 1 internal error.
"""
from __future__ import annotations

import re

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _events

GATE = "check-review"
ROLE = "work-reviewer"
MARKER = re.compile(r"<!--\s*REVIEW\s+phase=(P\d)\s+round=(\d+)\s+verdict=(\w+)\s*-->")


def reviewers(events_file: str) -> int:
    """How many reviewer sub-agents the run started: a start and an end of one agent count once."""
    if not os.path.isfile(events_file):
        return 0
    rows = [row for row in _events.read_events(events_file)
            if str(row.get("type") or "").split(":")[-1] == ROLE]
    return max(sum(row.get("ev") == kind for row in rows) for kind in ("agent", "agent-start", "agent-end"))


def check(text: str, ran: int, phase: str) -> list[str]:
    markers = MARKER.findall(text)
    verdicts = [verdict for marked, _, verdict in markers if marked == phase]
    if not verdicts:
        return [f"{phase} has no review: launch the {ROLE} and record its verdict"]
    problems = []
    if ran < len(markers):
        problems.append(f"the journal records {len(markers)} review(s) and the run started {ran} {ROLE}(s)")
    last = verdicts[-1]
    asked = not re.search(rf"<!--\s*GATE-AUTO\s+phase={phase}\b", text)
    if last != "PASS" and not (last == "EXHAUSTED" and asked):
        problems.append(f"{phase} review ended in `{last}`: fix the Must findings, or ask the human at the gate")
    return problems


def main(argv: list[str]) -> int:
    _, argv = _common.split_config_arg(argv)    # the server passes --config to every check; this one needs none
    parser = _common.make_parser("check-review.py", __doc__, "check-review.py --journal JOURNAL.md --phase P3|P5")
    parser.add_argument("--journal", required=True)
    parser.add_argument("--phase", required=True, choices=["P3", "P5"])
    args = parser.parse_args(argv)
    text = _common.read_text(args.journal, "run journal")
    problems = check(text, reviewers(_events.event_file(args.journal)), args.phase)
    return _common.verdict(GATE, problems, phase=args.phase)


if __name__ == "__main__":
    _common.run(main)
