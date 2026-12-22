"""Claude Code adapter: tokens per model from transcripts (main session scan, sub-agents, replay)."""
import _claude
import normalize
from factories import hooks, transcripts

OPUS, SONNET = "claude-opus-5-6", "claude-sonnet-5-6"


def test_usage_per_model_last_record_of_a_request_counts(tmp_path):
    path = transcripts.write_jsonl(tmp_path / "t.jsonl", [
        transcripts.assistant("r1", OPUS, 10, 5, 100, 1000), transcripts.assistant("r1", OPUS, 10, 50, 100, 1000),
        transcripts.assistant("r2", SONNET, 3, 7), transcripts.assistant("r3", "<synthetic>", 0, 0),
        transcripts.assistant("r4", OPUS, 1, 1, sidechain=True)])
    state = {}
    peak, _, usage, _ = _claude.scan(str(path), state)
    transcripts.write_jsonl(path, [transcripts.assistant("r5", OPUS, 2, 2)], append=True)
    _, _, usage_after, _ = _claude.scan(str(path), state)

    assert usage == {OPUS: {"in": 10, "out": 50, "cw": 100, "cr": 1000}, SONNET: {"in": 3, "out": 7, "cw": 0, "cr": 0}}
    assert peak == 1110
    assert usage_after == {OPUS: {"in": 2, "out": 2, "cw": 0, "cr": 0}}     # only what came after the last scan


def test_agent_usage_keeps_the_split(tmp_path):
    path = transcripts.write_jsonl(tmp_path / "agent-x.jsonl", [transcripts.assistant("r1", SONNET, 1, 2, 3, 4)])
    usage = _claude.agent_usage(str(path))

    assert usage["tokens"] == 10
    assert usage["usage"] == {SONNET: {"in": 1, "out": 2, "cw": 3, "cr": 4}}


def test_turn_and_session_end_events_carry_usage():
    usage = {"m": {"in": 1, "out": 2, "cw": 0, "cr": 0}}
    turn = normalize.to_event(hooks.stop("s", _ctx=5, _usage=usage))
    session = normalize.to_event(hooks.session_end("s", _usage=usage))

    assert turn["data"] == {"ctx": 5, "usage": usage}
    assert session["data"]["usage"] == usage
