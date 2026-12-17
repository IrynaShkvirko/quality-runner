"""Plugin manifest for Claude Code: the version matches SKILL.md and README, and hooks/hooks.json points at the
Claude Code adapter."""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import REPO  # noqa: E402

SKILL = REPO / "skills" / "quality-runner"


def manifest(folder):
    return json.loads((REPO / folder / "plugin.json").read_text(encoding="utf-8"))


class Manifests(unittest.TestCase):
    def test_version_matches_skill_and_readme(self):
        version = manifest(".claude-plugin")["version"]
        match = re.search(r'^\s+version:\s*"([^"]+)"', (SKILL / "SKILL.md").read_text(encoding="utf-8"), re.M)
        self.assertEqual(match.group(1), version)
        self.assertTrue(f"`{version}`" in (REPO / "README.md").read_text(encoding="utf-8"), f"README Status must name `{version}`")

    def test_hooks_point_at_claude_code_adapter(self):
        self.assertEqual(manifest(".claude-plugin")["name"], "quality-runner")
        hooks = json.loads((REPO / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        self.assertIn("adapters/claude-code/", json.dumps(hooks))


if __name__ == "__main__":
    unittest.main()
