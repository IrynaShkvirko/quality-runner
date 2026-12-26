"""_stream_json: a whole stream in small chunks, tool results, run outcomes, subscription windows, broken lines."""
import json

import pytest
from _stream_json import TOOL_RESULT_LIMIT, TRUNCATED_MARKER, LineSplitter, parse_line
from helpers import REPO

STREAM = (REPO / "tests" / "data" / "stream-run.jsonl").read_text(encoding="utf-8")


def parse(value):
    return parse_line(json.dumps(value))


def test_split_lines_are_joined_and_the_tail_waits_for_flush():
    splitter = LineSplitter()

    assert splitter.push('{"a":1}\n{"b"') == ['{"a":1}']
    assert splitter.push(':2}\r\n\n{"c":3}') == ['{"b":2}']
    assert splitter.flush() == ['{"c":3}']
    assert splitter.flush() == []


def test_a_stream_fed_in_small_chunks():
    splitter = LineSplitter()
    lines = [line for start in range(0, len(STREAM), 7) for line in splitter.push(STREAM[start:start + 7])]
    found = [item for line in lines + splitter.flush() for item in parse_line(line)]

    assert [item["kind"] for item in found if item["type"] == "event"] == [
        "system", "text", "tool_use", "tool_result", "result"]
    assert {item["message_id"] for item in found if item["type"] == "usage"} == {"msg_1"}
    assert [item["outcome"] for item in found if item["type"] == "outcome"] == ["result"]
    limits = next(item for item in found if item["type"] == "subscription_limits")
    assert (limits["five_hour"]["utilization"], limits["seven_day"]) == (0.1, None)


def test_subagent_events_keep_the_parent_and_long_results_are_cut():
    [event] = parse({"type": "user", "parent_tool_use_id": "tu_parent", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "tu_2", "is_error": True, "content": "x" * (TOOL_RESULT_LIMIT + 10)}]}})

    assert (event["parent_tool_use_id"], event["payload"]["is_error"]) == ("tu_parent", True)
    assert event["payload"]["content"] == "x" * TOOL_RESULT_LIMIT + TRUNCATED_MARKER


def test_usage_limit_error_is_its_own_outcome():
    found = parse({"type": "result", "subtype": "success", "is_error": True, "result": "Claude usage limit reached"})

    assert found[-1] == {"type": "outcome", "outcome": "rate_limited", "message": "Claude usage limit reached"}


def test_single_window_form():
    [limits] = parse({"type": "rate_limit_event", "rate_limit_info": {
        "rateLimitType": "seven_day", "utilization": 0.5, "resetsAt": 1798300000}})

    assert (limits["five_hour"], limits["seven_day"]["status"]) == (None, "unknown")


@pytest.mark.parametrize("raw", [
    "not json", "[1, 2]", "null", "[" * 100_000,
    '{"type": "assistant", "message": 5}',
    '{"type": "assistant", "message": {"content": "text"}}',
    '{"type": "result", "num_turns": Infinity, "duration_ms": NaN}',
    '{"type": "rate_limit_event", "rate_limit_info": {"rateLimitType": "five_hour", "utilization": 1, "resetsAt": 1e30}}',
], ids=["text", "list", "null", "deep", "message-number", "content-string", "not-finite", "far-future"])
def test_broken_lines_do_not_raise(raw):
    assert isinstance(parse_line(raw), list)
