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
    pats: dict[str, list[str]] = {k: list(v) for k, v in BUILTIN_CMD.items()}
    api_tool = str(cfg.get("channels.api.tool") or "").strip()
    words = api_tool.split()
    if len(words) >= 2 and api_tool.lower() not in ("none", "human"):
        # A wrapper such as `python3 tools/api.py …`: its program + script name is the project's API sender.
        pats["rest"].append(re.escape(" ".join(words[:2])))
    for ch, v in (cfg.get("guards.channel_command_patterns") or {}).items():
        pats.setdefault(ch, []).extend([v] if isinstance(v, str) else list(v))
    for ch, ps in pats.items():
        CH_CMDS.extend((ch, re.compile(p)) for p in ps)
    for ch, v in (cfg.get("guards.channel_tool_prefixes") or {}).items():
        CH_TOOLS.extend((p, ch) for p in ([v] if isinstance(v, str) else v))


def channels(name: str, kind: str, inp: dict) -> list[str]:
    """Channels of the run that this tool call is (empty - not a channel)."""
    for pre, ch in CH_TOOLS:
        if name.startswith(pre):
            return [ch]
    if kind == "shell":
        cmd = (inp or {}).get("command") or ""
        seen: list[str] = []
        for ch, rx in CH_CMDS:
            if ch not in seen and rx.search(cmd):
                seen.append(ch)
        return seen
    return []


now = _common.utc_now


def redact(t) -> str:
    return SECRET.sub("«…»", t or "")


def norm(s) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().strip(".").lower()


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
            with open(self.st_path) as f:
                self.st = json.load(f)
        except Exception:  # noqa: BLE001
            self.st = {}
        self.pull_later = False

    def emit(self, ev: str, ts=None, **kw) -> None:
        rec = {"ts": ts or now(), "sid": self.sid, "ev": ev}
        rec.update({k: v for k, v in kw.items() if v not in (None, "", [], {})})
        with open(self.buf, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def bind(self, journal: str, ts) -> None:
        dst = journal[:-3] + ".events.jsonl"
        if self.st.get("bound") == dst:
            return
        if self.st.get("bound") is None:
            self.st["bound"], self.st["synced"], self.st["bound_from"] = dst, 0, 0   # first journal: the whole buffer
            self.emit("journal", ts, path=rel(journal))
            self.pull_later = True
            return
        if os.path.basename(self.st["bound"]) == os.path.basename(dst) and same_repo(self.st["bound"], dst):
            # The same journal in another worktree (the session moved): continue into the new file from the start of
            # the binding so the tail from the old directory is not lost; the reader drops duplicates.
            self.st["bound"], self.st["synced"] = dst, self.st.get("bound_from") or 0
            self.pull_later = True
            return
        # The session moved to ANOTHER journal: the new file gets events only from now on, with a repeated session head.
        self.st["bound"] = dst
        self.st["synced"] = self.st["bound_from"] = os.path.getsize(self.buf) if os.path.exists(self.buf) else 0
        if self.st.get("session_rec"):
            self.emit("session", ts, **dict(self.st["session_rec"], rebind=True))
        self.emit("journal", ts, path=rel(journal))
        self.pull_later = True

    def sync(self) -> None:
        dst = self.st.get("bound")
        if not dst or not os.path.isdir(os.path.dirname(dst)) or not os.path.exists(self.buf):
            return
        with open(self.buf, "rb") as f:
            f.seek(self.st.get("synced", 0))
            new = f.read()
        if not new.endswith(b"\n"):
            new = new[:new.rfind(b"\n") + 1]
        if new:
            with open(dst, "ab") as f:
                f.write(new)
            self.st["synced"] = self.st.get("synced", 0) + len(new)

    def close(self) -> None:
        try:
            self.sync()
            if self.pull_later and self.st.get("bound"):
                pull(self.st["bound"], self.sid)
            tmp = self.st_path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self.st, f, ensure_ascii=False)
            os.replace(tmp, self.st_path)
        finally:
            fcntl.flock(self.lockf, fcntl.LOCK_UN)
            self.lockf.close()


def repo_root(path: str) -> str:
    """Repo root from an event-file path: the directory before the runs dir, and for a worktree the one before
    the worktrees dir. Without git - the session directory may be gone."""
    i = path.find("/" + RUNS_REL + "/")
    top = path[:i] if i >= 0 else os.path.dirname(path)
    for w in WORKTREE_DIRS:
        j = top.find(w)
        if j >= 0:
            return top[:j]
    return top


def same_repo(a: str, b: str) -> bool:
    return repo_root(os.path.abspath(a)) == repo_root(os.path.abspath(b))


def bound_start(data: bytes, frm) -> int:
    """Offset in the buffer from which the session is bound to the current journal. State without an offset
    (legacy) falls back to the last `journal` event (with the rebind head before it), or the whole buffer."""
    if frm is not None:
        return frm
    marks = [m.start() for m in re.finditer(rb'(?m)^\{[^\n]*"ev": "journal"', data)]
    if len(marks) < 2:
        return 0
    k = marks[-1]
    prev = data.rfind(b"\n", 0, k - 1) + 1
    return prev if b'"rebind": true' in data[prev:k] else k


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
            st = json.load(open(stf, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        b = st.get("bound")
        if sid != own and b and (b != dst or sid == also) and os.path.basename(b) == name and same_repo(b, dst):
            sibs.append((sid, st.get("bound_from")))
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
        with open(dst, "a", encoding="utf-8") as f:
            f.writelines(l + "\n" for l in new)
    return len(new)


# -- handlers, one per normalized event kind ----------------------------------------------------------------

def tag(t: str, name: str):
    m = re.search(rf"<{name}>(.*?)</{name}>", t, re.S)
    return m.group(1).strip() if m else None


def on_start(s: Session, ev: _common.Event, ts) -> None:
    data = ev.d.get("data") or {}
    if data.get("source") == "compact":
        return                              # compaction is its own event
    cwd = ev.cwd or ""
    rec = {"host": data.get("host") or socket.gethostname(), "cwd": cwd,
           "branch": data.get("branch") or _common.current_branch(cwd), "source": data.get("source")}
    s.st["session_rec"] = {k: v for k, v in rec.items() if v}
    s.emit("session", ts, **rec)


def on_prompt(s: Session, ev: _common.Event, ts) -> None:
    raw = ev.text.strip()
    data = ev.d.get("data") or {}
    t = REMINDER.sub("", raw).strip()
    pk = data.get("prompt_kind")             # an adapter that already knows the class may say it
    if pk == "agent-done" or t.startswith("<task-notification>"):
        num = lambda k: int(tag(t, k)) if (tag(t, k) or "").isdigit() else None   # noqa: E731
        s.emit("agent-done", ts, id=tag(t, "task-id") or data.get("id"), status=tag(t, "status") or data.get("status"),
               tokens=num("subagent_tokens") or data.get("tokens"), calls=num("tool_uses") or data.get("calls"),
               ms=num("duration_ms") or data.get("ms"))
        return
    if pk == "agent-msg" or t.startswith("<agent-message"):
        s.emit("prompt", ts, kind="agent-msg", text=redact(t)[:160])
        return
    rel_hit = next((r for r in RELAYED if r in t), None)
    if pk == "relayed" or rel_hit:
        s.emit("prompt", ts, kind="relayed", text=redact(t[t.index(rel_hit):] if rel_hit else t)[:200])
        return
    if pk == "session-msg" or "<cross-session-message" in t or "Another Claude session sent a message" in t \
            or BRIEF.match(t):
        s.emit("prompt", ts, kind="session-msg", text=redact(t)[:160])
        return
    if pk == "system" or not t or re.match(r"<(side-sessions-event|ci-monitor-event|scheduled|system)", t):
        s.emit("prompt", ts, kind="system", text=(t or raw)[:80])
        return
    cmd = tag(t, "command-name")
    m = re.match(r"/([\w:.-]+)\s*(.*)", t, re.S) if cmd is None else None
    if cmd is not None or m:
        name = (cmd or m.group(1)).lstrip("/")
        args = tag(t, "command-args") if cmd is not None else m.group(2)
        s.emit("prompt", ts, kind="command", name=name, args=redact(args or "")[:160])
        return
    opts = s.st.pop("gate_opts", None) or []
    label = next((lab for msg, lab in opts if msg and norm(t) == msg), None)
    if label is not None:
        s.emit("prompt", ts, kind="click", label=label)
    else:
        s.emit("prompt", ts, kind="human", chars=len(t), text=redact(t)[:200])


def flush_tools(s: Session, who: str):
    return (s.st.get("counts") or {}).pop(who, None) or None


def on_turn_end(s: Session, ev: _common.Event, ts) -> None:
    data = ev.d.get("data") or {}
    if isinstance(data.get("ctx"), int):
        s.st["turn_ctx"] = max(s.st.get("turn_ctx", 0), data["ctx"])
    text = ev.text.strip()
    tail = text[-240:]
    form = gate_form(text)
    s.emit("turn", ts, ctx=s.st.pop("turn_ctx", None) or None, usage=data.get("usage") or None,
           tools=flush_tools(s, "main"), tc=data.get("tool_calls") or None,
           q=True if ("?" in tail or form) else None, gate_form=True if form else None,
           ask=redact(form)[:200] if form else None, cont=True if ev.in_followup_stop else None,
           gate=s.st.pop("turn_gate", None), tail=redact(tail))


def gate_form(text: str) -> str:
    """The first decision line when the text is a gate report (fixed strings, not punctuation), else ''."""
    m = GATE_DECISION.search(text or "")
    if not m or not GATE_FRAME.search(text):
        return ""
    rest = text[m.end():].strip()
    return (rest.splitlines() or [""])[0].strip() or "Decision"


def on_compact(s: Session, ev: _common.Event, ts) -> None:
    d = ev.d.get("data") or {}
    s.emit("compact", ts, trigger=d.get("trigger"), pre=d.get("pre"), post=d.get("post"))


def on_actor_start(s: Session, ev: _common.Event, ts) -> None:
    if not ev.is_main:
        s.emit("agent-start", ts, id=ev.actor_id, type=ev.actor)


def on_actor_end(s: Session, ev: _common.Event, ts) -> None:
    if ev.is_main:
        return                              # the main session ends with session.end
    d = ev.d.get("data") or {}
    s.emit("agent-end", ts, id=ev.actor_id, type=ev.actor, tools=flush_tools(s, ev.actor_id or ev.actor),
           usage_sum=d.get("tokens"), usage=d.get("usage") or None, calls=d.get("calls"), ms=d.get("ms"),
           tc=d.get("tool_calls") or None)


def markers(text: str) -> set:
    out = set()
    for m in MARKER.finditer(text or ""):
        out.add((m.group(1), m.group(2), m.group(3), m.group(4)))
    return out


def note_markers(s: Session, new: str, old: str, ts) -> None:
    done = set(s.st.get("markers") or [])
    for phase, kind, sess, n in sorted(markers(new) - markers(old), key=lambda x: (x[1], int(x[3] or 0))):
        key = f"{phase}-{kind}-{sess}-{n}"
        if key in done:
            continue
        done.add(key)
        s.emit("marker", ts, phase=phase, kind=kind, n=int(n) if n else None, of=sess[:8] if sess != s.sid else None)
    s.st["markers"] = sorted(done)


def count(s: Session, ev: _common.Event) -> None:
    who = ev.actor_id or (None if ev.is_main else ev.actor) or "main"
    for ch in channels(ev.tool_name, ev.tool_kind, ev.tool_input):
        c = s.st.setdefault("counts", {}).setdefault(who, {})
        c[ch] = c.get(ch, 0) + 1


def bash_journal(s: Session, cmd: str, cwd: str, ts) -> None:
    if J_WRITE.search(cmd):
        m = JOURNAL_IN.search(cmd)
        if m:
            path = os.path.expanduser(m.group(0))
            s.bind(path if os.path.isabs(path) else os.path.join(cwd, path), ts)
            note_markers(s, cmd, "", ts)


def is_sub(ev: _common.Event) -> bool:
    return bool(ev.actor_id) or not ev.is_main


def commits_made(cwd: str, duration_ms) -> list[tuple[str, str]]:
    """Commits created by this shell call: git over the call's time window, not the command output (output lies both
    ways: a failed commit prints the old HEAD). `duration_ms` comes from the event's `data`."""
    end = time.time()
    t0 = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end - (duration_ms or 0) / 1000 - 2))
    t1 = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end + 1))
    try:
        out = subprocess.run(["git", "log", "HEAD", f"--since={t0}", f"--until={t1}", "-n", "20", "--format=%h%x1f%s"],
                             cwd=cwd if cwd and os.path.isdir(cwd) else None, capture_output=True, text=True,
                             timeout=5).stdout
    except Exception:  # noqa: BLE001
        out = ""
    return [tuple(l.split("\x1f", 1)) for l in out.splitlines() if "\x1f" in l]


def emit_commits(s: Session, cmd: str, ev: _common.Event, ts) -> None:
    if not re.search(r"\bcommit\b", cmd):
        return
    made = commits_made(ev.cwd or "", (ev.d.get("data") or {}).get("duration_ms"))
    br = _common.current_branch(ev.cwd) if made else None
    for sha, subj in made:
        s.emit("commit", ts, sha=sha, branch=br, subject=redact(subj)[:160])


CHECK = re.compile(r"(?:^|[\s/;&|(])scripts/(?:(?:run|guards|checks|cases)/)?([\w-]+)\.py(?:\s+([a-z][\w-]*))?")
EXIT = re.compile(r"(?:Exit code|exit code|exit status)[:\s]+(\d+)")


def check_result(ev: _common.Event, failed: bool) -> tuple[int | None, str | None, str]:
    """(exit code, status, first reason) of a shell call, from the tool output: the script's JSON on stdout
    (``status``, ``violations``), the exit code a failed call reports, the last stderr line."""
    out = ev.tool_output if isinstance(ev.tool_output, dict) else {}
    stdout = out.get("stdout") if isinstance(out.get("stdout"), str) else (ev.tool_output if isinstance(ev.tool_output, str) else "")
    err = out.get("stderr") if isinstance(out.get("stderr"), str) else ""
    etxt = ev.tool_error if isinstance(ev.tool_error, str) else (json.dumps(ev.tool_error) if ev.tool_error else "")
    code = None
    m = EXIT.search(etxt or "")
    if m:
        code = int(m.group(1))
    elif not failed:
        code = 0
    status, reason = None, ""
    i = (stdout or "").find("{")
    if i >= 0:
        try:
            d = json.JSONDecoder().raw_decode(stdout[i:])[0]
            if isinstance(d, dict):
                status = d.get("status")
                v = d.get("violations") or []
                reason = str(v[0]) if v else ""
        except ValueError:
            pass
    if not status:
        status = {0: "pass", 2: "violation", 3: "config", 4: "input", 64: "usage", 1: "error"}.get(code, "failed" if failed else None)
    if not reason and (failed or (code or 0) != 0):
        lines = [l.strip() for l in ((err or "") + "\n" + (etxt or "")).splitlines() if l.strip() and not EXIT.match(l.strip())]
        reason = lines[-1] if lines else ""
    return code, status, redact(reason)[:160]


def emit_checks(s: Session, ev: _common.Event, ts, failed: bool) -> None:
    if ev.tool_kind != "shell":
        return
    hits = CHECK.findall(ev.command or "")
    if not hits:
        return
    code, status, reason = check_result(ev, failed)
    for i, (name, sub) in enumerate(hits):
        last = i == len(hits) - 1               # in a chain only the last script's result is known
        s.emit("check", ts, script=name + ".py", sub=sub or None, exit=code if last else None,
               status=status if last else None, reason=reason if last else None,
               by=None if ev.is_main else (ev.actor or "subagent"))


def on_guard(s: Session, ev: _common.Event, ts) -> None:
    d = ev.d.get("data") or {}
    s.emit("guard", ts, gates=[str(g) for g in d.get("gates") or []][:6], tool=d.get("tool") or None,
           reason=redact(str(d.get("reason") or ""))[:200], by=None if ev.is_main else (ev.actor or "subagent"))


def on_tool_failed(s: Session, ev: _common.Event, ts) -> None:
    """A failed call (exit != 0, tool error). Failed calls still count as channel use, and a chain `write journal &&
    git commit` whose commit gate failed did write the journal; `git commit && git push` with a failed push did commit."""
    count(s, ev)
    emit_checks(s, ev, ts, failed=True)
    if is_sub(ev) or ev.tool_kind != "shell":
        return
    bash_journal(s, ev.command, ev.cwd or "", ts)
    emit_commits(s, ev.command, ev, ts)


def on_tool_after(s: Session, ev: _common.Event, ts) -> None:
    kind, inp = ev.tool_kind, ev.tool_input
    count(s, ev)
    emit_checks(s, ev, ts, failed=False)
    if is_sub(ev):
        return                              # inside a sub-agent only the channel counter and the check rows run
    out = ev.tool_output if isinstance(ev.tool_output, dict) else {}
    cwd = ev.cwd or ""
    if kind == "spawn":
        s.emit("agent", ts, id=out.get("agent_id"), type=inp.get("role") or "general",
               model=out.get("model") or inp.get("model"), effort=inp.get("effort"), desc=(inp.get("description") or "")[:120],
               bg=out.get("background"), tokens=out.get("tokens"), calls=out.get("calls"), ms=out.get("ms"))
    elif kind == "gate" and inp.get("ask") and inp.get("options"):
        opts = [o for o in inp["options"]]
        labels = [(o.get("label") or o.get("action") or "") if isinstance(o, dict) else str(o) for o in opts]
        s.st["gate_opts"] = [[norm((o.get("message") or o.get("label")) if isinstance(o, dict) else o), lab]
                             for o, lab in zip(opts, labels, strict=False)]
        s.st["turn_gate"] = True
        s.emit("gate", ts, via="gate", ask=redact(inp["ask"])[:200], options=labels)
    elif kind == "ask_human":
        q = inp.get("question") or ""
        ans = inp.get("answers") if inp.get("answers") is not None else out.get("answers")
        ans_txt = " | ".join(str(v) for v in ans.values()) if isinstance(ans, dict) else \
            (" | ".join(map(str, ans)) if isinstance(ans, list) else str(ans or ""))
        s.emit("gate", ts, via="ask", ask=redact(q)[:200],
               options=[o.get("label", "") if isinstance(o, dict) else str(o) for o in (inp.get("options") or [])][:12],
               answer=redact(ans_txt)[:200])
    elif ev.tool_name.lower() == "skill" or inp.get("skill"):
        s.emit("skill", ts, name=inp.get("skill") or inp.get("name"), args=redact(inp.get("args") or "")[:160])
    elif kind in ("write", "edit"):
        fp = inp.get("path") or ""
        if JOURNAL.search(fp):
            s.bind(fp if os.path.isabs(fp) else os.path.join(cwd, fp), ts)
            note_markers(s, inp.get("content") or "", inp.get("old") or "", ts)
    elif kind == "shell":
        bash_journal(s, ev.command, cwd, ts)
        emit_commits(s, ev.command, ev, ts)


def on_session_end(s: Session, ev: _common.Event, ts) -> None:
    d = ev.d.get("data") or {}
    s.emit("end", ts, reason=d.get("reason"), usage=d.get("usage") or None, tools=flush_tools(s, "main"),
           tc=d.get("tool_calls") or None)


HANDLERS = {"session.start": on_start, "prompt": on_prompt, "turn.end": on_turn_end, "compact": on_compact,
            "actor.start": on_actor_start, "actor.end": on_actor_end, "tool.after": on_tool_after,
            "tool.failed": on_tool_failed, "session.end": on_session_end, "guard.block": on_guard}


def protect(ev: _common.Event) -> str | None:
    """tool.before: the event file is written only by the harness - writes by the model are blocked. Returns the
    offending target, or None."""
    if ev.tool_kind in ("write", "edit") and ev.path.endswith(".events.jsonl"):
        return ev.path
    if ev.tool_kind == "shell":
        cmd = ev.command
        # A script may open the event file in a heredoc: the path can be in the body only.
        if ".events.jsonl" in cmd and "run-events.py" not in cmd.split("<<", 1)[0] and EV_WRITE.search(cmd):
            return "shell command"
    return None


def handle(ev: _common.Event) -> int:
    if ev.kind == "tool.before":
        hit = protect(ev)
        if hit:
            msg = (f"{rel(hit)}: the run event file is written by the harness (hooks, run-events.py), not by the "
                   "model. Put a missing fact into the run journal as prose with a label; bind a session with "
                   "`run-events.py attach <session> <journal.md>`.")
            return _common.verdict("run-events", [msg])
        if ev.session_id and not is_sub(ev) and ev.tool_kind == "shell" and GIT_COMMIT.search(ev.command):
            s = Session(ev.session_id)      # before a commit: pull phase tails from other worktrees
            try:
                if s.st.get("bound"):
                    s.pull_later = True
            finally:
                s.close()
        _common.emit({"gate": "run-events", "status": "pass"})
        return EXIT_OK
    if not ev.session_id or ev.kind not in HANDLERS:
        _common.emit({"gate": "run-events", "status": "pass", "recorded": False})
        return EXIT_OK
    s = Session(ev.session_id)
    try:
        HANDLERS[ev.kind](s, ev, ev.ts)
    finally:
        s.close()
    _common.emit({"gate": "run-events", "status": "pass", "recorded": True, "kind": ev.kind})
    return EXIT_OK


def cmd_hook(cfg_arg) -> int:
    ev = _common.read_event()
    configure(_config.load_for_dir(cfg_arg, ev.cwd))
    try:
        return handle(ev)
    except (_config.ConfigError, InputError):
        raise
    except Exception as e:  # noqa: BLE001 - recording must not take the work down, but never be silent
        print(f"run-events: event {ev.kind} not recorded: {type(e).__name__}: {e}", file=sys.stderr)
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
    for f in glob.glob(os.path.join(BUF, "*.jsonl")):
        sid = os.path.basename(f)[:-6]
        if any(k.startswith(sid[:8]) for k in known):
            continue
        used, cwd = False, None
        for line in open(f, encoding="utf-8", errors="ignore"):
            try:
                e = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            if e.get("ev") == "session" and e.get("cwd") and not cwd:
                cwd = e["cwd"]
            if (e.get("ev") == "skill" and e.get("name") in SKILL_NAMES) or \
                    (e.get("ev") == "prompt" and e.get("kind") == "command" and e.get("name") in SKILL_NAMES):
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
            st = json.load(open(os.path.join(BUF, sid + ".state"), encoding="utf-8"))
            data = open(os.path.join(BUF, sid + ".jsonl"), "rb").read()
        except Exception:  # noqa: BLE001
            continue
        if os.path.basename(st.get("bound") or "") != os.path.basename(path):
            continue
        data = data[:data.rfind(b"\n") + 1]
        data = data[bound_start(data, st.get("bound_from")):]
        n = sum(1 for l in data.decode("utf-8", "ignore").splitlines() if l and l not in have)
        if n:
            out.append((sid, n))
    return out


def events_path(arg: str):
    if arg.endswith(".md"):
        return arg[:-3] + ".events.jsonl", arg
    j = arg[:-len(".events.jsonl")] + ".md" if arg.endswith(".events.jsonl") else None
    return arg, j


def cmd_show(cfg_arg, target: str, as_json: bool) -> int:
    path, journal = events_path(target)
    configure(_config.load(cfg_arg, os.path.dirname(os.path.abspath(path))))
    if not os.path.isfile(path):
        raise InputError(f"{path}: there is no event file - there are NO harness facts for this run (this is not zero "
                         "events). Runs recorded before the harness hooks existed have none.")
    jt = open(journal, encoding="utf-8").read() if journal and os.path.isfile(journal) else ""
    S = summarize(read_events(path), jt)
    if as_json:
        print(json.dumps(S, ensure_ascii=False, indent=1))
        return EXIT_OK
    print(f"source: {path} - {S['events']} events (UTC), {len(S['sessions'])} sessions")
    print("\n-- Sessions")
    for s in S["sessions"]:
        print(f"  {s['sid'][:8]}  {s.get('host') or '?'}  {s['first'][:16]} -> {s['last'][:16]}  branch {s.get('branch') or '?'}"
              f"  peak context {s.get('peak_ctx', '-')}" + (f"  tokens {_usage.fmt_tokens(s['tokens'])}" if s.get("tokens") else "")
              + (f"  end: {s['end']}" if s.get("end") else ""))
    print("\n-- Phases (commits with a phase in the subject; an event belongs to the phase of the NEXT such commit)")
    groups = []
    for p in S["phases"]:
        if groups and groups[-1][0] == p["phase"]:
            groups[-1][2], groups[-1][3] = p["ts"], groups[-1][3] + 1
        else:
            groups.append([p["phase"], p["ts"], p["ts"], 1])
    for ph, t0, t1, n in groups:
        print(f"  {ph:<8} {t0[:16]}" + (f" ... {t1[5:16]}" if n > 1 else "") + f"  commits {n}")
    if not groups:
        print("  no commit has a phase in its subject - the phase of the events is unknown (-)")
    print(f"\n-- Sub-agents: {len(S['agents'])}")
    by = {}
    for a in S["agents"]:
        k = f"{a.get('type', '?')}/{(a.get('model') or '?')}"
        by[k] = by.get(k, 0) + 1
    if by:
        print("  " + " | ".join(f"{k} x{v}" for k, v in sorted(by.items(), key=lambda x: -x[1])))
    for a in S["agents"]:
        tools = ", ".join(f"{k} {v}" for k, v in (a.get("tools") or {}).items())
        print(f"  [{a['phase']}] {a['ts'][5:16]} {a.get('type', '?')} \"{a.get('desc', '')}\""
              + (f" | model {a['model']}" if a.get("model") else "")
              + (f" | effort {a['effort']} (requested)" if a.get("effort") else "")
              + (f" | tokens {a['tokens']}" if a.get("tokens") else "")
              + (f" | usage sum {a['usage_sum']}" if a.get("usage_sum") else "")
              + (f" | calls {a['calls']}" if a.get("calls") is not None else "")
              + (f" | {tools}" if tools else "") + (" | nested" if a.get("nested") else ""))
    print("\n-- Channels (calls)")
    for k in sorted(set(S["channels"]["main"]) | set(S["channels"]["subagents"])):
        print(f"  {k:<13} main {S['channels']['main'].get(k, 0):>5} | sub-agents {S['channels']['subagents'].get(k, 0):>5}")
    print(f"\n-- Gates and answers: {len(S['gates'])}  (human messages: {S['prompts']['human']}, clicks: {S['prompts']['click']})")
    for g in S["gates"]:
        print(f"  [{g['phase']}] {g['ts'][:16]} ({g['via']}) {(g.get('ask') or '')[-110:]!r}\n      -> {g.get('kind', '')} {(g.get('answer') or '')[:110]!r}")
    print_usage(S["usage"], _usage.Prices(CFG))
    print(f"\n-- Checks (package scripts run from a shell): {sum(c['runs'] for c in S['checks'].values())}")
    for name, c in sorted(S["checks"].items()):
        print(f"  {name:<28} runs {c['runs']:>3} | not passed {c['failed']:>3} | last {c['last'] or '-'}")
    print(f"-- Guard blocks: {sum(S['guards'].values())}" + "".join(f"\n  {g}: {n}" for g, n in sorted(S["guards"].items())))
    print("\n-- Journal markers: " + (", ".join(f"{m['phase']}-{m['kind']}{' ' + str(m['n']) if m.get('n') else ''}" for m in S["markers"]) or "-"))
    print(f"-- Compactions: {len(S['compacts'])}" + "".join(f"\n  {c['ts'][:16]} {c['trigger']}: {c['pre']} -> {c['post']}" for c in S["compacts"]))
    lost = unbound_sessions(journal or path, {s["sid"] for s in S["sessions"]})
    if lost:
        print("\nWARNING: sessions on this machine that used the skill in this repo but did not write a journal - "
              "their events are not in the file: " + ", ".join(x[:8] for x in lost)
              + f"\n   they belong to the run -> `run-events.py attach <session> {rel(journal or path)}`")
    gaps = [g for g in tail_gaps(path, {s["sid"] for s in S["sessions"]}) if g[0] not in S["replayed"]]
    if gaps:
        print("\nWARNING: session tails left in another worktree (in this machine's buffer, not in the file): "
              + ", ".join(f"{sid[:8]} - {n}" for sid, n in gaps)
              + f"\n   pull them -> `run-events.py attach <session> {rel(journal or path)}`")
    if S["journal_sessions_without_events"]:
        print("\nWARNING: sessions the journal names but that have no events (the journal was not written by them, "
              "or the harness hooks were not installed): " + ", ".join(m[:8] for m in S["journal_sessions_without_events"]))
    return EXIT_OK


def print_usage(U: dict, prices) -> None:
    print("\n-- Tokens and API-equivalent cost (tokens x [pricing.models]; not a bill)")
    if not _usage.total(U["run"]):
        print("  no usage rows (event files written before per-model usage, or hooks without --scan)")
        return
    rows = [("run", U["run"])] + [(f"phase {k}", v) for k, v in U["phases"].items()] + \
           [(f"session {k[:8]}", v) for k, v in U["sessions"].items()]
    for name, acc in rows:
        c, miss = prices.cost(acc) if prices.table else (None, [])
        cost = "" if c is None else f" | {'≥ ' if miss or acc['unsplit'] else ''}{_usage.money(c, prices.currency)}"
        print(f"  {name:<16} {_usage.describe(acc)}{cost}")
    for model, row in sorted(U["run"]["models"].items()):
        p = prices.price_for(model)
        print(f"  model {model}: " + " · ".join(f"{_usage.LABELS[k]} {_usage.fmt_tokens(row[k])}" for k in _usage.KEYS)
              + ("" if p else " | no price in [pricing.models]"))
    if not prices.table:
        print("  cost: not configured - fill [pricing.models] (references/setup.md §\"Token prices\")")
    elif prices.as_of:
        print(f"  prices as of {prices.as_of}" + (f" ({prices.source})" if prices.source else ""))


def print_top(U: dict, n: int, budget: int) -> None:
    f = _usage.fmt_tokens
    print(f"\n-- Heaviest main-session turns (top {n}) - a turn re-reads its whole context on every call")
    for tok, ts, ph, sid, ctx in U["top_turns"][:n]:
        flag = " ⚠" if budget and ctx and ctx > budget else ""
        print(f"  {f(tok):>7}  [{ph}] {ts[5:16]} session {str(sid)[:8]}  context {f(ctx or 0)}{flag}")
    print(f"-- Heaviest sub-agents (top {n})")
    for tok, ts, ph, typ, desc in U["top_agents"][:n]:
        rl = " (re-launch)" if _usage.RELAUNCH.search(desc or "") else ""
        print(f"  {f(tok):>7}  [{ph}] {ts[5:16]} {typ}: {(desc or '')[:70]}{rl}")
    if U.get("relaunch"):
        print("-- Re-launched sub-agents by phase: " + ", ".join(f"{k} {f(v)}" for k, v in U["relaunch"].items()))
    if budget:
        over = {k: v for k, v in (U.get("peak") or {}).items() if v > budget}
        print(f"-- Peak context over the budget ({f(budget)}, guards.context_budget): "
              + (", ".join(f"{k} {f(v)}" for k, v in over.items()) or "none"))


def cmd_usage(cfg_arg, target: str, phase: str | None, as_json: bool, top: int = 0) -> int:
    """The `Tokens:` line of a gate report (with --phase), or the usage table of the run."""
    path, journal = events_path(target)
    configure(_config.load(cfg_arg, os.path.dirname(os.path.abspath(path))))
    prices = _usage.Prices(CFG)
    probs = prices.problems()
    if probs:
        raise _config.ConfigError("; ".join(probs))
    if not os.path.isfile(path):
        line, status, U = ("Tokens: not recorded - no event file (the harness hooks did not run for this run)", "ok",
                           None)
    else:
        jt = open(journal, encoding="utf-8").read() if journal and os.path.isfile(journal) else ""
        U = summarize(read_events(path), jt)["usage"]
        line, status = _usage.gate_line(U, prices, phase or "run",
                                        context_budget=int(CFG.get("guards.context_budget") or 0))
    ask = status == "over" and prices.action == "ask"
    if as_json:
        print(json.dumps({"line": line, "status": status, "ask": ask, "usage": U}, ensure_ascii=False, indent=1))
    elif phase or U is None:
        print(line)
    else:
        print_usage(U, prices)
    if top and U is not None and not as_json:
        print_top(U, top, int(CFG.get("guards.context_budget") or 0))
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
    jt = open(journal, encoding="utf-8").read() if journal and os.path.isfile(journal) else ""
    S = summarize(evs, jt)
    run = os.path.basename(path)[:-len(".events.jsonl")]
    project = str(CFG.get("project.name") or "project")
    b = _otel.Builder(run, project, evs, S, phase_labeller(evs), phase, _usage.Prices(CFG), CFG.channel_prefixes())
    b.build_spans(final)
    sent = _otel.load_sent(run)
    new = [sp for sp in b.spans if sp["spanId"] not in sent]
    traces, mets = _otel.payloads(str(CFG.get("observability.service_name") or "quality-runner"),
                                  {"qr.project": project}, new, b.metrics())
    if dry:
        print(json.dumps({"traces": traces, "metrics": mets}, ensure_ascii=False, indent=1))
        return EXIT_OK
    exporter = _otel.OtlpHttpExporter(CFG)
    base = exporter.endpoint
    try:
        exporter.send(traces if new else None, mets, lambda: _otel.save_sent(run, sent | {sp["spanId"] for sp in new}))
    except Exception as e:  # noqa: BLE001 - a backend problem must never stop a run
        print(f"observability: export to {base} failed ({type(e).__name__}: {str(e)[:160]}) - the run goes on; "
              "nothing is lost, the next export sends the same spans", file=sys.stderr)
        _common.emit({"gate": "run-events", "action": "otel", "status": "failed", "endpoint": base,
                      "error": f"{type(e).__name__}: {str(e)[:200]}"})
        return EXIT_OK
    _common.emit({"gate": "run-events", "action": "otel", "status": "sent", "endpoint": base, "trace_id": b.trace,
                  "spans": len(new), "metrics": len(mets["resourceMetrics"][0]["scopeMetrics"][0]["metrics"])})
    return EXIT_OK


def cmd_attach(cfg_arg, sid: str, journal: str) -> int:
    configure(_config.load(cfg_arg, os.path.dirname(os.path.abspath(journal))))
    if not JOURNAL.search(journal):
        raise UsageError(f"attach: {journal} is not a run journal ({RUNS_REL}/<run>.md)")
    cands = glob.glob(os.path.join(BUF, f"{sid}*.jsonl"))
    if len(cands) != 1:
        raise InputError(f"buffer of session {sid}: found {len(cands)} under {BUF} - exactly one is needed.")
    s = Session(os.path.basename(cands[0])[:-6])
    dst = os.path.abspath(journal)[:-3] + ".events.jsonl"
    b = s.st.get("bound")
    # The same journal name (here or in another worktree) is the same run: pull the missing rows, do not rebind.
    sib = b and os.path.basename(b) == os.path.basename(dst) and same_repo(b, dst)
    try:
        if not sib:
            s.bind(os.path.abspath(journal), None)
    finally:
        s.close()
    if sib:
        _common.emit({"gate": "run-events", "status": "pass", "action": "pulled", "events": pull(dst, also=s.sid),
                      "file": rel(dst)})
    else:
        _common.emit({"gate": "run-events", "status": "pass", "action": "attached", "session": s.sid,
                      "file": rel(s.st["bound"])})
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
        rows = [r for r in rows if r["phase"] == phase]
    choice = _tools.choices(rows, CFG.channel_prefixes())
    if as_json:
        print(json.dumps({"tools": rows, "choices": choice}, ensure_ascii=False, indent=1))
        return EXIT_OK
    if not rows:
        print("no tool calls recorded (the transcript scan adds them from this version on)")
        return EXIT_OK
    print(f"{'phase':<9} {'actor':<18} {'tool':<44} {'calls':>6} {'failed':>6} {'denied':>6} {'avg s':>7} {'max s':>7}")
    for r in sorted(rows, key=lambda r: (r["phase"], r["actor"], -r["calls"])):
        ran = r["calls"] - r["denied"]
        avg = r["ms"] / ran / 1000 if ran else 0
        print(f"{r['phase']:<9} {r['actor'][:18]:<18} {r['key'][:44]:<44} {r['calls']:>6} {r['failed']:>6} "
              f"{r['denied']:>6} {avg:>7.1f} {r['max_ms'] / 1000:>7.1f}")
    if choice:
        print("\ntool choice (job: tool -> expected)")
        for c in choice:
            print(f"  {c['phase']:<9} {c['job']:<8} {c['tool']:<32} {c['expected']:<6} {c['calls']}")
    return EXIT_OK


def build_parser() -> _common.Parser:
    ap = _common.make_parser("run-events.py", __doc__)
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="{hook,show,usage,tools,otel,attach}")
    sub.add_parser("hook", help="record one normalized event from stdin (hook entry point); tool.before blocks "
                   "writes to *.events.jsonl with exit 2")
    sh = sub.add_parser("show", help="print the facts of a run (human text, or --json)")
    sh.add_argument("target", help="<journal.md> or <file.events.jsonl>")
    sh.add_argument("--json", action="store_true", help="print the summary as JSON")
    us = sub.add_parser("usage", help="tokens and API-equivalent cost: the `Tokens:` line of a gate report "
                        "(--phase), or the run's table; exit 2 when over budget and pricing.budget_action = ask")
    us.add_argument("target", help="<journal.md> or <file.events.jsonl>")
    us.add_argument("--phase", choices=[f"P{i}" for i in range(1, 7)], help="the phase the gate closes")
    us.add_argument("--json", action="store_true", help="print line, status and usage as JSON")
    us.add_argument("--top", type=int, default=0, metavar="N", help="also list the N heaviest turns and sub-agents, "
                    "re-launched sub-agents and phases whose context went over guards.context_budget")
    tl = sub.add_parser("tools", help="tool calls by phase, actor and tool (calls, failed, denied, time) and the "
                        "tool choice for jobs with an expected tool (browser, API)")
    tl.add_argument("target", help="<journal.md> or <file.events.jsonl>")
    tl.add_argument("--phase", help="only this phase label (P1 ... P6, `after P3`)")
    tl.add_argument("--json", action="store_true", help="print rows and choices as JSON")
    ot = sub.add_parser("otel", help="send the run's QA traces and metrics over OTLP/HTTP ([observability]); "
                        "never blocks: exit 0 with a status")
    ot.add_argument("target", help="<journal.md> or <file.events.jsonl>")
    ot.add_argument("--phase", choices=[f"P{i}" for i in range(1, 7)],
                    help="the phase whose gate is shown: rows after the last phase commit belong to it")
    ot.add_argument("--final", action="store_true", help="also send the run span (Phase 6 closure)")
    ot.add_argument("--dry-run", action="store_true", help="print the OTLP JSON, send nothing, remember nothing")
    at = sub.add_parser("attach", help="bind a session buffer to a run journal by hand")
    at.add_argument("session", help="session id (prefix is enough when unique)")
    at.add_argument("journal", help="<qa.runs>/<run>.md")
    return ap


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    a = build_parser().parse_args(argv)
    if a.cmd == "hook":
        return cmd_hook(cfg_arg)
    if a.cmd == "show":
        return cmd_show(cfg_arg, a.target, a.json)
    if a.cmd == "usage":
        return cmd_usage(cfg_arg, a.target, a.phase, a.json, a.top)
    if a.cmd == "tools":
        return cmd_tools(cfg_arg, a.target, a.phase, a.json)
    if a.cmd == "otel":
        return cmd_otel(cfg_arg, a.target, a.phase, a.final, a.dry_run)
    return cmd_attach(cfg_arg, a.session, a.journal)


if __name__ == "__main__":
    _common.run(main)
