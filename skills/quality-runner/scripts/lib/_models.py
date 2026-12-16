"""Sub-agent models per role and the main-session model per phase (`[models]`): the logic behind run/models.py,
imported by the Claude Code agent-model guard as well.

  roles(cfg) · resolve(cfg, role) · phase(cfg, "P3") · role_of(cfg, subagent_type, description) · same_model(a, b)
"""
from __future__ import annotations

import re

import _common
import _config

TIERS = ("fast", "strong")


def roles(cfg) -> dict:
    return {str(k): str(v) for k, v in (cfg.get("models.roles") or {}).items()}


def tier_model(cfg, value: str) -> tuple[str, str | None]:
    v = (value or "").strip()
    if v in TIERS:
        m = str(cfg.get(f"models.{v}") or "").strip()
        if not m:
            raise _config.ConfigError(f"models.{v} is empty")
        return m, v
    return v, None


def resolve(cfg, role: str) -> dict:
    rs = roles(cfg)
    if role not in rs:
        raise _config.ConfigError(f"unknown role {role!r} — models.roles has: {', '.join(sorted(rs))}")
    model, tier = tier_model(cfg, rs[role])
    effort = str((cfg.get("models.effort") or {}).get(role) or "").strip() or None
    return {"role": role, "model": model, "tier": tier, "effort": effort}


def phase(cfg, p: str) -> dict:
    key = p.upper() if re.fullmatch(r"[Pp][1-6]", p) else None
    if not key:
        raise _common.UsageError(f"phase expects P1…P6, got {p!r}")
    v = str((cfg.get("models.phases") or {}).get(key) or "").strip()
    if not v:
        return {"phase": key, "model": None, "tier": None}
    model, tier = tier_model(cfg, v)
    return {"phase": key, "model": model, "tier": tier}


def role_of(cfg, subagent_type: str, description: str) -> str | None:
    """The role of a spawn: its agent type (`plugin:name` → name), else a description that starts with `<role>:`."""
    rs = roles(cfg)
    t = (subagent_type or "").split(":")[-1].strip()
    if t in rs:
        return t
    m = re.match(r"\s*([a-z][a-z0-9-]*)\s*:", description or "")
    return m.group(1) if m and m.group(1) in rs else None


def same_model(a: str, b: str) -> bool:
    """`opus` matches `claude-opus-5-5`; ids compare case-blind."""
    x, y = (a or "").strip().lower(), (b or "").strip().lower()
    return bool(x and y) and (x == y or x in y.split("-") or y in x.split("-"))
