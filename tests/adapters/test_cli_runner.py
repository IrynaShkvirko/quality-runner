"""_cli_runner against a fake ``claude``: a run, a resume, follow-up input, stop, failures, the child environment."""
import sys
import textwrap

import pytest
from _cli_args import RunSpec
from _cli_runner import ClaudeRun, child_env

SESSION = "0f8fad5b-d9cb-469f-a165-70867728950e"

# Behaves by the prompt's first word. It reads its input like the real CLI: one JSON user message per line.
FAKE = textwrap.dedent('''
    import json, os, signal, subprocess, sys, time

    def say(value):
        print(json.dumps(value), flush=True)

    def text_of(line):
        return json.loads(line)["message"]["content"][0]["text"]

    def assistant(text):
        say({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})

    prompt = text_of(sys.stdin.readline())
    mode = prompt.split()[0]
    if mode == "crash":
        print("boom secret-value", file=sys.stderr)
        sys.exit(3)
    if mode == "hang":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        assistant("ready")
        time.sleep(60)
    if mode == "orphan":
        subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    if mode == "linger":
        say({"type": "result", "subtype": "success", "result": "Done"})
        time.sleep(60)
    if mode == "follow":
        assistant("first")
        assistant(text_of(sys.stdin.readline()))
    assistant(" ".join(sys.argv[1:]))
    assistant(",".join(sorted(os.environ)))
    say({"type": "result", "subtype": "success", "result": "Done"})
    sys.stdin.read()  # exits when the runner closes the input
''')


@pytest.fixture
def start(tmp_path):
    fake = tmp_path / "fake_claude.py"
    fake.write_text(FAKE, encoding="utf-8")
    runs = []

    def start_run(prompt, **options):
        items = []
        spec = options.pop("spec", RunSpec(plugin_dir="/plugin", session_id=SESSION))
        options.setdefault("listener", items.append)
        run = ClaudeRun(spec, prompt, str(tmp_path), command=(sys.executable, str(fake)), grace=1.0, **options)
        runs.append(run)
        return run, items

    yield start_run
    for run in runs:
        run.stop()


def texts(items):
    return [item["payload"]["text"] for item in items if item.get("kind") == "text"]


def wait_for_text(items, text, run):
    for _ in range(200):
        if text in texts(items):
            return
        run.wait(0.05)
    pytest.fail(f"no {text!r} in {texts(items)}")


def test_a_run_ends_with_its_result(start):
    run, items = start("go")

    assert run.wait(20)["outcome"] == "result"
    assert items[-1]["outcome"] == "result"
    assert f"--session-id {SESSION}" in texts(items)[0]
    assert run.send("too late") is False


def test_resume(start):
    run, items = start("go", spec=RunSpec(plugin_dir="/plugin", resume=SESSION))

    assert run.wait(20)["outcome"] == "result"
    assert f"--resume {SESSION}" in texts(items)[0]


def test_follow_up_message(start):
    run, items = start("follow")
    wait_for_text(items, "first", run)

    assert run.send("the answer — так") is True
    assert run.wait(20)["outcome"] == "result"
    assert texts(items)[1] == "the answer — так"


def test_stop_kills_a_run_that_ignores_terminate(start):
    run, items = start("hang")
    wait_for_text(items, "ready", run)

    assert run.stop()["outcome"] == "stopped"


def test_a_leftover_child_process_does_not_hang_the_run(start):
    run, _ = start("orphan")

    assert run.wait(20)["outcome"] == "result"


def test_exit_without_a_result_reports_redacted_stderr(start):
    run, _ = start("crash", redact=lambda text: text.replace("secret-value", "***"))
    outcome = run.wait(20)

    assert (outcome["outcome"], outcome["code"]) == ("exit", 3)
    assert outcome["message"] == "claude exited with code 3 without a result: boom ***"


def test_missing_executable(tmp_path):
    items = []
    run = ClaudeRun(RunSpec(plugin_dir="/plugin", session_id=SESSION), "go", str(tmp_path), items.append,
                    command=(str(tmp_path / "no-claude"),))

    assert run.wait(1)["outcome"] == "exit"
    assert "Cannot start" in items[0]["message"]
    assert run.stop() == items[0]


def test_a_failing_listener_does_not_break_the_run(start):
    def fail(item):
        raise RuntimeError("listener")

    run, _ = start("go", listener=fail)

    assert run.wait(20)["outcome"] == "result"


def test_the_child_does_not_inherit_other_variables(start, monkeypatch):
    monkeypatch.setenv("QUALITY_RUNNER_UI_TOKEN", "secret")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    run, items = start("go")
    run.wait(20)
    names = texts(items)[1].split(",")

    assert "PATH" in names
    assert "QUALITY_RUNNER_UI_TOKEN" not in names and "ANTHROPIC_API_KEY" not in names


def test_extra_names_are_passed():
    source = {"PATH": "/bin", "GITHUB_PAT": "value", "OTHER": "value"}

    assert child_env(source, ["GITHUB_PAT", "ABSENT"]) == {"PATH": "/bin", "GITHUB_PAT": "value"}


def test_a_process_that_stays_after_its_result_is_ended(start):
    run, items = start("linger", linger=0.5)

    outcome = run.wait(20)

    assert (outcome["outcome"], outcome["message"]) == ("result", "Done")
    assert items[-1] == outcome


def test_a_stop_after_the_result_keeps_the_result(start):
    run, items = start("linger")
    for _ in range(200):
        if any(item.get("kind") == "result" for item in items):
            break
        run.wait(0.05)

    assert run.stop()["outcome"] == "result"
