"""Claude Code payload helpers shared by the adapter scripts (normalize, transcript, output-hygiene, ...).

Everything that knows what a Claude Code hook payload or transcript looks like lives in this directory, never in
``skills/quality-runner/scripts``. See docs/event-schema.md for the neutral side.
"""
from __future__ import annotations

import calendar
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def plugin_root() -> Path:
    """The plugin directory: $CLAUDE_PLUGIN_ROOT when Claude Code runs the hook, else this checkout."""
    env = os.environ.get("CLAUDE_PLUGIN_ROOT")
    return Path(env) if env else REPO


COMMAND_DIRS = ("run", "guards", "checks", "cases", "automation")  # scripts/<group>/<name>.py; shared modules in scripts/lib


def scripts_dir() -> Path:
    return plugin_root() / "skills" / "quality-runner" / "scripts"


def script_path(name: str) -> Path:
    """A package script by file name (`run-events.py`) or by group path (`run/run-events.py`)."""
    root = scripts_dir()
    if "/" in name:
        return root / name
    for group in COMMAND_DIRS:
        if (root / group / name).is_file():
            return root / group / name
    return root / name


def use_scripts_on_path() -> None:
    """Make ``import _config`` / ``import _common`` (the skill's shared modules, scripts/lib) work from adapter code."""
    lib_dir = str(scripts_dir() / "lib")
    if lib_dir not in sys.path:
        sys.path.insert(0, lib_dir)


FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
# Usage per model in the neutral events (docs/event-schema.md): {model: {in, out, cw, cr}}.
SHORT = {"input_tokens": "in", "output_tokens": "out", "cache_creation_input_tokens": "cw",
         "cache_read_input_tokens": "cr"}


def usage_by_model(per_request: dict) -> dict:
    """{request: (model, usage)} -> {model: {in, out, cw, cr}}. Synthetic records (no model, zero usage) are dropped."""
    out: dict = {}
    for model, usage in per_request.values():
        row = {SHORT[key]: int(usage.get(key) or 0) for key in FIELDS}
        if not any(row.values()) or not model or model.startswith("<"):
            continue
        acc = out.setdefault(model, {"in": 0, "out": 0, "cw": 0, "cr": 0})
        for key, value in row.items():
            acc[key] += value
    return out


# A tool result whose call never ran: a PreToolUse hook blocked it, or permission was refused or declined.
BLOCKED = ("PreToolUse:", "Claude requested permission", "The user doesn't want to proceed",
           "Permission for this tool use was denied")


def _result_text(block: dict) -> str:
    content = block.get("content")
    return content if isinstance(content, str) else " ".join(part.get("text", "") for part in content or [] if isinstance(part, dict))


class ToolCounter:
    """Tool calls of a transcript into a `_tools` tally: name (+ the shell program), outcome, duration from the
    tool_use record to its tool_result record. ``pending`` (tool_use id -> [key, ts]) may be kept between scans."""

    def __init__(self, pending: dict | None = None):
        use_scripts_on_path()
        import _tools
        self.tools_lib = _tools
        self.tally: dict = {}
        self.pending = dict(pending or {})

    def feed(self, record: dict) -> None:
        message = record.get("message") or {}
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            return
        ts = record.get("timestamp")
        for block in content:
            if not isinstance(block, dict):
                continue
            if record.get("type") == "assistant" and block.get("type") == "tool_use" and block.get("id"):
                inp = block.get("input") if isinstance(block.get("input"), dict) else {}
                name = str(block.get("name") or "?")
                self.pending[block["id"]] = [self.tools_lib.key_of(name, inp.get("command") if name == "Bash" else None), ts]
            elif record.get("type") == "user" and block.get("type") == "tool_result" and block.get("tool_use_id") in self.pending:
                key, started = self.pending.pop(block["tool_use_id"])
                err = bool(block.get("is_error"))
                denied = err and _result_text(block).lstrip().startswith(BLOCKED)
                elapsed_ms = None
                if started and ts:
                    try:
                        elapsed_ms = iso_ms(ts) - iso_ms(started)
                    except ValueError:
                        elapsed_ms = None
                self.tools_lib.add(self.tally, key, error=err, denied=denied, elapsed_ms=None if denied else elapsed_ms)


def request_key(record: dict) -> str | None:
    message = record.get("message") or {}
    return record.get("requestId") or message.get("id") or record.get("uuid")


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def iso(stamp: str) -> int:
    return calendar.timegm(time.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S"))


def iso_ms(stamp: str) -> int:
    """Milliseconds since the epoch of `2026-12-14T10:00:01.250Z` (transcript timestamps carry milliseconds)."""
    match = re.match(r".{19}\.(\d+)", stamp)
    return iso(stamp) * 1000 + (int((match.group(1) + "00")[:3]) if match else 0)


def state_home() -> Path:
    use_scripts_on_path()
    import _paths
    return _paths.state("claude-adapter")


def old_python_answer(session_id: str | None) -> int:
    """A hook inside a quality-runner project on Python < 3.12 (scripts/lib/_pyguard.py): say so on stderr and exit 1 (a
    non-blocking error Claude Code shows to the human) once per session, then exit 0 quietly. The SessionStart hook
    (``normalize.py session-id``) puts the same text into the model's context. Call it only when ``_pyguard.ok()`` is
    False and the payload belongs to a quality-runner project."""
    import _pyguard
    mark = state_home() / "old-python" / (re.sub(r"[^A-Za-z0-9_.-]", "_", session_id or "") or "nosession")
    if session_id and mark.exists():
        return 0
    print(_pyguard.message() + " — the quality-runner gates are OFF until then.", file=sys.stderr)
    if session_id:
        try:
            mark.parent.mkdir(parents=True, exist_ok=True)
            mark.touch()
        except OSError:
            pass
    return 1


# The gate question of a run started from the web app (ask_owner_mcp.py, under the server name quality_runner).
ASK_OWNER = "mcp__quality_runner__ask_owner"


# -- tools -------------------------------------------------------------------------------------------------------

def tool_object(name: str, inp: dict | None, resp=None, error=None) -> dict:
    """Claude Code tool call -> the normalized ``tool`` object (docs/event-schema.md)."""
    inp = inp if isinstance(inp, dict) else {}
    tool: dict = {"name": name}
    if name == "Read":
        tool.update(kind="read", input={"path": inp.get("file_path", ""), **_keep(inp, "offset", "limit")})
    elif name == "Write":
        tool.update(kind="write", input={"path": inp.get("file_path", ""), "content": inp.get("content", "")})
    elif name == "Edit":
        tool.update(kind="edit", input={"path": inp.get("file_path", ""), "content": inp.get("new_string", ""),
                                     "old": inp.get("old_string", "")})
    elif name == "MultiEdit":
        edits = [edit for edit in inp.get("edits") or [] if isinstance(edit, dict)]
        tool.update(kind="edit", input={"path": inp.get("file_path", ""),
                                     "content": "".join(edit.get("new_string", "") for edit in edits),
                                     "old": "".join(edit.get("old_string", "") for edit in edits)})
    elif name == "NotebookEdit":
        tool.update(kind="edit", input={"path": inp.get("notebook_path", ""), "content": inp.get("new_source", "")})
    elif name == "Bash":
        tool.update(kind="shell", input={"command": inp.get("command", ""), **_keep(inp, "description")})
    elif name == "Grep":
        tool.update(kind="search", input={"pattern": inp.get("pattern", ""), "path": inp.get("path", ""), "content": True})
    elif name == "Glob":
        tool.update(kind="search", input={"pattern": inp.get("pattern", ""), "path": inp.get("path", ""), "content": False})
    elif name in ("Agent", "Task"):
        tool.update(kind="spawn", input={"role": inp.get("subagent_type") or "general-purpose",
                                      "prompt": inp.get("prompt", ""), "description": inp.get("description", ""),
                                      **_keep(inp, "model", "effort")})
    elif name == "AskUserQuestion":
        questions = [question for question in inp.get("questions") or [] if isinstance(question, dict)]
        ans = resp.get("answers") if isinstance(resp, dict) else None
        answer_data = {"question": " | ".join(question.get("question", "") for question in questions),
             "options": [option.get("label", "") for question in questions for option in (question.get("options") or []) if isinstance(option, dict)]}
        if ans is not None:
            answer_data["answers"] = ans
        tool.update(kind="ask_human", input=answer_data)
    elif name.endswith("wrap_up") and inp.get("ask") and inp.get("actions"):
        tool.update(kind="gate", input={"ask": inp["ask"], "options": [action for action in inp["actions"] if isinstance(action, dict)]})
    elif name == ASK_OWNER and inp.get("question") and inp.get("options"):
        tool.update(kind="gate", input={"ask": inp["question"], "options": inp["options"]})
    elif name in ("WebFetch", "WebSearch"):
        tool.update(kind="web", input={key: value for key, value in (("url", inp.get("url")), ("query", inp.get("query"))) if value is not None})
    elif name.startswith("mcp__"):
        tool.update(kind="mcp", input=inp)
    else:
        tool.update(kind="other", input=inp)
    if resp is not None:
        tool["output"] = spawn_output(resp) if tool["kind"] == "spawn" and isinstance(resp, dict) else resp
    if error:
        tool["error"] = error if isinstance(error, str) else json.dumps(error, ensure_ascii=False)
    return tool


def _keep(source: dict, *keys: str) -> dict:
    return {key: source[key] for key in keys if source.get(key) not in (None, "")}


def spawn_output(resp: dict) -> dict:
    out = {"agent_id": resp.get("agentId"), "model": resp.get("resolvedModel"), "background": resp.get("isAsync"),
           "tokens": resp.get("totalTokens"), "calls": resp.get("totalToolUseCount"), "ms": resp.get("totalDurationMs")}
    return {key: value for key, value in out.items() if value is not None}


# -- transcripts -------------------------------------------------------------------------------------------------

def scan(path: str | None, state: dict, ts: str | None = None) -> tuple[int | None, list[dict], dict, dict]:
    """Read a main transcript from the last offset in ``state``: (peak context of the turn, new compactions, usage,
    tool calls - a `_tools` tally of the main session since the last scan; a call still open is kept in ``state``).

    ``state`` is mutated (``tx_off``, ``compacts``). Peak context = max of input + cache tokens over assistant
    records outside side chains. A compaction is a ``compact_boundary`` system record not seen before. Usage = the
    tokens of the main session's API calls since the last scan, per model (one call is written as several records
    with one request id: the last record of a request counts; a request is never split across two scans, because a
    scan runs at the end of a turn).
    """
    if not path or not os.path.isfile(path):
        return None, [], {}, {}
    off = state.get("tx_off", 0)
    if off > os.path.getsize(path):
        off = 0
    with open(path, "rb") as handle:
        handle.seek(off)
        data = handle.read()
    end = data.rfind(b"\n") + 1
    seen = set(state.get("compacts") or [])
    peak, comps, reqs = 0, [], {}
    tools = ToolCounter(state.get("tc_pending"))
    for line in data[:end].splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not record.get("isSidechain"):
            tools.feed(record)
        if record.get("type") == "assistant" and not record.get("isSidechain"):
            message = record.get("message") or {}
            usage = message.get("usage") or {}
            peak = max(peak, sum(int(usage.get(field) or 0) for field in FIELDS[:3]))
            if usage:
                reqs[request_key(record)] = (message.get("model"), usage)
        elif record.get("type") == "system" and record.get("subtype") == "compact_boundary" and record.get("uuid") not in seen:
            compact_meta = record.get("compactMetadata") or {}
            seen.add(record.get("uuid"))
            comps.append({"ts": record.get("timestamp") or ts, "trigger": compact_meta.get("trigger"), "pre": compact_meta.get("preTokens"),
                          "post": compact_meta.get("postTokens")})
    state["compacts"] = sorted(uuid for uuid in seen if uuid)
    state["tx_off"] = off + end
    state["tc_pending"] = tools.pending
    return (peak or None), comps, usage_by_model(reqs), tools.tally


def agent_usage(path: str | None) -> dict:
    """Tokens (by requestId), tool calls and duration from a sub-agent transcript: {tokens, usage, calls, ms,
    tool_calls} (tool_calls: a `_tools` tally of the whole transcript, cumulative like usage).

    ``usage`` is per model ({model: {in, out, cw, cr}}) over the WHOLE transcript: a sub-agent resumed several times
    reports its cumulative usage at each end, so a reader keeps the last one, it does not add them up."""
    seen, calls, first, last = {}, 0, None, None
    tools = ToolCounter()
    try:
        with open(path or "", encoding="utf-8") as handle:
            for line in handle:
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                stamp = record.get("timestamp")
                first, last = first or stamp, stamp or last
                tools.feed(record)
                message = record.get("message") or {}
                if record.get("type") == "assistant" and isinstance(message, dict):
                    if message.get("usage"):
                        seen[request_key(record)] = (message.get("model"), message["usage"])
                    calls += sum(1 for block in message.get("content") or [] if isinstance(block, dict) and block.get("type") == "tool_use")
    except OSError:
        return {}
    tok = sum(int(usage.get(key) or 0) for _, usage in seen.values() for key in FIELDS)
    elapsed_ms = None
    if first and last:
        try:
            elapsed_ms = int((iso(last) - iso(first)) * 1000)
        except ValueError:
            pass
    return {key: value for key, value in (("tokens", tok or None), ("usage", usage_by_model(seen) or None), ("calls", calls),
                              ("ms", elapsed_ms), ("tool_calls", tools.tally or None)) if value is not None}
