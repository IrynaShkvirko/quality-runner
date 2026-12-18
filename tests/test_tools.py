"""Tool calls: the _tools tally, the Claude Code transcript counter, the `tc` rows, `run-events.py tools` and the
OTLP metrics (qr.tool.calls, qr.tool.duration, qr.tool.choice)."""
import json

import _claude
import _tools
import normalize
import pytest
from factories import hooks
from factories.transcripts import tool_result, tool_use, write_jsonl
from helpers import run_script
from support.otlp import attributes, metric_points, spans

TRANSCRIPT = [tool_use(1, "Read", {"file_path": "a.md"}, "2026-12-14T10:00:00.000Z"),
              tool_result(1, "2026-12-14T10:00:00.250Z"),
              tool_use(2, "Bash", {"command": "git push --force"}, "2026-12-14T10:00:01.000Z"),
              tool_result(2, "2026-12-14T10:00:03.500Z", "rejected", error=True),
              tool_use(3, "Bash", {"command": "curl http://x"}, "2026-12-14T10:00:04.000Z"),
              tool_result(3, "2026-12-14T10:00:04.100Z", "PreToolUse:Bash hook error: security-guard: egress", error=True),
              tool_use(4, "mcp__playwright__browser_click", {"ref": "e1"}, "2026-12-14T10:00:05.000Z")]
CHOICE_ROWS = [{"phase": "P5", "key": "mcp__claude-in-chrome__navigate", "calls": 4},
               {"phase": "P5", "key": "mcp__playwright__browser_click", "calls": 2},
               {"phase": "P5", "key": "Bash|python3 api-call.py", "calls": 5},
               {"phase": "P5", "key": "Bash|curl", "calls": 1},
               {"phase": "P5", "key": "Read", "calls": 9}]


@pytest.mark.parametrize(("command", "program"), [
    ("git status --short", "git"),
    ("cd /p && python3 -W ignore scripts/run/api-call.py --role admin GET /api/x", "python3 api-call.py"),
    ("FOO=1 sudo docker compose up -d", "docker"),
    ("python3 -m pytest -q tests", "python3 -m pytest"),
    ("curl -s -H 'Authorization: Bearer abc' http://x", "curl"),
    ("ls -la | head", "ls"),
    ("", "?"),
])
def test_program_names_only(command, program):
    assert _tools.program(command) == program


def test_a_key_never_carries_arguments():
    assert "abc" not in _tools.key_of("Bash", "curl -H 'Authorization: Bearer abc' http://x")


def test_add_and_merge():
    tally = {}
    _tools.add(tally, "Read", elapsed_ms=100)
    _tools.add(tally, "Read", error=True, elapsed_ms=300)
    _tools.add(tally, "Read", denied=True)
    after_add = list(tally["Read"])
    _tools.merge(tally, {"Read": [1, 0, 0, 50, 50], "Bash|git": [2, 0, 0, 10, 6]})

    assert after_add == [3, 1, 1, 400, 300]
    assert tally["Read"] == [4, 1, 1, 450, 300]


@pytest.mark.parametrize(("key", "parts"), [
    ("mcp__playwright__browser_click", ("mcp__playwright__browser_click", "playwright", "")),
    ("Bash|git", ("Bash", "", "git")),
])
def test_split(key, parts):
    assert _tools.split(key) == parts


def test_collect_main_adds_up_agents_keep_last():
    rows = [{"ev": "turn", "ts": "1", "tc": {"Read": [2, 0, 0, 10, 6]}},
            {"ev": "turn", "ts": "2", "tc": {"Read": [1, 1, 0, 5, 5]}},
            {"ev": "agent-end", "ts": "3", "id": "a", "type": "live-verifier", "tc": {"Bash|curl": [1, 0, 0, 1, 1]}},
            {"ev": "agent-end", "ts": "4", "id": "a", "type": "live-verifier", "tc": {"Bash|curl": [3, 0, 0, 9, 4]}}]
    collected = {(item["actor"], item["key"]): item for item in _tools.collect(rows, lambda ts: "P5")}

    assert collected[("main", "Read")]["calls"] == 3
    assert collected[("main", "Read")]["failed"] == 1
    assert collected[("live-verifier", "Bash|curl")]["calls"] == 3     # cumulative: the last end counts


def test_choices():
    got = {(choice["job"], choice["tool"]): (choice["expected"], choice["calls"])
           for choice in _tools.choices(CHOICE_ROWS, ["claude-in-chrome"])}

    assert got == {("browser", "mcp:claude-in-chrome"): ("yes", 4), ("browser", "mcp:playwright"): ("no", 2),
                   ("api", "api-call.py"): ("yes", 5), ("api", "curl"): ("no", 1)}


def test_choices_without_channel_config_are_unset():
    assert {choice["expected"] for choice in _tools.choices(CHOICE_ROWS[:1], [])} == {"unset"}


def test_scan_counts_tools_and_keeps_an_open_call(tmp_path):
    path = write_jsonl(tmp_path / "t.jsonl", TRANSCRIPT)
    state = {}
    tally = _claude.scan(str(path), state)[3]
    pending = dict(state["tc_pending"])
    write_jsonl(path, [tool_result(4, "2026-12-14T10:00:06.000Z")], append=True)

    assert tally == {"Read": [1, 0, 0, 250, 250], "Bash|git": [1, 1, 0, 2500, 2500], "Bash|curl": [1, 0, 1, 0, 0]}
    assert "t4" in pending                                   # its result comes after this scan
    assert _claude.scan(str(path), state)[3] == {"mcp__playwright__browser_click": [1, 0, 0, 1000, 1000]}


def test_agent_transcript_counts_tools(tmp_path):
    path = write_jsonl(tmp_path / "agent-x.jsonl", TRANSCRIPT[:2])

    assert _claude.agent_usage(str(path))["tool_calls"] == {"Read": [1, 0, 0, 250, 250]}


def test_stop_event_carries_tool_calls():
    event = normalize.to_event(hooks.stop("s", _tools={"Read": [1, 0, 0, 1, 1]}))

    assert event["data"]["tool_calls"] == {"Read": [1, 0, 0, 1, 1]}
    assert "push" not in json.dumps(_claude.scan.__doc__)


def test_turn_and_agent_end_rows_carry_tc_and_tools_prints_them(recorder):
    recorder.write_journal()
    recorder.send("turn.end", text="done", data={"tool_calls": {"Read": [3, 1, 0, 900, 500], "Bash|git": [1, 0, 1, 0, 0]}})
    recorder.send("actor.end", actor="live-verifier", actor_id="ag1",
                  data={"tool_calls": {"mcp__claude-in-chrome__navigate": [2, 0, 0, 4000, 3000]}})
    rows = recorder.rows()
    code, out, err = run_script("run-events.py", ["tools", str(recorder.journal), "--json"], cwd=recorder.root)
    text_code, text, text_err = run_script("run-events.py", ["tools", str(recorder.journal)], cwd=recorder.root)

    assert next(item for item in rows if item["ev"] == "turn")["tc"]["Read"] == [3, 1, 0, 900, 500]
    assert "tc" in next(item for item in rows if item["ev"] == "agent-end")
    assert code == 0, err
    assert {(item["actor"], item["key"]) for item in json.loads(out)["tools"]} == \
        {("main", "Read"), ("main", "Bash|git"), ("live-verifier", "mcp__claude-in-chrome__navigate")}
    assert text_code == 0, text_err
    assert "live-verifier" in text


def test_metrics_and_span_attribute(tool_events_project, tmp_path):
    root, journal = tool_events_project
    code, out, err = run_script("run-events.py", ["otel", str(journal), "--phase", "P5", "--dry-run"], cwd=root,
                                env={"QUALITY_RUNNER_HOME": str(tmp_path / "h")})
    payload = json.loads(out)
    points = metric_points(payload)
    calls = {(attributes(point)["qr.tool"], attributes(point)["qr.outcome"]): int(point["asInt"]) for point in points["qr.tool.calls"]}
    turn = next(span for span in spans(payload) if span["name"] == "turn")

    assert code == 0, err
    assert (calls[("Read", "ok")], calls[("Read", "failed")], calls[("Read", "denied")]) == (1, 1, 1)
    assert {attributes(point)["qr.program"] for point in points["qr.tool.calls"] if attributes(point)["qr.tool"] == "Bash"} == {"curl"}
    assert "qr.tool.duration" in points
    assert {(attributes(point)["qr.tool"], attributes(point)["qr.expected"]) for point in points["qr.tool.choice"]} == \
        {("mcp:claude-in-chrome", "yes"), ("curl", "no")}
    assert "Read 3 (1 failed) (1 denied)" in json.dumps(turn["attributes"])
