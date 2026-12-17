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
    return {str(role): str(model) for role, model in (cfg.get("models.roles") or {}).items()}


def tier_model(cfg, value: str) -> tuple[str, str | None]:
    text = (value or "").strip()
    if text in TIERS:
        model = str(cfg.get(f"models.{text}") or "").strip()
        if not model:
            raise _config.ConfigError(f"models.{text} is empty")
        return model, text
    return text, None


def resolve(cfg, role: str) -> dict:
    known = roles(cfg)
    if role not in known:
        raise _config.ConfigError(f"unknown role {role!r} — models.roles has: {', '.join(sorted(known))}")
    model, tier = tier_model(cfg, known[role])
    effort = str((cfg.get("models.effort") or {}).get(role) or "").strip() or None
    return {"role": role, "model": model, "tier": tier, "effort": effort}


def phase(cfg, phase_arg: str) -> dict:
    key = phase_arg.upper() if re.fullmatch(r"[Pp][1-6]", phase_arg) else None
    if not key:
        raise _common.UsageError(f"phase expects P1…P6, got {phase_arg!r}")
    value = str((cfg.get("models.phases") or {}).get(key) or "").strip()
    if not value:
        return {"phase": key, "model": None, "tier": None}
    model, tier = tier_model(cfg, value)
    return {"phase": key, "model": model, "tier": tier}


def role_of(cfg, subagent_type: str, description: str) -> str | None:
    """The role of a spawn: its agent type (`plugin:name` → name), else a description that starts with `<role>:`."""
    known = roles(cfg)
    agent_type = (subagent_type or "").split(":")[-1].strip()
    if agent_type in known:
        return agent_type
    match = re.match(r"\s*([a-z][a-z0-9-]*)\s*:", description or "")
    return match.group(1) if match and match.group(1) in known else None


def same_model(first: str, second: str) -> bool:
    """`opus` matches `claude-opus-5-5`; ids compare case-blind."""
    left, right = (first or "").strip().lower(), (second or "").strip().lower()
    return bool(left and right) and (left == right or left in right.split("-") or right in left.split("-"))
