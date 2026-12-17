#!/usr/bin/env python3
"""PreToolUse guard: a sub-agent is spawned only with an explicit model.

WHY. Without `model` in the call and without `model:` in the agent definition, the harness picks the model of the
sub-agent. Measured over 30 days of one project: about a third of the calls had no explicit model, and the same agent
type got different models (the same built-in type ran on a small and on the largest model). The matrix "action type ->
model / effort" (SKILL.md, section "Model and effort per action") is held by discipline alone without a mechanism.
This is a Claude Code specific rule and it is optional: it acts only when `guards.require_agent_model = "yes"`
in quality-runner.toml (default "no": the guard exits 0 silently, and the model used is only recorded in the run
events). With it on, a spawn of a package role (by agent type, or a description that starts with `<role>:`) whose
model differs from `models.roles` is refused as well.

WHAT IT DOES. An `Agent` / `Task` call passes when: the agent type is `fork` (inherits the model by construction) ·
the call has a non-empty `model` · the agent definition named `name: <type>` (project `.claude/agents/*.md`, then
`~/.claude/agents/`) has a `model:` line and was not changed after the session started (the harness registers agents
at start: a newer definition does not act yet and the type would go to the built-in agent). A plugin agent (`x:y`) is
looked up in `${CLAUDE_PLUGIN_ROOT}/agents/y.md` as well. Otherwise the call is denied with a hint. Agents spawned by
a Workflow do not go through `Agent` and are not seen.

The denial is the JSON `hookSpecificOutput.permissionDecision: "deny"` with exit 0. A project without
quality-runner.toml is not a quality-runner project: exit 0, silently.

Usage:
  agent-model-guard.py hook [--config FILE]       (PreToolUse payload on stdin)
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _claude  # noqa: E402

_claude.use_scripts_on_path()
import _pyguard  # noqa: E402

_pyguard.defer()   # a hook: outside a quality-runner project it stays silent on any Python; checked in main()
import _common  # noqa: E402
import normalize  # noqa: E402

GATE = "agent-model-guard"
HINT = ("pass `model` in the call (matrix 'action type -> model / effort' - SKILL.md section 'Model and effort per "
        "action') or give the agent definition a `model:` line")


def project_root(payload: dict):
    for base in (os.environ.get("CLAUDE_PROJECT_DIR"), payload.get("cwd"), os.getcwd()):
        if not base:
            continue
        base_path = Path(base).resolve()
        for folder in (base_path, *base_path.parents):
            if (folder / ".claude" / "agents").is_dir():
                return folder
    return None


def frontmatter(text: str):
    """(readable?, model) of the front matter. Claude Code silently drops a definition with broken YAML and takes the
    built-in agent or the default (live test: a `: ` in a description sent the agent to a small model despite
    `model: sonnet`), so broken front matter = no model. Without PyYAML a simple-scalar heuristic is used: a `: ` in
    an unquoted value."""
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n") or "\n---" not in text[3:]:
        return False, None
    head = text[4:].split("\n---", 1)[0]
    try:
        import yaml
        data = yaml.safe_load(head)
        if not isinstance(data, dict):
            return False, None
        return True, (str(data["model"]).strip() or None) if data.get("model") else None
    except ImportError:
        pass
    except Exception:  # noqa: BLE001
        return False, None
    for line in head.splitlines():
        val = re.sub(r"^(\s*-\s+)?[\w-]+:(\s|$)", "", line, count=1) if re.match(r"^(\s*-\s+)?[\w-]+:(\s|$)", line) \
            else re.sub(r"^\s*-\s+", "", line)
        val = val.strip()
        if val[:1] in "\"'[{>|" or not val:
            continue
        if ": " in val or val.endswith(":"):
            return False, None
    match = re.search(r"^model:\s*(\S+)", head, re.M)
    return True, match.group(1) if match else None


def def_model(agent_type: str, roots: list):
    """Model from the agent definition: found by `name:` (how Claude Code registers), else by file name; the first
    hit decides (project beats user). Returns (path or None, readable?, model)."""
    for root in roots:
        agent_files = sorted(root.glob("*.md")) if root.is_dir() else []
        named = [agent_file for agent_file in agent_files if re.search(rf"^name:\s*['\"]?{re.escape(agent_type)}['\"]?\s*$",
                                            agent_file.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n---", 1)[0],
                                            re.M)]
        for agent_file in named or [agent_file for agent_file in agent_files if agent_file.stem == agent_type]:
            return (agent_file, *frontmatter(agent_file.read_text(encoding="utf-8")))
    return None, True, None


def session_start(payload: dict):
    """Session start time = birth of its transcript (macOS `st_birthtime`); unknown - None."""
    try:
        return os.stat(payload["transcript_path"]).st_birthtime
    except (KeyError, OSError, AttributeError, TypeError):
        return None


def decide(payload: dict, roots: list, plugin_agents: Path | None = None):
    """None - allow; a string - the denial reason."""
    if payload.get("tool_name") not in ("Agent", "Task"):
        return None
    inp = payload.get("tool_input") or {}
    agent_type = inp.get("subagent_type") or "general-purpose"
    if agent_type == "fork" or str(inp.get("model") or "").strip():
        return None
    if ":" in agent_type:                       # plugin agent `plugin:name`
        name = agent_type.split(":")[-1]
        agent_file, ok, model = def_model(name, [plugin_agents]) if plugin_agents else (None, True, None)
        if agent_file and not ok:
            return (f"{GATE}: the definition `{agent_file}` does not read as YAML (usually a `: ` in the description) - Claude "
                    f"Code drops it silently. Fix the front matter or {HINT}.")
        if model:
            return None
        return f"{GATE}: plugin agent `{agent_type}` without an explicit model - the harness will decide it. {HINT}."
    agent_file, ok, model = def_model(agent_type, roots)
    if agent_file and not ok:
        return (f"{GATE}: the definition `{agent_file}` does not read as YAML (usually a `: ` in the description) - Claude Code "
                f"drops it silently and `{agent_type}` goes to the built-in agent or the default model. Fix the front matter or "
                f"{HINT}.")
    started = session_start(payload)
    if model and agent_file and started and agent_file.stat().st_mtime > started:
        return (f"{GATE}: the definition `{agent_file}` changed after the session started - the harness still works with the "
                f"old one (for `{agent_type}` - the built-in agent or the default model). {HINT}.")
    if model:
        return None
    return (f"{GATE}: sub-agent `{agent_type}` without an explicit model - the harness will decide it, and the same type here "
            f"got a small and the largest model alike. {HINT}.")


def model_mismatch(payload: dict, cfg, roots: list, plugin_agents: Path | None = None):
    """None, or the denial reason when the spawn's model differs from its role's in `models.roles` (scripts/run/models.py).
    The role is the agent type (`plugin:name` -> name) or a description that starts with `<role>:`; other spawns are
    not the package's roles and are left to `decide`."""
    if payload.get("tool_name") not in ("Agent", "Task"):
        return None
    import _models
    inp = payload.get("tool_input") or {}
    agent_type = inp.get("subagent_type") or "general-purpose"
    if agent_type == "fork":
        return None
    role = _models.role_of(cfg, agent_type, str(inp.get("description") or ""))
    if not role:
        return None
    want = _models.resolve(cfg, role)["model"]
    if want == "inherit":
        return None
    given = str(inp.get("model") or "").strip()
    if not given:
        search = [plugin_agents] if ":" in agent_type and plugin_agents else roots
        _, _, given = def_model(agent_type.split(":")[-1], search)
        given = given or ""
    if given and not _models.same_model(given, want):
        return (f"{GATE}: role `{role}` is configured as `{want}` (models.roles in quality-runner.toml), but this spawn "
                f"uses `{given}` - pass model=\"{want}\" (python3 scripts/run/models.py resolve {role}).")
    return None


def roots_for(payload: dict) -> list:
    project = project_root(payload)
    roots = [project / ".claude" / "agents"] if project else []
    return roots + [Path.home() / ".claude" / "agents"]


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("agent-model-guard.py", __doc__, "agent-model-guard.py hook [--config FILE]")
    parser.add_argument("mode", choices=["hook"], help="hook: PreToolUse payload on stdin")
    parser.parse_args(argv)
    try:
        payload = json.loads(sys.stdin.read())
        assert isinstance(payload, dict)
    except Exception:  # noqa: BLE001
        print(f"{GATE}: stdin is not a JSON hook payload", file=sys.stderr)
        return _common.EXIT_ERROR
    cwd = payload.get("cwd") or os.getcwd()
    if not cfg_arg and not normalize.has_quality_runner(cwd):
        return 0
    if not _pyguard.ok():
        return _claude.old_python_answer(payload.get("session_id"))
    import _config
    cfg = _config.load_for_dir(cfg_arg, cwd)       # an invalid config is loud (exit 3)
    if str(cfg.get("guards.require_agent_model", "no")).strip().lower() != "yes":
        return 0                                   # optional rule: off unless the project asks for it
    why = (model_mismatch(payload, cfg, roots_for(payload), _claude.plugin_root() / "agents")
           or decide(payload, roots_for(payload), _claude.plugin_root() / "agents"))
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": why}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    _common.run(main)
