#!/usr/bin/env python3
"""Claude Code adapter: hook payload -> normalized event -> gate script -> hook answer.

The gate scripts in skills/quality-runner/scripts/ never see a Claude Code payload (docs/event-schema.md). This
program sits between them and the hooks declared in hooks/hooks.json.

Usage:
  normalize.py run [--scan] [--subagent-only] SCRIPT [SCRIPT ARGS...]
      Read one Claude Code hook payload on stdin, translate it to a normalized event, run
      ${CLAUDE_PLUGIN_ROOT}/skills/quality-runner/scripts/SCRIPT with the event on stdin, translate the answer back.
        --scan           (Stop / PostCompact / SessionEnd) also read the main transcript: peak context of the turn and
                         the tokens of its API calls per model go into the event, every new compaction becomes its
                         own `compact` event
        --subagent-only  do nothing unless the payload comes from a sub-agent (skeptic guard: it only acts on one)
  normalize.py pre
      (PreToolUse) The one hook for every pre-action gate (PRE_GATES below): matches the tool name against each
      gate's pattern, searches the config once and runs the applicable gates in parallel. Outside a quality-runner
      project it costs one Python start per tool call instead of one per gate. Any denial -> one deny with all reasons.
  normalize.py event
      Print the normalized event for the payload on stdin (debugging, tests).
  normalize.py session-id
      (SessionStart) Print the session id into the model's context: Claude Code adds a SessionStart hook's stdout to the
      context, and nothing else tells the agent its own id. The method stamps `session=<id>` into gate and Phase 5
      markers (references/markers.md), and the gate hooks match those markers against the hook payload's session id,
      so a guessed id silently disables them. Printed again after a compaction (source "compact"), followed by the
      lines of run/run-reminder.py: the run, an open gate, what to read again. Silent outside a
      quality-runner project and for sub-agent payloads. On Python < 3.12 inside a project it prints the
      "needs Python 3.12+" message instead, so the agent tells the human.

Answer translation:
  script exit 0           -> exit 0, nothing on stdout (a `released` stop gate answers with a systemMessage)
  script exit 2 (violation)
      PreToolUse          -> exit 0 and JSON hookSpecificOutput.permissionDecision = "deny" with the reason
      other events        -> exit 2, reason on stderr (Stop: the reason goes back to the model)
  script exit 3/4/64/1    -> LOUD: message on stderr, exit 1 (a non-blocking error Claude Code shows to the user)

Plugin hooks run in every session. A project without quality-runner.toml is not a quality-runner project: this adapter
exits 0 silently. A project WITH a config but a missing/failing script is an error and says so.

Python < 3.12 (scripts/lib/_pyguard.py): this file and everything it imports parse and run on 3.8+, and the config SEARCH
needs no tomllib, so outside a project the answer is still a silent exit 0. Inside a project the hook reports
"quality-runner needs Python 3.12+ ..." on stderr with exit 1 once per session (_claude.old_python_answer), then 0.

Exit codes: 0 pass or not a quality-runner project · 2 blocking violation (non-PreToolUse events) · 1 error · 64 usage.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _claude  # noqa: E402

_claude.use_scripts_on_path()
import _pyguard  # noqa: E402  (Python < 3.12: _config imports, finds configs, and never loads one; see _pyguard.py)
import _config  # noqa: E402

SCAN_EVENTS = {"Stop", "PostCompact", "SessionEnd"}


def role_name(agent_type: str | None) -> str:
    """`quality-runner:rules-skeptic` (plugin agent) -> `rules-skeptic`."""
    return (agent_type or "").split(":")[-1].strip()


def to_event(payload: dict, ts: str | None = None) -> dict | None:
    """Claude Code hook payload -> normalized event, or None when the event is not one we record."""
    name = payload.get("hook_event_name")
    ts = ts or payload.get("_ts") or _claude.now()
    base: dict = {"schema": 1, "session_id": payload.get("session_id") or "", "cwd": payload.get("cwd") or os.getcwd(), "ts": ts}
    if payload.get("transcript_path"):
        base["transcript_path"] = payload["transcript_path"]
    aid, atype = payload.get("agent_id"), role_name(payload.get("agent_type"))
    if aid or atype:
        base["actor"] = atype or "subagent"
        if aid:
            base["actor_id"] = aid
    else:
        base["actor"] = "main"

    if name == "SessionStart":
        data = {"source": payload.get("source"), "host": payload.get("_host") or socket.gethostname()}
        branch = payload.get("_branch") or _branch(base["cwd"])
        if branch:
            data["branch"] = branch
        return {**base, "kind": "session.start", "data": {key: value for key, value in data.items() if value}}
    if name == "SessionEnd":
        data = {"reason": payload.get("reason")}
        if payload.get("_usage"):
            data["usage"] = payload["_usage"]          # calls after the last turn end (an interrupted turn)
        if payload.get("_tools"):
            data["tool_calls"] = payload["_tools"]
        return {**base, "kind": "session.end", "data": data}
    if name == "UserPromptSubmit":
        return {**base, "kind": "prompt", "text": payload.get("prompt") or ""}
    if name == "Stop":
        event = {**base, "kind": "turn.end", "text": payload.get("last_assistant_message") or "",
              "continuation": bool(payload.get("stop_hook_active"))}
        data = {}
        if isinstance(payload.get("_ctx"), int):
            data["ctx"] = payload["_ctx"]
        if payload.get("_usage"):
            data["usage"] = payload["_usage"]
        if payload.get("_tools"):
            data["tool_calls"] = payload["_tools"]
        if data:
            event["data"] = data
        return event
    if name == "PostCompact":
        compact_meta = payload.get("_compact") or {}
        return {**base, "kind": "compact",
                "data": {"trigger": compact_meta.get("trigger"), "pre": compact_meta.get("preTokens"), "post": compact_meta.get("postTokens")}}
    if name == "SubagentStart":
        if not atype:
            return None
        return {**base, "kind": "actor.start", "actor": atype, "actor_id": aid or payload.get("agent_id")}
    if name == "SubagentStop":
        if not atype:
            return None                      # the compaction agent has no type: it is a `compact`, not a sub-agent
        usage = _claude.agent_usage(payload.get("agent_transcript_path"))
        return {**base, "kind": "actor.end", "actor": atype, "actor_id": aid, "data": usage}
    if name in ("PreToolUse", "PostToolUse", "PostToolUseFailure"):
        tool = _claude.tool_object(payload.get("tool_name") or "", payload.get("tool_input"),
                             payload.get("tool_response") if name == "PostToolUse" else None,
                             payload.get("error") if name == "PostToolUseFailure" else None)
        kind = {"PreToolUse": "tool.before", "PostToolUse": "tool.after", "PostToolUseFailure": "tool.failed"}[name]
        event = {**base, "kind": kind, "tool": tool}
        if payload.get("duration_ms") is not None:
            event["data"] = {"duration_ms": payload["duration_ms"]}
        return event
    return None


def _branch(cwd: str) -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd or None, capture_output=True,
                             text=True, timeout=3)
        return out.stdout.strip() if out.returncode == 0 else None
    except Exception:  # noqa: BLE001
        return None


# -- running a gate ----------------------------------------------------------------------------------------------

def err(msg: str) -> None:
    print(f"quality-runner adapter: {msg}", file=sys.stderr)


def has_quality_runner(cwd: str) -> bool:
    """True when a quality-runner.toml is reachable from cwd (or named by the env var). Not found = not our project."""
    if os.environ.get(_config.ENV_VAR):
        return True                           # an explicitly named config must exist: the script says so loudly
    try:
        _config.find_config(None, cwd)
        return True
    except _config.ConfigError:
        return False


def run_script(script: str, args: list[str], event: dict) -> tuple[int, str, str]:
    path = _claude.script_path(script)
    if not path.is_file():
        return -1, "", f"script {path} does not exist (CLAUDE_PLUGIN_ROOT={os.environ.get('CLAUDE_PLUGIN_ROOT', '-')})"
    completed = subprocess.run([sys.executable, str(path), *args], input=json.dumps(event, ensure_ascii=False),
                       capture_output=True, text=True, timeout=120)
    return completed.returncode, completed.stdout, completed.stderr


def violation_reason(out: str, errtxt: str) -> str:
    try:
        violations = json.loads(out).get("violations") or []
        if violations:
            return "\n".join(str(violation) for violation in violations)
    except ValueError:
        pass
    return errtxt.strip() or "blocked by a quality-runner gate"


def answer(payload_event: str, code: int, out: str, errtxt: str, script: str) -> int:
    """Translate a gate's result into the hook answer."""
    if code == 0:
        try:
            data = json.loads(out)
        except ValueError:
            data = {}
        if isinstance(data, dict) and data.get("status") == "released" and data.get("reason"):
            print(json.dumps({"systemMessage": f"{script}: {data['reason']}"}, ensure_ascii=False))
        return 0
    if code == 2:
        reason = violation_reason(out, errtxt)
        if payload_event == "PreToolUse":
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                     "permissionDecisionReason": reason}}, ensure_ascii=False))
            return 0
        print(reason, file=sys.stderr)
        return 2
    err(f"{script} failed with exit code {code}: {(errtxt or out).strip() or 'no message'}")
    return 1


def record_guard(event: dict | None, gates: list[str], reason: str, tool: str | None = None) -> None:
    """Best effort: a guard's refusal becomes a `guard` row in the run events (docs/event-schema.md `guard.block`).
    A failure here never changes the hook's answer."""
    if not event or not gates:
        return
    guard_event = {key: event[key] for key in ("schema", "session_id", "cwd", "ts", "actor", "actor_id", "transcript_path") if key in event}
    guard_event.update(kind="guard.block", data={"gates": gates, "reason": reason[:400],
                                        **({"tool": tool} if tool else {})})
    try:
        run_script("run-events.py", ["hook"], guard_event)
    except Exception:  # noqa: BLE001
        pass


def cmd_run(argv: list[str]) -> int:
    scan = "--scan" in argv
    sub_only = "--subagent-only" in argv
    rest = [arg for arg in argv if arg not in ("--scan", "--subagent-only")]
    if not rest:
        err("usage: normalize.py run [--scan] [--subagent-only] SCRIPT [ARGS...]")
        return 64
    script, args = rest[0], rest[1:]
    try:
        payload = json.loads(sys.stdin.read())
        assert isinstance(payload, dict)
    except Exception:  # noqa: BLE001
        err("stdin is not a JSON hook payload")
        return 1
    if sub_only and not (payload.get("agent_id") or payload.get("agent_type")):
        return 0
    cwd = payload.get("cwd") or os.getcwd()
    if not has_quality_runner(cwd):
        return 0
    if not _pyguard.ok():
        return _claude.old_python_answer(payload.get("session_id"))
    name = payload.get("hook_event_name") or ""
    events: list[dict] = []
    if scan and name in SCAN_EVENTS:
        sid = payload.get("session_id") or "nosession"
        state_file = _claude.state_home() / f"{sid}.json"
        try:
            state = json.loads(state_file.read_text())
        except Exception:  # noqa: BLE001
            state = {}
        ctx, comps, usage, tools = _claude.scan(payload.get("transcript_path"), state, _claude.now())
        try:
            state_file.parent.mkdir(parents=True, exist_ok=True)
            state_file.write_text(json.dumps(state))
        except OSError:
            pass
        for compaction in comps:
            events.append(to_event({**payload, "hook_event_name": "PostCompact", "_compact":
                                    {"trigger": compaction["trigger"], "preTokens": compaction["pre"], "postTokens": compaction["post"]}},
                                   ts=compaction["ts"]))
        if name == "PostCompact":
            events = events or []                   # the scan produced the compactions; no bare compact event
        else:
            event = to_event({**payload, **({"_ctx": ctx} if ctx else {}), **({"_usage": usage} if usage else {}),
                           **({"_tools": tools} if tools else {})})
            if event:
                events.append(event)
    else:
        event = to_event(payload)
        if event:
            events.append(event)
    final = 0
    for event in events:
        code, out, errtxt = run_script(script, args, event)
        if code == -1:
            err(errtxt)
            return 1
        hook_code = answer(name, code, out, errtxt, script)
        if code == 2 and script != "run-events.py":
            record_guard(event, [script], violation_reason(out, errtxt), event.get("tool", {}).get("name"))
        final = max(final, hook_code) if hook_code != 2 else 2
        if hook_code == 2 or (name == "PreToolUse" and code == 2):
            break
    return final


# -- PreToolUse: every pre-action gate behind one hook ------------------------------------------------------------

# (tool-name pattern, sub-agents only, where the program lives, program, args). The patterns are the matchers the
# separate PreToolUse hook entries had; they are full-matched against the tool name, as Claude Code matches them.
# "gate": a skill script fed the normalized event (exit 2 = violation). "adapter": a Claude Code adapter script fed the
# raw payload, which answers a denial itself as hookSpecificOutput JSON with exit 0.
PRE_GATES: list[tuple[str, bool, str, str, list[str]]] = [
    (r"Write|Edit|MultiEdit|NotebookEdit|Bash", False, "gate", "run-events.py", ["hook"]),
    (r".*", False, "gate", "security-guard.py", ["hook"]),
    (r"Write|Edit|MultiEdit|Bash", False, "gate", "gate-wait-hook.py", ["hook"]),
    (r".*", True, "gate", "skeptic-guard.py", ["hook"]),
    (r"Bash|Read|Agent|Task|mcp__.*", False, "gate", "live-executor-guard.py", ["hook"]),
    (r"Agent|Task", False, "adapter", "agent-model-guard.py", ["hook"]),
    (r"Read|Write|Bash|mcp__.*", False, "adapter", "output-hygiene.py", ["pre"]),
]


def pre_gates_for(payload: dict) -> list[tuple[str, str, list[str]]]:
    """The (kind, program, args) of PRE_GATES that apply to this tool call."""
    import re
    tool = payload.get("tool_name") or ""
    sub = bool(payload.get("agent_id") or payload.get("agent_type"))
    return [(kind, prog, args) for pat, sub_only, kind, prog, args in PRE_GATES
            if re.fullmatch(pat, tool) and (sub or not sub_only)]


def _run_pre_gate(gate: tuple[str, str, list[str]], payload: dict, event: dict) -> tuple[str | None, str | None]:
    """Run one pre-action gate: (denial reason or None, error or None)."""
    kind, prog, args = gate
    if kind == "gate":
        code, out, errtxt = run_script(prog, args, event)
        if code == 0:
            return None, None
        if code == 2:
            return violation_reason(out, errtxt), None
        msg = errtxt if code == -1 else f"{prog} failed with exit code {code}: {(errtxt or out).strip() or 'no message'}"
        if prog == "security-guard.py":         # fail closed: a broken security guard must not let everything through
            return f"{msg}\nThe security guard could not check this call - fix the error (often the [security] config).", None
        return None, msg
    completed = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / prog), *args],
                       input=json.dumps(payload, ensure_ascii=False), capture_output=True, text=True, timeout=120)
    if completed.returncode != 0:
        return None, f"{prog} failed with exit code {completed.returncode}: {(completed.stderr or completed.stdout).strip() or 'no message'}"
    try:
        hook_output = (json.loads(completed.stdout) if completed.stdout.strip() else {}).get("hookSpecificOutput") or {}
    except (ValueError, AttributeError):
        return None, f"{prog} printed something that is not a hook answer: {completed.stdout.strip()[:200]}"
    if hook_output.get("permissionDecision") == "deny":
        return hook_output.get("permissionDecisionReason") or f"blocked by {prog}", None
    return None, None


def cmd_pre() -> int:
    """One PreToolUse hook for every pre-action gate (PRE_GATES).

    Separate hook entries cost one Python start each on every matching tool call, in every project where the plugin
    is enabled. Here the tool name is matched and the config searched once; outside a quality-runner project that is the
    whole cost. Inside one, the applicable gates run in parallel (as separate hooks would) and every one of them runs:
    a denial from one does not skip the others (run-events.py still records the call). Any denial -> one
    hookSpecificOutput deny with every reason; a failing gate is reported on stderr, and when nothing denies it makes
    the hook exit 1 (a non-blocking error Claude Code shows to the user). A failing security-guard.py denies instead.
    """
    try:
        payload = json.loads(sys.stdin.read())
        assert isinstance(payload, dict)
    except Exception:  # noqa: BLE001
        err("stdin is not a JSON hook payload")
        return 1
    gates = pre_gates_for(payload)
    if not gates:
        return 0
    cwd = payload.get("cwd") or os.getcwd()
    if not has_quality_runner(cwd):
        return 0
    if not _pyguard.ok():
        return _claude.old_python_answer(payload.get("session_id"))
    event = to_event(payload)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=len(gates)) as pool:
        results = list(pool.map(lambda gate: _run_pre_gate(gate, payload, event), gates))
    reasons = [reason for reason, _ in results if reason]
    errors = [error for _, error in results if error]
    for error in errors:
        err(error)
    if reasons:
        record_guard(event, [gate[1] for gate, (reason, _) in zip(gates, results, strict=False) if reason], "\n\n".join(reasons),
                     payload.get("tool_name"))
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": "\n\n".join(reasons)}},
                         ensure_ascii=False))
        return 0
    return 1 if errors else 0


def compaction_reminder(session_id: str, cwd: str) -> list[str]:
    """The lines of run-reminder.py, or none: a reminder must never break a session start."""
    try:
        done = subprocess.run([sys.executable, str(_claude.script_path("run-reminder.py")), "--session", session_id],
                              cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
        return [str(line) for line in json.loads(done.stdout)["lines"]] if done.returncode == 0 else []
    except Exception:  # noqa: BLE001
        return []


def cmd_session_id() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        err("stdin is not a JSON hook payload")
        return 1
    sid, cwd = payload.get("session_id") or "", payload.get("cwd") or os.getcwd()
    if payload.get("agent_id") or not has_quality_runner(cwd):
        return 0
    if not _pyguard.ok():
        print(f"{_pyguard.message()}.\n"
              f"Tell the human this first, before any quality-runner work: until `python3` is 3.12+, the quality-runner "
              f"gate hooks are OFF and its scripts exit 3.")
        return 0
    if not sid:
        return 0
    print(f"[quality-runner] session id: {sid}\n"
          f"Write it as {{session}} / <id> in the run journal markers (GATE-OPEN, GATE-CLOSED, P5-PLAN, P5-CARD, "
          f"P5-CLOSED, P5-ABORTED, [P<N>][resume]) and pass it as --session to the gate scripts; the hooks match the "
          f"markers against this id.")
    if payload.get("source") == "compact":
        for line in compaction_reminder(sid, cwd):
            print(line)
    return 0


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 64
    if argv[0] == "event":
        try:
            payload = json.loads(sys.stdin.read())
        except ValueError:
            err("stdin is not a JSON hook payload")
            return 1
        print(json.dumps(to_event(payload), ensure_ascii=False, indent=1))
        return 0
    if argv[0] == "run":
        return cmd_run(argv[1:])
    if argv[0] == "session-id":
        return cmd_session_id()
    if argv[0] == "pre":
        return cmd_pre()
    err(f"unknown command {argv[0]!r}; see --help")
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
