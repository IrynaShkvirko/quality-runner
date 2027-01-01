"""The side panel of a started run: its repository and branch, its facts, the documents it produced, what each phase spent, and the budgets.
"""
from __future__ import annotations

import re
from pathlib import Path

import _config
import _journal
import _repo
import _runs
import _usage
import _usage_view


def mentions(cfg: _config.Config, path: str, key: str) -> bool:
    try:
        return re.search(rf"\b{re.escape(key)}\b", _runs.get_document(cfg, path)["content"]) is not None
    except (OSError, TypeError, _runs.TooLarge):    # gone since it was listed, or too large to read
        return False


def artifacts(cfg: _config.Config, key: str, feature: str, modules: list[str]) -> list[dict]:
    """The ticket's context, note and reports, by a path segment that is its name; also a note that mentions the ticket,
    since notes are often named after the feature. Test cases belong to a module."""
    terms = {term.lower() for term in (key, feature) if term}
    found = []
    for entry in _runs.list_documents(cfg):
        path = Path(entry["path"])
        if entry["kind"] == "writes":    # the run's own record of tickets; the Bugs tab reads it
            continue
        if entry["kind"] == "test_cases":
            mine = path.parent.name in modules
        else:
            mine = bool(terms & {part.lower() for part in (*path.parts[:-1], path.stem)})
            mine = mine or bool(key and entry["kind"] in ("note", "plan") and mentions(cfg, entry["path"], key))
        if mine:
            found.append({"path": entry["path"], "kind": entry["kind"]})
    return found


def _limits(cfg: _config.Config) -> list[list[str]]:
    prices = _usage.Prices(cfg)

    def money(amount: float) -> str:
        return f"{amount:g} {prices.currency}" if amount else "no limit"

    context = cfg.get("guards.context_budget")
    return [["Budget per phase", money(prices.budget_phase)], ["Budget per run", money(prices.budget_run)],
            ["Context budget", f"{int(context):,} tokens" if context else "no limit"]]


def panel(cfg: _config.Config, run: str, key: str) -> dict:
    """``run`` is '' until the session has a journal; ``key`` is the ticket the command names, or ''."""
    summary, phases, feature = {}, [], ""
    cfg = _runs.home(cfg, run)
    for found, journal, events in _runs.each_run(cfg) if run else []:
        if found["id"] != run:
            continue
        summary = found
        feature = _journal.header_field(journal.read_text(encoding="utf-8", errors="replace"), "feature") or ""
        rows = _usage_view.table(cfg, [(found, journal, events)])["runs"][0]["phases"]
        phases = [{"phase": row["phase"], "total": row["total"], "cost": row["cost"]} for row in rows]
    repository, page = _repo.repository(cfg)
    facts = [["Repo", repository], ["Branch", _repo.current_branch(cfg)],
             ["Ticket", key], ["Platform", summary.get("platform", "")], ["Environment", summary.get("env", "")],
             ["Build", summary.get("build", "")], ["Journal", run]]
    return {"facts": [fact for fact in facts if fact[1]], "repo_url": page, "phases": phases, "limits": _limits(cfg),
            "artifacts": artifacts(cfg, key, feature, summary.get("modules", []))}
