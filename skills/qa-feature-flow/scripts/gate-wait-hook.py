#!/usr/bin/env python3
"""Gate-wait guard: while a phase gate is open (the human has not answered), the feature note and the test cases
may not be written.

WHY. A phase gate is a question with options shown to the human; it must end the agent's turn. A measured run showed
a session that, after the gate box, printed the recommended option itself and wrote the note — the gate was passed
without the human. "Wait for OK" in prose does not hold, so this gate does.

WHAT IT DOES. Before a write to the guarded artifacts — the feature notes (``qa.feature_notes``) and the test cases
(``qa.test_cases``) — it decides whether a gate is open for this session. Run journals are never guarded (they are
written without asking).

Where "gate open" comes from:
  1. the harness-written event file ``<journal>.events.jsonl`` — the model cannot forge it. A gate is open after
     a ``gate`` event (a structured question tool) or a ``turn`` event with ``gate_form`` (a text gate: the turn's
     last message is a gate report by its fixed strings, ``**Decision:**`` plus ``Details:`` / ``## P{N} ·``),
     until the human's next ``prompt`` event. A ``turn`` that only ends with "?" does not open a gate here: a stop
     hook may send such a turn back to work (the Phase 5 stop gate), and blocking the writes then would deadlock the
     two gates;
  2. markers in the run journals: ``<!-- GATE-OPEN session=<id> -->`` / ``<!-- GATE-CLOSED session=<id> -->``;
  3. optionally a transcript (``--transcript FILE`` or the event's ``transcript_path``; Claude Code JSONL format).
Open in the event file → open, whatever the markers say. Otherwise a ``GATE-OPEN`` marker → open (the model's own
marker can only add a wait, never remove one the harness recorded). Otherwise closed if a source knows of a gate;
the transcript is read only when neither the event file nor the markers know of one. No source knows of a gate →
nothing to wait for → exit 0.

Input: one normalized event of kind ``tool.before`` (docs/event-schema.md) with a ``write`` / ``edit`` / ``shell``
tool.

Usage:
  gate-wait-hook.py hook [--transcript FILE]        decide for the event on stdin (default mode)
  gate-wait-hook.py --replay TRANSCRIPT [...]       calibration: for every write to a guarded path in Claude Code
                                                    transcripts, print what the gate would have decided
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402
import _config  # noqa: E402
import _journal  # noqa: E402

GATE = "gate-wait-hook"
HUMAN_PROMPTS = ("human", "click", "relayed", "session-msg")   # answers; agent-msg / system / command are not


def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().strip(".").lower()


class Guard:
    def __init__(self, cfg: _config.Config):
        self.cfg = cfg
        self.runs = cfg.path("qa.runs")
        self.dirs = [cfg.rel(cfg.base_dir(k)).rstrip("/") for k in ("qa.feature_notes", "qa.test_cases")]
        alt = "|".join(re.escape(d) for d in self.dirs)
        self.guarded = re.compile(rf"(^|/)(?:{alt})/")
        self.guarded_txt = re.compile(rf"(?:{alt})/")
        self.target_rx = re.compile(rf"[\w./-]*(?:{alt})/[^\s;|&\"']*")
        # A shell command that WRITES: cp/mv/tee/…, in-place sed/perl, redirection into a guarded path, or a script
        # that opens a file for writing.
        self.bash_write = re.compile(
            r"\b(cp|mv|tee|install|rsync|ditto)\b|\bsed\s+-i|\bperl\s+-i|"
            rf">{{1,2}}\s*[\"']?[^\s;|&]*(?:{alt})/"
            r"|\b(python3?|node|perl)\b[\s\S]*(open\([^)]*['\"][wa]b?['\"]|write_text|writeFile|\.write\()")

    # -- target ------------------------------------------------------------------------------------
    def shell_target(self, cmd: str):
        """The guarded path a shell command seems to write to, or None (reads are not touched)."""
        if not cmd:
            return None
        # Look for the target in the COMMAND, not in a heredoc body: appending to the journal often mentions a note
        # path inside the text. A false block costs more than a miss.
        head = cmd.split("<<", 1)[0]
        if not self.guarded_txt.search(head) or not self.bash_write.search(cmd):
            return None
        m = self.target_rx.search(head)
        return m.group(0) if m else self.dirs[0] + "/…"

    def target(self, ev: _common.Event):
        if ev.tool_kind in ("write", "edit"):
            return ev.path
        if ev.tool_kind == "shell":
            return self.shell_target(ev.command) or ""
        return ""

    # -- gate state ---------------------------------------------------------------------------------
    def from_events_files(self, sid: str):
        """'open' / 'closed' / None from the harness event files of this session."""
        state, seen = None, False
        if not self.runs.is_dir():
            return None
        rows = []
        for f in sorted(self.runs.glob("*.events.jsonl")):
            try:
                lines = f.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            for n, line in enumerate(lines):
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if sid and str(e.get("sid") or "") == sid:
                    rows.append((e.get("ts") or "", n, e))
        rows.sort(key=lambda r: (r[0], r[1]))
        for _, _, e in rows:
            if e.get("ev") == "gate":
                seen = True
                state = "closed" if (e.get("via") == "ask" and e.get("answer")) else "open"
            elif e.get("ev") == "turn" and e.get("gate_form"):
                seen = True
                state = "open"          # a text gate: the report was shown and the turn ended
            elif e.get("ev") == "prompt" and e.get("kind") in HUMAN_PROMPTS and state == "open":
                state = "closed"
        return state if seen else None

    def from_journals(self, sid: str):
        """'open' / 'closed' / None from GATE-OPEN / GATE-CLOSED markers owned by the session."""
        esc = re.escape(sid)
        state = None
        for f in _journal.list_journals(self.runs):
            try:
                text = f.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for m in re.finditer(rf"<!--\s*GATE-(OPEN|CLOSED)\s+session={esc}\b[^>]*-->", text):
                state = m.group(1).lower()
        return state

    def from_transcript(self, path: str):
        """'open' / 'closed' / None from a Claude Code JSONL transcript (optional source)."""
        recs = load_transcript(path)
        last_gate = last_human = -1
        for i, r in enumerate(recs):
            if is_gate(r):
                last_gate = i
            elif r.get("type") == "user" and user_text(r) is not None:
                last_human = i
        if last_gate < 0:
            return None
        return "open" if last_gate > last_human else "closed"

    def decide(self, ev: _common.Event, transcript: str | None) -> tuple[int, str]:
        fp = self.target(ev)
        if not fp or not self.guarded.search(fp):
            return 0, ""
        ev_state, j_state = self.from_events_files(ev.session_id), self.from_journals(ev.session_id)
        state = "open" if "open" in (ev_state, j_state) else (ev_state or j_state)
        if state is None and (transcript or ev.transcript_path):
            tp = transcript or ev.transcript_path
            if not os.path.isfile(tp):
                raise _common.InputError(f"transcript {tp} does not exist")
            state = self.from_transcript(tp)
        if state == "open":
            hint = ("" if ev_state == "open" else " If the human has already answered, append "
                    f"<!-- GATE-CLOSED session={ev.session_id} --> to the run journal first.")
            return 2, (f"{GATE}: a gate is open — the human has not answered since the last gate question. A write "
                       f"to {os.path.basename(fp)} is blocked: end your turn and wait for the answer. The text of "
                       "an option typed by you is NOT an answer." + hint)
        return 0, ""


# -- Claude Code transcript format (optional source and --replay only) ---------------------------------

def load_transcript(path):
    out = []
    with open(path, errors="ignore") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def user_text(r):
    """The human's text from a transcript ``user`` record, or None (tool result / only reminders)."""
    c = (r.get("message") or {}).get("content")
    if isinstance(c, str):
        parts = [c]
    elif isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return None
        parts = [b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"]
    else:
        return None
    t = re.sub(r"<system-reminder>.*?</system-reminder>", "", "\n".join(parts), flags=re.S).strip()
    if not t or t.startswith("<command-") or t.startswith("Base directory for this skill"):
        return None
    return t


def is_gate(r):
    m = r.get("message")
    if r.get("type") != "assistant" or not isinstance(m, dict):
        return False
    for b in m.get("content") or []:
        if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name", "").endswith("wrap_up"):
            inp = b.get("input") or {}
            if inp.get("ask") and inp.get("actions"):
                return True
    return False


def replay(guard: Guard, path: str) -> int:
    recs = load_transcript(path)
    n = 0
    for i, r in enumerate(recs):
        m = r.get("message")
        if r.get("type") != "assistant" or not isinstance(m, dict):
            continue
        for b in m.get("content") or []:
            if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                continue
            fp = None
            if b.get("name") in ("Write", "Edit", "MultiEdit"):
                fp = (b.get("input") or {}).get("file_path", "")
            elif b.get("name") == "Bash":
                fp = guard.shell_target((b.get("input") or {}).get("command", ""))
            if fp and guard.guarded.search(fp):
                n += 1
                last_gate = last_human = -1
                for j, x in enumerate(recs[:i]):
                    if is_gate(x):
                        last_gate = j
                    elif x.get("type") == "user" and user_text(x) is not None:
                        last_human = j
                block = last_gate > last_human
                print(f"  {str(r.get('timestamp', ''))[:19]} {b['name']:5} {os.path.basename(fp):32} -> "
                      f"{'BLOCK' if block else 'pass'}")
    print(f"  writes to guarded paths: {n}")
    return n


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    ap = _common.make_parser("gate-wait-hook.py", __doc__,
                             "gate-wait-hook.py [hook] [--transcript FILE] | --replay TRANSCRIPT [...]  [--config FILE]")
    ap.add_argument("mode", nargs="?", choices=["hook"], default="hook")
    ap.add_argument("--transcript", help="Claude Code JSONL transcript to use when no event file/journal marker knows")
    ap.add_argument("--replay", nargs="+", metavar="TRANSCRIPT", help="calibrate on transcripts and exit")
    a = ap.parse_args(argv)
    cfg = _config.load(cfg_arg)
    if a.replay:
        for p in a.replay:
            if not os.path.isfile(p):
                raise _common.InputError(f"transcript {p} does not exist")
            print(f"-- {os.path.basename(p)}")
            replay(Guard(cfg), p)
        return 0
    ev = _common.read_event(want=("tool.before",))
    cfg = _config.load_for_dir(cfg_arg, ev.cwd)
    code, msg = Guard(cfg).decide(ev, a.transcript)
    if code:
        _common.info(msg)
    _common.emit({"gate": GATE, "status": "violation" if code else "pass", "violations": [msg] if code else []})
    return code


if __name__ == "__main__":
    _common.run(main)
