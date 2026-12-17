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

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common  # noqa: E402
import _config  # noqa: E402
import _guard  # noqa: E402
import _journal  # noqa: E402

GATE = "gate-wait-hook"
HUMAN_PROMPTS = ("human", "click", "relayed", "session-msg")   # answers; agent-msg / system / command are not


def norm(text):
    return re.sub(r"\s+", " ", (text or "")).strip().strip(".").lower()


class Guard:
    def __init__(self, cfg: _config.Config):
        self.cfg = cfg
        self.runs = cfg.path("qa.runs")
        self.dirs = [cfg.rel(cfg.base_dir(key)).rstrip("/") for key in ("qa.feature_notes", "qa.test_cases")]
        alt = "|".join(re.escape(folder) for folder in self.dirs)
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
        match = self.target_rx.search(head)
        return match.group(0) if match else self.dirs[0] + "/…"

    def target(self, event: _common.Event):
        if event.tool_kind in ("write", "edit"):
            return event.path
        if event.tool_kind == "shell":
            return self.shell_target(event.command) or ""
        return ""

    # -- gate state ---------------------------------------------------------------------------------
    def from_events_files(self, sid: str):
        """'open' / 'closed' / None from the harness event files of this session."""
        state, seen = None, False
        if not self.runs.is_dir():
            return None
        rows = []
        for events_file in sorted(self.runs.glob("*.events.jsonl")):
            try:
                lines = events_file.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            for line_no, line in enumerate(lines):
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if sid and str(row.get("sid") or "") == sid:
                    rows.append((row.get("ts") or "", line_no, row))
        rows.sort(key=lambda row: (row[0], row[1]))
        for _, _, row in rows:
            if row.get("ev") == "gate":
                seen = True
                state = "closed" if (row.get("via") == "ask" and row.get("answer")) else "open"
            elif row.get("ev") == "turn" and row.get("gate_form"):
                seen = True
                state = "open"          # a text gate: the report was shown and the turn ended
            elif row.get("ev") == "prompt" and row.get("kind") in HUMAN_PROMPTS and state == "open":
                state = "closed"
        return state if seen else None

    def from_journals(self, sid: str):
        """'open' / 'closed' / None from GATE-OPEN / GATE-CLOSED markers owned by the session."""
        esc = re.escape(sid)
        state = None
        for journal in _journal.list_journals(self.runs):
            try:
                text = journal.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for marker in re.finditer(rf"<!--\s*GATE-(OPEN|CLOSED)\s+session={esc}\b[^>]*-->", text):
                state = marker.group(1).lower()
        return state

    def from_transcript(self, path: str):
        """'open' / 'closed' / None from a Claude Code JSONL transcript (optional source)."""
        recs = load_transcript(path)
        last_gate = last_human = -1
        for i, record in enumerate(recs):
            if is_gate(record):
                last_gate = i
            elif record.get("type") == "user" and user_text(record) is not None:
                last_human = i
        if last_gate < 0:
            return None
        return "open" if last_gate > last_human else "closed"

    def decide(self, event: _common.Event, transcript: str | None) -> tuple[int, str]:
        file_path = self.target(event)
        if not file_path or not self.guarded.search(file_path):
            return 0, ""
        ev_state, j_state = self.from_events_files(event.session_id), self.from_journals(event.session_id)
        state = "open" if "open" in (ev_state, j_state) else (ev_state or j_state)
        if state is None and (transcript or event.transcript_path):
            transcript_path = transcript or event.transcript_path
            if not os.path.isfile(transcript_path):
                raise _common.InputError(f"transcript {transcript_path} does not exist")
            state = self.from_transcript(transcript_path)
        if state == "open":
            hint = ("" if ev_state == "open" else " If the human has already answered, append "
                    f"<!-- GATE-CLOSED session={event.session_id} --> to the run journal first.")
            return 2, (f"{GATE}: a gate is open — the human has not answered since the last gate question. A write "
                       f"to {os.path.basename(file_path)} is blocked: end your turn and wait for the answer. The text of "
                       "an option typed by you is NOT an answer." + hint)
        return 0, ""


# -- Claude Code transcript format (optional source and --replay only) ---------------------------------

def load_transcript(path):
    out = []
    with open(path, errors="ignore") as handle:
        for line in handle:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def user_text(record):
    """The human's text from a transcript ``user`` record, or None (tool result / only reminders)."""
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        parts = [content]
    elif isinstance(content, list):
        if any(isinstance(block, dict) and block.get("type") == "tool_result" for block in content):
            return None
        parts = [block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text"]
    else:
        return None
    text = re.sub(r"<system-reminder>.*?</system-reminder>", "", "\n".join(parts), flags=re.S).strip()
    if not text or text.startswith("<command-") or text.startswith("Base directory for this skill"):
        return None
    return text


def is_gate(record):
    message = record.get("message")
    if record.get("type") != "assistant" or not isinstance(message, dict):
        return False
    for block in message.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name", "").endswith("wrap_up"):
            inp = block.get("input") or {}
            if inp.get("ask") and inp.get("actions"):
                return True
    return False


def replay(guard: Guard, path: str) -> int:
    recs = load_transcript(path)
    found = 0
    for i, record in enumerate(recs):
        message = record.get("message")
        if record.get("type") != "assistant" or not isinstance(message, dict):
            continue
        for content_block in message.get("content") or []:
            if not (isinstance(content_block, dict) and content_block.get("type") == "tool_use"):
                continue
            file_path = None
            if content_block.get("name") in ("Write", "Edit", "MultiEdit"):
                file_path = (content_block.get("input") or {}).get("file_path", "")
            elif content_block.get("name") == "Bash":
                file_path = guard.shell_target((content_block.get("input") or {}).get("command", ""))
            if file_path and guard.guarded.search(file_path):
                found += 1
                last_gate = last_human = -1
                for earlier, prior in enumerate(recs[:i]):
                    if is_gate(prior):
                        last_gate = earlier
                    elif prior.get("type") == "user" and user_text(prior) is not None:
                        last_human = earlier
                block = last_gate > last_human
                print(f"  {str(record.get('timestamp', ''))[:19]} {content_block['name']:5} {os.path.basename(file_path):32} -> "
                      f"{'BLOCK' if block else 'pass'}")
    print(f"  writes to guarded paths: {found}")
    return found


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("gate-wait-hook.py", __doc__,
                             "gate-wait-hook.py [hook] [--transcript FILE] | --replay TRANSCRIPT [...]  [--config FILE]")
    parser.add_argument("mode", nargs="?", choices=["hook"], default="hook")
    parser.add_argument("--transcript", help="Claude Code JSONL transcript to use when no event file/journal marker knows")
    parser.add_argument("--replay", nargs="+", metavar="TRANSCRIPT", help="calibrate on transcripts and exit")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    if args.replay:
        for path in args.replay:
            if not os.path.isfile(path):
                raise _common.InputError(f"transcript {path} does not exist")
            print(f"-- {os.path.basename(path)}")
            replay(Guard(cfg), path)
        return 0
    return _guard.run_hook(cfg_arg, GATE, ("tool.before",),
                           lambda cfg, event: _guard.Verdict.from_code(*Guard(cfg).decide(event, args.transcript)))


if __name__ == "__main__":
    _common.run(main)
