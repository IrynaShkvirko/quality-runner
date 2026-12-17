"""mutants.json covers every integration test and still applies to the code.

check_mutants.py runs the mutants (slow: it copies the repository per mutant). This test is the fast part that keeps
the manifest honest on every run: a new integration test without a mutant fails here, and so does a mutant whose
`old` text no longer occurs exactly once after the code it targets was changed.
"""
import inspect
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from helpers import REPO  # noqa: E402
from integration import test_agent_context, test_fake_mcp, test_mcp_contract  # noqa: E402
from integration.check_mutants import MANIFEST  # noqa: E402

MODULES = (test_fake_mcp, test_mcp_contract, test_agent_context, sys.modules[__name__])


def integration_tests() -> set[str]:
    """Dotted ids of every integration test; the real-agent class is covered through its scripted twin."""
    ids = set()
    for module in MODULES:
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if issubclass(cls, unittest.TestCase) and cls.__module__ == module.__name__ and cls.__name__ != "RealAgent":
                ids |= {f"{module.__name__}.{cls.__name__}.{name}" for name in unittest.TestLoader().getTestCaseNames(cls)}
    return ids


class Manifest(unittest.TestCase):
    def setUp(self):
        self.mutants = json.loads(MANIFEST.read_text(encoding="utf-8"))

    def test_every_integration_test_has_a_mutant(self):
        covered = {mutant["test"] for mutant in self.mutants}
        self.assertEqual(sorted(integration_tests() - covered), [], "add a mutant to mutants.json for these tests")
        self.assertEqual(sorted(covered - integration_tests()), [], "mutants for tests that do not exist")

    def test_every_mutant_is_complete_and_applies_once(self):
        ids = [mutant["id"] for mutant in self.mutants]
        self.assertEqual(len(ids), len(set(ids)), "duplicate mutant ids")
        for mutant in self.mutants:
            with self.subTest(mutant=mutant["id"]):
                self.assertTrue(mutant.get("why") and mutant.get("expect"), "a mutant names what it breaks and the failure it expects")
                self.assertTrue(("file" in mutant) != ("env" in mutant), "a mutant is a code edit or an agent flaw, not both")
                if "file" in mutant:
                    self.assertNotEqual(mutant["old"], mutant["new"])
                    text = (REPO / mutant["file"]).read_text(encoding="utf-8")
                    self.assertEqual(text.count(mutant["old"]), 1, f"`old` must occur exactly once in {mutant['file']}")


if __name__ == "__main__":
    unittest.main()
