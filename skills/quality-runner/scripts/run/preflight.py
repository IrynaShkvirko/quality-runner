#!/usr/bin/env python3
"""Phase 5 machine preflight: what can be checked before a single card runs (references/5-preflight.md, Step 1).

WHY. In a real run Phase 5 spent about 19M tokens re-running cards after problems that had nothing to do with the
product: a browser tool whose tools the guards did not recognise, an app that was not running, a login that needed a
credential file the agent was not allowed to read, a hung Docker daemon. Each was discoverable before the plan gate.
This script finds them first, so the plan gate shows a green environment or a list of what to fix.

  preflight.py --env NAME [--journal JOURNAL.md]
      NAME: the run's environment (`run-args.py parse` gives it; with --journal, the journal's `env:` when NAME is "run").
      Checks, each pass / warn / fail:
        env        the environment is in envs.list; live_allowed / write_allowed stated
        reach      base_url and api_url answer HTTP (any status counts; refused / timeout fails) - config hosts only
        secrets    roles.secrets_file exists and names every variable of [[roles.list]] `account` (names only, values
                   are never printed)
        web        channels.web.tool resolves to a tool-name prefix the guards recognise (CHANNEL_TOOL_PREFIXES or
                   channels.web.tool_prefix); a project MCP server for it is declared in .mcp.json when it is one
        login      channels.web.login / channels.api.login_path: a method that does not need the agent to read a
                   credential file (session reuse, api-call.py) - a method that does is a warning
        state      the state channel's program is on PATH; a docker-based one answers `docker info` within 10 s
      Prints one table and a `Preflight:` line for the plan gate. Exit 2 on any fail, 0 otherwise (warnings stay).
Exit codes: 0 green (warnings allowed) · 2 a check failed · 3 config · 64 usage · 1 internal error.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config
import _envs
import _http
import _journal

GATE = "preflight"
MCP_SERVER_HINT = {"playwright": "playwright", "chrome-devtools": "chrome-devtools"}   # project servers to look for


def reach(url: str, timeout: float) -> tuple[bool, str]:
    try:
        return True, f"HTTP {_http.request('GET', url, timeout=timeout).status}"   # any answer: the server is up
    except _http.Unreachable as error:
        return False, str(error)


def mcp_servers(root: Path) -> list[str]:
    try:
        return list((json.loads((root / ".mcp.json").read_text(encoding="utf-8")).get("mcpServers") or {}).keys())
    except (OSError, ValueError, AttributeError):
        return []


def run(cfg, env_name: str, timeout: float) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    add = lambda check, status, detail: rows.append((check, status, detail))  # noqa: E731
    row = _envs.env_row(cfg, env_name)
    names = _envs.env_names(cfg)
    if not row:
        add("env", "fail", f"`{env_name}` is not in envs.list ({', '.join(names) or 'empty'})")
    else:
        live_allowed, write_allowed = str(row.get("live_allowed", "?")), str(row.get("write_allowed", "?"))
        add("env", "warn" if live_allowed == "no" else "pass", f"{env_name}: live_allowed {live_allowed} · write_allowed {write_allowed}"
            + (" - Phase 5 needs a PROD-OVERRIDE here" if live_allowed == "no" else ""))
        for key in ("base_url", "api_url"):
            url = str(row.get(key) or "")
            if not url or url.startswith("{"):
                add("reach", "warn", f"{key} not set")
                continue
            ok, detail = reach(url, timeout)
            add("reach", "pass" if ok else "fail", f"{key} {url} → {detail}" + ("" if ok else " (is the app running?)"))
    want = _envs.all_role_vars(cfg)
    files = _envs.secrets_files(cfg)
    if files:
        missing_files = [cfg.rel(path) for path in files if not path.is_file()]
        if missing_files:
            add("secrets", "fail", f"secrets file missing: {', '.join(missing_files)} (create it; it must be gitignored)")
        else:
            have = _envs.declared(files)
            miss = [name for name in want if name not in have]
            add("secrets", "fail" if miss else "pass",
                (f"variables not in the secrets file: {', '.join(miss)}" if miss else
                 f"{len(want)} role variable(s) present (values not read)"))
    elif want:
        add("secrets", "warn", "roles name variables but roles.secrets_file is not set")
    web = str(cfg.get("channels.web.tool") or "none").strip().lower()
    if web in ("none", "human", "manual"):
        add("web", "warn", f"channels.web.tool = {web}: page cases become a manual checklist")
    else:
        explicit = cfg.value("channels.web.tool_prefix")
        known = _config.CHANNEL_TOOL_PREFIXES.get(web)
        prefix = explicit or known or web.split("-")[0]
        if not known and not explicit:
            add("web", "warn", f"channels.web.tool = {web} is not a known channel; the guards assume tools named "
                               f"mcp__{prefix}__… - set channels.web.tool_prefix to the real prefix")
        else:
            add("web", "pass", f"{web} → tools mcp__{prefix}__…")
        hint = MCP_SERVER_HINT.get(prefix)
        if hint:
            servers = mcp_servers(cfg.root)
            if not any(hint in server.lower() for server in servers):
                add("web", "warn", f"no `{hint}` server in .mcp.json ({', '.join(servers) or 'none'}) - a user-level "
                                   "server works too; otherwise add it (README §Set up)")
    login = str(cfg.get("channels.web.login") or "none").strip()
    if web not in ("none", "human", "manual"):
        if login in ("session-reuse", "human"):
            add("login", "pass", f"web login = {login}: the executor never reads credentials")
        elif login == "ui-login":
            add("login", "warn", "web login = ui-login: the executor must read the secrets file to type a password - "
                                 "agent permission checks may refuse it mid-run; prefer `session-reuse`")
        else:
            add("login", "pass" if login not in ("none", "") else "warn", f"web login = {login or 'none'}")
    if cfg.is_set("channels.api.login_path"):
        add("login", "pass", "API cards log in through api-call.py (credentials stay in the script)")
    elif cfg.is_set("channels.api.tool", unset=("human",)):
        add("login", "warn", "channels.api has no login_path: API cards handle tokens themselves - set login_path "
                             "to use api-call.py")
    state_tool = str(cfg.get("channels.state.tool") or "none").strip()
    if state_tool and state_tool not in ("none", "human"):
        prog = state_tool.split()[0]
        if not shutil.which(prog):
            add("state", "fail", f"`{prog}` (channels.state.tool) is not on PATH")
        elif prog == "docker":
            try:
                path = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True,
                                   text=True, timeout=10)
                ok = path.returncode == 0
                add("state", "pass" if ok else "fail",
                    f"docker answers (server {path.stdout.strip()})" if ok else f"docker info: {path.stderr.strip()[:100]}")
            except subprocess.TimeoutExpired:
                add("state", "fail", "docker info did not answer within 10 s (daemon hung? restarting it is the human's call)")
        else:
            add("state", "pass", f"`{prog}` found")
    return rows


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("preflight.py", __doc__, "preflight.py --env NAME [--journal J] [--timeout S]")
    parser.add_argument("--env", required=True)
    parser.add_argument("--journal")
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    env = args.env
    if env == "run" and args.journal:
        env = _journal.header_field_of(args.journal, "env") or _envs.default_env(cfg)
    rows = run(cfg, env, args.timeout)
    width = max(len(row[0]) for row in rows) if rows else 5
    for check, status, detail in rows:
        _common.info(f"  {'✅' if status == 'pass' else '⚠️ ' if status == 'warn' else '❌'} {check:<{width}}  {detail}")
    fails = [f"{check}: {detail}" for check, status, detail in rows if status == "fail"]
    warns = sum(1 for row in rows if row[1] == "warn")
    line = (f"Preflight: {env} · {sum(1 for row in rows if row[1] == 'pass')} pass · {warns} warn · {len(fails)} fail"
            + (" — " + "; ".join(fails) if fails else ""))
    _common.info(line)
    return _common.verdict(GATE, fails, env=env, line=line, checks=[{"check": check, "status": status, "detail": detail} for check, status, detail in rows])


if __name__ == "__main__":
    _common.run(main)
