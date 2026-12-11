#!/usr/bin/env python3
"""Phase 5 executor guard: during live verification only the executor role drives a device or browser.

WHY. A Phase 5 card is executed by an executor role (default actor name ``live-verifier``); the main session only
weighs verdicts. When the main session drives the browser itself the oracle is no longer blind (it knows the
forecast) and screenshots/dumps pile up in its context. Prose does not hold that rule, so this gate does.

WHAT IT DOES, only inside this session's Phase 5 window: a run journal in ``qa.runs`` with ``status: in-progress``,
a ``<!-- P5-PLAN session=<id> … -->`` marker and no ``P5-CLOSED`` / ``P5-ABORTED`` after it. Outside the window it
stays silent (exit 0).
  1. Device/browser channel (tools with a prefix in ``guards.device_tool_prefixes`` or derived from
     ``channels.*.tool``; shell commands in ``guards.device_commands`` / ``guards.device_command_patterns``) is
     allowed for the executor actor only. The main session is refused, except under the marker
     ``<!-- P5-DISPATCHER session=<id> n=<N> reason="human: …|flaky: …" -->`` which holds until the next
     ``P5-CARD`` of this session. Other actors are refused.
  2. Blindness of the brief: spawning the executor with ``BUG-N``, a static verdict, a forecast field
     ("Expected result:", "Covers:", "Forecast:") or a path to test cases / feature notes is refused.
  3. Blindness of reading: the executor reading test cases, feature notes or run journals is refused.

Input: one normalized event (docs/event-schema.md), kind ``tool.before``, on stdin.

Usage:
  live-executor-guard.py hook [--config FILE]     read the event from stdin and decide
  live-executor-guard.py brief FILE --session ID [--cwd DIR]
                                                  L1 form (no hook): check an executor brief saved in FILE before
                                                  you spawn the executor; exit 2 = the brief carries the forecast
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402
import _config  # noqa: E402
import _journal  # noqa: E402

GATE = "live-executor-guard"

# Generic device command words (any project); the project adds more through guards.device_commands.
BUILTIN_COMMANDS = ("adb", "maestro", "xcrun simctl")
# Channel tool values that do not name an MCP tool prefix.
NON_TOOLS = {"none", "human", "manual", "ui-login", "ui-flow", "builtin-browser", "curl", "mcp", ""}

LEAK = [
    (re.compile(r"\bBUG-(?:\d+|N)\b"), "mentions BUG-N"),
    (re.compile(r"\bstatic[- ](?:pass|fail|confirm|verdict)", re.I), "static verdict"),
    (re.compile(r"(?im)^[\s>*_|-]*(?:expected(?:\s+(?:result|outcome))?|covers|forecast"
                # COMPAT: Ukrainian field names of old briefs
                r"|очікуван\w*(?:\s+результат\w*)?|покриває|прогноз)[\s*_]*:"),
     "forecast field (Expected result / Covers / Forecast)"),
]


class Guard:
    def __init__(self, cfg: _config.Config):
        self.cfg = cfg
        self.executor = str(cfg.get("guards.executor_actor", "live-verifier")).strip()
        self.runs = cfg.path("qa.runs")
        self.prefixes = self._tool_prefixes()
        self.device_rx = self._device_regex()
        self.blind_rx = self._blind_regex()
        self.leak_paths = self._leak_path_regex()

    # -- config-derived matchers ------------------------------------------------------------------
    def _tool_prefixes(self) -> list[str]:
        out = [str(x) for x in (self.cfg.get("guards.device_tool_prefixes") or [])]
        for key in ("channels.web.tool", "channels.mobile.tool"):
            v = str(self.cfg.get(key) or "").strip().lower()
            if v and v not in NON_TOOLS:
                out.append(v.split("-")[0])   # "playwright-mcp" -> "playwright"
        return out

    def _device_regex(self):
        words = list(BUILTIN_COMMANDS) + [str(x) for x in (self.cfg.get("guards.device_commands") or [])]
        parts = [r"(?:^|[\s;&|(/])(?:" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in words) + r")\s"]
        parts += [str(x) for x in (self.cfg.get("guards.device_command_patterns") or [])]
        return re.compile("|".join(parts))

    def _blind_dirs(self) -> list[str]:
        names = []
        for key in ("qa.test_cases", "qa.feature_notes"):
            names.append(self.cfg.base_dir(key).name)
        return names

    def _blind_regex(self):
        names = "|".join(re.escape(n) for n in self._blind_dirs())
        runs_tail = "/".join(self.cfg.path("qa.runs").parts[-2:])
        parts = [rf"(?:^|[\s/\"'=])(?:{names})/",
                 re.escape(runs_tail) + r"/[^/\s\"']*\.md",
                 r"(?:^|[\s\"'=])runs/[^/\s\"']*\.md"]
        parts += [str(x) for x in (self.cfg.get("guards.executor_blind_paths") or [])]
        return re.compile("|".join(parts))

    def _leak_path_regex(self):
        rels = []
        for key in ("qa.test_cases", "qa.feature_notes"):
            rels.append(re.escape(self.cfg.rel(self.cfg.base_dir(key)).rstrip("/") + "/"))
        return re.compile("|".join(rels))

    # -- decision ---------------------------------------------------------------------------------
    def device_call(self, ev: _common.Event) -> str | None:
        name = ev.tool_name
        if ev.tool_kind in ("mcp", "other") and any(name.startswith(p) or p in name.lower()
                                                     for p in self.prefixes if p):
            return name
        if ev.tool_kind == "shell":
            m = self.device_rx.search(ev.command)
            return f"shell: {m.group(0).strip()}" if m else None
        return None

    def decide(self, ev: _common.Event) -> tuple[int, str]:
        kind = ev.tool_kind
        spawned = str(ev.tool_input.get("role") or "").strip() if kind == "spawn" else ""
        dev = self.device_call(ev)
        reads = kind in ("read", "shell") and ev.actor == self.executor
        if not (dev or spawned == self.executor or reads):
            return 0, ""
        win = _journal.live_window(self.runs, ev.session_id)
        if not win:
            return 0, ""
        journal, exc = win

        if spawned == self.executor:
            brief = f"{ev.tool_input.get('prompt') or ''}\n{ev.tool_input.get('description') or ''}"
            hits = [why for rx, why in LEAK if rx.search(brief)]
            if self.leak_paths.search(brief):
                hits.append("path to test cases or feature notes")
            if hits:
                return 2, (f"{GATE}: the {self.executor} brief carries the forecast — {'; '.join(hits)}. Blindness "
                           "protocol (Phase 5, Step 2): the executor gets the actions to record and the input to "
                           "confirm; the expected result, static verdicts, BUG-N and the 'Covers' line stay with the "
                           "dispatcher. Remove them and spawn again.")
            return 0, ""

        if reads and not dev:
            target = ev.path or ev.command
            if self.blind_rx.search(target):
                return 2, (f"{GATE}: the executor does not read test cases, feature notes or run journals — they hold "
                           "the forecast (blindness protocol, Phase 5 Step 2). Everything needed is in the card and "
                           "in references/5-executor-standard.md.")
            return 0, ""

        if ev.actor == self.executor:
            return 0, ""
        if not ev.is_main:
            return 2, (f"{GATE}: during Phase 5 only `{self.executor}` drives the device, not `{ev.actor}` ({dev}). "
                       "The map goes to the executor; so does screen reconnaissance.")
        if exc:
            return 0, ""
        return 2, (f"{GATE}: Phase 5 is open ({journal.name}) — only the executor `{self.executor}` drives the device "
                   f"and browser ({dev}). Give the card to it (phases/5-execute.md, Step 4); you merge the "
                   "verdict. Exception — a card with a human or debugging flaky behaviour: first write the journal "
                   f"line `<!-- P5-DISPATCHER session={ev.session_id} n=<N> reason=\"human: …\" -->` (or "
                   "`reason=\"flaky: …\"`); it holds until the next `P5-CARD` marker.")


def cmd_hook(cfg_arg: str | None) -> int:
    ev = _common.read_event(want=("tool.before",))
    cfg = _config.load_for_dir(cfg_arg, ev.cwd)
    code, msg = Guard(cfg).decide(ev)
    if code:
        _common.info(msg)
    _common.emit({"gate": GATE, "status": "violation" if code else "pass",
                  "violations": [msg] if code else []})
    return code


def cmd_brief(cfg_arg: str | None, path: str, session: str, cwd: str | None) -> int:
    cwd = cwd or os.getcwd()
    cfg = _config.load_for_dir(cfg_arg, cwd)
    g = Guard(cfg)
    ev = _common.Event({"kind": "tool.before", "session_id": session, "cwd": cwd, "actor": "main",
                        "tool": {"name": "brief", "kind": "spawn",
                                 "input": {"role": g.executor, "prompt": _common.read_text(path, "brief file")}}})
    code, msg = g.decide(ev)
    if code:
        _common.info(msg)
    _common.emit({"gate": GATE, "status": "violation" if code else "pass", "violations": [msg] if code else [],
                  "note": "" if code else "pass also when no Phase 5 window is open for --session"})
    return code


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    ap = _common.make_parser("live-executor-guard.py", __doc__,
                             "live-executor-guard.py {hook | brief FILE --session ID [--cwd DIR]} [--config FILE]")
    ap.add_argument("mode", choices=["hook", "brief"], help="hook: read a tool.before event on stdin and decide; "
                    "brief: check a saved executor brief")
    ap.add_argument("file", nargs="?", help="brief: the file holding the executor brief")
    ap.add_argument("--session", help="brief: your session id (the window is scoped by it)")
    ap.add_argument("--cwd", help="brief: working directory (default: current)")
    a = ap.parse_args(argv)
    if a.mode == "brief":
        if not a.file or not a.session:
            raise _common.UsageError("brief needs FILE and --session ID")
        return cmd_brief(cfg_arg, a.file, a.session, a.cwd)
    return cmd_hook(cfg_arg)


if __name__ == "__main__":
    _common.run(main)
