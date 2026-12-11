#!/usr/bin/env python3
"""Phase 5 stop gate: do not let a session end in the middle of a live phase.

Reads one normalized `turn.end` event on stdin (docs/event-schema.md) and exits 2 with a reminder when the session
owns a live-verification run that is still open. Usage: live-stop-gate.py [--config FILE] < event.json

WHERE THE RULE COMES FROM. The class "stop at a card boundary" was caught three times, each time by a human:
a question between cards, a card report after which the turn simply ended. A card report is text addressed to the
human, and the natural end of such text is the end of the turn - the ban on asking permission and the mandatory
report fought each other. Prose does not cure that, so a mechanism does: the rule is the same, but its
enforcement no longer depends on the agent reading the instruction correctly.

HOW IT KNOWS THE PHASE IS LIVE. The run journal (append-only, written without permission) carries markers that are
invisible when Markdown is rendered:
    <!-- P5-PLAN session=<id> cards=8 -->     Step 3, after the human's OK
    <!-- P5-CARD session=<id> n=2 -->         Step 4, after each card
    <!-- P5-CLOSED session=<id> -->           Step 7, when the phase is closed
    <!-- P5-ABORTED session=<id> reason=... -->  a deliberate stop
The trigger is STATE that is kept anyway, not a line someone must remember to write:
    - `status: in-progress` in the journal header, AND
    - at least one sign of a live Phase 5: `P5` in `phases:` OR a card report (`CARD-N … executed k/n`) OR a P5-PLAN marker.
OWNERSHIP is only a marker of THIS session (`<!-- P5-... session=<id> -->`) in the journal. An unowned live journal is
not this session's business - and a claim without a marker would block the legitimate wait at the Step 3 gate, where
Phase 5 waits for the human's OK (the plan is written AFTER the OK).
Open = a plan and neither CLOSED nor ABORTED after it; fewer reported cards than planned means block.

THREE REMINDERS, THEN A STOP WITH A REASON. The counter lives in a per-session state file:
    - a stop without `continuation` (a new turn) starts the chain at reminder 1;
    - a stop inside a chain is reminder k+1; if more card markers appeared between reminders the session is
      working and the chain restarts (otherwise a long honest phase would exhaust the limit in three cards);
    - k > 3: the stop is RELEASED - exit 0, stdout JSON {"status": "released", "reason": ...}, the reason on stderr.
      A reason, not silence: the human sees the journal and what is left.
When the phase closes (CLOSED / ABORTED / status) the state file is removed.

OTHER ZONES. A project may keep more multi-unit runs the same gate must guard (a regression sweep, a ticket-by-ticket
verification). Declare each as a `[[guards.stop_gate_zones]]` table: `dir` (journals folder, project-relative), `glob`
(default `*.md`), `prefix` (marker prefix, e.g. `REG` -> `<!-- REG-PLAN session=<id> units=8 -->`, `REG-UNIT n=N`,
`REG-CLOSED`, `REG-ABORTED reason="..."`), `live` (list of regexes: a line that shows the run is live, e.g.
`^\\|\\s*\\**CELL-\\d+`; a `PLAN` marker always counts), `unit` (noun in the reminder, default `unit`), `rule`
(where the project states the rule, shown in the reminder). Same state, same three reminders, one counter per session.

EXIT CODES: 0 pass or released; 2 reminder (block the stop); 3 config; 4 bad event; 64 usage.
NOTE vs earlier versions: "released" used to be exit 3; 3 now means config error everywhere.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import _common  # noqa: E402
import _config  # noqa: E402
import _journal as J  # noqa: E402
from _common import EXIT_OK, InputError  # noqa: E402

GATE = "live-stop-gate"
MAX_REMINDERS = 3
RULE = "phases/5-execute.md, 'When to stop'"
# A card report line in the journal. COMPAT: the old Ukrainian "виконано".
CARD_DONE = r"CARD-\d+.*(?:executed|done|completed|виконано|викон)"   # COMPAT: Ukrainian wording (виконано, викон)


def state_dir(cfg: _config.Config) -> Path:
    env = os.environ.get("QA_STOP_GATE_STATE")
    return Path(env) if env else cfg.state_dir("guards.stop_gate_state_dir", "stop-gate")


def state_file(sd: Path, sid: str) -> Path:
    return sd / (re.sub(r"[^\w.-]", "_", sid) + ".json")


def load_state(sd: Path, sid: str):
    try:
        return json.loads(state_file(sd, sid).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def save_state(sd: Path, sid: str, count: int, done: int) -> bool:
    try:
        sd.mkdir(parents=True, exist_ok=True)
        state_file(sd, sid).write_text(json.dumps({"count": count, "done": done}), encoding="utf-8")
        return True
    except OSError:
        return False


def clear_state(sd: Path, sid: str) -> None:
    try:
        state_file(sd, sid).unlink()
    except OSError:
        pass


class Zone:
    """One place the gate guards: a set of run journals and the marker prefix their markers carry."""

    def __init__(self, label, files, prefix_rx, live, phases=False, unit="card", rule=RULE, prefix_text="P5"):
        self.label, self.files, self.prefix_rx, self.live = label, files, prefix_rx, live
        self.phases, self.unit, self.rule, self.prefix_text = phases, unit, rule, prefix_text


def phase5_zone(cfg: _config.Config) -> Zone:
    return Zone("Phase 5", J.list_journals(cfg.path("qa.runs")), J.P5, [CARD_DONE], phases=True)


def config_zones(cfg: _config.Config) -> list:
    """Zones declared by the project in `[[guards.stop_gate_zones]]` (see the docstring)."""
    out = []
    raw = cfg.get("guards.stop_gate_zones") or []
    if not isinstance(raw, list):
        raise _config.ConfigError("guards.stop_gate_zones must be an array of tables: [[guards.stop_gate_zones]]")
    for i, z in enumerate(raw, 1):
        if not isinstance(z, dict) or not z.get("dir") or not z.get("prefix"):
            raise _config.ConfigError(f"guards.stop_gate_zones[{i}] needs `dir` and `prefix`")
        prefix = str(z["prefix"]).strip()
        if not re.fullmatch(r"[A-Za-z0-9_]+", prefix):
            raise _config.ConfigError(f"guards.stop_gate_zones[{i}].prefix {prefix!r}: letters, digits, _ only")
        live = z.get("live") or []
        live = [live] if isinstance(live, str) else [str(x) for x in live]
        for rx in live:
            try:
                re.compile(rx)
            except re.error as e:
                raise _config.ConfigError(f"guards.stop_gate_zones[{i}].live {rx!r}: {e}")
        d = cfg.abs(str(z["dir"]))
        files = sorted(p for p in d.glob(str(z.get("glob") or "*.md")) if p.is_file()) if d.is_dir() else []
        out.append(Zone(f"The {prefix} run", files, re.escape(prefix), live, unit=str(z.get("unit") or "unit"),
                        rule=str(z.get("rule") or RULE), prefix_text=prefix))
    return out


def open_runs(zone: Zone, sid: str) -> list:
    """[(zone, journal, planned|None, done_sorted, missing|None)] for every open run of ``zone`` owned by ``sid``."""
    esc = re.escape(sid)
    P = zone.prefix_rx
    found = []
    for f in zone.files:
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        head = text[:J.HEAD_CHARS]
        if not J.status_in_progress(text):
            continue                                   # the run is not declared live
        live = ((zone.phases and re.search(rf"^phases:.*{J.P5}", head, re.M) is not None)
                or any(re.search(rx, text, re.M) is not None for rx in zone.live)
                or re.search(rf"<!--\s*{P}-{J.K_PLAN}\s+session=", text) is not None)
        if not live:
            continue                                   # the phase shows no sign of life
        if not re.search(rf"<!--\s*{P}-\w+\s+session={esc}", text):
            continue                                   # someone else's, or no marker of mine yet (Step 3 gate)
        plans = list(re.finditer(rf"<!--\s*{P}-{J.K_PLAN}\s+session={esc}\s+{J.A_CARDS}=(\d+)\s*-->", text))
        tail = text[plans[-1].end():] if plans else text
        if re.search(rf"<!--\s*{P}-(?:{J.K_CLOSED}|{J.K_ABORTED})\s+session=", tail):
            continue                                   # closed or deliberately aborted
        planned = int(plans[-1].group(1)) if plans else None
        done = {m.group(1) for m in re.finditer(
            rf"<!--\s*{P}-{J.K_CARD}\s+session={esc}\s+n=(\d+)\s*-->", tail)}
        if planned is not None and len(done) >= planned:
            continue                                   # every planned card is reported
        missing = ([str(n) for n in range(1, planned + 1) if str(n) not in done] if planned is not None else None)
        found.append((zone, f, planned, sorted(done, key=int), missing))
    return found


def reminder_text(k: int, runs: list) -> str:
    out = [f"Reminder {k} of {MAX_REMINDERS}"
           + (" - the last one: the next stop without a recorded reason will pass, and the human will see that the "
              "phase was abandoned." if k == MAX_REMINDERS else "."), ""]
    for z, f, planned, done, missing in runs:
        pre, unit = z.prefix_text, z.unit
        p5 = z.phases
        out += [f"STOP: {z.label} is NOT FINISHED - stopping early. This is not advice, it is a gate.",
                f"   journal: {f}"]
        if planned is None:
            out.append(f"   `status: in-progress`, the run is live, there is no `{pre}-PLAN` marker - the gate does not "
                       f"know the number of {unit}s, but you have not closed the run.")
        else:
            out.append(f"   {unit}s per the plan{' (Step 3)' if p5 else ''}: {planned} | reported: {len(done)} | "
                       f"left: {', '.join(missing)}")
        out += [
            "",
            f"   A {unit} boundary is NOT a gate ({z.rule}).",
            f"   A {unit} report is a journal entry, not an address to the human: it does not end the turn.",
            f"   Run the next {unit}.",
            "",
            "   If the stop is GENUINE (" + ("one of the five conditions of Phase 5 Step 4" if p5 else
                                              "one of the stop conditions of the rule above")
            + ", or the human decided to close the run incomplete) - record it:",
            f"     CLOSED:  <!-- {pre}-CLOSED session=<id> -->                    (complete: every {unit} reported)",
            f"     ABORTED: <!-- {pre}-ABORTED session=<id> reason=\"...\" -->   (any other end, also the human "
            f"closing it with {unit}s left: reason=\"human: ...\")",
            f"   A {unit} report is <!-- {pre}-{'CARD' if p5 else 'UNIT'} session=<id> n=N -->. All of it goes into the "
            "same journal. A stop without",
            "   a reason is not accepted: a silent exit in mid-phase is indistinguishable from a forgotten run.",
            "",
            "   The third legitimate exit - the run is really finished: `status:` in the journal header is no longer",
            "   `in-progress` (`closed`/`provisional`), and the gate falls silent by itself.",
            "",
        ]
    return "\n".join(out).rstrip()


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    ap = _common.make_parser("live-stop-gate.py", __doc__,
                             "live-stop-gate.py [--config FILE] < turn.end-event.json\n"
                             "       live-stop-gate.py --session ID [--cwd DIR] [--config FILE]")
    ap.add_argument("--session", metavar="ID", help="L1 form (no hook): run the check for this session id instead "
                    "of reading an event; use it at every card boundary. Exit 2 = Phase 5 is still open")
    ap.add_argument("--cwd", metavar="DIR", help="with --session: working directory (default: current)")
    a = ap.parse_args(argv)
    if a.session:
        ev = _common.Event({"kind": "turn.end", "session_id": a.session, "cwd": a.cwd or os.getcwd()})
    else:
        ev = _common.read_event(want=("turn.end",))
    if not ev.session_id:
        raise InputError("turn.end event has no session_id - ownership of a run is decided by it (docs/event-schema.md)")
    cfg = _config.load_for_dir(cfg_arg, ev.cwd)
    sd = state_dir(cfg)
    runs_dir = cfg.path("qa.runs")
    runs = []
    for zone in [phase5_zone(cfg), *config_zones(cfg)]:
        runs += open_runs(zone, ev.session_id)
    if not runs:
        clear_state(sd, ev.session_id)
        return _common.verdict(GATE, [], open_runs=0, runs_dir_exists=runs_dir.is_dir())

    done_now = sum(len(r[3]) for r in runs)
    st = load_state(sd, ev.session_id) if ev.in_followup_stop else None
    if st is None or done_now > st.get("done", 0):
        k = 1                                          # a new turn, or the session made progress
    else:
        k = int(st.get("count", 0)) + 1

    if k > MAX_REMINDERS:
        clear_state(sd, ev.session_id)
        why = []
        for z, f, planned, done, missing in runs:
            left = (f"{z.unit}s left: {', '.join(missing)}" if missing
                    else f"the gate does not know the number of {z.unit}s (no {z.prefix_text}-PLAN marker)")
            why.append(f"{z.label} not finished - {f}; {left}.")
        why.append(f"The stop gate reminded {MAX_REMINDERS} times in a row and the session neither continued nor "
                   "recorded a reason (CLOSED / ABORTED) - the stop is released so the turn does not loop. Continue "
                   "with a new message in this session or a fresh session per SKILL.md.")
        reason = "\n".join(why)
        _common.emit({"gate": GATE, "status": "released", "reason": reason, "journals": [str(r[1]) for r in runs]})
        _common.info(reason)
        return EXIT_OK
    if not save_state(sd, ev.session_id, k, done_now) and ev.in_followup_stop:
        # No state, nothing to count with: one reminder only (as before the counter existed), so the turn cannot loop.
        _common.emit({"gate": GATE, "status": "released", "reason": "state file not writable; reminder suppressed"})
        _common.info(f"{GATE}: cannot write the reminder counter in {sd}; releasing the stop")
        return EXIT_OK
    return _common.verdict(GATE, [reminder_text(k, runs)], reminder=k, max_reminders=MAX_REMINDERS,
                           journals=[str(r[1]) for r in runs])


if __name__ == "__main__":
    _common.run(main)
