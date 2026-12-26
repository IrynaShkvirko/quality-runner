"""What the Config & limits page shows: the project's quality-runner.toml with its defaults, and the limits in force.

Read-only, and read from disk on each request, so an edit to the file shows on the next one. The file is meant to hold
only the names of secrets; a value that looks like a secret anyway is masked.

The page's part is adapted from jarvis-agent, ``web/src/features/config/ConfigPage.tsx`` at commit 741cd75,
Copyright (c) 2026 Ivan Lapa, MIT License.
"""
from __future__ import annotations

import re
import tomllib

import _config
import _usage

MASK = "«hidden»"
_SECRET_KEY = re.compile(r"(?i)^(password|passwd|token|secret|api[_-]?key|authorization)$")
_SECRET = re.compile(
    r"eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]+|Bearer\s+[\w.~+/-]{8,}=*|\b(?:sk|pk|rk)[-_][\w-]{16,}|\bgh[pousr]_\w{16,}"
    r"|\bgithub_pat_\w{16,}|\bAKIA[0-9A-Z]{16}\b|(?<=://)[^/\s:@]+:[^/\s@]+(?=@)"
    r"|(?i:(?<=password=)|(?<=passwd=)|(?<=token=)|(?<=secret=)|(?<=key=))[^\s&'\"${}]+")


def settings(cfg: _config.Config, launcher) -> dict:
    """``{path, error, problems, limits, web, sections}``; with ``error`` set, the rest is empty."""
    found: dict = {"path": str(cfg.file), "error": "", "problems": [], "limits": [], "web": [], "sections": []}
    try:
        now = _config.load(explicit=str(cfg.file))
        with open(cfg.file, "rb") as handle:
            written = tomllib.load(handle)
        prices = _usage.Prices(now)
        limits = _limits(now, prices)
    except (_config.ConfigError, OSError, ValueError, TypeError, AttributeError) as error:
        found["error"] = _shown(str(error))
        return found
    found["problems"] = prices.problems()
    found["limits"] = limits
    found["web"] = _web(launcher)
    found["sections"] = [{"name": name, "rows": _rows(value, written.get(name), "")}
                         for name, value in now.data.items() if isinstance(value, dict) and value]
    return found


def _limits(cfg: _config.Config, prices: _usage.Prices) -> list[list[str]]:
    def money(amount: float) -> str:
        return f"{amount:g} {prices.currency}" if amount else "no limit"

    def number(key: str) -> str:
        return str(cfg.get(key, "not set"))

    return [
        ["pricing.budget_per_phase", money(prices.budget_phase), "API-equivalent cost allowed for one phase"],
        ["pricing.budget_per_run", money(prices.budget_run), "API-equivalent cost allowed for one run"],
        ["pricing.budget_warn_at", f"{prices.warn_at:.0%}", "Share of a budget at which the gate line warns"],
        ["pricing.budget_action", prices.action, "Over budget: warn, or ask at the gate whether to go on"],
        ["guards.context_budget", number("guards.context_budget"), "Main-session tokens before a batch closes"],
        ["context.link_depth", number("context.link_depth"), "How far the ticket's links are followed"],
        ["context.max_items", number("context.max_items"), "Items collected into one context file"],
        ["context.excerpt_chars", number("context.excerpt_chars"), "Characters kept of each item"],
        ["context.figma.max_frames", number("context.figma.max_frames"), "Design frames read per run"],
        ["guards.big_file_chars", number("guards.big_file_chars"), "Larger notes and test cases are not read whole"],
        ["guards.output_cap_chars", number("guards.output_cap_chars"), "Characters of a capped tool's output kept"],
        ["guards.frames_per_card", number("guards.frames_per_card"), "Screenshots the main session loads per card"],
        ["guards.frames_per_agent", number("guards.frames_per_agent"), "Screenshots a sub-agent loads per run"],
    ]


def _web(launcher) -> list[list[str]]:
    """What holds for a run started from the page, on top of the project's config and your agent settings."""
    return [
        ["Runs at once", "1"],
        ["A permission request waits", f"{launcher.permission_timeout / 60:g} minutes"],
        ["Tools allowed by --allow-tool", ", ".join(launcher.allowed_tools) or "none"],
        ["Variables passed by --pass-env", ", ".join(launcher.pass_env) or "none"],
    ]


def _rows(value: dict, written: object, prefix: str) -> list[dict]:
    """One row per setting; ``set`` says it is written in the file rather than a default."""
    rows: list[dict] = []
    written = written if isinstance(written, dict) else {}
    for key, item in value.items():
        name = f"{prefix}{key}"
        if isinstance(item, dict) and item:
            rows += _rows(item, written.get(key), f"{name}.")
        elif isinstance(item, list) and item and all(isinstance(entry, dict) for entry in item):
            for number, entry in enumerate(item, 1):
                for row in _rows(entry, entry, f"{name}[{number}]."):
                    rows.append({**row, "set": key in written})
        else:
            rows.append({"key": name, "value": MASK if _SECRET_KEY.match(key) and item else _shown(item),
                         "set": key in written})
    return rows


def _shown(value: object) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return ", ".join(_shown(entry) for entry in value) or "—"
    text = "—" if value in ("", {}) else str(value)
    return _SECRET.sub(MASK, text)
