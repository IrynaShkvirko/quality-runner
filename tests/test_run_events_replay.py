"""Reader side of the transcript replay: replayed rows replace the hook's rows up to the replay moment."""
import json

from factories.journal import SESSION_ID, read_rows, write_rows
from helpers import run_script, write


def texts(rows, kinds=("prompt", "turn")):
    return [item.get("text") or item.get("tail") for item in rows if item["ev"] in kinds]


def test_replay_replaces_hook_rows_up_to_the_replay_moment(run_events_module, replayed_events_file):
    rows = run_events_module.read_events(str(replayed_events_file))
    commits = [item for item in rows if item["ev"] == "commit"]
    sessions = [item for item in rows if item["ev"] == "session"]

    assert "hook copy" not in texts(rows)
    assert "hook turn" not in texts(rows)
    assert {"replay copy", "replay turn", "written after the replay"} <= set(texts(rows))   # later hook rows stay
    assert {item["sha"] for item in commits} == {"abc1234", "def5678"}       # a commit only the hook saw stays
    assert [item["sha"] for item in commits].count("def5678") == 1
    assert next(item for item in commits if item["sha"] == "def5678")["branch"] == "feature/x"   # from the hook
    assert len(sessions) == 2                                                 # hook session/end stay, no counters
    assert all("tools" not in item for item in rows if item["ev"] in ("session", "end") and item.get("src") != "transcript")


def test_replay_without_replayed_at_replaces_nothing(run_events_module, replayed_events_file):
    write_rows(replayed_events_file, [{key: value for key, value in item.items() if key != "replayed_at"}
                                      for item in read_rows(replayed_events_file)])
    prompts = texts(run_events_module.read_events(str(replayed_events_file)), kinds=("prompt",))

    assert "hook copy" in prompts
    assert "replay copy" in prompts


def test_show_json_reports_replayed_sessions(root, replayed_events_file):
    target = write(root / "qa-work/quality-runner/runs/run.events.jsonl", replayed_events_file.read_text())
    code, out, err = run_script("run-events.py", ["show", str(target), "--json"], cwd=root)
    result = json.loads(out)

    assert code == 0, err
    assert result["replayed"] == [SESSION_ID]
    assert result["prompts"]["human"] == 2                     # the replay copy + the one written after
