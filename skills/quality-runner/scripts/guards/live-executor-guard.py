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

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common  # noqa: E402
import _config  # noqa: E402
import _guard  # noqa: E402
import _journal  # noqa: E402

GATE = "live-executor-guard"

# Generic device command words (any project); the project adds more through guards.device_commands.
BLIND_KEYS = ("qa.test_cases", "qa.test_plans", "qa.feature_notes")   # they hold the expected results
BUILTIN_COMMANDS = ("adb", "maestro", "xcrun simctl")
# Channel tool values that do not name an MCP tool prefix.
NON_TOOLS = {"none", "human", "manual", "ui-login", "ui-flow", "builtin-browser", "curl", "mcp", ""}

LEAK = [
    (re.compile(r"\bBUG-(?:\d+|N)\b"), "mentions BUG-N"),
    (re.compile(r"\bstatic[- ](?:pass|fail|confirm|verdict)", re.I), "static verdict"),
    (re.compile(r"(?im)^[\s>*_|-]*(?:expected(?:\s+(?:result|outcome))?|covers|forecast)[\s*_]*:"),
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
        return _config.channel_tool_prefixes(self.cfg)   # "chrome-mcp" -> "claude-in-chrome", "playwright-mcp" -> "playwright"

    def _device_regex(self):
        words = list(BUILTIN_COMMANDS) + [str(pattern) for pattern in (self.cfg.get("guards.device_commands") or [])]
        parts = [r"(?:^|[\s;&|(/])(?:" + "|".join(re.escape(word).replace(r"\ ", r"\s+") for word in words) + r")\s"]
        parts += [str(pattern) for pattern in (self.cfg.get("guards.device_command_patterns") or [])]
        return re.compile("|".join(parts))

    def _blind_dirs(self) -> list[str]:
        names = []
        for key in BLIND_KEYS:
            names.append(self.cfg.base_dir(key).name)
        return names

    def _blind_regex(self):
        names = "|".join(re.escape(name) for name in self._blind_dirs())
        runs_tail = "/".join(self.cfg.path("qa.runs").parts[-2:])
        parts = [rf"(?:^|[\s/\"'=])(?:{names})/",
                 re.escape(runs_tail) + r"/[^/\s\"']*\.md",
                 r"(?:^|[\s\"'=])runs/[^/\s\"']*\.md"]
        parts += [str(pattern) for pattern in (self.cfg.get("guards.executor_blind_paths") or [])]
        return re.compile("|".join(parts))

    def _leak_path_regex(self):
        rels = []
        for key in BLIND_KEYS:
            rels.append(re.escape(self.cfg.rel(self.cfg.base_dir(key)).rstrip("/") + "/"))
        return re.compile("|".join(rels))

    # -- decision ---------------------------------------------------------------------------------
    def device_call(self, event: _common.Event) -> str | None:
        name = event.tool_name
        if event.tool_kind in ("mcp", "other") and any(name.startswith(prefix) or prefix.lower() in name.lower()
                                                     for prefix in self.prefixes if prefix):
            return name
        if event.tool_kind == "shell":
            match = self.device_rx.search(event.command)
            return f"shell: {match.group(0).strip()}" if match else None
        return None

    def decide(self, event: _common.Event) -> tuple[int, str]:
        kind = event.tool_kind
        spawned = str(event.tool_input.get("role") or "").strip() if kind == "spawn" else ""
        dev = self.device_call(event)
        reads = kind in ("read", "shell") and event.actor == self.executor
        if not (dev or spawned == self.executor or reads):
            return 0, ""
        win = _journal.live_window(self.runs, event.session_id)
        if not win:
            return 0, ""
        journal, exc = win

        if spawned == self.executor:
            brief = f"{event.tool_input.get('prompt') or ''}\n{event.tool_input.get('description') or ''}"
            hits = [why for pattern, why in LEAK if pattern.search(brief)]
            if self.leak_paths.search(brief):
                hits.append("path to test cases or feature notes")
            if hits:
                return 2, (f"{GATE}: the {self.executor} brief carries the forecast — {'; '.join(hits)}. Blindness "
                           "protocol (Phase 5, Step 2): the executor gets the actions to record and the input to "
                           "confirm; the expected result, static verdicts, BUG-N and the 'Covers' line stay with the "
                           "dispatcher. Remove them and spawn again.")
            return 0, ""

        if reads and not dev:
            target = event.path or event.command
            if self.blind_rx.search(target):
                return 2, (f"{GATE}: the executor does not read test cases, feature notes or run journals — they hold "
                           "the forecast (blindness protocol, Phase 5 Step 2). Everything needed is in the card and "
                           "in references/5-executor-standard.md.")
            return 0, ""

        if event.actor == self.executor:
            return 0, ""
        if not event.is_main:
            return 2, (f"{GATE}: during Phase 5 only `{self.executor}` drives the device, not `{event.actor}` ({dev}). "
                       "The map goes to the executor; so does screen reconnaissance.")
        if exc:
            return 0, ""
        return 2, (f"{GATE}: Phase 5 is open ({journal.name}) — only the executor `{self.executor}` drives the device "
                   f"and browser ({dev}). Give the card to it (phases/5-execute.md, Step 4); you merge the "
                   "verdict. Exception — a card with a human or debugging flaky behaviour: first write the journal "
                   f"line `<!-- P5-DISPATCHER session={event.session_id} n=<N> reason=\"human: …\" -->` (or "
                   "`reason=\"flaky: …\"`); it holds until the next `P5-CARD` marker.")


def cmd_hook(cfg_arg: str | None) -> int:
    return _guard.run_hook(cfg_arg, GATE, ("tool.before",), lambda cfg, event: _guard.Verdict.from_code(*Guard(cfg).decide(event)))


def cmd_brief(cfg_arg: str | None, path: str, session: str, cwd: str | None) -> int:
    cwd = cwd or os.getcwd()
    cfg = _config.load_for_dir(cfg_arg, cwd)
    guard = Guard(cfg)
    event = _common.Event({"kind": "tool.before", "session_id": session, "cwd": cwd, "actor": "main",
                        "tool": {"name": "brief", "kind": "spawn",
                                 "input": {"role": guard.executor, "prompt": _common.read_text(path, "brief file")}}})
    code, msg = guard.decide(event)
    return _guard.answer(GATE, _guard.Verdict.from_code(code, msg, **({} if code else {
        "note": "pass also when no Phase 5 window is open for --session"})))


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("live-executor-guard.py", __doc__,
                             "live-executor-guard.py {hook | brief FILE --session ID [--cwd DIR]} [--config FILE]")
    parser.add_argument("mode", choices=["hook", "brief"], help="hook: read a tool.before event on stdin and decide; "
                    "brief: check a saved executor brief")
    parser.add_argument("file", nargs="?", help="brief: the file holding the executor brief")
    parser.add_argument("--session", help="brief: your session id (the window is scoped by it)")
    parser.add_argument("--cwd", help="brief: working directory (default: current)")
    args = parser.parse_args(argv)
    if args.mode == "brief":
        if not args.file or not args.session:
            raise _common.UsageError("brief needs FILE and --session ID")
        return cmd_brief(cfg_arg, args.file, args.session, args.cwd)
    return cmd_hook(cfg_arg)


if __name__ == "__main__":
    _common.run(main)
