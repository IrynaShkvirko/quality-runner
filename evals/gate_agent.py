#!/usr/bin/env python3
"""A model-free stand-in for the agent in a run with gates, for testing the dialogue harness without a model.

The first turn (`--session-id`) does Step 0 like tests/integration/scripted_agent.py, then answers with recorded gate
report 1. Each resumed turn (`--resume`) logs the prompt it got, the simulated human's answer, and answers with the
next recorded report; when they run out it says it stopped, with no gate. The reports are QR_GATE_AGENT_REPORTS/1.md,
2.md, ...; the files a turn wrote (a feature note, ...) are QR_GATE_AGENT_REPORTS/<turn>/, copied into the project
before the turn answers. The plugin scripts a turn ran are QR_GATE_AGENT_REPORTS/<turn>.steps.json (`run_steps`).
The received answers go to .gate-agent-answers.jsonl in the project.

It prints the CLI's `--output-format json` answer: {"type": "result", "result": ..., "session_id": ...}.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPTED_AGENT = REPO / "tests" / "integration" / "scripted_agent.py"
SCRIPTS = REPO / "skills" / "quality-runner" / "scripts"
ANSWERS = ".gate-agent-answers.jsonl"


def run_steps(steps_file: Path, root: Path) -> None:
    """Run the plugin scripts a recorded turn ran, in order. A step is {"script": name, "args": [...]}, with an
    optional `event` (JSON sent on stdin, as a hook gets it) and `save` (keep the script's JSON output under that name).
    "{root}" and "{<saved>.<field>}" in args and events are filled in; `.canary` is the canary next to a saved
    `packet` (skeptic-guard.py arm)."""
    saved: dict[str, dict] = {}

    def fill(value):
        if isinstance(value, str):
            for name, output in saved.items():
                for key, text in output.items():
                    value = value.replace(f"{{{name}.{key}}}", str(text))
            return value.replace("{root}", str(root))
        if isinstance(value, dict):
            return {key: fill(item) for key, item in value.items()}
        return [fill(item) for item in value] if isinstance(value, list) else value

    for step in json.loads(steps_file.read_text(encoding="utf-8")):
        script = next(SCRIPTS.rglob(step["script"]))
        stdin = json.dumps(fill(step["event"])) if "event" in step else None
        done = subprocess.run([sys.executable, str(script), *fill(step["args"])], input=stdin, capture_output=True,
                              text=True, cwd=root)
        if "save" in step:
            output = json.loads(done.stdout)
            if "packet" in output:
                output["canary"] = output["packet"].replace("-input.md", "-canary.txt")
            saved[step["save"]] = output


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
    if (recorded / f"{turn}.steps.json").is_file():
        run_steps(recorded / f"{turn}.steps.json", Path.cwd())
    report = recorded / f"{turn}.md"
    result = report.read_text(encoding="utf-8") if report.is_file() else "Phases done; stopping before the next phase."
    print(json.dumps({"type": "result", "result": result, "session_id": session}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
