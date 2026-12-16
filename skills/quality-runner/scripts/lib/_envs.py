"""Environments, roles and their credentials as the config describes them ([[envs.list]], [[roles.list]],
`roles.secrets_file`). Used by run-args.py, preflight.py, api-call.py and security-guard.py.

  env_row(cfg, name)        the [[envs.list]] row of `name`, or None
  env_names(cfg)            names in envs.list order
  default_env(cfg)          envs.default ("" when unset)
  role_vars(cfg, role)      the variable names in the role's `account` ("$USER / $PASS" -> ["USER", "PASS"]), or None
  all_role_vars(cfg)        every role's variable names, in order, without duplicates
  secrets_files(cfg)        the paths of roles.secrets_file (several, comma-separated; none / human -> [])
  declared(paths)           variable names a secrets file sets (KEY=…; values are not returned)
  read_secrets(cfg)         {KEY: value} from the secrets files - api-call.py only; never print it
"""
from __future__ import annotations

import re
from pathlib import Path

VAR = re.compile(r"\$([A-Z_][A-Z0-9_]*)")
ASSIGN = re.compile(r"\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)\s*=\s*(.*)$")
UNSET = ("", "none", "human")


def env_row(cfg, name: str) -> dict | None:
    for e in cfg.get("envs.list") or []:
        if isinstance(e, dict) and str(e.get("name")) == name:
            return e
    return None


def env_names(cfg) -> list[str]:
    return [str(e.get("name")) for e in (cfg.get("envs.list") or []) if isinstance(e, dict) and e.get("name")]


def default_env(cfg) -> str:
    return str(cfg.get("envs.default") or "").strip()


def role_vars(cfg, role: str) -> list[str] | None:
    for r in cfg.get("roles.list") or []:
        if isinstance(r, dict) and str(r.get("role")) == role:
            return VAR.findall(str(r.get("account") or ""))
    return None


def all_role_vars(cfg) -> list[str]:
    out = []
    for r in cfg.get("roles.list") or []:
        if isinstance(r, dict):
            out += VAR.findall(str(r.get("account") or ""))
    return list(dict.fromkeys(out))


def secrets_files(cfg) -> list[Path]:
    raw = str(cfg.get("roles.secrets_file") or "")
    return [cfg.abs(x.strip()) for x in raw.split(",")
            if x.strip() and x.strip().lower() not in UNSET and not x.strip().startswith("{")]


def _assignments(paths: list[Path]):
    for p in paths:
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for ln in text.splitlines():
            m = ASSIGN.match(ln)
            if m and m.group(2).strip():
                yield m.group(1), m.group(2).strip().strip('"').strip("'")


def declared(paths: list[Path]) -> set[str]:
    return {k for k, _ in _assignments(paths)}


def read_secrets(cfg) -> dict:
    return dict(_assignments(secrets_files(cfg)))

