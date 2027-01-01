"""The ``ask_owner`` tool: its MCP server, and the gate that a call leaves in the run's event file."""
import json
import subprocess
import sys
from pathlib import Path

from _claude import ASK_OWNER, tool_object

SERVER = str(Path(__file__).resolve().parents[2] / "adapters" / "claude-code" / "ask_owner_mcp.py")
ASKED = {"question": "Is the scope right?", "options": ["Yes", "No, change it"]}


def talk(*messages):
    lines = "".join(json.dumps(message) + "\n" for message in messages)
    done = subprocess.run([sys.executable, SERVER], input="not json\n" + lines, capture_output=True, text=True,
                          timeout=30, check=True)
    return [json.loads(line) for line in done.stdout.splitlines()]


def request(number, method, **params):
    return {"jsonrpc": "2.0", "id": number, "method": method, "params": params}


def test_the_server_offers_one_tool():
    started, listed, unknown = talk(request(1, "initialize", protocolVersion="2025-06-18"),
                                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                                    request(2, "tools/list"), request(3, "resources/list"))

    assert started["result"]["protocolVersion"] == "2025-06-18"
    assert [tool["name"] for tool in listed["result"]["tools"]] == ["ask_owner"]
    assert unknown["error"]["code"] == -32601


def test_a_call_needs_a_question_and_answers():
    good, bad = talk(request(1, "tools/call", name="ask_owner", arguments=ASKED),
                     request(2, "tools/call", name="ask_owner", arguments={"question": "Right?", "options": []}))

    assert good["result"]["isError"] is False and bad["result"]["isError"] is True


def test_a_call_is_recorded_as_a_gate(recorder):
    recorder.write_journal()
    tool = tool_object(ASK_OWNER, ASKED)

    recorder.tool_after(tool["kind"], ASK_OWNER, tool["input"])
    recorder.send("prompt", text="No, change it")

    gate, reply = recorder.rows()[-2:]
    assert (gate["ev"], gate["ask"], gate["options"]) == ("gate", ASKED["question"], ASKED["options"])
    assert (reply["kind"], reply["label"]) == ("click", "No, change it")
