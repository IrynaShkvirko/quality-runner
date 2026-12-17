#!/usr/bin/env python3
"""Rebuild run events from Claude Code transcripts, and check a recorded event file against them.

Hooks record the events of a run at the moment they happen (skills/quality-runner/scripts/run/run-events.py). A
transcript is the other, complete record of the same session: local to the machine and kept for a limited time
(Claude Code's ``cleanupPeriodDays``). This tool turns a transcript back into the hook payloads Claude Code would
have sent, converts them with normalize.py and runs them through the same run-events handlers, so the events come
out in the same shape (``src: transcript``).

Usage:
  transcript.py extract {session|transcript.jsonl} [-o FILE | --into JOURNAL.md]
      Replay one session. No option: JSONL on stdout. ``-o FILE``: write it to FILE (never a ``*.events.jsonl``).
      ``--into JOURNAL.md``: append to ``<journal>.events.jsonl`` only the part of the session that belongs to this
      journal and only rows not there yet (idempotent). Replay rows (``src: transcript``) replace the hook's rows up
      to the replay moment when ``run-events.py show`` reads the file; the hook's commits the replay did not find
      and its session/end rows stay.
      ``session`` is a session id or a prefix; the transcript is looked for under ~/.claude/projects/*/
      (override: $QA_CLAUDE_PROJECTS).
  transcript.py diff FILE.events.jsonl {session|transcript.jsonl}
      Count agents launched, compactions, human messages, gates and channel calls straight from the transcript and
      compare with the event file. Exit 2 on any mismatch (a row explained by a turn that has not ended yet is
      reported separately and does not count).

  transcript.py context {session|transcript.jsonl} [--budget N]
      The context meter for Phase 5 batch boundaries (`guards.context_meter`): the main session's current context
      (input + cache tokens of its last API call), its peak since the last compaction, and the compactions so far.
      With --budget (default `guards.context_budget` when a config is found): exit 2 when the current context is
      over it - close the card batch and continue in a fresh session.

Exit codes: 0 ok / no mismatch · 2 diff found a mismatch · 3 config missing or invalid · 4 transcript or input
missing · 64 usage error · 1 unexpected error.
"""
from __future__ import annotations

import glob
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _claude  # noqa: E402
import normalize  # noqa: E402

_claude.use_scripts_on_path()
import _common  # noqa: E402
import _config  # noqa: E402
from _common import EXIT_OK, EXIT_VIOLATION, InputError, UsageError  # noqa: E402

GATE = "transcript"
FIELDS = _claude.FIELDS


def projects_dir() -> str:
    return os.environ.get("QA_CLAUDE_PROJECTS") or os.path.expanduser("~/.claude/projects")


# A tool result the PreToolUse hook blocked, or that did not get permission, never ran: no Post event exists for it.
BLOCKED = _claude.BLOCKED
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
# Built-in slash commands run locally: UserPromptSubmit does not fire for them (skill commands are expanded and do).
BUILTIN = {"compact", "clear", "resume", "model", "cost", "config", "context", "exit", "help", "status",
           "memory", "permissions", "hooks", "mcp", "login", "logout", "doctor", "init", "fast", "effort",
           "agents", "add-dir", "rename", "export", "usage", "plugin", "rewind", "statusline", "terminal-setup"}
COMMIT = re.compile(r"^\[([^\]\s]+)(?: \([^)]*\))? ([0-9a-f]{7,40})\] (.+)$", re.M)
COMMIT_MSG = re.compile(r"(?:--commit|\s-m)\s+([\"'])(.+?)(?:\1|\n)", re.S)


# -- finding and reading transcripts --------------------------------------------------------------------------------

def load(path: str) -> list[dict]:
    out = []
    with open(path, encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def transcript_files(arg: str):
    """(session id, main transcript, [sub-agent transcripts]); main is None when nothing is found."""
    if arg.endswith(".jsonl") and os.path.isfile(arg):
        mains = [arg]
    else:
        mains = glob.glob(os.path.join(projects_dir(), "*", f"{arg}*.jsonl"))
    if not mains:
        return None, None, []
    main = max(mains, key=os.path.getsize)               # copies after a move into a worktree: the fullest wins
    subs: dict = {}
    for main_file in mains:
        for sub_file in glob.glob(os.path.join(main_file[:-6], "subagents", "agent-*.jsonl")):
            if os.path.getsize(sub_file) >= os.path.getsize(subs.get(os.path.basename(sub_file), sub_file)):
                subs[os.path.basename(sub_file)] = sub_file
    return os.path.basename(main)[:-6], main, sorted(subs.values())


def tag(text: str, name: str):
    match = re.search(rf"<{name}>(.*?)</{name}>", text, re.S)
    return match.group(1).strip() if match else None


def prompt_text(record: dict):
    """The text of the message UserPromptSubmit would fire for, or None. Returned WHOLE, with ``<system-reminder>``
    blocks, as in the hook payload (the run-events classifier strips them itself)."""
    if record.get("isMeta") or record.get("isCompactSummary"):
        return None
    content = (record.get("message") or {}).get("content")
    if isinstance(content, list):
        if any(isinstance(block, dict) and block.get("type") == "tool_result" for block in content):
            return None
        content = "\n".join(block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text")
    if not isinstance(content, str):
        return None
    text = REMINDER.sub("", content).strip()
    # `<bash-input>`: a command the person ran with `!` - the model does not get it as a request, no hook fires.
    if not text or text.startswith(("Base directory for this skill", "<local-command", "Caveat:", "[Request interrupted",
                              "<bash-input", "<bash-stdout", "<bash-stderr")):
        return None
    cmd = tag(text, "command-name")
    if cmd and cmd.lstrip("/") in BUILTIN:
        return None
    return content.strip()


def result_hook(block: dict):
    """The hook Claude Code would have fired for a tool result: PostToolUse, PostToolUseFailure or nothing."""
    if not block.get("is_error"):
        return "PostToolUse"
    content = block.get("content")
    content = content if isinstance(content, str) else " ".join(part.get("text", "") for part in content or [] if isinstance(part, dict))
    return None if content.lstrip().startswith(BLOCKED) else "PostToolUseFailure"


def synth(sid: str, main: str, subs: list[str]):
    """Hook payloads that Claude Code would have sent for this transcript, in time order."""
    out, recs = [], load(main)
    first = next((record for record in recs if record.get("timestamp")), {})
    branch = next((record.get("gitBranch") for record in recs if record.get("gitBranch")), None)
    cwd = next((record.get("cwd") for record in recs if record.get("cwd")), None)
    out.append((first.get("timestamp", ""), 0, {"hook_event_name": "SessionStart", "source": "startup", "cwd": cwd,
                                                "_branch": branch}))
    pending, last_text, ctx, active, reqs, last_ts = {}, "", 0, False, set(), first.get("timestamp", "")
    turn_reqs: dict = {}                    # request -> (model, usage) of the current turn
    for record in recs:
        rec_type, ts = record.get("type"), record.get("timestamp") or last_ts
        last_ts = ts
        if record.get("isSidechain"):
            continue
        message = record.get("message") if isinstance(record.get("message"), dict) else {}
        if rec_type == "assistant":
            usage, key = message.get("usage"), record.get("requestId") or message.get("id")
            if usage and key not in reqs:
                reqs.add(key)
                ctx = max(ctx, sum(int(usage.get(field) or 0) for field in FIELDS[:3]))
            if usage:
                turn_reqs[_claude.request_key(record)] = (message.get("model"), usage)     # the last record of a request counts
            for block in message.get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and block.get("text", "").strip():
                    last_text = block["text"]
                elif block.get("type") == "tool_use":
                    pending[block.get("id")] = (block.get("name"), block.get("input"), ts)
                    active = True
        elif rec_type == "user":
            content = message.get("content")
            if isinstance(content, list) and any(isinstance(block, dict) and block.get("type") == "tool_result" for block in content):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("tool_use_id") in pending:
                        name, inp, started = pending.pop(block["tool_use_id"])
                        hook_name = result_hook(block)
                        if hook_name:
                            tur = record.get("toolUseResult")
                            out.append((ts, 1, {"hook_event_name": hook_name, "tool_name": name, "tool_input": inp,
                                                "tool_response": tur, "error": tur if isinstance(tur, str) else None,
                                                "cwd": cwd, "_t0": (started or ts)[:19] + "Z"}))
                continue
            text = prompt_text(record)
            if text is None:
                continue
            if active or last_text:
                out.append((ts, 0, {"hook_event_name": "Stop", "last_assistant_message": last_text, "_ctx": ctx,
                                    "_usage": _claude.usage_by_model(turn_reqs), "cwd": cwd}))
                turn_reqs = {}
            last_text, ctx, active = "", 0, False
            out.append((ts, 2, {"hook_event_name": "UserPromptSubmit", "prompt": text, "cwd": cwd}))
        elif rec_type == "system" and record.get("subtype") == "compact_boundary":
            out.append((ts, 1, {"hook_event_name": "PostCompact", "_compact": record.get("compactMetadata") or {},
                                "cwd": cwd}))
    if active or last_text or turn_reqs:
        out.append((last_ts, 3, {"hook_event_name": "Stop", "last_assistant_message": last_text, "_ctx": ctx,
                                 "_usage": _claude.usage_by_model(turn_reqs), "cwd": cwd}))
    for sub in subs:
        aid = os.path.basename(sub)[len("agent-"):-len(".jsonl")]
        try:
            meta = json.load(open(sub[:-6] + ".meta.json"))
        except (OSError, ValueError):
            meta = {}
        atype = meta.get("agentType") or "?"
        srecs = load(sub)
        if not srecs:
            continue
        started = next((record.get("timestamp") for record in srecs if record.get("timestamp")), "")
        ended = next((record.get("timestamp") for record in reversed(srecs) if record.get("timestamp")), started)
        out.append((started, 1, {"hook_event_name": "SubagentStart", "agent_id": aid, "agent_type": atype, "cwd": cwd}))
        spend: dict = {}
        for record in srecs:
            message = record.get("message") if isinstance(record.get("message"), dict) else {}
            for block in (message.get("content") or []) if isinstance(message.get("content"), list) else []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    spend[block.get("id")] = (block.get("name"), block.get("input"))
                elif block.get("type") == "tool_result" and block.get("tool_use_id") in spend:
                    name, inp = spend.pop(block["tool_use_id"])
                    hook_name = result_hook(block)
                    if hook_name:
                        out.append((record.get("timestamp") or ended, 1, {"hook_event_name": hook_name, "agent_id": aid,
                                                                   "agent_type": atype, "tool_name": name,
                                                                   "tool_input": inp, "cwd": cwd}))
        out.append((ended, 3, {"hook_event_name": "SubagentStop", "agent_id": aid, "agent_type": atype,
                            "agent_transcript_path": sub, "cwd": cwd}))
    out.sort(key=lambda item: (item[0], item[1]))
    for ts, _, payload in out:
        payload["session_id"], payload["_ts"] = sid, ts[:19] + "Z" if ts else None
        yield payload


# -- the run-events machinery, in process ---------------------------------------------------------------------------

def load_run_events():
    path = _claude.script_path("run-events.py")
    if not path.is_file():
        raise InputError(f"{path} does not exist (CLAUDE_PLUGIN_ROOT={os.environ.get('CLAUDE_PLUGIN_ROOT', '-')})")
    spec = importlib.util.spec_from_file_location("run_events", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run_events"] = mod
    spec.loader.exec_module(mod)
    return mod


def utc(sec: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(sec))


def replay_commits(cmd: str, cwd: str, since: str, until: str, out_text) -> list[tuple[str, str]]:
    """Commits made by a replayed shell call: ALL branches over the call's time window, kept only when the subject
    starts like a message in the command (parallel sessions commit at the same time). If git no longer knows the
    commit (branch deleted, commits squashed at merge) the command output is the second source."""
    low, high = utc(_claude.iso(since) - 2), utc(_claude.iso(until) + 2)
    try:
        out = subprocess.run(["git", "log", "--all", f"--since={low}", f"--until={high}", "-n", "20", "--format=%h%x1f%s"],
                             cwd=cwd if cwd and os.path.isdir(cwd) else None, capture_output=True, text=True,
                             timeout=5).stdout
    except Exception:  # noqa: BLE001
        out = ""
    found = [tuple(line.split("\x1f", 1)) for line in out.splitlines() if "\x1f" in line]
    msgs = [match.group(2).strip()[:40] for match in COMMIT_MSG.finditer(cmd)]
    # `git commit -F - <<'EOF'` - the subject is the first line of the heredoc.
    msgs += [match.group(1).strip()[:40] for match in re.finditer(r"-F\s*-\s*<<-?\s*['\"]?\w+['\"]?\s*\n(.+)", cmd)]
    # `-m "$(cat <<'EOF'` - the default commit style of Claude Code: the subject is the first heredoc line.
    msgs += [match.group(1).strip()[:40] for match in re.finditer(r"\$\(cat\s*<<-?\s*['\"]?\w+['\"]?\s*\n(.+)", cmd)]
    found = [(sha, sbj) for sha, sbj in found if any(sbj.startswith(match) for match in msgs if match)]
    if not found:
        text = out_text.get("stdout") if isinstance(out_text, dict) else (out_text if isinstance(out_text, str) else "")
        cand = [(sha[:9], sbj) for _, sha, sbj in COMMIT.findall(text or "")]
        found = [(sha, sbj) for sha, sbj in cand if any(sbj.startswith(match) for match in msgs if match)]
    return found


def patch_for_replay(re_mod, replayed_at: str) -> None:
    """Make run-events write replay rows into a scratch buffer only: no event-file sync, no cross-worktree pull,
    ``src``/``replayed_at`` on every row, commits found by time window over all branches."""
    orig_emit = re_mod.Session.emit

    def emit(self, event_type, ts=None, **fields):
        fields["src"] = "transcript"
        if event_type == "session":
            fields["replayed_at"] = replayed_at
        orig_emit(self, event_type, ts, **fields)

    re_mod.Session.emit = emit
    re_mod.Session.sync = lambda self: None
    re_mod.pull = lambda *args, **kwargs: 0

    def emit_commits(session, cmd, event, ts):
        if not re.search(r"\bcommit\b", cmd):
            return
        data = event.raw.get("data") or {}
        started = data.get("replay_t0") or ts
        made = replay_commits(cmd, event.cwd or "", started, ts or started,
                              event.tool_output if event.tool_output is not None else event.tool_error)
        for sha, subj in made:                  # the branch is not written in a replay: the session dir may differ
            session.emit("commit", ts, sha=sha, subject=re_mod.redact(subj)[:160])

    re_mod.emit_commits = emit_commits


def replay(cfg, sid: str, main: str, subs: list[str]):
    """Feed the session through the run-events handlers. Returns (events as JSONL text, scratch dir)."""
    re_mod = load_run_events()
    re_mod.configure(cfg)
    tmp = tempfile.mkdtemp(prefix="run-events-")
    re_mod.BUF = tmp
    patch_for_replay(re_mod, _claude.now())
    for payload in synth(sid, main, subs):
        event_data = normalize.to_event(payload, ts=payload["_ts"])
        if event_data is None or event_data["kind"] not in re_mod.HANDLERS:
            continue
        if payload.get("_t0"):
            event_data.setdefault("data", {})["replay_t0"] = payload["_t0"]
        event = _common.Event(event_data)
        session = re_mod.Session(sid)
        try:
            re_mod.HANDLERS[event.kind](session, event, event.ts)
        finally:
            session.close()
    buf = os.path.join(tmp, sid + ".jsonl")
    data = open(buf, encoding="utf-8").read() if os.path.exists(buf) else ""
    return data, re_mod


def row_key(line: str) -> str:
    """Identity of an event row for de-duplication: the row without `replayed_at`. That field is the wall-clock moment
    of THIS replay, so comparing whole lines made a second `extract --into` append every row again as soon as the
    clock had moved on (a replay one second later, let alone a day later)."""
    try:
        data = json.loads(line)
    except ValueError:
        return line
    if isinstance(data, dict):
        data.pop("replayed_at", None)
        return json.dumps(data, sort_keys=True, ensure_ascii=False)
    return line


def window(lines: list[str], name: str) -> list[str]:
    """Replay rows that belong to the journal ``name``: a session that worked on run A and then on run B gives file B
    only the part from the switch (the same rule as the hook's binding). A session bound to none: everything."""
    out, hold, cur = [], [], None
    for line in lines:
        row = json.loads(line)
        if row.get("ev") == "journal":
            cur = os.path.basename(row.get("path") or "")
            if cur == name:
                out += hold + [line]
            hold = []
        elif cur is None or (row.get("ev") == "session" and row.get("rebind")):
            hold.append(line)                  # which run this belongs to is told by the next `journal` row
        elif cur == name:
            out.append(line)
    return out if cur is not None else hold


# -- commands -------------------------------------------------------------------------------------------------------

def cmd_extract(cfg_arg, args) -> int:
    if args.out and args.out.endswith(".events.jsonl"):
        raise UsageError("-o would overwrite a run event file; to append the replay to a run use `--into <journal.md>`")
    start = os.path.dirname(os.path.abspath(args.into)) if args.into else os.getcwd()
    cfg = _config.load(cfg_arg, start)
    if args.into:
        runs = str(cfg.require("qa.runs")).strip("/")
        if not re.search(r"(?:^|/)" + re.escape(runs) + r"/(?!README)[^/\s]+\.md$", args.into.replace(os.sep, "/")):
            raise UsageError(f"--into expects a run journal: {runs}/<run>.md (got {args.into})")
    sid, main, subs = transcript_files(args.session)
    if not main:
        raise InputError(f"{args.session}: no transcript found under {projects_dir()}/*/ - replay is impossible "
                         "(Claude Code removes transcripts after cleanupPeriodDays; they are local to the machine)")
    data, _ = replay(cfg, sid, main, subs)
    if args.into:
        dst = args.into[:-3] + ".events.jsonl"
        have = {row_key(line) for line in open(dst, encoding="utf-8").read().splitlines()} if os.path.exists(dst) else set()
        new = [line for line in window(data.splitlines(), os.path.basename(args.into)) if row_key(line) not in have]
        with open(dst, "a", encoding="utf-8") as handle:
            handle.writelines(line + "\n" for line in new)
        print(f"source: {main} + {len(subs)} sub-agents -> {len(new)} events appended (src: transcript) to {dst}",
              file=sys.stderr)
        _common.emit({"gate": GATE, "status": "pass", "action": "extract", "session": sid, "appended": len(new),
                      "file": dst})
    elif args.out:
        open(args.out, "w", encoding="utf-8").write(data)
        print(f"source: {main} + {len(subs)} sub-agents -> {data.count(chr(10))} events in {args.out}", file=sys.stderr)
        _common.emit({"gate": GATE, "status": "pass", "action": "extract", "session": sid,
                      "events": data.count("\n"), "file": args.out})
    else:
        sys.stdout.write(data)
    return EXIT_OK


def direct_counts(re_mod, main: str, subs: list[str]) -> dict:
    """Counts straight from the transcript, without the event handlers - the independent side of the comparison."""
    counts = {"agents_launched": 0, "subagent_files": len(subs), "compacts": 0, "human_prompts": 0,
         "gates_wrap_up": 0, "ch_main": {}, "ch_sub": {}}

    def errors(recs):
        # Calls that never ran (blocked by a PreToolUse hook, no permission): the live hook does not see them at all;
        # failed ones are seen only as PostToolUseFailure: the channel counts, the agent or gate does not.
        skip, failed = set(), set()
        for record in recs:
            message = record.get("message") if record.get("type") == "user" and isinstance(record.get("message"), dict) else {}
            for block in (message.get("content") or []) if isinstance(message.get("content"), list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error"):
                    text = block.get("content")
                    text = text if isinstance(text, str) else " ".join(part.get("text", "") for part in text or [] if isinstance(part, dict))
                    (skip if text.lstrip().startswith(BLOCKED) else failed).add(block.get("tool_use_id"))
        return skip, failed

    def chans(name, inp):
        return re_mod.channels(name or "", _claude.tool_object(name or "", inp)["kind"], inp or {})

    recs = load(main)
    skip, failed = errors(recs)
    for record in recs:
        if record.get("isSidechain"):
            continue
        message = record.get("message") if isinstance(record.get("message"), dict) else {}
        if record.get("type") == "assistant":
            for block in message.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("id") not in skip:
                    if block.get("name") in ("Agent", "Task") and block.get("id") not in failed:
                        counts["agents_launched"] += 1
                    if block.get("name", "").endswith("wrap_up") and block.get("id") not in failed \
                            and (block.get("input") or {}).get("ask") and (block.get("input") or {}).get("actions"):
                        counts["gates_wrap_up"] += 1
                    for channel in chans(block.get("name", ""), block.get("input")):
                        counts["ch_main"][channel] = counts["ch_main"].get(channel, 0) + 1
        elif record.get("type") == "system" and record.get("subtype") == "compact_boundary":
            counts["compacts"] += 1
        elif record.get("type") == "user":
            text = REMINDER.sub("", prompt_text(record) or "").strip()
            # A person is everything except service blocks; `<pasted_content>` is the person's paste. The brief that
            # another session started this one with is not a person.
            if text and not re.match(r"<(task-notification|cross-session-message|agent-message|side-sessions-event|"
                                  r"ci-monitor-event|scheduled|system|command-name|command-message)|/[\w:.-]+"
                                  r"|(Task|Background) \(from the session that started", text) \
                    and "Another Claude session" not in text:
                counts["human_prompts"] += 1
    for sub in subs:
        srecs = load(sub)
        sskip = errors(srecs)[0]
        for record in srecs:
            message = record.get("message") if isinstance(record.get("message"), dict) else {}
            if record.get("type") == "assistant":
                for block in message.get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("id") not in sskip:
                        for channel in chans(block.get("name", ""), block.get("input")):
                            counts["ch_sub"][channel] = counts["ch_sub"].get(channel, 0) + 1
    return counts


def cmd_diff(cfg_arg, args) -> int:
    path = args.events
    if not os.path.isfile(path):
        raise InputError(f"{path}: event file does not exist")
    cfg = _config.load(cfg_arg, os.path.dirname(os.path.abspath(path)))
    re_mod = load_run_events()
    re_mod.configure(cfg)
    sid, main, subs = transcript_files(args.session)
    if not main:
        raise InputError(f"{args.session}: no transcript found under {projects_dir()}/*/ - the comparison is impossible")
    evs = [event for event in re_mod.read_events(path) if sid.startswith(event["sid"]) or event["sid"].startswith(sid)]
    summary, direct = re_mod.summarize(evs), direct_counts(re_mod, main, subs)
    launched = sum(1 for event in evs if event["ev"] == "agent")
    ended = {event["id"] for event in evs if event["ev"] == "agent-end"}
    rows = [("agents launched (main)", direct["agents_launched"], launched),
            ("sub-agents with a transcript", direct["subagent_files"], len(ended)),
            ("compactions", direct["compacts"], len(summary["compacts"])),
            ("human messages (human+click)", direct["human_prompts"], summary["prompts"]["human"] + summary["prompts"]["click"]),
            ("gates (gate box)", direct["gates_wrap_up"], sum(1 for event in evs if event["ev"] == "gate" and event.get("via") == "gate"))]
    # Channel counts are flushed into the file at the end of a turn (Stop) or of a sub-agent; while a turn runs they sit
    # in the session state on this machine. Measuring mid-turn must not read that as a loss.
    pend = {"main": {}, "sub": {}}
    if not any(event.get("src") == "transcript" for event in evs) and evs and evs[-1]["ev"] != "end":
        try:
            state = json.load(open(os.path.join(re_mod.BUF, sid + ".state"), encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
        for who, cnt in (state.get("counts") or {}).items():
            side = pend["main" if who == "main" else "sub"]
            for channel, count in cnt.items():
                side[channel] = side.get(channel, 0) + count
    for channel in sorted(set(direct["ch_main"]) | set(summary["channels"]["main"])):
        rows.append((f"channel {channel}: main", direct["ch_main"].get(channel, 0), summary["channels"]["main"].get(channel, 0), pend["main"].get(channel, 0)))
    for channel in sorted(set(direct["ch_sub"]) | set(summary["channels"]["subagents"])):
        rows.append((f"channel {channel}: sub-agents", direct["ch_sub"].get(channel, 0), summary["channels"]["subagents"].get(channel, 0),
                     pend["sub"].get(channel, 0)))
    bad = wait = 0
    out_rows = []
    print(f"source: transcript {main} (+{len(subs)} sub-agents), direct count <-> {path} ({len(evs)} events of "
          f"session {sid[:8]})", file=sys.stderr)
    for name, in_transcript, in_events, *rest in rows:
        pending_n = rest[0] if rest else 0
        ok, later = in_transcript == in_events, in_transcript != in_events and pending_n and in_transcript == in_events + pending_n
        bad += not ok and not later
        wait += bool(later)
        status = "ok" if ok else "pending" if later else "mismatch"
        out_rows.append({"row": name, "transcript": in_transcript, "events": in_events, "status": status, **({"pending": pending_n} if later else {})})
        print(f"  {'OK ' if ok else 'WAIT' if later else 'DIFF'} {name:<34} transcript {in_transcript:>5} | events {in_events:>5}"
              + (f" | {pending_n} still in the session state (the turn or sub-agent has not ended; if the session was killed "
                 "this is a loss)" if later else ""), file=sys.stderr)
    print(f"mismatches: {bad}" + (f" | rows explained by an unfinished turn: {wait}" if wait else ""), file=sys.stderr)
    _common.emit({"gate": GATE, "status": "violation" if bad else "pass", "mismatches": bad, "pending": wait,
                  "rows": out_rows, "violations": [f"{out_row['row']}: transcript {out_row['transcript']} != events {out_row['events']}"
                                                    for out_row in out_rows if out_row["status"] == "mismatch"]})
    return EXIT_VIOLATION if bad else EXIT_OK


def cmd_context(cfg_arg, args) -> int:
    sid, main, _ = transcript_files(args.session)
    if not main:
        raise InputError(f"{args.session}: no transcript found under {projects_dir()}/*/")
    cur = peak = 0
    comps = 0
    seen = set()
    for record in load(main):
        if record.get("isSidechain"):
            continue
        if record.get("type") == "system" and record.get("subtype") == "compact_boundary":
            comps += 1
            peak = 0
            continue
        message = record.get("message") if isinstance(record.get("message"), dict) else {}
        usage = message.get("usage") if record.get("type") == "assistant" else None
        key = record.get("requestId") or message.get("id")
        if usage and key not in seen:
            seen.add(key)
            cur = sum(int(usage.get(field) or 0) for field in FIELDS[:3])
            peak = max(peak, cur)
    budget = args.budget
    if budget is None:
        try:
            budget = int(_config.load(cfg_arg).get("guards.context_budget") or 0)
        except _config.ConfigError:
            budget = 0
    over = bool(budget and cur > budget)
    print(f"context {cur} · peak {peak} since the last compaction · compactions {comps}"
          + (f" · budget {budget}: {'OVER - close the batch' if over else 'ok'}" if budget else ""), file=sys.stderr)
    _common.emit({"gate": GATE, "status": "violation" if over else "pass", "action": "context", "session": sid,
                  "context": cur, "peak": peak, "compactions": comps, "budget": budget or None})
    return EXIT_VIOLATION if over else EXIT_OK


def build_parser() -> _common.Parser:
    parser = _common.make_parser("transcript.py", __doc__)
    sub = parser.add_subparsers(dest="cmd", required=True, metavar="{extract,diff,context}")
    extract_cmd = sub.add_parser("extract", help="replay a session transcript as run events")
    extract_cmd.add_argument("session", help="session id (or prefix), or a transcript .jsonl path")
    target = extract_cmd.add_mutually_exclusive_group()
    target.add_argument("-o", dest="out", metavar="FILE", help="write the events to FILE (not a *.events.jsonl)")
    target.add_argument("--into", metavar="JOURNAL.md", help="append the part that belongs to this run journal to its "
                   "<journal>.events.jsonl (idempotent)")
    diff_cmd = sub.add_parser("diff", help="compare an event file with a direct count from the transcript")
    diff_cmd.add_argument("events", help="<run>.events.jsonl")
    diff_cmd.add_argument("session", help="session id (or prefix), or a transcript .jsonl path")
    context_cmd = sub.add_parser("context", help="the main session's current and peak context (Phase 5 batch boundary)")
    context_cmd.add_argument("session", help="session id (or prefix), or a transcript .jsonl path")
    context_cmd.add_argument("--budget", type=int, default=None, help="tokens; exit 2 when the current context is over it")
    return parser


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    args = build_parser().parse_args(argv)
    return {"extract": cmd_extract, "diff": cmd_diff, "context": cmd_context}[args.cmd](cfg_arg, args)


if __name__ == "__main__":
    _common.run(main)
