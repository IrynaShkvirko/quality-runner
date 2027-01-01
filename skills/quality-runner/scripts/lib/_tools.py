"""Tool calls of a run: which tools, by whom, in which phase, with what outcome and how long - and whether the agent
picked the expected tool for a job. Agent-neutral: an adapter fills a Tally from its own records (the Claude Code
adapter from the session transcripts) and the events carry it; this module only reads and combines tallies.

A tally is {key: [calls, failed, denied, total_ms, max_ms]}. The key is the tool name (`Read`, `mcp__playwright__
browser_click`), for a shell call `Bash|<program>` (`Bash|git`, `Bash|python3 run-events.py`). Nothing else of the
call is kept: no arguments, no paths, no output. `denied` = the call never ran (a hook guard or a permission refusal);
`failed` = it ran and returned an error.

  program(command)            the program of a shell command: `git`, `docker`, `python3 api-call.py`
  add(tally, key, error=False, denied=False, elapsed_ms=None)
  merge(a, b)                 a += b
  split(key) -> (tool, mcp_server, program)
  collect(evs, phase_of) -> [{"phase", "actor", "key", "calls", "failed", "denied", "ms", "max_ms"}]
  choices(rows, cfg) -> [{"phase", "job", "tool", "expected"}] with a count each, see JOBS

This module parses and runs on Python 3.8+ (the adapter imports it from a hook).
"""
from __future__ import annotations

import os
import re
import shlex

CALLS, FAILED, DENIED, TOTAL_MS, MAX = range(5)

# `cd x && FOO=1 sudo env BAR=2 python3 -W ignore scripts/run/api-call.py …` -> `python3 api-call.py`
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_WRAPPERS = {"sudo", "env", "nohup", "time", "exec", "command", "xargs", "timeout", "nice"}
_INTERPRETERS = re.compile(r"^(python[\d.]*|node|bash|sh|zsh|ruby|perl|deno|bun|npx|uv|pipx)$")


def program(command: str) -> str:
    """The program a shell command runs (the last segment after `cd … &&`), with the script name for an interpreter.
    Arguments are dropped: only a name goes into the events."""
    cmd = (command or "").strip()
    seg = re.split(r"\s*(?:&&|\|\||;|\n)\s*", cmd)
    seg = [segment for segment in seg if segment and not re.match(r"^(cd|pushd|export|set|source|\.)\b", segment)] or [cmd]
    try:
        words = shlex.split(seg[0], posix=True)
    except ValueError:
        words = seg[0].split()
    words = [word for word in words if not _ASSIGN.match(word)]
    while words and words[0] in _WRAPPERS:
        words = words[1:]
        while words and (words[0].startswith("-") or re.fullmatch(r"\d+[smh]?", words[0])):
            words = words[1:]
    if not words:
        return "?"
    prog = os.path.basename(words[0])
    if _INTERPRETERS.match(prog):
        rest, skip = [], False
        for word in words[1:]:
            if skip:
                skip = False
            elif word in ("-W", "-X", "--import", "-r", "--require"):
                skip = True                      # an option that takes a value
            elif not word.startswith("-"):
                rest.append(word)
        if prog.startswith("python") and "-m" in words[1:]:
            i = words.index("-m")
            return f"{prog} -m {words[i + 1]}" if i + 1 < len(words) else prog
        if prog.startswith("python") and "-c" in words[1:]:
            return f"{prog} -c"
        if rest and re.search(r"\.(py|js|mjs|ts|sh|rb|pl)$", rest[0]):
            return f"{prog} {os.path.basename(rest[0])}"
    return prog[:40]


def key_of(name: str, command: str | None = None) -> str:
    return f"{name}|{program(command or '')}" if name == "Bash" and command is not None else name


def add(tally: dict, key: str, error: bool = False, denied: bool = False, elapsed_ms=None) -> None:
    row = tally.setdefault(key, [0, 0, 0, 0, 0])
    row[CALLS] += 1
    if denied:
        row[DENIED] += 1
    elif error:
        row[FAILED] += 1
    if isinstance(elapsed_ms, (int, float)) and elapsed_ms >= 0:
        row[TOTAL_MS] += int(elapsed_ms)
        row[MAX] = max(row[MAX], int(elapsed_ms))


def merge(into: dict, other: dict | None) -> dict:
    for key, incoming in (other or {}).items():
        row = into.setdefault(key, [0, 0, 0, 0, 0])
        for i in (CALLS, FAILED, DENIED, TOTAL_MS):
            row[i] += int(incoming[i] if i < len(incoming) else 0)
        row[MAX] = max(row[MAX], int(incoming[MAX] if len(incoming) > MAX else 0))
    return into


def split(key: str) -> tuple[str, str, str]:
    """(tool, MCP server or "", shell program or "")."""
    tool, _, prog = key.partition("|")
    match = re.match(r"^mcp__(.+?)__", tool)
    return tool, (match.group(1) if match else ""), prog


def collect(evs: list, phase_of) -> list[dict]:
    """One row per (phase, actor, key). The main session's tallies come per turn (`turn`, `end` rows) and add up; a
    sub-agent's tally covers its whole transcript, so its LAST `agent-end` counts (as for its tokens)."""
    acc: dict = {}
    agents: dict = {}
    for event in evs:
        if event.get("ev") in ("turn", "end") and event.get("tc"):
            merge(acc.setdefault((phase_of(event.get("ts") or ""), "main"), {}), event["tc"])
        elif event.get("ev") == "agent-end" and event.get("tc") and event.get("id"):
            prev = agents.get(event["id"])
            agents[event["id"]] = (prev[0] if prev else phase_of(event.get("ts") or ""), event.get("type") or "?", event["tc"])
    for phase, actor, agent_tally in agents.values():
        merge(acc.setdefault((phase, actor), {}), agent_tally)
    rows = []
    for (phase, actor), tally in acc.items():
        for key, row in sorted(tally.items()):
            rows.append({"phase": phase, "actor": actor, "key": key, "calls": row[CALLS], "failed": row[FAILED],
                         "denied": row[DENIED], "ms": row[TOTAL_MS], "max_ms": row[MAX]})
    return rows


# -- tool choice: for a job, the tool the run expects and what the agent used ---------------------------------------
BROWSER = re.compile(r"chrome|playwright|browser|puppeteer|devtools|selenium|webdriver|safari|firefox", re.I)
HTTP_PROGRAMS = {"curl", "wget", "http", "https", "httpie", "xh"}


def _job(key: str):
    """(job, tool label) for a call that does a job with an expected tool, else None."""
    tool, server, prog = split(key)
    if server and BROWSER.search(server):
        return "browser", f"mcp:{server}"
    if tool == "Bash" and prog:
        if prog.endswith("api-call.py"):
            return "api", "api-call.py"
        if prog in HTTP_PROGRAMS:
            return "api", prog
    return None


def choices(rows: list[dict], prefixes) -> list[dict]:
    """[{phase, job, tool, expected: yes|no|unset, calls}]. `prefixes` = the configured browser tool prefixes
    (Config.channel_prefixes()); empty -> browser calls are `unset`. An API call is expected through api-call.py
    (the script signs in itself; curl / wget by the agent is the other choice)."""
    pre = [prefix.lower() for prefix in (prefixes or [])]
    out: dict = {}
    for row in rows:
        found = _job(row["key"])
        if not found:
            continue
        job, label = found
        if job == "browser":
            exp = "unset" if not pre else ("yes" if any(prefix in row["key"].lower() for prefix in pre) else "no")
        else:
            exp = "yes" if label == "api-call.py" else "no"
        key = (row["phase"], job, label, exp)
        out[key] = out.get(key, 0) + row["calls"]
    return [{"phase": key[0], "job": key[1], "tool": key[2], "expected": key[3], "calls": calls} for key, calls in sorted(out.items())]
