"""Claude Code payload helpers shared by the adapter scripts (normalize, transcript, output-hygiene, ...).

Everything that knows what a Claude Code hook payload or transcript looks like lives in this directory, never in
``skills/qa-feature-flow/scripts``. See docs/event-schema.md for the neutral side.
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


def scripts_dir() -> Path:
    return plugin_root() / "skills" / "qa-feature-flow" / "scripts"


def use_scripts_on_path() -> None:
    """Make ``import _config`` / ``import _common`` (the skill's scripts) work from adapter code."""
    d = str(scripts_dir())
    if d not in sys.path:
        sys.path.insert(0, d)


FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def iso(t: str) -> int:
    return calendar.timegm(time.strptime(t[:19], "%Y-%m-%dT%H:%M:%S"))


def state_home() -> Path:
    return Path(os.environ.get("QA_FEATURE_FLOW_HOME", str(Path.home() / ".qa-feature-flow"))) / "claude-adapter"


def old_python_answer(session_id: str | None) -> int:
    """A hook inside a feature-flow project on Python < 3.11 (scripts/_pyguard.py): say so on stderr and exit 1 (a
    non-blocking error Claude Code shows to the human) once per session, then exit 0 quietly. The SessionStart hook
    (``normalize.py session-id``) puts the same text into the model's context. Call it only when ``_pyguard.ok()`` is
    False and the payload belongs to a feature-flow project."""
    import _pyguard
    mark = state_home() / "old-python" / (re.sub(r"[^A-Za-z0-9_.-]", "_", session_id or "") or "nosession")
    if session_id and mark.exists():
        return 0
    print(_pyguard.message() + " — the qa-feature-flow gates are OFF until then.", file=sys.stderr)
    if session_id:
        try:
            mark.parent.mkdir(parents=True, exist_ok=True)
            mark.touch()
        except OSError:
            pass
    return 1


# -- tools -------------------------------------------------------------------------------------------------------

def tool_object(name: str, inp: dict | None, resp=None, error=None) -> dict:
    """Claude Code tool call -> the normalized ``tool`` object (docs/event-schema.md)."""
    inp = inp if isinstance(inp, dict) else {}
    t: dict = {"name": name}
    if name == "Read":
        t.update(kind="read", input={"path": inp.get("file_path", ""), **_keep(inp, "offset", "limit")})
    elif name == "Write":
        t.update(kind="write", input={"path": inp.get("file_path", ""), "content": inp.get("content", "")})
    elif name == "Edit":
        t.update(kind="edit", input={"path": inp.get("file_path", ""), "content": inp.get("new_string", ""),
                                     "old": inp.get("old_string", "")})
    elif name == "MultiEdit":
        edits = [e for e in inp.get("edits") or [] if isinstance(e, dict)]
        t.update(kind="edit", input={"path": inp.get("file_path", ""),
                                     "content": "".join(e.get("new_string", "") for e in edits),
                                     "old": "".join(e.get("old_string", "") for e in edits)})
    elif name == "NotebookEdit":
        t.update(kind="edit", input={"path": inp.get("notebook_path", ""), "content": inp.get("new_source", "")})
    elif name == "Bash":
        t.update(kind="shell", input={"command": inp.get("command", ""), **_keep(inp, "description")})
    elif name == "Grep":
        t.update(kind="search", input={"pattern": inp.get("pattern", ""), "path": inp.get("path", ""), "content": True})
    elif name == "Glob":
        t.update(kind="search", input={"pattern": inp.get("pattern", ""), "path": inp.get("path", ""), "content": False})
    elif name in ("Agent", "Task"):
        t.update(kind="spawn", input={"role": inp.get("subagent_type") or "general-purpose",
                                      "prompt": inp.get("prompt", ""), "description": inp.get("description", ""),
                                      **_keep(inp, "model")})
    elif name == "AskUserQuestion":
        qs = [q for q in inp.get("questions") or [] if isinstance(q, dict)]
        ans = resp.get("answers") if isinstance(resp, dict) else None
        d = {"question": " | ".join(q.get("question", "") for q in qs),
             "options": [o.get("label", "") for q in qs for o in (q.get("options") or []) if isinstance(o, dict)]}
        if ans is not None:
            d["answers"] = ans
        t.update(kind="ask_human", input=d)
    elif name.endswith("wrap_up") and inp.get("ask") and inp.get("actions"):
        t.update(kind="gate", input={"ask": inp["ask"], "options": [a for a in inp["actions"] if isinstance(a, dict)]})
    elif name in ("WebFetch", "WebSearch"):
        t.update(kind="web", input={k: v for k, v in (("url", inp.get("url")), ("query", inp.get("query"))) if v is not None})
    elif name.startswith("mcp__"):
        t.update(kind="mcp", input=inp)
    else:
        t.update(kind="other", input=inp)
    if resp is not None:
        t["output"] = spawn_output(resp) if t["kind"] == "spawn" and isinstance(resp, dict) else resp
    if error:
        t["error"] = error if isinstance(error, str) else json.dumps(error, ensure_ascii=False)
    return t


def _keep(d: dict, *keys: str) -> dict:
    return {k: d[k] for k in keys if d.get(k) not in (None, "")}


def spawn_output(resp: dict) -> dict:
    out = {"agent_id": resp.get("agentId"), "model": resp.get("resolvedModel"), "background": resp.get("isAsync"),
           "tokens": resp.get("totalTokens"), "calls": resp.get("totalToolUseCount"), "ms": resp.get("totalDurationMs")}
    return {k: v for k, v in out.items() if v is not None}


# -- transcripts -------------------------------------------------------------------------------------------------

def scan(path: str | None, state: dict, ts: str | None = None) -> tuple[int | None, list[dict]]:
    """Read a main transcript from the last offset in ``state``: (peak context of the turn, new compactions).

    ``state`` is mutated (``tx_off``, ``compacts``). Peak context = max of input + cache tokens over assistant
    records outside side chains. A compaction is a ``compact_boundary`` system record not seen before.
    """
    if not path or not os.path.isfile(path):
        return None, []
    off = state.get("tx_off", 0)
    if off > os.path.getsize(path):
        off = 0
    with open(path, "rb") as f:
        f.seek(off)
        data = f.read()
    end = data.rfind(b"\n") + 1
    seen = set(state.get("compacts") or [])
    peak, comps = 0, []
    for line in data[:end].splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("type") == "assistant" and not r.get("isSidechain"):
            u = (r.get("message") or {}).get("usage") or {}
            peak = max(peak, sum(int(u.get(k) or 0) for k in FIELDS[:3]))
        elif r.get("type") == "system" and r.get("subtype") == "compact_boundary" and r.get("uuid") not in seen:
            cm = r.get("compactMetadata") or {}
            seen.add(r.get("uuid"))
            comps.append({"ts": r.get("timestamp") or ts, "trigger": cm.get("trigger"), "pre": cm.get("preTokens"),
                          "post": cm.get("postTokens")})
    state["compacts"] = sorted(x for x in seen if x)
    state["tx_off"] = off + end
    return (peak or None), comps


def agent_usage(path: str | None) -> dict:
    """Tokens (by requestId), tool calls and duration from a sub-agent transcript: {tokens, calls, ms}."""
    seen, calls, first, last = {}, 0, None, None
    try:
        with open(path or "", encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                t = r.get("timestamp")
                first, last = first or t, t or last
                m = r.get("message") or {}
                if r.get("type") == "assistant" and isinstance(m, dict):
                    if m.get("usage"):
                        seen[r.get("requestId") or m.get("id") or r.get("uuid")] = m["usage"]
                    calls += sum(1 for b in m.get("content") or [] if isinstance(b, dict) and b.get("type") == "tool_use")
    except OSError:
        return {}
    tok = sum(int(u.get(k) or 0) for u in seen.values() for k in FIELDS)
    ms = None
    if first and last:
        try:
            ms = int((iso(last) - iso(first)) * 1000)
        except ValueError:
            pass
    return {k: v for k, v in (("tokens", tok or None), ("calls", calls), ("ms", ms)) if v is not None}
