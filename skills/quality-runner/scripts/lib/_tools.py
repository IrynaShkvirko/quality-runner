"""Tool calls of a run: which tools, by whom, in which phase, with what outcome and how long - and whether the agent
picked the expected tool for a job. Agent-neutral: an adapter fills a Tally from its own records (the Claude Code
adapter from the session transcripts) and the events carry it; this module only reads and combines tallies.

A tally is {key: [calls, failed, denied, total_ms, max_ms]}. The key is the tool name (`Read`, `mcp__playwright__
browser_click`), for a shell call `Bash|<program>` (`Bash|git`, `Bash|python3 run-events.py`). Nothing else of the
call is kept: no arguments, no paths, no output. `denied` = the call never ran (a hook guard or a permission refusal);
`failed` = it ran and returned an error.

  program(command)            the program of a shell command: `git`, `docker`, `python3 api-call.py`
  add(tally, key, error=False, denied=False, ms=None)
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

N, FAILED, DENIED, MS, MAX = range(5)

# `cd x && FOO=1 sudo env BAR=2 python3 -W ignore scripts/run/api-call.py …` -> `python3 api-call.py`
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_WRAPPERS = {"sudo", "env", "nohup", "time", "exec", "command", "xargs", "timeout", "nice"}
_INTERPRETERS = re.compile(r"^(python[\d.]*|node|bash|sh|zsh|ruby|perl|deno|bun|npx|uv|pipx)$")


def program(command: str) -> str:
    """The program a shell command runs (the last segment after `cd … &&`), with the script name for an interpreter.
    Arguments are dropped: only a name goes into the events."""
    cmd = (command or "").strip()
    seg = re.split(r"\s*(?:&&|\|\||;|\n)\s*", cmd)
    seg = [s for s in seg if s and not re.match(r"^(cd|pushd|export|set|source|\.)\b", s)] or [cmd]
    try:
        words = shlex.split(seg[0], posix=True)
    except ValueError:
        words = seg[0].split()
    words = [w for w in words if not _ASSIGN.match(w)]
    while words and words[0] in _WRAPPERS:
        words = words[1:]
        while words and (words[0].startswith("-") or re.fullmatch(r"\d+[smh]?", words[0])):
            words = words[1:]
    if not words:
        return "?"
    prog = os.path.basename(words[0])
    if _INTERPRETERS.match(prog):
        rest, skip = [], False
        for w in words[1:]:
            if skip:
                skip = False
            elif w in ("-W", "-X", "--import", "-r", "--require"):
                skip = True                      # an option that takes a value
            elif not w.startswith("-"):
                rest.append(w)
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


def add(tally: dict, key: str, error: bool = False, denied: bool = False, ms=None) -> None:
    row = tally.setdefault(key, [0, 0, 0, 0, 0])
    row[N] += 1
    if denied:
        row[DENIED] += 1
    elif error:
        row[FAILED] += 1
    if isinstance(ms, (int, float)) and ms >= 0:
        row[MS] += int(ms)
        row[MAX] = max(row[MAX], int(ms))


def merge(a: dict, b: dict | None) -> dict:
    for k, r in (b or {}).items():
        row = a.setdefault(k, [0, 0, 0, 0, 0])
        for i in (N, FAILED, DENIED, MS):
            row[i] += int(r[i] if i < len(r) else 0)
        row[MAX] = max(row[MAX], int(r[MAX] if len(r) > MAX else 0))
    return a


def split(key: str) -> tuple[str, str, str]:
    """(tool, MCP server or "", shell program or "")."""
    tool, _, prog = key.partition("|")
    m = re.match(r"^mcp__(.+?)__", tool)
    return tool, (m.group(1) if m else ""), prog


def collect(evs: list, phase_of) -> list[dict]:
    """One row per (phase, actor, key). The main session's tallies come per turn (`turn`, `end` rows) and add up; a
    sub-agent's tally covers its whole transcript, so its LAST `agent-end` counts (as for its tokens)."""
    acc: dict = {}
    agents: dict = {}
    for e in evs:
        if e.get("ev") in ("turn", "end") and e.get("tc"):
            merge(acc.setdefault((phase_of(e.get("ts") or ""), "main"), {}), e["tc"])
        elif e.get("ev") == "agent-end" and e.get("tc") and e.get("id"):
            prev = agents.get(e["id"])
            agents[e["id"]] = (prev[0] if prev else phase_of(e.get("ts") or ""), e.get("type") or "?", e["tc"])
    for ph, actor, tc in agents.values():
        merge(acc.setdefault((ph, actor), {}), tc)
    rows = []
    for (ph, actor), tally in acc.items():
        for k, r in sorted(tally.items()):
            rows.append({"phase": ph, "actor": actor, "key": k, "calls": r[N], "failed": r[FAILED],
                         "denied": r[DENIED], "ms": r[MS], "max_ms": r[MAX]})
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
    pre = [p.lower() for p in (prefixes or [])]
    out: dict = {}
    for r in rows:
        j = _job(r["key"])
        if not j:
            continue
        job, label = j
        if job == "browser":
            exp = "unset" if not pre else ("yes" if any(p in r["key"].lower() for p in pre) else "no")
        else:
            exp = "yes" if label == "api-call.py" else "no"
        k = (r["phase"], job, label, exp)
        out[k] = out.get(k, 0) + r["calls"]
    return [{"phase": k[0], "job": k[1], "tool": k[2], "expected": k[3], "calls": n} for k, n in sorted(out.items())]
