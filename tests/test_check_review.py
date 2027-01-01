"""check-review.py: a single-approval phase is reviewed by someone who did not write it."""
import json

import pytest
from helpers import run_json, write

SCRIPT = "check-review.py"
PASS = "<!-- REVIEW phase=P3 round=1 verdict=PASS -->"
EXHAUSTED = "<!-- REVIEW phase=P3 round=3 verdict=EXHAUSTED -->"
AUTO = "<!-- GATE-AUTO phase=P3 session=a -->"


def review(tmp_path, journal: str, agents: int):
    path = write(tmp_path / "run.md", journal + "\n")
    rows = [{"ev": kind, "type": "quality-runner:work-reviewer", "id": str(number)}
            for number in range(agents) for kind in ("agent-start", "agent-end")]
    write(tmp_path / "run.events.jsonl", "".join(json.dumps(row) + "\n" for row in rows))
    return run_json(SCRIPT, ["--journal", str(path), "--phase", "P3"], cwd=tmp_path)


@pytest.mark.parametrize(("journal", "agents"), [(PASS, 1), (PASS.replace("PASS", "MUST") + PASS, 2), (EXHAUSTED, 1)],
                         ids=["pass", "fixed-then-pass", "exhausted-and-asked"])
def test_a_reviewed_phase_passes(tmp_path, journal, agents):
    code, _, err = review(tmp_path, journal, agents)

    assert code == 0, err


@pytest.mark.parametrize(("journal", "agents", "message"), [
    ("# Run", 1, "P3 has no review"),
    (PASS, 0, "the run started 0 work-reviewer(s)"),
    (PASS.replace("PASS", "MUST"), 1, "ended in `MUST`"),
    (EXHAUSTED + AUTO, 1, "ended in `EXHAUSTED`"),
], ids=["no-review", "no-reviewer-ran", "must-open", "exhausted-but-passed-on-its-own"])
def test_an_unreviewed_phase_is_refused(tmp_path, journal, agents, message):
    code, _, err = review(tmp_path, journal, agents)

    assert code == 2 and message in err
