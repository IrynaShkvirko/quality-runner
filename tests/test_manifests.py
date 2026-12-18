"""Plugin manifest for Claude Code: the version matches SKILL.md and README, and hooks/hooks.json points at the
Claude Code adapter."""
import json
import re

from helpers import REPO

SKILL = REPO / "skills" / "quality-runner"


def manifest(folder):
    return json.loads((REPO / folder / "plugin.json").read_text(encoding="utf-8"))


def test_version_matches_skill_and_readme():
    version = manifest(".claude-plugin")["version"]
    match = re.search(r'^\s+version:\s*"([^"]+)"', (SKILL / "SKILL.md").read_text(encoding="utf-8"), re.M)

    assert match.group(1) == version
    assert f"`{version}`" in (REPO / "README.md").read_text(encoding="utf-8"), f"README Status must name `{version}`"


def test_hooks_point_at_claude_code_adapter():
    hooks = json.loads((REPO / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]

    assert manifest(".claude-plugin")["name"] == "quality-runner"
    assert "adapters/claude-code/" in json.dumps(hooks)
