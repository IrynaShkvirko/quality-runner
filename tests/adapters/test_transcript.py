"""transcript.py: extract / diff on a synthetic Claude Code transcript (tests/data/claude)."""
import json

import pytest
from factories.journal import read_rows, write_rows
from fixtures.adapter import SESSION
from support.adapter import json_lines, transcript

JOURNAL = "qa-work/quality-runner/runs/2026-10-26-demo-web.md"
EVENTS = JOURNAL.replace(".md", ".events.jsonl")


def extract_into(project, journal=JOURNAL):
    return transcript(["extract", str(project.main), "--into", journal], project.root, project.env)


def diff(project):
    return transcript(["diff", str(project.root / EVENTS), str(project.main)], project.root, project.env)


def rest_on_main(result):
    return next(row["transcript"] for row in result["rows"] if row["row"] == "channel rest: main")


def test_extract_to_stdout_marks_every_row_as_replayed(extracted):
    assert extracted and all(row["src"] == "transcript" for row in extracted)
    assert "replayed_at" in extracted[0]


@pytest.mark.parametrize("event", ["session", "prompt", "journal", "marker", "agent", "agent-start", "agent-end", "compact", "turn"])
def test_extract_finds_every_kind_of_row(extracted, event):
    assert event in [row["ev"] for row in extracted]


def test_extract_reads_prompts_session_agents_and_markers(extracted):
    def first(event):
        return next(row for row in extracted if row["ev"] == event)

    assert sum(1 for row in extracted if row["ev"] == "prompt" and row["kind"] == "human") == 2
    assert first("session")["branch"] == "feature/demo"
    assert (first("agent")["type"], first("agent")["model"], first("agent")["tokens"]) == ("live-verifier", "sonnet", 4200)
    assert first("agent-end")["tools"] == {"rest": 1}
    assert (first("marker")["phase"], first("marker")["kind"], first("marker")["n"]) == ("P5", "PLAN", 2)
    assert first("turn")["tools"] == {"rest": 2}      # the failed curl counts as channel use of the main context


def test_extract_by_session_prefix(transcript_project):
    code, out, err = transcript(["extract", SESSION[:8]], transcript_project.root, transcript_project.env)

    assert code == 0, err
    assert '"ev": "session"' in out


def test_extract_to_file(transcript_project):
    target = transcript_project.root / "out.jsonl"
    code, out, err = transcript(["extract", str(transcript_project.main), "-o", str(target)], transcript_project.root,
                                transcript_project.env)

    assert code == 0, err
    assert json.loads(out)["action"] == "extract"
    assert len(json_lines(target.read_text())) > 5


def test_extract_refuses_event_file_as_output(transcript_project):
    code, _, err = transcript(["extract", str(transcript_project.main), "-o", str(transcript_project.runs / "x.events.jsonl")],
                              transcript_project.root, transcript_project.env)

    assert code == 64
    assert "--into" in err


def test_extract_into_is_idempotent(transcript_project):
    code, out, err = extract_into(transcript_project)
    first = (transcript_project.root / EVENTS).read_text()
    again_code, again, again_err = extract_into(transcript_project)

    assert code == 0, err
    assert json.loads(out)["appended"] > 5
    assert again_code == 0, again_err
    assert json.loads(again)["appended"] == 0
    assert (transcript_project.root / EVENTS).read_text() == first


def test_extract_into_is_idempotent_across_time(transcript_project):
    """`replayed_at` is the moment of the replay: a later second replay must not append the rows again."""
    extract_into(transcript_project)
    events_file = transcript_project.root / EVENTS
    rows = read_rows(events_file)
    replayed = [row for row in rows if row.get("replayed_at")]
    for row in replayed:                                   # pretend the first replay happened a long time ago
        row["replayed_at"] = "2020-01-01T00:00:00Z"
    write_rows(events_file, rows)
    before = events_file.read_text()
    code, out, err = extract_into(transcript_project)

    assert replayed
    assert code == 0, err
    assert json.loads(out)["appended"] == 0
    assert events_file.read_text() == before


def test_extract_into_other_journal_gets_nothing_before_the_switch(transcript_project):
    code, out, err = extract_into(transcript_project, "qa-work/quality-runner/runs/2026-10-27-other-web.md")

    assert code == 0, err
    assert json.loads(out)["appended"] == 0              # the session was bound to a different journal


def test_extract_into_bad_path_is_usage_error(transcript_project):
    code, _, err = extract_into(transcript_project, "notes/not-a-run.md")

    assert code == 64
    assert "run journal" in err


def test_missing_transcript_is_input_error(transcript_project):
    code, _, err = transcript(["extract", "no-such-session"], transcript_project.root, transcript_project.env)
    diff_code, _, _ = transcript(["diff", str(transcript_project.runs / "none.events.jsonl"), str(transcript_project.main)],
                                 transcript_project.root, transcript_project.env)

    assert code == 4
    assert "no transcript found" in err
    assert diff_code == 4


def test_missing_config_is_config_error(transcript_project, bare_dir):
    assert transcript(["extract", str(transcript_project.main)], bare_dir, transcript_project.env)[0] == 3


def test_diff_match(transcript_project):
    extract_into(transcript_project)
    code, out, err = diff(transcript_project)
    result = json.loads(out)

    assert code == 0, err
    assert (result["status"], result["mismatches"]) == ("pass", 0)
    assert rest_on_main(result) == 2


def test_diff_mismatch(transcript_project):
    extract_into(transcript_project)
    events_file = transcript_project.root / EVENTS
    kept = [line for line in events_file.read_text().splitlines() if '"ev": "compact"' not in line]
    events_file.write_text("\n".join(kept) + "\n")
    code, out, err = diff(transcript_project)

    assert code == 2
    assert json.loads(out)["mismatches"] == 1
    assert "compactions" in err


def test_blocked_tool_call_is_not_counted(transcript_project):
    # a tool result the PreToolUse hook blocked never ran: no event, and the direct count must agree
    records = read_rows(transcript_project.main)
    for record in records:
        content = (record.get("message") or {}).get("content")
        if record.get("type") == "user" and isinstance(content, list) and content[0].get("tool_use_id") == "t4":
            content[0]["content"] = "PreToolUse:Bash hook blocked this call"
    write_rows(transcript_project.main, records)
    code, _, err = extract_into(transcript_project)
    diff_code, out, diff_err = diff(transcript_project)

    assert code == 0, err
    assert diff_code == 0, diff_err
    assert rest_on_main(json.loads(out)) == 1


def test_help(transcript_project):
    code, out, _ = transcript(["--help"], transcript_project.root)

    assert code == 0
    assert "exit codes" in out


@pytest.mark.parametrize("args", [[], ["extract"]], ids=["no-command", "extract-without-a-source"])
def test_usage_errors(transcript_project, args):
    assert transcript(args, transcript_project.root)[0] == 64
