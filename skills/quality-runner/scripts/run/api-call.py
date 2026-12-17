#!/usr/bin/env python3
"""An API request under a role, with the login done here - the agent never reads or handles a credential.

WHY. Phase 5 API cards used to read a password or a stored token from a file and paste it into curl. Agent
permission checks rightly refuse reading such files mid-run (in a real run that stopped two card batches), and every
token that passes through the model can leak into a journal, a report or a bug. This script reads the role's
credentials from `roles.secrets_file` (or the environment) itself, logs in once per role and environment, keeps the
token outside the repository (`~/.quality-runner/tokens/`, mode 600; no role may read it - security-guard.py) and
prints only the status and the response body.

  api-call.py --role ROLE [--env NAME] METHOD PATH [--data JSON | --data @FILE] [--max N]
  api-call.py --anon [--env NAME] METHOD PATH …          no login (a visitor)
  api-call.py --role ROLE [--env NAME] --forget          drop the cached token (after a role change, a logout test)

Config ([channels.api]):
  login_path  "/api/admin/login"                      POST target, relative to the environment's api_url (or base_url)
  login_body  '{"email": "{user}", "password": "{password}"}'   {user} / {password} = the role's two account variables
  token_path  "token"                                  dot path of the token in the login response JSON
  auth        "Bearer"                                 Bearer -> `Authorization: Bearer <t>` · a header name -> `<name>: <t>`
The role's variables come from `[[roles.list]] account = "$EMAIL_VAR / $PASS_VAR"`.
Output: `HTTP <status>` on the first line, then the body (JSON pretty-printed, cut at --max characters, default 6000).
Exit codes: 0 a response was received (any status - the status is the observation) · 2 login refused · 3 config ·
4 input missing (secrets file, variable) · 64 usage · 1 internal error.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config
import _envs
import _http
import _paths

GATE = "api-call"
TTL = 30 * 60


def token_dir() -> Path:
    return _paths.tokens()


def env_row(cfg, name):
    row = _envs.env_row(cfg, name)
    if row is None:
        raise _config.ConfigError(f"environment `{name}` is not in envs.list")
    return row


def role_vars(cfg, role: str) -> list[str]:
    names = _envs.role_vars(cfg, role)
    if names is None:
        raise _config.ConfigError(f"role `{role}` is not in roles.list")
    return names


def http(method: str, url: str, body: bytes | None, headers: dict, timeout: float = 30):
    return tuple(_http.request(method, url, body, headers, timeout))


def dig(node, path: str):
    for part in path.split("."):
        if isinstance(node, dict):
            node = node.get(part)
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            return None
    return node


def login(cfg, env: str, role: str, base: str) -> str:
    cache = token_dir() / re.sub(r"[^\w.-]+", "-", f"{cfg.get('project.name') or 'project'}-{env}-{role}.json")
    try:
        cached = json.loads(cache.read_text())
        if time.time() - cached["at"] < TTL:
            return cached["token"]
    except (OSError, ValueError, KeyError):
        pass
    path = cfg.value("channels.api.login_path")
    if not path:
        raise _config.ConfigError("channels.api.login_path is not set - api-call.py cannot log in")
    names = role_vars(cfg, role)
    if len(names) < 2:
        raise _config.ConfigError(f"role `{role}`: account needs two variables ($USER_VAR / $PASS_VAR)")
    vals = {**_envs.read_secrets(cfg), **{name: value for name, value in os.environ.items() if name in names}}
    miss = [name for name in names[:2] if not vals.get(name)]
    if miss:
        raise _common.InputError(f"role `{role}`: {', '.join(miss)} not found in roles.secrets_file or the environment")
    tmpl = str(cfg.get("channels.api.login_body") or '{"email": "{user}", "password": "{password}"}')
    body = tmpl.replace("{user}", json.dumps(vals[names[0]])[1:-1]).replace("{password}", json.dumps(vals[names[1]])[1:-1])
    status, raw = http("POST", base + path, body.encode(), {"Content-Type": "application/json"})
    try:
        tok = dig(json.loads(raw or b"{}"), str(cfg.get("channels.api.token_path") or "token"))
    except ValueError:
        tok = None
    if status >= 300 or not tok:
        raise LoginRefused(f"login as `{role}` on `{env}` refused: HTTP {status} (no token at "
                           f"`{cfg.get('channels.api.token_path') or 'token'}`)")
    cache.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    cache.unlink(missing_ok=True)                    # O_CREAT keeps an existing file's mode: start fresh at 600
    with os.fdopen(os.open(cache, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as handle:
        handle.write(json.dumps({"token": tok, "at": time.time()}))
    return str(tok)


class LoginRefused(Exception):
    pass


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("api-call.py", __doc__, "api-call.py --role ROLE|--anon [--env NAME] METHOD PATH [--data …]")
    who = parser.add_mutually_exclusive_group(required=True)
    who.add_argument("--role")
    who.add_argument("--anon", action="store_true")
    parser.add_argument("--env")
    parser.add_argument("--forget", action="store_true")
    parser.add_argument("--data")
    parser.add_argument("--max", type=int, default=6000)
    parser.add_argument("method", nargs="?")
    parser.add_argument("path", nargs="?")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    env = args.env or _envs.default_env(cfg)
    row = env_row(cfg, env)
    base = str(row.get("api_url") or row.get("base_url") or "").rstrip("/")
    if args.forget:
        for token_file in token_dir().glob(f"*-{env}-{args.role or ''}*.json"):
            token_file.unlink(missing_ok=True)
        _common.emit({"gate": GATE, "status": "pass", "forgot": args.role, "env": env})
        return _common.EXIT_OK
    if not args.method or not args.path:
        raise _common.UsageError("METHOD and PATH are required")
    url = args.path if args.path.startswith("http") else base + ("" if args.path.startswith("/") else "/") + args.path
    if not base or urlparse(url)[:2] != urlparse(base)[:2]:        # scheme + host:port, not a text prefix
        raise _common.UsageError(f"{url} is not on the environment's API ({base or 'no api_url / base_url'})")
    headers = {"Accept": "application/json"}
    tok = None
    if args.role:
        try:
            tok = login(cfg, env, args.role, base)
        except LoginRefused as error:
            _common.info(str(error))
            return _common.EXIT_VIOLATION
        auth = str(cfg.get("channels.api.auth") or "Bearer")
        if auth.lower() == "bearer":
            headers["Authorization"] = f"Bearer {tok}"
        else:
            headers[auth] = tok
    body = None
    if args.data:
        body = (Path(args.data[1:]).read_bytes() if args.data.startswith("@") else args.data.encode())
        headers["Content-Type"] = "application/json"
    status, raw = http(args.method.upper(), url, body, headers)
    text = raw.decode("utf-8", errors="replace")
    try:
        text = json.dumps(json.loads(text), ensure_ascii=False, indent=1)
    except ValueError:
        pass
    if tok:
        text = text.replace(str(tok), "<token>")
    print(f"HTTP {status}")
    print(text[:args.max] + (f"\n… cut at {args.max} characters" if len(text) > args.max else ""))
    return _common.EXIT_OK


if __name__ == "__main__":
    _common.run(main)
