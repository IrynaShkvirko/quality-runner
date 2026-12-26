"""What a run can use: the plugin's skills, its sub-agents and the guards that check them, read from its own files.

Read-only: these change through git. Only names, descriptions, models and withheld tools are sent to the page.

The page's part is adapted from jarvis-agent, ``web/src/features/capabilities/CapabilitiesPage.tsx`` at commit
741cd75, Copyright (c) 2026 Ivan Lapa, MIT License.
"""
from __future__ import annotations

import ast
from pathlib import Path

import _config
import _models

PLUGIN = Path(__file__).resolve().parents[1]
GUARDS = ("skills/quality-runner/scripts/guards/*.py", "adapters/claude-code/agent-model-guard.py",
          "adapters/claude-code/output-hygiene.py")


def capabilities(cfg: _config.Config, plugin: Path = PLUGIN) -> dict:
    """``{skills, agents, guards}``; a file that cannot be read is left out."""
    try:
        cfg = _config.load(explicit=str(cfg.file))    # the models as the file has them now
    except _config.ConfigError:
        pass
    skills = []
    for path in sorted(plugin.glob("skills/*/SKILL.md")):
        fields = _frontmatter(path)
        if fields:
            skills.append({"name": fields.get("name", path.parent.name), "description": fields.get("description", ""),
                           "facts": [["Version", fields["version"]]] if "version" in fields else []})
    agents = []
    for path in sorted(plugin.glob("agents/*.md")):
        fields = _frontmatter(path)
        if fields:
            name = fields.get("name", path.stem)
            agents.append({"name": name, "description": fields.get("description", ""),
                           "facts": [["Model", _model(cfg, name, fields.get("model", "inherit"))],
                                     ["Cannot use", fields.get("disallowedTools", "nothing")]]})
    guards = []
    for pattern in GUARDS:
        for path in sorted(plugin.glob(pattern)):
            summary = _summary(path)
            if summary:
                guards.append({"name": path.stem, "description": summary, "facts": []})
    return {"skills": skills, "agents": agents, "guards": guards}


def _model(cfg: _config.Config, role: str, own: str) -> str:
    """The model the project's config gives the role, else the one in the agent's own file."""
    try:
        found = _models.resolve(cfg, role)
    except (_config.ConfigError, AttributeError, TypeError):
        return own
    return f"{found['model']} ({found['tier']})" if found["tier"] else found["model"]


def _frontmatter(path: Path) -> dict[str, str]:
    """The flat ``key: value`` lines between the first two ``---``, a folded value joined into one line. Nested keys
    are read under their own name, which is all ``metadata.version`` needs."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return {}
    if not lines or lines[0].strip() != "---":
        return {}
    fields: dict[str, str] = {}
    folded = ""
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if folded and line.startswith("  "):
            fields[folded] = f"{fields[folded]} {line.strip()}".strip()
            continue
        folded = ""
        key, colon, value = line.strip().partition(":")
        if not colon:
            continue
        value = value.strip()
        if value in (">", ">-", "|", "|-"):
            folded, value = key, ""
        fields[key] = value.strip("\"'")
    return fields


def _summary(path: Path) -> str:
    """The first paragraph of the script's docstring, on one line."""
    try:
        text = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""
    except (OSError, UnicodeDecodeError, SyntaxError, ValueError):
        return ""
    return " ".join(text.split("\n\n")[0].replace("``", "").split())
