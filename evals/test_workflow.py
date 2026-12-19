"""The evals workflow: runs only by hand, reads only, passes secrets only as environment variables, uploads the report
even when an eval fails, and sends telemetry only when its secret is set."""
import os
import re
import subprocess
import sys

import pytest
import yaml
from helpers import REPO

from evals.tasks import task_ids

WORKFLOW_TEXT = (REPO / ".github" / "workflows" / "evals.yml").read_text(encoding="utf-8")
WORKFLOW = yaml.safe_load(WORKFLOW_TEXT)
JOB = WORKFLOW["jobs"]["evals"]
TASKS = len(task_ids())
STEPS = {step.get("name", step.get("uses")): step for step in JOB["steps"]}


def test_it_runs_only_by_hand():
    assert list(WORKFLOW[True]) == ["workflow_dispatch"]           # `on:` parses as True


def test_it_only_reads_the_repository():
    assert WORKFLOW["permissions"] == {"contents": "read"}


def test_secrets_reach_the_steps_only_as_environment_variables():
    in_commands = [step["name"] for step in JOB["steps"] if "secrets." in step.get("run", "")]

    assert in_commands == []
    assert set(re.findall(r"secrets\.(\w+)", WORKFLOW_TEXT)) == {"ANTHROPIC_API_KEY", "OTEL_EXPORTER_OTLP_ENDPOINT",
                                                                  "OTEL_EXPORTER_OTLP_HEADERS"}


def test_it_runs_the_evals_with_the_real_agent():
    assert JOB["env"]["QR_EVAL_REAL"] == "1"
    assert STEPS["Evals with the real agent"]["run"].startswith("python -m pytest evals")
    assert STEPS["Evals with the real agent"]["env"]["ANTHROPIC_API_KEY"] == "${{ secrets.ANTHROPIC_API_KEY }}"


def test_a_missing_key_stops_the_run_before_the_evals():
    names = list(STEPS)

    assert names.index("Check the key is there") < names.index("Evals with the real agent")
    assert "exit 1" in STEPS["Check the key is there"]["run"]


def test_the_report_is_kept_even_when_an_eval_fails():
    assert STEPS["Upload the report"]["if"] == "always()"
    assert STEPS["Report in the job summary"]["if"] == "always()"
    assert STEPS["Upload the report"]["with"]["path"] == "eval-results/"
    assert JOB["env"]["QR_EVAL_RESULTS"].endswith("/eval-results")


def test_telemetry_is_sent_only_when_its_secret_is_set():
    env = STEPS["Evals with the real agent"]["env"]

    assert env["OTEL_EXPORTER_OTLP_ENDPOINT"] == "${{ secrets.OTEL_EXPORTER_OTLP_ENDPOINT }}"   # an unset secret is ""
    assert "QR_EVAL_TELEMETRY" not in {**JOB["env"], **env}                                    # no fallback to localhost


@pytest.mark.parametrize(("test_file", "outcome"), [
    ("evals/test_scoring.py", r"^\d+ skipped in "),              # harness tests: skipped, none run
    ("evals/test_phase1.py", rf"^{TASKS} failed, {TASKS} errors? in "),   # its two scored evals per task: stop at the missing claude
], ids=["harness-tests-skipped", "scored-evals-reach-for-the-agent"])
def test_with_the_real_agent_only_the_scored_evals_run(tmp_path, test_file, outcome):
    """The grader and harness tests check exact stand-in outputs: under QR_EVAL_REAL=1 they are skipped, and only the
    scored evals reach for the real agent (here there is no claude on PATH, so they stop there)."""
    env = {**os.environ, "QR_EVAL_REAL": "1", "QR_EVAL_TRIALS": "1", "QR_EVAL_RESULTS": str(tmp_path),
           "PATH": os.path.dirname(sys.executable) + os.pathsep + "/usr/bin:/bin", "DEEPEVAL_TELEMETRY_OPT_OUT": "1"}
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", test_file], capture_output=True, text=True, cwd=REPO,
                          env=env, timeout=300)

    assert re.search(outcome, done.stdout.strip().splitlines()[-1]), done.stdout[-2000:]
