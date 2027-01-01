"""gate-wait-hook.py: while a gate waits for the human's answer, the note and the test cases stay unwritten."""
import pytest
from factories import events
from factories.journal import row
from factories.qa_files import gate_closed, gate_open
from factories.transcripts import write_jsonl
from helpers import run_script

SID = "sess-aaaa-1111"
GATE_TURN = row("turn", "2026-10-26T10:00:00Z", SID, q=True, gate_form=True,
                tail="**Your answer:** OK on the set, or tell me what to change.")
HUMAN_OK = row("prompt", "2026-10-26T10:05:00Z", SID, kind="human", text="OK")


def write_to(gate_project, path, tool_kind="write"):
    return events.tool_before(gate_project.root, "x", tool_kind, {"path": str(path)}, session_id=SID)


def shell(gate_project, command):
    return events.tool_before(gate_project.root, "x", "shell", {"command": command}, session_id=SID)


def test_open_gate_in_event_file_blocks_note_and_case_writes(gate_project):
    gate_project.write_events(row("gate", "2026-10-26T10:00:00Z", SID, via="wrap_up", ask="OK?"))

    assert gate_project.decide(write_to(gate_project, gate_project.note)) == 2
    assert gate_project.decide(write_to(gate_project, gate_project.case_file, "edit")) == 2


@pytest.mark.parametrize(("rows", "code"), [
    ([row("gate", "2026-10-26T10:00:00Z", SID, via="wrap_up"),
      row("prompt", "2026-10-26T10:05:00Z", SID, kind="click", label="OK")], 0),
    ([row("gate", "2026-10-26T10:00:00Z", SID, via="wrap_up"),
      row("prompt", "2026-10-26T10:01:00Z", SID, kind="system")], 2),
    ([row("gate", "2026-10-26T10:00:00Z", SID, via="ask", answer="yes")], 0),
], ids=["answer-closes-gate", "system-prompt-does-not-close-gate", "ask-with-answer-is-closed"])
def test_what_closes_a_gate(gate_project, rows, code):
    gate_project.write_events(*rows)

    assert gate_project.decide(write_to(gate_project, gate_project.note)) == code


@pytest.mark.parametrize(("journal", "code"), [
    (gate_open(SID), 2),
    (gate_open(SID) + gate_closed(SID), 0),
], ids=["open", "open-then-closed"])
def test_journal_markers(gate_project, journal, code):
    gate_project.write_journal("status: in-progress\n" + journal)

    assert gate_project.decide(write_to(gate_project, gate_project.note)) == code


# -- text gates (I-2): a turn recorded with gate_form opens the gate until the human's next prompt --------------

def test_text_gate_turn_blocks(gate_project):
    gate_project.write_events(GATE_TURN)

    assert gate_project.decide(write_to(gate_project, gate_project.note)) == 2


def test_continuation_turn_and_system_prompt_do_not_answer_a_text_gate(gate_project):
    gate_project.write_events(GATE_TURN, row("turn", "2026-10-26T10:00:05Z", SID, cont=True, tail="addendum"),
                              row("prompt", "2026-10-26T10:00:06Z", SID, kind="system"))

    assert gate_project.decide(write_to(gate_project, gate_project.case_file, "edit")) == 2


def test_human_prompt_answers_a_text_gate(gate_project):
    gate_project.write_events(GATE_TURN, HUMAN_OK)

    assert gate_project.decide(write_to(gate_project, gate_project.note)) == 0


def test_text_gate_is_not_closed_by_a_forged_marker(gate_project):
    gate_project.write_events(row("turn", "2026-10-26T10:00:00Z", SID, q=True, gate_form=True))
    gate_project.write_journal(gate_open(SID) + gate_closed(SID))

    assert gate_project.decide(write_to(gate_project, gate_project.note)) == 2


def test_ordinary_turn_is_not_a_gate(gate_project):
    # negative control: a turn that only ends with a question, and a plain turn, open nothing
    gate_project.write_events(row("turn", "2026-10-26T10:00:00Z", SID, q=True, tail="Card 1 done. Continue?"),
                              row("turn", "2026-10-26T10:01:00Z", SID, tail="Verdicts written."))

    assert gate_project.decide(write_to(gate_project, gate_project.note)) == 0


def test_marker_opens_after_an_earlier_closed_gate(gate_project):
    # a closed gate in the event file does not hide a fresh GATE-OPEN of the same session
    gate_project.write_events(row("turn", "2026-10-26T10:00:00Z", SID, q=True, gate_form=True), HUMAN_OK)
    gate_project.write_journal(gate_open(SID) + gate_closed(SID) + gate_open(SID))
    code, _, err = gate_project.ask(write_to(gate_project, gate_project.note))

    assert code == 2
    assert "GATE-CLOSED" in err


def test_other_session_gate_ignored(gate_project):
    gate_project.write_journal(gate_open("other"))

    assert gate_project.decide(write_to(gate_project, gate_project.note)) == 0


@pytest.mark.parametrize("path", ["qa-work/quality-runner/runs/r.md", "src/a.py"], ids=["the-journal", "product-code"])
def test_journal_and_other_paths_are_never_guarded(gate_project, path):
    gate_project.write_journal(gate_open(SID))

    assert gate_project.decide(write_to(gate_project, gate_project.root / path)) == 0


@pytest.mark.parametrize(("command", "code"), [
    ("cp /tmp/draft.md {note}", 2),
    ("cat x > qa-work/feature-notes/o/x.md", 2),
    ("sed -i 's/a/b/' qa-work/test-cases/o/f.md", 2),
    ("tee qa-work/test-cases/o/f.md < x", 2),
    ("cat qa-work/feature-notes/o/x.md", 0),
    ("git status", 0),
    ("cat >> qa-work/quality-runner/runs/r.md <<'EOF'\nsee qa-work/feature-notes/o/x.md\nEOF", 0),
], ids=["cp-onto-note", "redirect-into-note", "sed-in-place", "tee", "read-only", "git", "heredoc-into-journal"])
def test_shell_writes(gate_project, command, code):
    gate_project.write_journal(gate_open(SID))

    assert gate_project.decide(shell(gate_project, command.format(note=gate_project.note))) == code


def test_transcript_fallback(gate_project):
    transcript = write_jsonl(gate_project.root / "t.jsonl", [
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "x_wrap_up",
                                                       "input": {"ask": "OK?", "actions": [{"label": "a"}]}}]}}])

    assert gate_project.decide(write_to(gate_project, gate_project.note), ("hook", "--transcript", str(transcript))) == 2


def test_missing_transcript_is_input_error(gate_project):
    code, _, err = gate_project.ask(write_to(gate_project, gate_project.note),
                                    ("hook", "--transcript", str(gate_project.root / "none.jsonl")))

    assert code == 4
    assert "does not exist" in err


def test_missing_config_is_a_config_error(bare_dir):
    event = events.tool_before(bare_dir, "x", "write", {"path": "a"}, session_id=SID)

    assert run_script("gate-wait-hook.py", ["hook"], stdin=event, cwd=bare_dir)[0] == 3


def test_bad_input_usage_and_help(gate_project):
    code, out, _ = run_script("gate-wait-hook.py", ["--help"])

    assert gate_project.decide("{") == 4
    assert gate_project.decide(None, ("--bogus",)) == 64
    assert code == 0
    assert "exit codes" in out
