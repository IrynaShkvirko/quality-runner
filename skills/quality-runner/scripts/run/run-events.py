#!/usr/bin/env python3
"""Run event file: facts written by the harness, not by the model.

WHY. What happened in a run used to be written by the model as prose into the run journal, and then the same
model read it back as evidence. Hooks record the facts at the moment of the event instead; the model neither
writes nor edits them. The events land in git next to the journal, so they outlive the agent's local transcripts.

WHAT IT WRITES (JSONL, one event per line, metadata only - message and tool-output content is not stored):
  session    session start: host, directory, branch, source (startup / resume)
  prompt     a message into the session: human (the person's own words, excerpt <=200) | click (the label of a gate
             button) | relayed (the person's words at a gate, relayed by a conductor session) | command (slash
             command) | session-msg (another session, incl. the brief that started this one) | agent-msg (a
             sub-agent's report) | system (app events)
  turn       end of a turn: peak context for the turn, tokens of the turn's API calls per model (input, output, cache
             write, cache read), tail of the last message (<=240), whether it asked a question
  gate       a phase gate: a gate box with a question, or an ask-the-human tool (question, options, answers)
  agent      a sub-agent launched from the main session: id, role, model, requested effort, description
  agent-start / agent-end   a sub-agent started / finished: role; tokens (total and per model, cumulative over the
             sub-agent's transcript), calls, duration, channels used inside it
  agent-done a background sub-agent finished (from a completion notification): tokens, calls, duration
  tools      channel use of the main context per turn (see guards.channel_* in the config); failed calls count too
  tc         (on turn, agent-end, end) tool calls from the transcript: {tool or Bash|program: [calls, failed, denied,
             total ms, max ms]} - names only, no arguments (_tools.py); `tools {journal}` prints them
  skill      a skill invocation (name, arguments <=160)
  journal    the session wrote a run journal - this is what tells where to put the event file
  marker     a machine marker in a journal entry (P5 PLAN / CARD n / DISPATCHER n / CLOSED / ABORTED)
  commit     a commit made by the session (hash, subject <=160); a commit at a gate is a phase boundary
  compact    context compaction (trigger, tokens before -> after)
  check      a package script run from a shell call (scripts/<name>.py): script, subcommand, exit code, status, the
             first reason (<=160) - main session and sub-agents
  guard      a guard refused an action (the pre-action gates, the stop gates): which gates, the tool, the reason (<=200)
  end        session end (reason; tokens of calls after the last turn end)

WHERE. Every session writes to a machine-local buffer (default ~/.quality-runner/run-events/<session>.jsonl, not
in git). As soon as a session WRITES a run journal (<qa.runs>/<run>.md), the whole buffer and every new event
after it are appended to <run>.events.jsonl beside the journal - in git. A session that never wrote a journal
leaves nothing in git; bind it by hand with `attach`.

PHASES IN DIFFERENT WORKTREES. A commit event appears AFTER the commit, so the tail of a session stays uncommitted
in its directory and the next phase in another worktree merges the branch without it. Therefore, when a session
binds to a journal and before each of its commits, the rows of sessions bound to the same-named journal in another
directory of the same repo are pulled into the event file (duplicates dropped). "Same repo" is decided by path
(worktrees live under <repo>/.claude/worktrees/), without git, because the session directory may be gone.

TOKENS AND COST. `turn`, `end` and `agent-end` rows carry tokens per model (input, output, cache write, cache read).
`usage --phase P<N>` prints the `Tokens:` line of the gate report: the phase and the run, with the API-equivalent
cost from `[pricing.models]` (tokens x list prices - not a bill) and a budget warning (`[pricing] budget_*`); exit 2
when over budget and `budget_action = "ask"`. The phase being closed has no phase commit yet: its rows are the open
tail after the last phase commit, up to the last turn that ended. Arithmetic and caveats: _usage.py.

OBSERVABILITY. `otel {journal} --phase P<N>` sends the run's QA traces (run -> phase -> turns, sub-agents, gates,
checks, guard refusals) and metrics over OTLP/HTTP to `[observability] endpoint` - at every gate, `--final` at
closure. Disabled or unreachable is a status, never a failure. Details: _otel.py.

THE MODEL DOES NOT EDIT. `tool.before` blocks writes to *.events.jsonl (exit 2).

Input for `hook` is ONE normalized event on stdin (docs/event-schema.md).
"""
from __future__ import annotations

import fcntl
import glob
import json
import os
import re
import socket
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common  # noqa: E402
import _config  # noqa: E402
import _otel  # noqa: E402
import _tools  # noqa: E402
from _events import PHASE, phase_labeller, read_events, summarize  # noqa: E402,F401 - re-exported (transcript.py)
import _usage  # noqa: E402
from _common import EXIT_ERROR, EXIT_OK, EXIT_VIOLATION, InputError, UsageError  # noqa: E402

BUF = ""            # set by configure()
RUNS_REL = ""       # qa.runs, project-relative, no trailing slash
JOURNAL = JOURNAL_IN = J_WRITE = None
CFG = None

# Worktrees of a repo live under <repo>/<one of these>/ (path heuristic, no git; see WHERE above).
WORKTREE_DIRS = ("/.claude/worktrees/",)
SKILL_NAMES = ("quality-runner", "qa-feature-flow")   # second name = event files of runs made before the rename

# Writers of the event file from a shell command word (start of a segment, so "rm" inside a commit message is fine).
EV_WRITE = re.compile(r">{1,2}\s*[^\s;|&]*\.events\.jsonl"
                      r"|(?:^|[;&|(]\s*)(?:sudo\s+)?(tee|cp|mv|rm|truncate|install|rsync|ditto)\b[^;|&]*\.events\.jsonl"
                      r"|(?:^|[;&|(]\s*)(sed|perl)\s+-i\b[^;|&]*\.events\.jsonl"
                      r"|(open|write_text|appendFile|writeFile)\([^)]*\.events\.jsonl")

# Journal marker: <!-- P5-CARD session=<id> n=2 -->
_KIND_WORDS = "PLAN|CARD|UNIT|DISPATCHER|CLOSED|ABORTED"
MARKER = re.compile(r"<!--\s*(P[1-6])-(" + _KIND_WORDS + r")\s+session=([\w<>-]+)"
                    r"(?:\s+(?:n|cards|units)=(\d+))?")

GIT_COMMIT = re.compile(r"\bgit\b[^;|&]*\bcommit\b")
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
BRIEF = re.compile(r"(?:Task|Background) \(from the session that started this one\):")
RELAYED = ("Human answer at the gate",)
# A gate report in the turn's last message, by the fixed strings of assets/output/_gate-report.md (references/markers.md
# §"Gate report"): the `**Decision:**` block plus the `Details:` line or the `## P{N} ·` heading. Punctuation is not a
# signal: a gate question may end with "… or tell me what to change." and no question mark.
GATE_DECISION = re.compile(r"(?m)^\s*\**Decision:\**")
GATE_FRAME = re.compile(r"(?m)^\s*(?:Details:|##\s*P[1-6]\s*·)")
SECRET = re.compile(r"eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]+|Bearer\s+\S+|\b(?:sk|pk|rk)_(?:live|test)_\w+"
                    r"|\b[A-Fa-f0-9]{32,}\b|[\w+/]{40,}={0,2}"
                    r"|(?i:password|passwd|token|secret|api[_-]?key)\s*[:=]\s*\S+")

# Generic channels only; project channels come from guards.channel_tool_prefixes / channel_command_patterns, plus the
# project's own API command (channels.api.tool) counted as "rest". The rest patterns also catch an HTTP sender written
# inline in a script (python http.client / urllib / requests / httpx, node fetch / axios) - an executor's concurrent
# sender in one run was invisible to a curl-only pattern.
REST_INLINE = (r"\bhttp\.client\b|\burllib\.request\b|\brequests\.(?:get|post|put|patch|delete|request|Session)\b"
               r"|\bhttpx\b|\baxios\b|\bfetch\(|\bwget\b|\bhttpie\b|(?:^|[\s;&|(])http\s+(?:GET|POST|PUT|PATCH|DELETE)\b")
BUILTIN_CMD = {"rest": [r"\bcurl\b", REST_INLINE], "maestro": [r"(?:^|[\s;&|(])maestro\s"], "adb": [r"(?:^|[\s;&|(])adb\s"],
               "simulator": [r"xcrun\s+simctl"]}
CH_TOOLS: list[tuple[str, str]] = []
CH_CMDS: list[tuple[str, re.Pattern]] = []


def configure(cfg: _config.Config) -> None:
    """Derive every path and regex from the config."""
    global BUF, RUNS_REL, JOURNAL, JOURNAL_IN, J_WRITE, CFG
    CFG = cfg
    BUF = os.environ.get("QA_RUN_EVENTS_DIR") or str(cfg.state_dir("qa.run_events_buffer", "run-events"))
    RUNS_REL = str(cfg.require("qa.runs")).strip("/")
    runs = re.escape(RUNS_REL) + r"/(?!README)[^/\s\"'`;|&<>()]+\.md"
    JOURNAL = re.compile(r"(?:^|/)" + runs + r"$")
    JOURNAL_IN = re.compile(r"[\w./~-]*" + runs)
    # A journal write from a shell: redirect into it, a write utility with the journal in the command, or a script
    # that opens the journal for writing. Reading (`cat`, `grep`) does not bind - audit sessions read dozens of journals.
    J_WRITE = re.compile(r">{1,2}\s*[\"']?[\w./~-]*" + runs
                         + r"|\b(tee|cp|mv|install)\b[^;|&]*" + runs
                         + r"|\b(sed|perl)\s+-i\b[^;|&]*" + runs
                         + r"|(open|write_text|appendFile|writeFile)\([^)]*" + runs)
    CH_TOOLS.clear()
    CH_CMDS.clear()
    pats: dict[str, list[str]] = {channel: list(patterns) for channel, patterns in BUILTIN_CMD.items()}
    api_tool = str(cfg.get("channels.api.tool") or "").strip()
    words = api_tool.split()
    if len(words) >= 2 and api_tool.lower() not in ("none", "human"):
        # A wrapper such as `python3 tools/api.py …`: its program + script name is the project's API sender.
        pats["rest"].append(re.escape(" ".join(words[:2])))
    for channel, patterns in (cfg.get("guards.channel_command_patterns") or {}).items():
        pats.setdefault(channel, []).extend([patterns] if isinstance(patterns, str) else list(patterns))
    for channel, channel_patterns in pats.items():
        CH_CMDS.extend((channel, re.compile(pattern)) for pattern in channel_patterns)
    for channel, patterns in (cfg.get("guards.channel_tool_prefixes") or {}).items():
        CH_TOOLS.extend((pattern, channel) for pattern in ([patterns] if isinstance(patterns, str) else patterns))


def channels(name: str, kind: str, inp: dict) -> list[str]:
    """Channels of the run that this tool call is (empty - not a channel)."""
    for pre, channel in CH_TOOLS:
        if name.startswith(pre):
            return [channel]
    if kind == "shell":
        cmd = (inp or {}).get("command") or ""
        seen: list[str] = []
        for channel, pattern in CH_CMDS:
            if channel not in seen and pattern.search(cmd):
                seen.append(channel)
        return seen
    return []


now = _common.utc_now


def redact(text) -> str:
    return SECRET.sub("«…»", text or "")


def norm(text) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip().strip(".").lower()


def rel(path: str) -> str:
    i = (path or "").find(RUNS_REL)
    return path[i:] if i >= 0 else path


class Session:
    """Buffer and state of one session under a lock: parallel sub-agents fire hooks at the same time."""

    def __init__(self, sid: str):
        os.makedirs(BUF, exist_ok=True)
        base = os.path.join(BUF, sid)
        self.sid, self.buf, self.st_path = sid, base + ".jsonl", base + ".state"
        self.lockf = open(base + ".lock", "a")
        fcntl.flock(self.lockf, fcntl.LOCK_EX)
        try:
            with open(self.st_path) as handle:
                self.state = json.load(handle)
        except Exception:  # noqa: BLE001
            self.state = {}
        self.pull_later = False

    def emit(self, event_type: str, ts=None, **fields) -> None:
        rec = {"ts": ts or now(), "sid": self.sid, "ev": event_type}
        rec.update({key: value for key, value in fields.items() if value not in (None, "", [], {})})
        with open(self.buf, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def bind(self, journal: str, ts) -> None:
        dst = journal[:-3] + ".events.jsonl"
        if self.state.get("bound") == dst:
            return
        if self.state.get("bound") is None:
            self.state["bound"], self.state["synced"], self.state["bound_from"] = dst, 0, 0   # first journal: the whole buffer
            self.emit("journal", ts, path=rel(journal))
            self.pull_later = True
            return
        if os.path.basename(self.state["bound"]) == os.path.basename(dst) and same_repo(self.state["bound"], dst):
            # The same journal in another worktree (the session moved): continue into the new file from the start of
            # the binding so the tail from the old directory is not lost; the reader drops duplicates.
            self.state["bound"], self.state["synced"] = dst, self.state.get("bound_from") or 0
            self.pull_later = True
            return
        # The session moved to ANOTHER journal: the new file gets events only from now on, with a repeated session head.
        self.state["bound"] = dst
        self.state["synced"] = self.state["bound_from"] = os.path.getsize(self.buf) if os.path.exists(self.buf) else 0
        if self.state.get("session_rec"):
            self.emit("session", ts, **dict(self.state["session_rec"], rebind=True))
        self.emit("journal", ts, path=rel(journal))
        self.pull_later = True

    def sync(self) -> None:
        dst = self.state.get("bound")
        if not dst or not os.path.isdir(os.path.dirname(dst)) or not os.path.exists(self.buf):
            return
        with open(self.buf, "rb") as handle:
            handle.seek(self.state.get("synced", 0))
            new = handle.read()
        if not new.endswith(b"\n"):
            new = new[:new.rfind(b"\n") + 1]
        if new:
            with open(dst, "ab") as handle:
                handle.write(new)
            self.state["synced"] = self.state.get("synced", 0) + len(new)

    def close(self) -> None:
        try:
            self.sync()
            if self.pull_later and self.state.get("bound"):
                pull(self.state["bound"], self.sid)
            tmp = self.st_path + ".tmp"
            with open(tmp, "w") as handle:
                json.dump(self.state, handle, ensure_ascii=False)
            os.replace(tmp, self.st_path)
        finally:
            fcntl.flock(self.lockf, fcntl.LOCK_UN)
            self.lockf.close()


def repo_root(path: str) -> str:
    """Repo root from an event-file path: the directory before the runs dir, and for a worktree the one before
    the worktrees dir. Without git - the session directory may be gone."""
    i = path.find("/" + RUNS_REL + "/")
    top = path[:i] if i >= 0 else os.path.dirname(path)
    for worktree_dir in WORKTREE_DIRS:
        position = top.find(worktree_dir)
        if position >= 0:
            return top[:position]
    return top


def same_repo(first: str, second: str) -> bool:
    return repo_root(os.path.abspath(first)) == repo_root(os.path.abspath(second))


def bound_start(data: bytes, frm) -> int:
    """Offset in the buffer from which the session is bound to the current journal. State without an offset
    (legacy) falls back to the last `journal` event (with the rebind head before it), or the whole buffer."""
    if frm is not None:
        return frm
    marks = [mark.start() for mark in re.finditer(rb'(?m)^\{[^\n]*"ev": "journal"', data)]
    if len(marks) < 2:
        return 0
    offset = marks[-1]
    prev = data.rfind(b"\n", 0, offset - 1) + 1
    return prev if b'"rebind": true' in data[prev:offset] else offset


def pull(dst: str, own=None, also=None) -> int:
    """Pull into the event file the rows of other sessions of THIS machine bound to a same-named journal in another
    directory of the same repo (phases of a run in different worktrees). Existing rows are not duplicated.
    `also` - a session to take even when it is bound to this very file (`attach`)."""
    if not os.path.isdir(os.path.dirname(dst)):
        return 0
    name, sibs = os.path.basename(dst), []
    for stf in glob.glob(os.path.join(BUF, "*.state")):
        sid = os.path.basename(stf)[:-len(".state")]
        try:
            state = json.load(open(stf, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        bound = state.get("bound")
        if sid != own and bound and (bound != dst or sid == also) and os.path.basename(bound) == name and same_repo(bound, dst):
            sibs.append((sid, state.get("bound_from")))
    if not sibs:
        return 0
    have = set(open(dst, encoding="utf-8").read().splitlines()) if os.path.exists(dst) else set()
    new = []
    for sid, frm in sibs:
        try:
            data = open(os.path.join(BUF, sid + ".jsonl"), "rb").read()
        except OSError:
            continue
        data = data[:data.rfind(b"\n") + 1]
        for line in data[bound_start(data, frm):].decode("utf-8", "ignore").splitlines():
            if line and line not in have:
                have.add(line)
                new.append(line)
    if new:
        with open(dst, "a", encoding="utf-8") as handle:
            handle.writelines(line + "\n" for line in new)
    return len(new)


# -- handlers, one per normalized event kind ----------------------------------------------------------------

def tag(text: str, name: str):
    match = re.search(rf"<{name}>(.*?)</{name}>", text, re.S)
    return match.group(1).strip() if match else None


def on_start(session: Session, event: _common.Event, ts) -> None:
    data = event.raw.get("data") or {}
    if data.get("source") == "compact":
        return                              # compaction is its own event
    cwd = event.cwd or ""
    rec = {"host": data.get("host") or socket.gethostname(), "cwd": cwd,
           "branch": data.get("branch") or _common.current_branch(cwd), "source": data.get("source")}
    session.state["session_rec"] = {key: value for key, value in rec.items() if value}
    session.emit("session", ts, **rec)


def on_prompt(session: Session, event: _common.Event, ts) -> None:
    raw = event.text.strip()
    data = event.raw.get("data") or {}
    text = REMINDER.sub("", raw).strip()
    prompt_kind = data.get("prompt_kind")             # an adapter that already knows the class may say it
    if prompt_kind == "agent-done" or text.startswith("<task-notification>"):
        num = lambda tag_name: int(tag(text, tag_name)) if (tag(text, tag_name) or "").isdigit() else None   # noqa: E731
        session.emit("agent-done", ts, id=tag(text, "task-id") or data.get("id"), status=tag(text, "status") or data.get("status"),
               tokens=num("subagent_tokens") or data.get("tokens"), calls=num("tool_uses") or data.get("calls"),
               ms=num("duration_ms") or data.get("ms"))
        return
    if prompt_kind == "agent-msg" or text.startswith("<agent-message"):
        session.emit("prompt", ts, kind="agent-msg", text=redact(text)[:160])
        return
    rel_hit = next((marker for marker in RELAYED if marker in text), None)
    if prompt_kind == "relayed" or rel_hit:
        session.emit("prompt", ts, kind="relayed", text=redact(text[text.index(rel_hit):] if rel_hit else text)[:200])
        return
    if prompt_kind == "session-msg" or "<cross-session-message" in text or "Another Claude session sent a message" in text \
            or BRIEF.match(text):
        session.emit("prompt", ts, kind="session-msg", text=redact(text)[:160])
        return
    if prompt_kind == "system" or not text or re.match(r"<(side-sessions-event|ci-monitor-event|scheduled|system)", text):
        session.emit("prompt", ts, kind="system", text=(text or raw)[:80])
        return
    cmd = tag(text, "command-name")
    match = re.match(r"/([\w:.-]+)\s*(.*)", text, re.S) if cmd is None else None
    if cmd is not None or match:
        name = (cmd or match.group(1)).lstrip("/")
        args = tag(text, "command-args") if cmd is not None else match.group(2)
        session.emit("prompt", ts, kind="command", name=name, args=redact(args or "")[:160])
        return
    opts = session.state.pop("gate_opts", None) or []
    label = next((lab for msg, lab in opts if msg and norm(text) == msg), None)
    if label is not None:
        session.emit("prompt", ts, kind="click", label=label)
    else:
        session.emit("prompt", ts, kind="human", chars=len(text), text=redact(text)[:200])


def flush_tools(session: Session, who: str):
    return (session.state.get("counts") or {}).pop(who, None) or None


def on_turn_end(session: Session, event: _common.Event, ts) -> None:
    data = event.raw.get("data") or {}
    if isinstance(data.get("ctx"), int):
        session.state["turn_ctx"] = max(session.state.get("turn_ctx", 0), data["ctx"])
    text = event.text.strip()
    tail = text[-240:]
    form = gate_form(text)
    session.emit("turn", ts, ctx=session.state.pop("turn_ctx", None) or None, usage=data.get("usage") or None,
           tools=flush_tools(session, "main"), tc=data.get("tool_calls") or None,
           q=True if ("?" in tail or form) else None, gate_form=True if form else None,
           ask=redact(form)[:200] if form else None, cont=True if event.in_followup_stop else None,
           gate=session.state.pop("turn_gate", None), tail=redact(tail))


def gate_form(text: str) -> str:
    """The first decision line when the text is a gate report (fixed strings, not punctuation), else ''."""
    match = GATE_DECISION.search(text or "")
    if not match or not GATE_FRAME.search(text):
        return ""
    rest = text[match.end():].strip()
    return (rest.splitlines() or [""])[0].strip() or "Decision"


def on_compact(session: Session, event: _common.Event, ts) -> None:
    data = event.raw.get("data") or {}
    session.emit("compact", ts, trigger=data.get("trigger"), pre=data.get("pre"), post=data.get("post"))


def on_actor_start(session: Session, event: _common.Event, ts) -> None:
    if not event.is_main:
        session.emit("agent-start", ts, id=event.actor_id, type=event.actor)


def on_actor_end(session: Session, event: _common.Event, ts) -> None:
    if event.is_main:
        return                              # the main session ends with session.end
    data = event.raw.get("data") or {}
    session.emit("agent-end", ts, id=event.actor_id, type=event.actor, tools=flush_tools(session, event.actor_id or event.actor),
           usage_sum=data.get("tokens"), usage=data.get("usage") or None, calls=data.get("calls"), ms=data.get("ms"),
           tc=data.get("tool_calls") or None)


def markers(text: str) -> set:
    out = set()
    for match in MARKER.finditer(text or ""):
        out.add((match.group(1), match.group(2), match.group(3), match.group(4)))
    return out


def note_markers(session: Session, new: str, old: str, ts) -> None:
    done = set(session.state.get("markers") or [])
    for phase, kind, sess, number in sorted(markers(new) - markers(old), key=lambda marker: (marker[1], int(marker[3] or 0))):
        key = f"{phase}-{kind}-{sess}-{number}"
        if key in done:
            continue
        done.add(key)
        session.emit("marker", ts, phase=phase, kind=kind, n=int(number) if number else None, of=sess[:8] if sess != session.sid else None)
    session.state["markers"] = sorted(done)


def count(session: Session, event: _common.Event) -> None:
    who = event.actor_id or (None if event.is_main else event.actor) or "main"
    for channel in channels(event.tool_name, event.tool_kind, event.tool_input):
        counts = session.state.setdefault("counts", {}).setdefault(who, {})
        counts[channel] = counts.get(channel, 0) + 1


def bash_journal(session: Session, cmd: str, cwd: str, ts) -> None:
    if J_WRITE.search(cmd):
        match = JOURNAL_IN.search(cmd)
        if match:
            path = os.path.expanduser(match.group(0))
            session.bind(path if os.path.isabs(path) else os.path.join(cwd, path), ts)
            note_markers(session, cmd, "", ts)


def is_sub(event: _common.Event) -> bool:
    return bool(event.actor_id) or not event.is_main


def commits_made(cwd: str, duration_ms) -> list[tuple[str, str]]:
    """Commits created by this shell call: git over the call's time window, not the command output (output lies both
    ways: a failed commit prints the old HEAD). `duration_ms` comes from the event's `data`."""
    end = time.time()
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end - (duration_ms or 0) / 1000 - 2))
    until = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end + 1))
    try:
        out = subprocess.run(["git", "log", "HEAD", f"--since={since}", f"--until={until}", "-n", "20", "--format=%h%x1f%s"],
                             cwd=cwd if cwd and os.path.isdir(cwd) else None, capture_output=True, text=True,
                             timeout=5).stdout
    except Exception:  # noqa: BLE001
        out = ""
    return [tuple(line.split("\x1f", 1)) for line in out.splitlines() if "\x1f" in line]


def emit_commits(session: Session, cmd: str, event: _common.Event, ts) -> None:
    if not re.search(r"\bcommit\b", cmd):
        return
    made = commits_made(event.cwd or "", (event.raw.get("data") or {}).get("duration_ms"))
    branch = _common.current_branch(event.cwd) if made else None
    for sha, subj in made:
        session.emit("commit", ts, sha=sha, branch=branch, subject=redact(subj)[:160])


CHECK = re.compile(r"(?:^|[\s/;&|(])scripts/(?:(?:run|guards|checks|cases|automation)/)?([\w-]+)\.py(?:\s+([a-z][\w-]*))?")
EXIT = re.compile(r"(?:Exit code|exit code|exit status)[:\s]+(\d+)")


def check_result(event: _common.Event, failed: bool) -> tuple[int | None, str | None, str]:
    """(exit code, status, first reason) of a shell call, from the tool output: the script's JSON on stdout
    (``status``, ``violations``), the exit code a failed call reports, the last stderr line."""
    out = event.tool_output if isinstance(event.tool_output, dict) else {}
    stdout = out.get("stdout") if isinstance(out.get("stdout"), str) else (event.tool_output if isinstance(event.tool_output, str) else "")
    err = out.get("stderr") if isinstance(out.get("stderr"), str) else ""
    etxt = event.tool_error if isinstance(event.tool_error, str) else (json.dumps(event.tool_error) if event.tool_error else "")
    code = None
    match = EXIT.search(etxt or "")
    if match:
        code = int(match.group(1))
    elif not failed:
        code = 0
    status, reason = None, ""
    i = (stdout or "").find("{")
    if i >= 0:
        try:
            answer = json.JSONDecoder().raw_decode(stdout[i:])[0]
            if isinstance(answer, dict):
                status = answer.get("status")
                violations = answer.get("violations") or []
                reason = str(violations[0]) if violations else ""
        except ValueError:
            pass
    if not status:
        status = {0: "pass", 2: "violation", 3: "config", 4: "input", 64: "usage", 1: "error"}.get(code, "failed" if failed else None)
    if not reason and (failed or (code or 0) != 0):
        lines = [line.strip() for line in ((err or "") + "\n" + (etxt or "")).splitlines() if line.strip() and not EXIT.match(line.strip())]
        reason = lines[-1] if lines else ""
    return code, status, redact(reason)[:160]


def emit_checks(session: Session, event: _common.Event, ts, failed: bool) -> None:
    if event.tool_kind != "shell":
        return
    hits = CHECK.findall(event.command or "")
    if not hits:
        return
    code, status, reason = check_result(event, failed)
    for i, (name, sub) in enumerate(hits):
        last = i == len(hits) - 1               # in a chain only the last script's result is known
        session.emit("check", ts, script=name + ".py", sub=sub or None, exit=code if last else None,
               status=status if last else None, reason=reason if last else None,
               by=None if event.is_main else (event.actor or "subagent"))


def on_guard(session: Session, event: _common.Event, ts) -> None:
    data = event.raw.get("data") or {}
    session.emit("guard", ts, gates=[str(gate) for gate in data.get("gates") or []][:6], tool=data.get("tool") or None,
           reason=redact(str(data.get("reason") or ""))[:200], by=None if event.is_main else (event.actor or "subagent"))


def on_tool_failed(session: Session, event: _common.Event, ts) -> None:
    """A failed call (exit != 0, tool error). Failed calls still count as channel use, and a chain `write journal &&
    git commit` whose commit gate failed did write the journal; `git commit && git push` with a failed push did commit."""
    count(session, event)
    emit_checks(session, event, ts, failed=True)
    if is_sub(event) or event.tool_kind != "shell":
        return
    bash_journal(session, event.command, event.cwd or "", ts)
    emit_commits(session, event.command, event, ts)


def on_tool_after(session: Session, event: _common.Event, ts) -> None:
    kind, inp = event.tool_kind, event.tool_input
    count(session, event)
    emit_checks(session, event, ts, failed=False)
    if is_sub(event):
        return                              # inside a sub-agent only the channel counter and the check rows run
    out = event.tool_output if isinstance(event.tool_output, dict) else {}
    cwd = event.cwd or ""
    if kind == "spawn":
        session.emit("agent", ts, id=out.get("agent_id"), type=inp.get("role") or "general",
               model=out.get("model") or inp.get("model"), effort=inp.get("effort"), desc=(inp.get("description") or "")[:120],
               bg=out.get("background"), tokens=out.get("tokens"), calls=out.get("calls"), ms=out.get("ms"))
    elif kind == "gate" and inp.get("ask") and inp.get("options"):
        opts = [option for option in inp["options"]]
        labels = [(option.get("label") or option.get("action") or "") if isinstance(option, dict) else str(option) for option in opts]
        session.state["gate_opts"] = [[norm((option.get("message") or option.get("label")) if isinstance(option, dict) else option), lab]
                             for option, lab in zip(opts, labels, strict=False)]
        session.state["turn_gate"] = True
        session.emit("gate", ts, via="gate", ask=redact(inp["ask"])[:200], options=labels)
    elif kind == "ask_human":
        question = inp.get("question") or ""
        ans = inp.get("answers") if inp.get("answers") is not None else out.get("answers")
        ans_txt = " | ".join(str(answer) for answer in ans.values()) if isinstance(ans, dict) else \
            (" | ".join(map(str, ans)) if isinstance(ans, list) else str(ans or ""))
        session.emit("gate", ts, via="ask", ask=redact(question)[:200],
               options=[option.get("label", "") if isinstance(option, dict) else str(option) for option in (inp.get("options") or [])][:12],
               answer=redact(ans_txt)[:200])
    elif event.tool_name.lower() == "skill" or inp.get("skill"):
        session.emit("skill", ts, name=inp.get("skill") or inp.get("name"), args=redact(inp.get("args") or "")[:160])
    elif kind in ("write", "edit"):
        file_path = inp.get("path") or ""
        if JOURNAL.search(file_path):
            session.bind(file_path if os.path.isabs(file_path) else os.path.join(cwd, file_path), ts)
            note_markers(session, inp.get("content") or "", inp.get("old") or "", ts)
    elif kind == "shell":
        bash_journal(session, event.command, cwd, ts)
        emit_commits(session, event.command, event, ts)


def on_session_end(session: Session, event: _common.Event, ts) -> None:
    data = event.raw.get("data") or {}
    session.emit("end", ts, reason=data.get("reason"), usage=data.get("usage") or None, tools=flush_tools(session, "main"),
           tc=data.get("tool_calls") or None)


HANDLERS = {"session.start": on_start, "prompt": on_prompt, "turn.end": on_turn_end, "compact": on_compact,
            "actor.start": on_actor_start, "actor.end": on_actor_end, "tool.after": on_tool_after,
            "tool.failed": on_tool_failed, "session.end": on_session_end, "guard.block": on_guard}


def protect(event: _common.Event) -> str | None:
    """tool.before: the event file is written only by the harness - writes by the model are blocked. Returns the
    offending target, or None."""
    if event.tool_kind in ("write", "edit") and event.path.endswith(".events.jsonl"):
        return event.path
    if event.tool_kind == "shell":
        cmd = event.command
        # A script may open the event file in a heredoc: the path can be in the body only.
        if ".events.jsonl" in cmd and "run-events.py" not in cmd.split("<<", 1)[0] and EV_WRITE.search(cmd):
            return "shell command"
    return None


def handle(event: _common.Event) -> int:
    if event.kind == "tool.before":
        hit = protect(event)
        if hit:
            msg = (f"{rel(hit)}: the run event file is written by the harness (hooks, run-events.py), not by the "
                   "model. Put a missing fact into the run journal as prose with a label; bind a session with "
                   "`run-events.py attach <session> <journal.md>`.")
            return _common.verdict("run-events", [msg])
        if event.session_id and not is_sub(event) and event.tool_kind == "shell" and GIT_COMMIT.search(event.command):
            session = Session(event.session_id)      # before a commit: pull phase tails from other worktrees
            try:
                if session.state.get("bound"):
                    session.pull_later = True
            finally:
                session.close()
        _common.emit({"gate": "run-events", "status": "pass"})
        return EXIT_OK
    if not event.session_id or event.kind not in HANDLERS:
        _common.emit({"gate": "run-events", "status": "pass", "recorded": False})
        return EXIT_OK
    session = Session(event.session_id)
    try:
        HANDLERS[event.kind](session, event, event.ts)
    finally:
        session.close()
    _common.emit({"gate": "run-events", "status": "pass", "recorded": True, "kind": event.kind})
    return EXIT_OK


def cmd_hook(cfg_arg) -> int:
    event = _common.read_event()
    configure(_config.load_for_dir(cfg_arg, event.cwd))
    try:
        return handle(event)
    except (_config.ConfigError, InputError):
        raise
    except Exception as error:  # noqa: BLE001 - recording must not take the work down, but never be silent
        print(f"run-events: event {event.kind} not recorded: {type(error).__name__}: {error}", file=sys.stderr)
        return EXIT_ERROR


# -- reader -------------------------------------------------------------------------------------------------

def toplevel(path: str):
    top = _common.git_toplevel(path)
    return str(top) if top else None


def unbound_sessions(journal: str, known: set) -> list[str]:
    """Sessions of THIS machine that invoked the skill in the same repo but never wrote a journal, so their events
    are not in the file. Their buffer stays on the machine - that is what we look for."""
    top = toplevel(os.path.dirname(os.path.abspath(journal)))
    out = []
    for buffer_file in glob.glob(os.path.join(BUF, "*.jsonl")):
        sid = os.path.basename(buffer_file)[:-6]
        if any(known_sid.startswith(sid[:8]) for known_sid in known):
            continue
        used, cwd = False, None
        for line in open(buffer_file, encoding="utf-8", errors="ignore"):
            try:
                row = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            if row.get("ev") == "session" and row.get("cwd") and not cwd:
                cwd = row["cwd"]
            if (row.get("ev") == "skill" and row.get("name") in SKILL_NAMES) or \
                    (row.get("ev") == "prompt" and row.get("kind") == "command" and row.get("name") in SKILL_NAMES):
                used = True
        if used and cwd and os.path.isdir(cwd) and toplevel(cwd) == top:
            out.append(sid)
    return sorted(out)


def tail_gaps(path: str, known: set) -> list[tuple[str, int]]:
    """Sessions of the file whose events in THIS machine's buffer outnumber those in the file: the tail stayed in
    another worktree."""
    try:
        have = set(open(path, encoding="utf-8").read().splitlines())
    except OSError:
        return []
    out = []
    for sid in known:
        try:
            state = json.load(open(os.path.join(BUF, sid + ".state"), encoding="utf-8"))
            data = open(os.path.join(BUF, sid + ".jsonl"), "rb").read()
        except Exception:  # noqa: BLE001
            continue
        if os.path.basename(state.get("bound") or "") != os.path.basename(path):
            continue
        data = data[:data.rfind(b"\n") + 1]
        data = data[bound_start(data, state.get("bound_from")):]
        missing = sum(1 for line in data.decode("utf-8", "ignore").splitlines() if line and line not in have)
        if missing:
            out.append((sid, missing))
    return out


def events_path(arg: str):
    if arg.endswith(".md"):
        return arg[:-3] + ".events.jsonl", arg
    journal = arg[:-len(".events.jsonl")] + ".md" if arg.endswith(".events.jsonl") else None
    return arg, journal


def cmd_show(cfg_arg, target: str, as_json: bool) -> int:
    path, journal = events_path(target)
    configure(_config.load(cfg_arg, os.path.dirname(os.path.abspath(path))))
    if not os.path.isfile(path):
        raise InputError(f"{path}: there is no event file - there are NO harness facts for this run (this is not zero "
                         "events). Runs recorded before the harness hooks existed have none.")
    journal_text = open(journal, encoding="utf-8").read() if journal and os.path.isfile(journal) else ""
    summary = summarize(read_events(path), journal_text)
    if as_json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
        return EXIT_OK
    print(f"source: {path} - {summary['events']} events (UTC), {len(summary['sessions'])} sessions")
    print("\n-- Sessions")
    for session in summary["sessions"]:
        print(f"  {session['sid'][:8]}  {session.get('host') or '?'}  {session['first'][:16]} -> {session['last'][:16]}  branch {session.get('branch') or '?'}"
              f"  peak context {session.get('peak_ctx', '-')}" + (f"  tokens {_usage.fmt_tokens(session['tokens'])}" if session.get("tokens") else "")
              + (f"  end: {session['end']}" if session.get("end") else ""))
    print("\n-- Phases (commits with a phase in the subject; an event belongs to the phase of the NEXT such commit)")
    groups = []
    for phase_row in summary["phases"]:
        if groups and groups[-1][0] == phase_row["phase"]:
            groups[-1][2], groups[-1][3] = phase_row["ts"], groups[-1][3] + 1
        else:
            groups.append([phase_row["phase"], phase_row["ts"], phase_row["ts"], 1])
    for phase, start, end, count in groups:
        print(f"  {phase:<8} {start[:16]}" + (f" ... {end[5:16]}" if count > 1 else "") + f"  commits {count}")
    if not groups:
        print("  no commit has a phase in its subject - the phase of the events is unknown (-)")
    print(f"\n-- Sub-agents: {len(summary['agents'])}")
    by_role = {}
    for agent in summary["agents"]:
        key = f"{agent.get('type', '?')}/{(agent.get('model') or '?')}"
        by_role[key] = by_role.get(key, 0) + 1
    if by_role:
        print("  " + " | ".join(f"{key} x{value}" for key, value in sorted(by_role.items(), key=lambda item: -item[1])))
    for agent in summary["agents"]:
        tools = ", ".join(f"{key} {value}" for key, value in (agent.get("tools") or {}).items())
        print(f"  [{agent['phase']}] {agent['ts'][5:16]} {agent.get('type', '?')} \"{agent.get('desc', '')}\""
              + (f" | model {agent['model']}" if agent.get("model") else "")
              + (f" | effort {agent['effort']} (requested)" if agent.get("effort") else "")
              + (f" | tokens {agent['tokens']}" if agent.get("tokens") else "")
              + (f" | usage sum {agent['usage_sum']}" if agent.get("usage_sum") else "")
              + (f" | calls {agent['calls']}" if agent.get("calls") is not None else "")
              + (f" | {tools}" if tools else "") + (" | nested" if agent.get("nested") else ""))
    print("\n-- Channels (calls)")
    for key in sorted(set(summary["channels"]["main"]) | set(summary["channels"]["subagents"])):
        print(f"  {key:<13} main {summary['channels']['main'].get(key, 0):>5} | sub-agents {summary['channels']['subagents'].get(key, 0):>5}")
    print(f"\n-- Gates and answers: {len(summary['gates'])}  (human messages: {summary['prompts']['human']}, clicks: {summary['prompts']['click']})")
    for gate in summary["gates"]:
        print(f"  [{gate['phase']}] {gate['ts'][:16]} ({gate['via']}) {(gate.get('ask') or '')[-110:]!r}\n      -> {gate.get('kind', '')} {(gate.get('answer') or '')[:110]!r}")
    print_usage(summary["usage"], _usage.Prices(CFG))
    print(f"\n-- Checks (package scripts run from a shell): {sum(check['runs'] for check in summary['checks'].values())}")
    for name, check in sorted(summary["checks"].items()):
        print(f"  {name:<28} runs {check['runs']:>3} | not passed {check['failed']:>3} | last {check['last'] or '-'}")
    print(f"-- Guard blocks: {sum(summary['guards'].values())}" + "".join(f"\n  {gate}: {count}" for gate, count in sorted(summary["guards"].items())))
    print("\n-- Journal markers: " + (", ".join(f"{marker['phase']}-{marker['kind']}{' ' + str(marker['n']) if marker.get('n') else ''}" for marker in summary["markers"]) or "-"))
    print(f"-- Compactions: {len(summary['compacts'])}" + "".join(f"\n  {check['ts'][:16]} {check['trigger']}: {check['pre']} -> {check['post']}" for check in summary["compacts"]))
    lost = unbound_sessions(journal or path, {session["sid"] for session in summary["sessions"]})
    if lost:
        print("\nWARNING: sessions on this machine that used the skill in this repo but did not write a journal - "
              "their events are not in the file: " + ", ".join(sid[:8] for sid in lost)
              + f"\n   they belong to the run -> `run-events.py attach <session> {rel(journal or path)}`")
    gaps = [gate for gate in tail_gaps(path, {session["sid"] for session in summary["sessions"]}) if gate[0] not in summary["replayed"]]
    if gaps:
        print("\nWARNING: session tails left in another worktree (in this machine's buffer, not in the file): "
              + ", ".join(f"{sid[:8]} - {count}" for sid, count in gaps)
              + f"\n   pull them -> `run-events.py attach <session> {rel(journal or path)}`")
    if summary["journal_sessions_without_events"]:
        print("\nWARNING: sessions the journal names but that have no events (the journal was not written by them, "
              "or the harness hooks were not installed): " + ", ".join(marker[:8] for marker in summary["journal_sessions_without_events"]))
    return EXIT_OK


def print_usage(usage: dict, prices) -> None:
    print("\n-- Tokens and API-equivalent cost (tokens x [pricing.models]; not a bill)")
    if not _usage.total(usage["run"]):
        print("  no usage rows (event files written before per-model usage, or hooks without --scan)")
        return
    rows = [("run", usage["run"])] + [(f"phase {key}", acc) for key, acc in usage["phases"].items()] + \
           [(f"session {key[:8]}", acc) for key, acc in usage["sessions"].items()]
    for name, acc in rows:
        amount, miss = prices.cost(acc) if prices.table else (None, [])
        cost = "" if amount is None else f" | {'≥ ' if miss or acc['unsplit'] else ''}{_usage.money(amount, prices.currency)}"
        print(f"  {name:<16} {_usage.describe(acc)}{cost}")
    for model, row in sorted(usage["run"]["models"].items()):
        price = prices.price_for(model)
        print(f"  model {model}: " + " · ".join(f"{_usage.LABELS[key]} {_usage.fmt_tokens(row[key])}" for key in _usage.KEYS)
              + ("" if price else " | no price in [pricing.models]"))
    if not prices.table:
        print("  cost: not configured - fill [pricing.models] (references/setup.md §\"Token prices\")")
    elif prices.as_of:
        print(f"  prices as of {prices.as_of}" + (f" ({prices.source})" if prices.source else ""))


def print_top(usage: dict, top: int, budget: int) -> None:
    fmt = _usage.fmt_tokens
    print(f"\n-- Heaviest main-session turns (top {top}) - a turn re-reads its whole context on every call")
    for tok, ts, phase, sid, ctx in usage["top_turns"][:top]:
        flag = " ⚠" if budget and ctx and ctx > budget else ""
        print(f"  {fmt(tok):>7}  [{phase}] {ts[5:16]} session {str(sid)[:8]}  context {fmt(ctx or 0)}{flag}")
    print(f"-- Heaviest sub-agents (top {top})")
    for tok, ts, phase, typ, desc in usage["top_agents"][:top]:
        relaunch_note = " (re-launch)" if _usage.RELAUNCH.search(desc or "") else ""
        print(f"  {fmt(tok):>7}  [{phase}] {ts[5:16]} {typ}: {(desc or '')[:70]}{relaunch_note}")
    if usage.get("relaunch"):
        print("-- Re-launched sub-agents by phase: " + ", ".join(f"{phase} {fmt(tokens)}" for phase, tokens in usage["relaunch"].items()))
    if budget:
        over = {phase: tokens for phase, tokens in (usage.get("peak") or {}).items() if tokens > budget}
        print(f"-- Peak context over the budget ({fmt(budget)}, guards.context_budget): "
              + (", ".join(f"{phase} {fmt(tokens)}" for phase, tokens in over.items()) or "none"))


def cmd_usage(cfg_arg, target: str, phase: str | None, as_json: bool, top: int = 0) -> int:
    """The `Tokens:` line of a gate report (with --phase), or the usage table of the run."""
    path, journal = events_path(target)
    configure(_config.load(cfg_arg, os.path.dirname(os.path.abspath(path))))
    prices = _usage.Prices(CFG)
    probs = prices.problems()
    if probs:
        raise _config.ConfigError("; ".join(probs))
    if not os.path.isfile(path):
        line, status, usage = ("Tokens: not recorded - no event file (the harness hooks did not run for this run)", "ok",
                           None)
    else:
        journal_text = open(journal, encoding="utf-8").read() if journal and os.path.isfile(journal) else ""
        usage = summarize(read_events(path), journal_text)["usage"]
        line, status = _usage.gate_line(usage, prices, phase or "run",
                                        context_budget=int(CFG.get("guards.context_budget") or 0))
    ask = status == "over" and prices.action == "ask"
    if as_json:
        print(json.dumps({"line": line, "status": status, "ask": ask, "usage": usage}, ensure_ascii=False, indent=1))
    elif phase or usage is None:
        print(line)
    else:
        print_usage(usage, prices)
    if top and usage is not None and not as_json:
        print_top(usage, top, int(CFG.get("guards.context_budget") or 0))
    if ask:
        print("over budget and pricing.budget_action = \"ask\": the gate asks the human whether to go on "
              "(a decision item)", file=sys.stderr)
        return EXIT_VIOLATION
    return EXIT_OK


def cmd_otel(cfg_arg, target: str, phase: str | None, final: bool, dry: bool) -> int:
    """Send the run's QA traces and metrics to cfg.observability.endpoint (OTLP/HTTP JSON). Never blocks a gate:
    a disabled exporter or an unreachable backend is a status in the JSON, exit 0."""
    path, journal = events_path(target)
    configure(_config.load(cfg_arg, os.path.dirname(os.path.abspath(path))))
    if str(CFG.get("observability.enabled") or "no") != "yes" and not dry:
        _common.emit({"gate": "run-events", "action": "otel", "status": "disabled",
                      "hint": "set [observability] enabled = \"yes\" (references/setup.md §\"Observability\")"})
        return EXIT_OK
    if not os.path.isfile(path):
        _common.emit({"gate": "run-events", "action": "otel", "status": "skipped", "reason": f"no event file {rel(path)}"})
        return EXIT_OK
    evs = read_events(path)
    journal_text = open(journal, encoding="utf-8").read() if journal and os.path.isfile(journal) else ""
    summary = summarize(evs, journal_text)
    run = os.path.basename(path)[:-len(".events.jsonl")]
    project = str(CFG.get("project.name") or "project")
    builder = _otel.Builder(run, project, evs, summary, phase_labeller(evs), phase, _usage.Prices(CFG), CFG.channel_prefixes())
    builder.build_spans(final)
    sent = _otel.load_sent(run)
    new = [span for span in builder.spans if span["spanId"] not in sent]
    traces, mets = _otel.payloads(str(CFG.get("observability.service_name") or "quality-runner"),
                                  {"qr.project": project}, new, builder.metrics())
    if dry:
        print(json.dumps({"traces": traces, "metrics": mets}, ensure_ascii=False, indent=1))
        return EXIT_OK
    exporter = _otel.OtlpHttpExporter(CFG)
    base = exporter.endpoint
    try:
        exporter.send(traces if new else None, mets, lambda: _otel.save_sent(run, sent | {span["spanId"] for span in new}))
    except Exception as error:  # noqa: BLE001 - a backend problem must never stop a run
        print(f"observability: export to {base} failed ({type(error).__name__}: {str(error)[:160]}) - the run goes on; "
              "nothing is lost, the next export sends the same spans", file=sys.stderr)
        _common.emit({"gate": "run-events", "action": "otel", "status": "failed", "endpoint": base,
                      "error": f"{type(error).__name__}: {str(error)[:200]}"})
        return EXIT_OK
    _common.emit({"gate": "run-events", "action": "otel", "status": "sent", "endpoint": base, "trace_id": builder.trace,
                  "spans": len(new), "metrics": len(mets["resourceMetrics"][0]["scopeMetrics"][0]["metrics"])})
    return EXIT_OK


def cmd_attach(cfg_arg, sid: str, journal: str) -> int:
    configure(_config.load(cfg_arg, os.path.dirname(os.path.abspath(journal))))
    if not JOURNAL.search(journal):
        raise UsageError(f"attach: {journal} is not a run journal ({RUNS_REL}/<run>.md)")
    cands = glob.glob(os.path.join(BUF, f"{sid}*.jsonl"))
    if len(cands) != 1:
        raise InputError(f"buffer of session {sid}: found {len(cands)} under {BUF} - exactly one is needed.")
    session = Session(os.path.basename(cands[0])[:-6])
    dst = os.path.abspath(journal)[:-3] + ".events.jsonl"
    bound = session.state.get("bound")
    # The same journal name (here or in another worktree) is the same run: pull the missing rows, do not rebind.
    sib = bound and os.path.basename(bound) == os.path.basename(dst) and same_repo(bound, dst)
    try:
        if not sib:
            session.bind(os.path.abspath(journal), None)
    finally:
        session.close()
    if sib:
        _common.emit({"gate": "run-events", "status": "pass", "action": "pulled", "events": pull(dst, also=session.sid),
                      "file": rel(dst)})
    else:
        _common.emit({"gate": "run-events", "status": "pass", "action": "attached", "session": session.sid,
                      "file": rel(session.state["bound"])})
    return EXIT_OK


def cmd_tools(cfg_arg, target: str, phase: str | None, as_json: bool) -> int:
    """Tool calls by phase, actor and tool, and the tool choices for jobs with an expected tool."""
    path, journal = events_path(target)
    configure(_config.load(cfg_arg, os.path.dirname(os.path.abspath(path))))
    if not os.path.isfile(path):
        raise InputError(f"no event file {rel(path)}")
    evs = read_events(path)
    rows = summarize(evs)["tools"]
    if phase:
        rows = [row for row in rows if row["phase"] == phase]
    choice = _tools.choices(rows, CFG.channel_prefixes())
    if as_json:
        print(json.dumps({"tools": rows, "choices": choice}, ensure_ascii=False, indent=1))
        return EXIT_OK
    if not rows:
        print("no tool calls recorded (the transcript scan adds them from this version on)")
        return EXIT_OK
    print(f"{'phase':<9} {'actor':<18} {'tool':<44} {'calls':>6} {'failed':>6} {'denied':>6} {'avg s':>7} {'max s':>7}")
    for row in sorted(rows, key=lambda row: (row["phase"], row["actor"], -row["calls"])):
        ran = row["calls"] - row["denied"]
        avg = row["ms"] / ran / 1000 if ran else 0
        print(f"{row['phase']:<9} {row['actor'][:18]:<18} {row['key'][:44]:<44} {row['calls']:>6} {row['failed']:>6} "
              f"{row['denied']:>6} {avg:>7.1f} {row['max_ms'] / 1000:>7.1f}")
    if choice:
        print("\ntool choice (job: tool -> expected)")
        for choice_row in choice:
            print(f"  {choice_row['phase']:<9} {choice_row['job']:<8} {choice_row['tool']:<32} {choice_row['expected']:<6} {choice_row['calls']}")
    return EXIT_OK


def build_parser() -> _common.Parser:
    parser = _common.make_parser("run-events.py", __doc__)
    sub = parser.add_subparsers(dest="cmd", required=True, metavar="{hook,show,usage,tools,otel,attach}")
    sub.add_parser("hook", help="record one normalized event from stdin (hook entry point); tool.before blocks "
                   "writes to *.events.jsonl with exit 2")
    show_cmd = sub.add_parser("show", help="print the facts of a run (human text, or --json)")
    show_cmd.add_argument("target", help="<journal.md> or <file.events.jsonl>")
    show_cmd.add_argument("--json", action="store_true", help="print the summary as JSON")
    usage_cmd = sub.add_parser("usage", help="tokens and API-equivalent cost: the `Tokens:` line of a gate report "
                        "(--phase), or the run's table; exit 2 when over budget and pricing.budget_action = ask")
    usage_cmd.add_argument("target", help="<journal.md> or <file.events.jsonl>")
    usage_cmd.add_argument("--phase", choices=[f"P{i}" for i in range(1, 7)], help="the phase the gate closes")
    usage_cmd.add_argument("--json", action="store_true", help="print line, status and usage as JSON")
    usage_cmd.add_argument("--top", type=int, default=0, metavar="N", help="also list the N heaviest turns and sub-agents, "
                    "re-launched sub-agents and phases whose context went over guards.context_budget")
    tools_cmd = sub.add_parser("tools", help="tool calls by phase, actor and tool (calls, failed, denied, time) and the "
                        "tool choice for jobs with an expected tool (browser, API)")
    tools_cmd.add_argument("target", help="<journal.md> or <file.events.jsonl>")
    tools_cmd.add_argument("--phase", help="only this phase label (P1 ... P6, `after P3`)")
    tools_cmd.add_argument("--json", action="store_true", help="print rows and choices as JSON")
    otel_cmd = sub.add_parser("otel", help="send the run's QA traces and metrics over OTLP/HTTP ([observability]); "
                        "never blocks: exit 0 with a status")
    otel_cmd.add_argument("target", help="<journal.md> or <file.events.jsonl>")
    otel_cmd.add_argument("--phase", choices=[f"P{i}" for i in range(1, 7)],
                    help="the phase whose gate is shown: rows after the last phase commit belong to it")
    otel_cmd.add_argument("--final", action="store_true", help="also send the run span (Phase 6 closure)")
    otel_cmd.add_argument("--dry-run", action="store_true", help="print the OTLP JSON, send nothing, remember nothing")
    attach_cmd = sub.add_parser("attach", help="bind a session buffer to a run journal by hand")
    attach_cmd.add_argument("session", help="session id (prefix is enough when unique)")
    attach_cmd.add_argument("journal", help="<qa.runs>/<run>.md")
    return parser


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    args = build_parser().parse_args(argv)
    if args.cmd == "hook":
        return cmd_hook(cfg_arg)
    if args.cmd == "show":
        return cmd_show(cfg_arg, args.target, args.json)
    if args.cmd == "usage":
        return cmd_usage(cfg_arg, args.target, args.phase, args.json, args.top)
    if args.cmd == "tools":
        return cmd_tools(cfg_arg, args.target, args.phase, args.json)
    if args.cmd == "otel":
        return cmd_otel(cfg_arg, args.target, args.phase, args.final, args.dry_run)
    return cmd_attach(cfg_arg, args.session, args.journal)


if __name__ == "__main__":
    _common.run(main)
