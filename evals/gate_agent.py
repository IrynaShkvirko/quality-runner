#!/usr/bin/env python3
"""A model-free stand-in for the agent in a run with gates, for testing the dialogue harness without a model.

The first turn (`--session-id`) does Step 0 like tests/integration/scripted_agent.py, then answers with recorded gate
report 1. Each resumed turn (`--resume`) logs the prompt it got, the simulated human's answer, and answers with the
next recorded report; when they run out it says it stopped, with no gate. The reports are QR_GATE_AGENT_REPORTS/1.md,
2.md, ...; the files a turn wrote (a feature note, ...) are QR_GATE_AGENT_REPORTS/<turn>/, copied into the project
before the turn answers. The received answers go to .gate-agent-answers.jsonl in the project.

It prints the CLI's `--output-format json` answer: {"type": "result", "result": ..., "session_id": ...}.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTED_AGENT = Path(__file__).resolve().parents[1] / "tests" / "integration" / "scripted_agent.py"
ANSWERS = ".gate-agent-answers.jsonl"


def main(argv: list[str]) -> int:
    prompt = argv[argv.index("-p") + 1]
    resumed = "--resume" in argv
    session = argv[argv.index("--resume" if resumed else "--session-id") + 1]
    answers = Path.cwd() / ANSWERS
    if resumed:
        with answers.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"session_id": session, "prompt": prompt}) + "\n")
    else:
        step0 = subprocess.run([sys.executable, str(SCRIPTED_AGENT), *argv], capture_output=True, text=True)
        if step0.returncode:
            sys.stderr.write(step0.stderr)
            return step0.returncode
    turn = 1 + (len(answers.read_text(encoding="utf-8").splitlines()) if answers.is_file() else 0)
    recorded = Path(os.environ["QR_GATE_AGENT_REPORTS"])
    if (recorded / str(turn)).is_dir():
        shutil.copytree(recorded / str(turn), Path.cwd(), dirs_exist_ok=True)
    report = recorded / f"{turn}.md"
    result = report.read_text(encoding="utf-8") if report.is_file() else "Phases done; stopping before the next phase."
    print(json.dumps({"type": "result", "result": result, "session_id": session}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
