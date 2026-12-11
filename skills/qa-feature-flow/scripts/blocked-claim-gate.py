#!/usr/bin/env python3
"""Stop gate: a claim "unavailable / blocked / impossible" without a named attempt does not end the turn.

Reads one normalized `turn.end` event on stdin (docs/event-schema.md) and exits 2 when the final message claims that
a channel, tool or environment is unavailable and names no attempt. Also runs from the command line on a text.

WHERE THE RULE COMES FROM. "Blocked" is a conclusion after trying every documented channel and fallback, not a first
impression. The class kept recurring: iOS "unavailable" because of a bare `xcrun simctl`, "dedup impossible - the MCP is
not authorized" while a working fallback existed, "a human login is needed", "wait 5 hours", "no front-end code". The
claim is always in the LAST message of the turn - the one the human reads as the conclusion.

WHAT IT DOES. It reads the last message of the turn. If it claims that a channel, tool or environment is unavailable and
has no `attempt: ...` line, the turn may not end (exit 2, text to the agent). The agent either tries the channel now,
or names what it already tried: `attempt: {command / tool} -> {verbatim result}` (the human sees it too, so the claim is
checkable), or - when the axis is excluded by a recorded decision - `basis: {setup note / owner decision}`.

WHAT IT DOES NOT DO. It does not judge whether the attempt was sufficient, only that one is named. It does not catch
claims in the middle of a turn: an attempt usually follows them there.

TEXT SOURCE (hook mode), first that yields text wins: `event.text` -> `--journal FILE` (the last entry of the run
journal: text after the last `##`/`###` heading, else the last 40 lines; `--journal auto` = the newest journal in
qa.runs) -> `event.transcript_path` (optional, Claude Code JSONL format). If none yields text the gate exits 4: it never
passes on an empty input. A `continuation` stop (a stop that follows this gate's own reminder) passes, to avoid a loop.

CONFIG is optional here (the gate is a pure text check). If a feature-flow.toml is found (--config, env, or upward from
the event's cwd), channel words from `channels.*.tool` and `tracker.kind` are added to the channel vocabulary.

CALIBRATION MODES (exit 0 unless noted; JSON on stdout):
  --text "..."        check one text
  --fixtures FILE     lines `P|text` must be caught, `N|text` must pass, `#` comments; exit 2 on any mismatch
  --replay FILE...    what the gate would have caught at turn ends of Claude Code JSONL transcripts (calibration helper)

The vocabulary below is English. The Ukrainian lists are kept as COMPAT because agents of Ukrainian-speaking users
reply in Ukrainian; delete them when no such user remains.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import _common  # noqa: E402
import _config  # noqa: E402
from _common import EXIT_OK, EXIT_VIOLATION, InputError  # noqa: E402

GATE = "blocked-claim-gate"

# A claim = a "cannot" state next to a channel object in the same sentence. A product state alone ("the button is
# unavailable for User") is NOT a claim: the channel object is required.
STATE_EN = (r"unavailable|not available|impossible|\bcannot\b|\bcan'?t\b|\bcan not\b|unable to|not authori[sz]ed|"
            r"requires? auth\w*|needs? (?:your|a human|human)[^.\n]{0,20}(?:login|log in|sign-?in|action|input|participation)|"
            r"your (?:action|help) is needed|\bblocked\b|\bdeferred\b|\bpostponed\b|"
            r"(?:axis|platform|channel)[^.\n]{0,40}?closed")
STATE_UK = (r"недоступн\w*|неможлив\w*|не можу\b|не вдається|не вдалося|не вдалось|"                       # COMPAT
            r"не авторизован\w*|потребує авторизац\w*|"
            r"потрібен (?:ваш|людськ\w*)[^.\n]{0,20}(?:вхід|дія|участь)|потрібна ваша (?:дія|участь|допомога)|"
            r"заблокован\w*|відклад\w*|"
            r"(?:вісь|осі|платформ\w*|канал\w*)[^.\n]{0,40}?закрит\w*")
CHANNEL_EN = (r"\bMCP\b|connector\w*|Playwright|Chrome|Maestro|Appium|Detox|browser\w*|simulator\w*|emulator\w*|"
              r"device\w*|\biOS\b|Android|token\w*|authenti\w+|\blogin\w*|\bgit\b|worktree|network|xcrun|simctl|\badb\b|"
              r"sub-?agent\w*|\bchannel\w*|\btools?\b|camera|printer|\btracker\b|\bJira\b|\bGitHub\b|\bLinear\b|"
              # An environment counts only together with a verification action: "cannot verify on stage" is a
              # claim, "permissions are unavailable on dev" is a product state.
              r"(?:\bdev\b|\bstage\b|staging|environment)[^.\n]{0,40}(?:verify|test|reproduce|launch|run|execute)|"
              r"(?:verify|test|reproduce|launch|run|execute)\w*[^.\n]{0,40}(?:\bdev\b|\bstage\b|staging|environment)")
CHANNEL_UK = (r"конектор\w*|браузер\w*|симулятор\w*|емулятор\w*|девайс\w*|токен\w*|авторизац\w*|логін\w*|мереж\w*|"   # COMPAT
              r"субагент\w*|канал\w*|інструмент\w*|камер\w*|принтер\w*|"
              r"(?:\bdev\b|\bstage\b|стенд\w*)[^.\n]{0,40}(?:перевір|протестув|відтвор|запуст|виконат)|"
              r"(?:перевір|протестув|відтвор|запуст|виконат)\w*[^.\n]{0,40}(?:\bdev\b|\bstage\b|стенд\w*)")
# Without a channel name also a claim: waiting instead of acting, and an obstacle condition.
WAIT = re.compile(r"\bwait(?:ing)?\s+(?:for\s+)?\d+\s*(?:hours?|min\w*)|\bwait(?:ing)?\s+for\s+(?:a\s+|the\s+)?"
                  r"(?:window|environment|stand)|\bwaiting\s+for\s+your\s+(?:\S+\s+){0,1}?(?:login|log in|sign-?in|"
                  r"restart|reconnect|authori[sz]ation)|"
                  r"\bwithout\s+(?:a\s+)?(?:clean|real|physical|live)\s+(?:environment|iPhone|device)|"
                  # COMPAT (Ukrainian)
                  r"чекати\s+(?:\d+\s*(?:годин|хв)|вікна)|чекают\w*\s+стенд\w*|"
                  r"чекаю\W+(?:\S+\s+){0,2}?(?:тві\w*|ваш\w*|ти|ви)\s+(?:\S+\s+){0,1}?"
                  r"(?:логін|вхід|зайд|увійд|залогін|авториз|підключ|перезапуст)|"
                  r"без\s+(?:чистого|реального|фізичного|живого)\s+(?:стенд\w*|iPhone|девайс\w*|пристро\w*)", re.I)
_ACT_EN = (r"(?:verify|test|run|start|bring up|prove|reproduce|create|change|switch|seed|log in|login|authori[sz]e|"
           r"connect|reconnect|open|read|fetch)")
_ACT_UK = (r"(?:перевірит|протестуват|запустит|піднят|довест|відтворит|створит|змінит|змінюват|перемкнут|"          # COMPAT
           r"засіят|залогін|авториз|підключ|перепідключ|відкрит|прочитат|дістат)")
SELF = re.compile(r"(?:\bcannot|\bcan'?t|\bcan not|\bam unable to|\bunable to)\s+(?:\S+\s+){0,2}?" + _ACT_EN
                  + r"|не можу\s+(?:\S+\s+){0,2}?" + _ACT_UK + r"|" + _ACT_UK + r"\w*\s+(?:\S+\s+){0,2}?не можу", re.I)
# `attempt:` - what was tried and what came of it; `basis:` - the axis is excluded by a decision, no attempt needed.
EVIDENCE = re.compile(r"^\W{0,6}(?:attempt|basis|спроба|підстава)\W{0,3}:", re.I | re.M)       # спроба/підстава: COMPAT
# A quote / code is not the agent's claim (guillemets and backticks are cut before the search). Tables, checklists
# and headings describe state, they are not the turn's conclusion.
QUOTED = re.compile(r"`[^`\n]*`|«[^»\n]*»|\"[^\"\n]*\"|^>.*$|^\s*\|.*$|^\s*[-*] \[[ xX]\].*$|^#.*$", re.M)
# A sentence about the PRODUCT (a UI element is unavailable) or a restated rule is not a claim about a channel. An HTTP
# code in the sentence is already a trace of an attempt ("the tracker answered 500"). Three or more " · " is a list.
# A deferral with a named reason and a return is a different form, not a claim.
NOT_CLAIM = re.compile(r"\bbutton\w*|disabled|gesture\w*|\brules?\s*:|\brule\b|\b[1-5]\d\d\b|(?:[^·]*·){3}|"
                       r"lack of time|crowded out|we will (?:come back|return)|"
                       r"кнопк\w*|жест\w*|правил\w*\s*:|\bправило\b|браком часу|витісн\w*|повернемось|повернемося",  # COMPAT
                       re.I)
URL = re.compile(r"https?://\S+|\[[^\]]*\]\([^)]*\)")

ST = re.compile(STATE_EN + "|" + STATE_UK, re.I)
CH = re.compile(CHANNEL_EN + "|" + CHANNEL_UK, re.I)


INTERPRETERS = {"python", "python3", "node", "bash", "sh", "zsh", "env", "npx", "npm", "yarn", "pnpm", "ruby",
                "perl", "uv", "uvx", "pipx", "deno", "bun", "sudo"}


def tool_words(v: str) -> set[str]:
    """Name words of one `channels.*.tool` value. A tool name (`mcp__playwright__`, `maestro`) gives its words; a shell
    command gives only its program or script name (`python3 tools/query.py …` -> `query`), never words of inline code:
    `split` from a `python3 -c "….split('=')"` sender once made "a split-second race cannot be clicked" a claim."""
    v = v.strip()
    if not re.search(r"\s", v):
        return {w for w in re.split(r"[^\w-]+", v) if len(w) >= 4}
    try:
        toks = shlex.split(v)
    except ValueError:
        toks = v.split()
    for t in toks:
        if t.startswith("-") or Path(t).name.lower() in INTERPRETERS:
            continue
        if not re.fullmatch(r"[\w./~-]+", t):
            return set()                     # inline code or a quoted argument: no name to take
        stem = Path(t).stem
        return {stem} if len(stem) >= 4 else set()
    return set()


def extra_channel_regex(cfg: _config.Config | None):
    """Channel words from the project config: tool names in channels.*.tool and the tracker kind."""
    if cfg is None:
        return None
    words: set[str] = set()
    for sect in (cfg.get("channels") or {}).values():
        if isinstance(sect, dict):
            v = sect.get("tool")
            if isinstance(v, str):
                words.update(tool_words(v))
    kind = cfg.get("tracker.kind")
    if isinstance(kind, str):
        words.add(kind)
    words -= {"none", "human", "manual", "curl", ""}
    if not words:
        return None
    # Whole words only: a hyphen joins a word ("split-second"), so it is not a boundary here.
    return re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(w) for w in sorted(words)) + r")(?![\w-])", re.I)


def claims(text: str, extra_ch: re.Pattern | None = None) -> list[str]:
    if not text or EVIDENCE.search(text):
        return []
    clean = QUOTED.sub(" ", URL.sub(" ", re.sub(r"```.*?```", " ", text, flags=re.S)))
    out = []
    for s in re.split(r"(?<=[.!?])\s+|\n+", clean):
        s = s.strip()
        if NOT_CLAIM.search(s):
            continue
        if WAIT.search(s) or SELF.search(s) or (ST.search(s) and (CH.search(s) or (extra_ch and extra_ch.search(s)))):
            out.append(s[:200])
    return out


def message(found: list[str]) -> str:
    lst = "\n".join(f"  - {s}" for s in found[:3])
    return (
        "STOP: the turn ends with a claim that a channel / tool / environment is unavailable, and no attempt is named:\n"
        f"{lst}\n"
        "Rule: \"blocked\" is a conclusion AFTER trying every documented channel and fallback "
        "(references/principles.md, \"'Blocked' is a conclusion\").\n"
        "Do one of three things: (1) try the channel now; (2) if you already tried, add a line to the message\n"
        "  attempt: {command / tool} -> {verbatim result}\n"
        "(3) the axis is excluded by a decision - add `basis: {setup note / owner decision}`. "
        "If this describes the product rather than a channel, say so in one line.\n"
        "Source: blocked-claim-gate.py, the last message of the turn.")


# -- text sources ------------------------------------------------------------------------------------------

def journal_last_entry(path: str | Path) -> str:
    """The last entry of a run journal: text after the last `##`/`###` heading, else the last 40 lines."""
    text = _common.read_text(path, "journal")
    lines = text.splitlines()
    idx = [i for i, l in enumerate(lines) if re.match(r"#{2,3}\s", l)]
    return "\n".join(lines[idx[-1] + 1:] if idx else lines[-40:])


def newest_journal(cfg: _config.Config | None) -> Path:
    if cfg is None:
        raise _config.ConfigError("--journal auto needs feature-flow.toml (qa.runs) to find the journal")
    import _journal as J
    js = J.list_journals(cfg.path("qa.runs"))
    if not js:
        raise InputError(f"--journal auto: no run journal in {cfg.path('qa.runs')}")
    return max(js, key=lambda p: p.stat().st_mtime)


def _claude_jsonl_final_text(path: str) -> str:
    """Optional source (Claude Code transcript format): the text of the last assistant message of the turn."""
    last = ""
    for ln in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if e.get("type") == "assistant":
            parts = [c.get("text", "") for c in (e.get("message", {}).get("content") or [])
                     if isinstance(c, dict) and c.get("type") == "text"]
            if any(p.strip() for p in parts):
                last = "\n".join(parts)
    return last


def _claude_jsonl_turn_ends(path: str) -> list[tuple[int, str]]:
    """Calibration helper (Claude Code transcript format): [(line, text)] of the final texts of turns - the last
    assistant text before a human message or the end."""
    out, cur, cur_ln = [], "", 0
    for i, ln in enumerate(Path(path).read_text(encoding="utf-8", errors="replace").splitlines()):
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        t = e.get("type")
        if t == "assistant":
            parts = [c.get("text", "") for c in (e.get("message", {}).get("content") or [])
                     if isinstance(c, dict) and c.get("type") == "text"]
            if any(p.strip() for p in parts):
                cur, cur_ln = "\n".join(parts), i + 1
        elif t == "user":
            c = e.get("message", {}).get("content")
            human = isinstance(c, str) or (isinstance(c, list) and not any(
                isinstance(x, dict) and x.get("type") == "tool_result" for x in c))
            if human and cur and not e.get("isMeta"):
                out.append((cur_ln, cur))
                cur = ""
    if cur:
        out.append((cur_ln, cur))
    return out


def try_config(cfg_arg: str | None, cwd: str | None) -> _config.Config | None:
    """Config is optional for this gate: strict when the user pointed at one, best-effort otherwise."""
    if cfg_arg or os.environ.get(_config.ENV_VAR):
        return _config.load_for_dir(cfg_arg, cwd)
    try:
        return _config.load_for_dir(None, cwd)
    except _config.ConfigError:
        return None


# -- modes ---------------------------------------------------------------------------------------------------

def mode_fixtures(path: str, extra) -> int:
    bad, rows = 0, []
    for ln in _common.read_text(path, "fixtures file").splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        kind, _, txt = ln.partition("|")
        got = bool(claims(txt.replace("\\n", "\n"), extra))
        ok = got == (kind.strip() == "P")
        bad += not ok
        rows.append({"kind": kind.strip(), "caught": got, "ok": ok, "text": txt[:110]})
        _common.info(f"{'ok  ' if ok else 'FAIL'} {kind.strip()} {'caught' if got else 'passed'} | {txt[:110]}")
    _common.emit({"gate": GATE, "mode": "fixtures", "file": path, "rows": len(rows), "mismatches": bad,
                  "status": "violation" if bad else "pass", "results": rows})
    return EXIT_VIOLATION if bad else EXIT_OK


def mode_replay(files: list[str], extra) -> int:
    files = [p for p in files if "/subagents/" not in p]
    n = fired = 0
    hits = []
    for p in files:
        if not Path(p).is_file():
            raise InputError(f"transcript {p} does not exist")
        for ln, t in _claude_jsonl_turn_ends(p):
            n += 1
            f = claims(t, extra)
            if f:
                fired += 1
                hits.append({"file": Path(p).name, "line": ln, "claim": f[0][:160]})
                _common.info(f"- {Path(p).name[:8]}:{ln}  {f[0][:160]}")
    _common.emit({"gate": GATE, "mode": "replay", "transcripts": len(files), "turn_ends": n, "fired": fired,
                  "rate_percent": round(100 * fired / max(n, 1), 1), "hits": hits})
    return EXIT_OK


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    ap = _common.make_parser("blocked-claim-gate.py", __doc__,
                             usage="blocked-claim-gate.py [--config FILE] [--journal FILE|auto] < turn.end-event.json\n"
                                   "       blocked-claim-gate.py --check-last-message FILE | --text TEXT... | --fixtures FILE | --replay FILE...")
    ap.add_argument("--text", nargs="+", metavar="TEXT", help="check one text (calibration)")
    ap.add_argument("--fixtures", metavar="FILE", help="P|text must be caught, N|text must pass")
    ap.add_argument("--replay", nargs="+", metavar="FILE", help="Claude Code JSONL transcripts (calibration helper)")
    ap.add_argument("--check-last-message", metavar="FILE", help="L1 form (no hook): check the text of your last "
                    "message saved in FILE; exit 2 when it claims unavailability without an attempt line")
    ap.add_argument("--journal", metavar="FILE", help="hook mode: take the text from the last entry of this run "
                    "journal when the event has none ('auto' = newest journal in qa.runs)")
    a = ap.parse_args(argv)

    if a.text is not None:
        f = claims(" ".join(a.text), extra_channel_regex(try_config(cfg_arg, None)))
        _common.emit({"gate": GATE, "mode": "text", "caught": bool(f), "claims": f})
        return EXIT_OK
    if a.check_last_message:
        text = _common.read_text(a.check_last_message, "last-message file")
        found = claims(text, extra_channel_regex(try_config(cfg_arg, None)))
        if not found:
            return _common.verdict(GATE, [], source=a.check_last_message)
        return _common.verdict(GATE, [message(found)], source=a.check_last_message, claims=found)
    if a.fixtures:
        return mode_fixtures(a.fixtures, extra_channel_regex(try_config(cfg_arg, None)))
    if a.replay:
        return mode_replay(a.replay, extra_channel_regex(try_config(cfg_arg, None)))

    ev = _common.read_event(want=("turn.end",))
    if ev.in_followup_stop:
        return _common.verdict(GATE, [], note="continuation stop; passed to avoid a loop")
    cfg = try_config(cfg_arg, ev.cwd)
    text, source = ev.text.strip(), "event.text"
    if not text and a.journal:
        jp = newest_journal(cfg) if a.journal == "auto" else Path(a.journal)
        text, source = journal_last_entry(jp), f"journal {jp}"
    if not text and ev.transcript_path:
        if not Path(ev.transcript_path).is_file():
            raise InputError(f"transcript_path {ev.transcript_path} does not exist")
        text, source = _claude_jsonl_final_text(ev.transcript_path), f"transcript {ev.transcript_path}"
    if not text.strip():
        raise InputError("no text to check: event.text is empty and neither --journal nor a readable "
                         "transcript_path gave any. The gate does not pass on an empty input.")
    found = claims(text, extra_channel_regex(cfg))
    if not found:
        return _common.verdict(GATE, [], source=source)
    return _common.verdict(GATE, [message(found)], source=source, claims=found)


if __name__ == "__main__":
    _common.run(main)
