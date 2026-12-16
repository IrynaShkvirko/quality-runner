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
import _claude as C  # noqa: E402
import normalize  # noqa: E402

C.use_scripts_on_path()
import _common  # noqa: E402
import _config  # noqa: E402
from _common import EXIT_OK, EXIT_VIOLATION, InputError, UsageError  # noqa: E402

GATE = "transcript"
FIELDS = C.FIELDS


def projects_dir() -> str:
    return os.environ.get("QA_CLAUDE_PROJECTS") or os.path.expanduser("~/.claude/projects")


# A tool result the PreToolUse hook blocked, or that did not get permission, never ran: no Post event exists for it.
BLOCKED = C.BLOCKED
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
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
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
    for m in mains:
        for f in glob.glob(os.path.join(m[:-6], "subagents", "agent-*.jsonl")):
            if os.path.getsize(f) >= os.path.getsize(subs.get(os.path.basename(f), f)):
                subs[os.path.basename(f)] = f
    return os.path.basename(main)[:-6], main, sorted(subs.values())


def tag(t: str, name: str):
    m = re.search(rf"<{name}>(.*?)</{name}>", t, re.S)
    return m.group(1).strip() if m else None


def prompt_text(r: dict):
    """The text of the message UserPromptSubmit would fire for, or None. Returned WHOLE, with ``<system-reminder>``
    blocks, as in the hook payload (the run-events classifier strips them itself)."""
    if r.get("isMeta") or r.get("isCompactSummary"):
        return None
    c = (r.get("message") or {}).get("content")
    if isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return None
        c = "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    if not isinstance(c, str):
        return None
    t = REMINDER.sub("", c).strip()
    # `<bash-input>`: a command the person ran with `!` - the model does not get it as a request, no hook fires.
    if not t or t.startswith(("Base directory for this skill", "<local-command", "Caveat:", "[Request interrupted",
                              "<bash-input", "<bash-stdout", "<bash-stderr")):
        return None
    cmd = tag(t, "command-name")
    if cmd and cmd.lstrip("/") in BUILTIN:
        return None
    return c.strip()


def result_hook(b: dict):
    """The hook Claude Code would have fired for a tool result: PostToolUse, PostToolUseFailure or nothing."""
    if not b.get("is_error"):
        return "PostToolUse"
    c = b.get("content")
    c = c if isinstance(c, str) else " ".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
    return None if c.lstrip().startswith(BLOCKED) else "PostToolUseFailure"


def synth(sid: str, main: str, subs: list[str]):
    """Hook payloads that Claude Code would have sent for this transcript, in time order."""
    out, recs = [], load(main)
    first = next((r for r in recs if r.get("timestamp")), {})
    branch = next((r.get("gitBranch") for r in recs if r.get("gitBranch")), None)
    cwd = next((r.get("cwd") for r in recs if r.get("cwd")), None)
    out.append((first.get("timestamp", ""), 0, {"hook_event_name": "SessionStart", "source": "startup", "cwd": cwd,
                                                "_branch": branch}))
    pending, last_text, ctx, active, reqs, last_ts = {}, "", 0, False, set(), first.get("timestamp", "")
    turn_reqs: dict = {}                    # request -> (model, usage) of the current turn
    for r in recs:
        t, ts = r.get("type"), r.get("timestamp") or last_ts
        last_ts = ts
        if r.get("isSidechain"):
            continue
        m = r.get("message") if isinstance(r.get("message"), dict) else {}
        if t == "assistant":
            u, key = m.get("usage"), r.get("requestId") or m.get("id")
            if u and key not in reqs:
                reqs.add(key)
                ctx = max(ctx, sum(int(u.get(k) or 0) for k in FIELDS[:3]))
            if u:
                turn_reqs[C.request_key(r)] = (m.get("model"), u)     # the last record of a request counts
            for b in m.get("content") or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and b.get("text", "").strip():
                    last_text = b["text"]
                elif b.get("type") == "tool_use":
                    pending[b.get("id")] = (b.get("name"), b.get("input"), ts)
                    active = True
        elif t == "user":
            c = m.get("content")
            if isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
                for b in c:
                    if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in pending:
                        name, inp, t0 = pending.pop(b["tool_use_id"])
                        ev = result_hook(b)
                        if ev:
                            tur = r.get("toolUseResult")
                            out.append((ts, 1, {"hook_event_name": ev, "tool_name": name, "tool_input": inp,
                                                "tool_response": tur, "error": tur if isinstance(tur, str) else None,
                                                "cwd": cwd, "_t0": (t0 or ts)[:19] + "Z"}))
                continue
            text = prompt_text(r)
            if text is None:
                continue
            if active or last_text:
                out.append((ts, 0, {"hook_event_name": "Stop", "last_assistant_message": last_text, "_ctx": ctx,
                                    "_usage": C.usage_by_model(turn_reqs), "cwd": cwd}))
                turn_reqs = {}
            last_text, ctx, active = "", 0, False
            out.append((ts, 2, {"hook_event_name": "UserPromptSubmit", "prompt": text, "cwd": cwd}))
        elif t == "system" and r.get("subtype") == "compact_boundary":
            out.append((ts, 1, {"hook_event_name": "PostCompact", "_compact": r.get("compactMetadata") or {},
                                "cwd": cwd}))
    if active or last_text or turn_reqs:
        out.append((last_ts, 3, {"hook_event_name": "Stop", "last_assistant_message": last_text, "_ctx": ctx,
                                 "_usage": C.usage_by_model(turn_reqs), "cwd": cwd}))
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
        t0 = next((r.get("timestamp") for r in srecs if r.get("timestamp")), "")
        t1 = next((r.get("timestamp") for r in reversed(srecs) if r.get("timestamp")), t0)
        out.append((t0, 1, {"hook_event_name": "SubagentStart", "agent_id": aid, "agent_type": atype, "cwd": cwd}))
        spend: dict = {}
        for r in srecs:
            m = r.get("message") if isinstance(r.get("message"), dict) else {}
            for b in (m.get("content") or []) if isinstance(m.get("content"), list) else []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use":
                    spend[b.get("id")] = (b.get("name"), b.get("input"))
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in spend:
                    name, inp = spend.pop(b["tool_use_id"])
                    ev = result_hook(b)
                    if ev:
                        out.append((r.get("timestamp") or t1, 1, {"hook_event_name": ev, "agent_id": aid,
                                                                   "agent_type": atype, "tool_name": name,
                                                                   "tool_input": inp, "cwd": cwd}))
        out.append((t1, 3, {"hook_event_name": "SubagentStop", "agent_id": aid, "agent_type": atype,
                            "agent_transcript_path": sub, "cwd": cwd}))
    out.sort(key=lambda x: (x[0], x[1]))
    for ts, _, p in out:
        p["session_id"], p["_ts"] = sid, ts[:19] + "Z" if ts else None
        yield p


# -- the run-events machinery, in process ---------------------------------------------------------------------------

def load_run_events():
    path = C.script_path("run-events.py")
    if not path.is_file():
        raise InputError(f"{path} does not exist (CLAUDE_PLUGIN_ROOT={os.environ.get('CLAUDE_PLUGIN_ROOT', '-')})")
    spec = importlib.util.spec_from_file_location("run_events", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run_events"] = mod
    spec.loader.exec_module(mod)
    return mod


def utc(sec: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(sec))


def replay_commits(cmd: str, cwd: str, t0: str, t1: str, out_text) -> list[tuple[str, str]]:
    """Commits made by a replayed shell call: ALL branches over the call's time window, kept only when the subject
    starts like a message in the command (parallel sessions commit at the same time). If git no longer knows the
    commit (branch deleted, commits squashed at merge) the command output is the second source."""
    lo, hi = utc(C.iso(t0) - 2), utc(C.iso(t1) + 2)
    try:
        out = subprocess.run(["git", "log", "--all", f"--since={lo}", f"--until={hi}", "-n", "20", "--format=%h%x1f%s"],
                             cwd=cwd if cwd and os.path.isdir(cwd) else None, capture_output=True, text=True,
                             timeout=5).stdout
    except Exception:  # noqa: BLE001
        out = ""
    found = [tuple(l.split("\x1f", 1)) for l in out.splitlines() if "\x1f" in l]
    msgs = [m.group(2).strip()[:40] for m in COMMIT_MSG.finditer(cmd)]
    # `git commit -F - <<'EOF'` - the subject is the first line of the heredoc.
    msgs += [m.group(1).strip()[:40] for m in re.finditer(r"-F\s*-\s*<<-?\s*['\"]?\w+['\"]?\s*\n(.+)", cmd)]
    # `-m "$(cat <<'EOF'` - the default commit style of Claude Code: the subject is the first heredoc line.
    msgs += [m.group(1).strip()[:40] for m in re.finditer(r"\$\(cat\s*<<-?\s*['\"]?\w+['\"]?\s*\n(.+)", cmd)]
    found = [(h, sbj) for h, sbj in found if any(sbj.startswith(m) for m in msgs if m)]
    if not found:
        text = out_text.get("stdout") if isinstance(out_text, dict) else (out_text if isinstance(out_text, str) else "")
        cand = [(sha[:9], sbj) for _, sha, sbj in COMMIT.findall(text or "")]
        found = [(h, sbj) for h, sbj in cand if any(sbj.startswith(m) for m in msgs if m)]
    return found


def patch_for_replay(re_mod, replayed_at: str) -> None:
    """Make run-events write replay rows into a scratch buffer only: no event-file sync, no cross-worktree pull,
    ``src``/``replayed_at`` on every row, commits found by time window over all branches."""
    orig_emit = re_mod.Session.emit

    def emit(self, ev, ts=None, **kw):
        kw["src"] = "transcript"
        if ev == "session":
            kw["replayed_at"] = replayed_at
        orig_emit(self, ev, ts, **kw)

    re_mod.Session.emit = emit
    re_mod.Session.sync = lambda self: None
    re_mod.pull = lambda *a, **k: 0

    def emit_commits(s, cmd, ev, ts):
        if not re.search(r"\bcommit\b", cmd):
            return
        d = ev.d.get("data") or {}
        t0 = d.get("replay_t0") or ts
        made = replay_commits(cmd, ev.cwd or "", t0, ts or t0,
                              ev.tool_output if ev.tool_output is not None else ev.tool_error)
        for sha, subj in made:                  # the branch is not written in a replay: the session dir may differ
            s.emit("commit", ts, sha=sha, subject=re_mod.redact(subj)[:160])

    re_mod.emit_commits = emit_commits


def replay(cfg, sid: str, main: str, subs: list[str]):
    """Feed the session through the run-events handlers. Returns (events as JSONL text, scratch dir)."""
    re_mod = load_run_events()
    re_mod.configure(cfg)
    tmp = tempfile.mkdtemp(prefix="run-events-")
    re_mod.BUF = tmp
    patch_for_replay(re_mod, C.now())
    for p in synth(sid, main, subs):
        d = normalize.to_event(p, ts=p["_ts"])
        if d is None or d["kind"] not in re_mod.HANDLERS:
            continue
        if p.get("_t0"):
            d.setdefault("data", {})["replay_t0"] = p["_t0"]
        ev = _common.Event(d)
        s = re_mod.Session(sid)
        try:
            re_mod.HANDLERS[ev.kind](s, ev, ev.ts)
        finally:
            s.close()
    buf = os.path.join(tmp, sid + ".jsonl")
    data = open(buf, encoding="utf-8").read() if os.path.exists(buf) else ""
    return data, re_mod


def row_key(line: str) -> str:
    """Identity of an event row for de-duplication: the row without `replayed_at`. That field is the wall-clock moment
    of THIS replay, so comparing whole lines made a second `extract --into` append every row again as soon as the
    clock had moved on (a replay one second later, let alone a day later)."""
    try:
        d = json.loads(line)
    except ValueError:
        return line
    if isinstance(d, dict):
        d.pop("replayed_at", None)
        return json.dumps(d, sort_keys=True, ensure_ascii=False)
    return line


def window(lines: list[str], name: str) -> list[str]:
    """Replay rows that belong to the journal ``name``: a session that worked on run A and then on run B gives file B
    only the part from the switch (the same rule as the hook's binding). A session bound to none: everything."""
    out, hold, cur = [], [], None
    for l in lines:
        e = json.loads(l)
        if e.get("ev") == "journal":
            cur = os.path.basename(e.get("path") or "")
            if cur == name:
                out += hold + [l]
            hold = []
        elif cur is None or (e.get("ev") == "session" and e.get("rebind")):
            hold.append(l)                  # which run this belongs to is told by the next `journal` row
        elif cur == name:
            out.append(l)
    return out if cur is not None else hold


# -- commands -------------------------------------------------------------------------------------------------------

def cmd_extract(cfg_arg, a) -> int:
    if a.out and a.out.endswith(".events.jsonl"):
        raise UsageError("-o would overwrite a run event file; to append the replay to a run use `--into <journal.md>`")
    start = os.path.dirname(os.path.abspath(a.into)) if a.into else os.getcwd()
    cfg = _config.load(cfg_arg, start)
    if a.into:
        runs = str(cfg.require("qa.runs")).strip("/")
        if not re.search(r"(?:^|/)" + re.escape(runs) + r"/(?!README)[^/\s]+\.md$", a.into.replace(os.sep, "/")):
            raise UsageError(f"--into expects a run journal: {runs}/<run>.md (got {a.into})")
    sid, main, subs = transcript_files(a.session)
    if not main:
        raise InputError(f"{a.session}: no transcript found under {projects_dir()}/*/ - replay is impossible "
                         "(Claude Code removes transcripts after cleanupPeriodDays; they are local to the machine)")
    data, _ = replay(cfg, sid, main, subs)
    if a.into:
        dst = a.into[:-3] + ".events.jsonl"
        have = {row_key(l) for l in open(dst, encoding="utf-8").read().splitlines()} if os.path.exists(dst) else set()
        new = [l for l in window(data.splitlines(), os.path.basename(a.into)) if row_key(l) not in have]
        with open(dst, "a", encoding="utf-8") as f:
            f.writelines(l + "\n" for l in new)
        print(f"source: {main} + {len(subs)} sub-agents -> {len(new)} events appended (src: transcript) to {dst}",
              file=sys.stderr)
        _common.emit({"gate": GATE, "status": "pass", "action": "extract", "session": sid, "appended": len(new),
                      "file": dst})
    elif a.out:
        open(a.out, "w", encoding="utf-8").write(data)
        print(f"source: {main} + {len(subs)} sub-agents -> {data.count(chr(10))} events in {a.out}", file=sys.stderr)
        _common.emit({"gate": GATE, "status": "pass", "action": "extract", "session": sid,
                      "events": data.count("\n"), "file": a.out})
    else:
        sys.stdout.write(data)
    return EXIT_OK


def direct_counts(re_mod, main: str, subs: list[str]) -> dict:
    """Counts straight from the transcript, without the event handlers - the independent side of the comparison."""
    c = {"agents_launched": 0, "subagent_files": len(subs), "compacts": 0, "human_prompts": 0,
         "gates_wrap_up": 0, "ch_main": {}, "ch_sub": {}}

    def errors(recs):
        # Calls that never ran (blocked by a PreToolUse hook, no permission): the live hook does not see them at all;
        # failed ones are seen only as PostToolUseFailure: the channel counts, the agent or gate does not.
        skip, failed = set(), set()
        for r in recs:
            m = r.get("message") if r.get("type") == "user" and isinstance(r.get("message"), dict) else {}
            for b in (m.get("content") or []) if isinstance(m.get("content"), list) else []:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error"):
                    t = b.get("content")
                    t = t if isinstance(t, str) else " ".join(x.get("text", "") for x in t or [] if isinstance(x, dict))
                    (skip if t.lstrip().startswith(BLOCKED) else failed).add(b.get("tool_use_id"))
        return skip, failed

    def chans(name, inp):
        return re_mod.channels(name or "", C.tool_object(name or "", inp)["kind"], inp or {})

    recs = load(main)
    skip, failed = errors(recs)
    for r in recs:
        if r.get("isSidechain"):
            continue
        m = r.get("message") if isinstance(r.get("message"), dict) else {}
        if r.get("type") == "assistant":
            for b in m.get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id") not in skip:
                    if b.get("name") in ("Agent", "Task") and b.get("id") not in failed:
                        c["agents_launched"] += 1
                    if b.get("name", "").endswith("wrap_up") and b.get("id") not in failed \
                            and (b.get("input") or {}).get("ask") and (b.get("input") or {}).get("actions"):
                        c["gates_wrap_up"] += 1
                    for ch in chans(b.get("name", ""), b.get("input")):
                        c["ch_main"][ch] = c["ch_main"].get(ch, 0) + 1
        elif r.get("type") == "system" and r.get("subtype") == "compact_boundary":
            c["compacts"] += 1
        elif r.get("type") == "user":
            t = REMINDER.sub("", prompt_text(r) or "").strip()
            # A person is everything except service blocks; `<pasted_content>` is the person's paste. The brief that
            # another session started this one with is not a person.
            if t and not re.match(r"<(task-notification|cross-session-message|agent-message|side-sessions-event|"
                                  r"ci-monitor-event|scheduled|system|command-name|command-message)|/[\w:.-]+"
                                  r"|(Task|Background) \(from the session that started", t) \
                    and "Another Claude session" not in t:
                c["human_prompts"] += 1
    for sub in subs:
        srecs = load(sub)
        sskip = errors(srecs)[0]
        for r in srecs:
            m = r.get("message") if isinstance(r.get("message"), dict) else {}
            if r.get("type") == "assistant":
                for b in m.get("content") or []:
                    if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id") not in sskip:
                        for ch in chans(b.get("name", ""), b.get("input")):
                            c["ch_sub"][ch] = c["ch_sub"].get(ch, 0) + 1
    return c


def cmd_diff(cfg_arg, a) -> int:
    path = a.events
    if not os.path.isfile(path):
        raise InputError(f"{path}: event file does not exist")
    cfg = _config.load(cfg_arg, os.path.dirname(os.path.abspath(path)))
    re_mod = load_run_events()
    re_mod.configure(cfg)
    sid, main, subs = transcript_files(a.session)
    if not main:
        raise InputError(f"{a.session}: no transcript found under {projects_dir()}/*/ - the comparison is impossible")
    evs = [e for e in re_mod.read_events(path) if sid.startswith(e["sid"]) or e["sid"].startswith(sid)]
    S, D = re_mod.summarize(evs), direct_counts(re_mod, main, subs)
    launched = sum(1 for e in evs if e["ev"] == "agent")
    ended = {e["id"] for e in evs if e["ev"] == "agent-end"}
    rows = [("agents launched (main)", D["agents_launched"], launched),
            ("sub-agents with a transcript", D["subagent_files"], len(ended)),
            ("compactions", D["compacts"], len(S["compacts"])),
            ("human messages (human+click)", D["human_prompts"], S["prompts"]["human"] + S["prompts"]["click"]),
            ("gates (gate box)", D["gates_wrap_up"], sum(1 for e in evs if e["ev"] == "gate" and e.get("via") == "gate"))]
    # Channel counts are flushed into the file at the end of a turn (Stop) or of a sub-agent; while a turn runs they sit
    # in the session state on this machine. Measuring mid-turn must not read that as a loss.
    pend = {"main": {}, "sub": {}}
    if not any(e.get("src") == "transcript" for e in evs) and evs and evs[-1]["ev"] != "end":
        try:
            st = json.load(open(os.path.join(re_mod.BUF, sid + ".state"), encoding="utf-8"))
        except (OSError, ValueError):
            st = {}
        for who, cnt in (st.get("counts") or {}).items():
            side = pend["main" if who == "main" else "sub"]
            for k, v in cnt.items():
                side[k] = side.get(k, 0) + v
    for k in sorted(set(D["ch_main"]) | set(S["channels"]["main"])):
        rows.append((f"channel {k}: main", D["ch_main"].get(k, 0), S["channels"]["main"].get(k, 0), pend["main"].get(k, 0)))
    for k in sorted(set(D["ch_sub"]) | set(S["channels"]["subagents"])):
        rows.append((f"channel {k}: sub-agents", D["ch_sub"].get(k, 0), S["channels"]["subagents"].get(k, 0),
                     pend["sub"].get(k, 0)))
    bad = wait = 0
    out_rows = []
    print(f"source: transcript {main} (+{len(subs)} sub-agents), direct count <-> {path} ({len(evs)} events of "
          f"session {sid[:8]})", file=sys.stderr)
    for name, d, e, *pd in rows:
        p = pd[0] if pd else 0
        ok, later = d == e, d != e and p and d == e + p
        bad += not ok and not later
        wait += bool(later)
        status = "ok" if ok else "pending" if later else "mismatch"
        out_rows.append({"row": name, "transcript": d, "events": e, "status": status, **({"pending": p} if later else {})})
        print(f"  {'OK ' if ok else 'WAIT' if later else 'DIFF'} {name:<34} transcript {d:>5} | events {e:>5}"
              + (f" | {p} still in the session state (the turn or sub-agent has not ended; if the session was killed "
                 "this is a loss)" if later else ""), file=sys.stderr)
    print(f"mismatches: {bad}" + (f" | rows explained by an unfinished turn: {wait}" if wait else ""), file=sys.stderr)
    _common.emit({"gate": GATE, "status": "violation" if bad else "pass", "mismatches": bad, "pending": wait,
                  "rows": out_rows, "violations": [f"{r['row']}: transcript {r['transcript']} != events {r['events']}"
                                                    for r in out_rows if r["status"] == "mismatch"]})
    return EXIT_VIOLATION if bad else EXIT_OK


def cmd_context(cfg_arg, a) -> int:
    sid, main, _ = transcript_files(a.session)
    if not main:
        raise InputError(f"{a.session}: no transcript found under {projects_dir()}/*/")
    cur = peak = 0
    comps = 0
    seen = set()
    for r in load(main):
        if r.get("isSidechain"):
            continue
        if r.get("type") == "system" and r.get("subtype") == "compact_boundary":
            comps += 1
            peak = 0
            continue
        m = r.get("message") if isinstance(r.get("message"), dict) else {}
        u = m.get("usage") if r.get("type") == "assistant" else None
        key = r.get("requestId") or m.get("id")
        if u and key not in seen:
            seen.add(key)
            cur = sum(int(u.get(k) or 0) for k in FIELDS[:3])
            peak = max(peak, cur)
    budget = a.budget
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
    ap = _common.make_parser("transcript.py", __doc__)
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="{extract,diff,context}")
    ex = sub.add_parser("extract", help="replay a session transcript as run events")
    ex.add_argument("session", help="session id (or prefix), or a transcript .jsonl path")
    g = ex.add_mutually_exclusive_group()
    g.add_argument("-o", dest="out", metavar="FILE", help="write the events to FILE (not a *.events.jsonl)")
    g.add_argument("--into", metavar="JOURNAL.md", help="append the part that belongs to this run journal to its "
                   "<journal>.events.jsonl (idempotent)")
    df = sub.add_parser("diff", help="compare an event file with a direct count from the transcript")
    df.add_argument("events", help="<run>.events.jsonl")
    df.add_argument("session", help="session id (or prefix), or a transcript .jsonl path")
    cx = sub.add_parser("context", help="the main session's current and peak context (Phase 5 batch boundary)")
    cx.add_argument("session", help="session id (or prefix), or a transcript .jsonl path")
    cx.add_argument("--budget", type=int, default=None, help="tokens; exit 2 when the current context is over it")
    return ap


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    a = build_parser().parse_args(argv)
    return {"extract": cmd_extract, "diff": cmd_diff, "context": cmd_context}[a.cmd](cfg_arg, a)


if __name__ == "__main__":
    _common.run(main)
