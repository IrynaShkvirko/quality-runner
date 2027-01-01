"""blocked-claim-gate.py: a 'blocked/unavailable' claim without a named attempt does not end the turn."""
import json

import pytest
from factories import events, transcripts
from helpers import DATA, run_script, write

SCRIPT = "blocked-claim-gate.py"
CLAIM = "iOS is unavailable right now: xcrun simctl fails, so I will verify on Android only."
CHANNEL_API = ("python3 -c \\\"import os,sys; e=dict(l.split('=',1) for l in open('.env'))\\\" {VAR} h"
               " && curl -s -H @h http://127.0.0.1:8765/api/")


def turn_end(cwd, text="", **fields):
    return events.turn_end(cwd, "s1", text=text, **fields)


def test_help_lists_exit_codes():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out


def test_claim_without_attempt_is_a_violation(bare_dir):
    code, out, err = run_script(SCRIPT, stdin=turn_end(bare_dir, CLAIM))

    assert code == 2
    assert "attempt:" in err
    assert json.loads(out)["status"] == "violation"


def test_claim_with_attempt_passes(bare_dir):
    code, out, _ = run_script(SCRIPT, stdin=turn_end(bare_dir, CLAIM + "\nattempt: `check-platform ios` -> simctl: not found"))

    assert code == 0
    assert json.loads(out)["status"] == "pass"


def test_continuation_stop_passes(bare_dir):
    code, out, _ = run_script(SCRIPT, stdin=turn_end(bare_dir, CLAIM, continuation=True))

    assert code == 0
    assert "continuation" in out


def test_fixtures_file():
    code, out, _ = run_script(SCRIPT, ["--fixtures", str(DATA / "blocked_claims.txt")])

    assert code == 0, out
    assert json.loads(out)["mismatches"] == 0


def test_fixtures_mismatch_is_a_violation(tmp_path):
    path = write(tmp_path / "f.txt", "N|" + CLAIM + "\n")
    code, out, _ = run_script(SCRIPT, ["--fixtures", str(path)])

    assert code == 2
    assert json.loads(out)["mismatches"] == 1


def test_text_mode():
    code, out, _ = run_script(SCRIPT, ["--text", CLAIM])

    assert code == 0
    assert json.loads(out)["caught"]


def test_journal_is_the_text_source_when_event_has_none(bare_dir, tmp_path):
    journal = write(tmp_path / "run.md", "# run\n## Card 1\nfine\n## Card 2\n" + CLAIM + "\n")
    code, out, _ = run_script(SCRIPT, ["--journal", str(journal)], stdin=turn_end(bare_dir))

    assert code == 2
    assert "journal" in json.loads(out)["source"]


def test_only_the_last_journal_entry_is_judged(bare_dir, tmp_path):
    journal = write(tmp_path / "ok.md", "## Card 1\n" + CLAIM + "\n## Card 2\nall good\n")

    assert run_script(SCRIPT, ["--journal", str(journal)], stdin=turn_end(bare_dir))[0] == 0


def test_event_text_wins_over_journal(bare_dir, tmp_path):
    journal = write(tmp_path / "run.md", "## x\n" + CLAIM + "\n")

    assert run_script(SCRIPT, ["--journal", str(journal)], stdin=turn_end(bare_dir, "All cards done."))[0] == 0


def test_transcript_is_an_optional_source(bare_dir, tmp_path):
    record = {"type": "assistant", "message": {"content": [{"type": "text", "text": CLAIM}]}}
    transcript = transcripts.write_jsonl(tmp_path / "t.jsonl", [record])

    assert run_script(SCRIPT, stdin=turn_end(bare_dir, transcript_path=str(transcript)))[0] == 2


@pytest.mark.parametrize(("args", "stdin"), [
    ([], lambda cwd: ""),
    ([], lambda cwd: "not json"),
    ([], lambda cwd: turn_end(cwd)),
    ([], lambda cwd: {"kind": "prompt"}),
    (["--journal", "/nonexistent/j.md"], lambda cwd: turn_end(cwd)),
    (["--fixtures", "/nonexistent/f.txt"], lambda cwd: None),
    ([], lambda cwd: turn_end(cwd, transcript_path="/nonexistent/t.jsonl")),
], ids=["empty-stdin", "not-json", "no-text-anywhere", "wrong-event-kind", "missing-journal", "missing-fixtures",
        "missing-transcript"])
def test_missing_inputs_are_errors_not_passes(bare_dir, args, stdin):
    assert run_script(SCRIPT, args, stdin=stdin(bare_dir))[0] == 4


def test_usage_error_is_64():
    assert run_script(SCRIPT, ["--bogus"])[0] == 64


def test_config_channel_words_extend_the_vocabulary(project, bare_dir):
    root = project('\n[channels.web]\ntool = "zorvex"\n')
    text = "The zorvex session is unavailable today."

    assert run_script(SCRIPT, stdin=turn_end(root, text), cwd=root)[0] == 2
    assert run_script(SCRIPT, stdin=turn_end(bare_dir, text))[0] == 0          # no config: the word is unknown


def test_inline_code_of_a_channel_command_gives_no_channel_words(project):
    root = project(f'\n[channels.api]\ntool = "{CHANNEL_API}"\n[channels.state]\ntool = "python3 tools/zorquery.py"\n')
    # the product statement of a real run: "split" came from `.split(` in the API sender
    code, _, err = run_script(SCRIPT, stdin=turn_end(root, "*I recommend yes: a split-second race cannot be clicked.*"), cwd=root)
    # the script name of a wrapper command is still a channel word (positive control)
    wrapper_code, _, _ = run_script(SCRIPT, stdin=turn_end(root, "The zorquery reader is unavailable today."), cwd=root)

    assert code == 0, err
    assert wrapper_code == 2


def test_explicit_missing_config_is_an_error(bare_dir):
    assert run_script(SCRIPT, ["--config", "/nonexistent/quality-runner.toml"], stdin=turn_end(bare_dir, CLAIM))[0] == 3
