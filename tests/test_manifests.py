"""Plugin manifest for Claude Code: the version matches SKILL.md and README, and hooks/hooks.json points at the
Claude Code adapter."""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import REPO  # noqa: E402

SKILL = REPO / "skills" / "qa-feature-flow"


def manifest(folder):
    return json.loads((REPO / folder / "plugin.json").read_text(encoding="utf-8"))


class Manifests(unittest.TestCase):
    def test_version_matches_skill_and_readme(self):
        v = manifest(".claude-plugin")["version"]
        m = re.search(r'^\s+version:\s*"([^"]+)"', (SKILL / "SKILL.md").read_text(encoding="utf-8"), re.M)
        self.assertEqual(m.group(1), v)
        self.assertTrue(f"`{v}`" in (REPO / "README.md").read_text(encoding="utf-8"), f"README Status must name `{v}`")

    def test_hooks_point_at_claude_code_adapter(self):
        self.assertEqual(manifest(".claude-plugin")["name"], "qa-feature-flow")
        hooks = json.loads((REPO / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        self.assertIn("adapters/claude-code/", json.dumps(hooks))


if __name__ == "__main__":
    unittest.main()
