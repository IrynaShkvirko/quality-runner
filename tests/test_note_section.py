import os
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script

FX = FIXTURES / "note-section"
NOTE = str(FX / "note.md")
ENV = {"QA_FEATURE_FLOW_SKILL_MD": str(FX / "SKILL.md")}
OLD_P3 = "Ф" + "1"          # COMPAT: the old Cyrillic number of the test-cases phase


def ns(*a, env=None):
    return run_script("note-section.py", list(a), env=env)


class NoteSection(unittest.TestCase):
    def test_toc_ignores_headings_in_code_blocks(self):
        c, out, _ = ns(NOTE, "--toc")
        self.assertEqual(c, 0)
        self.assertIn("1. Purpose", out)
        self.assertIn("  Entry points", out)
        self.assertNotIn("not a heading", out)

    def test_sections_by_number_and_title_and_left_out_report(self):
        c, out, _ = ns(NOTE, "3")
        self.assertEqual(c, 0)
        self.assertIn("rules text", out)
        self.assertIn("decision text", out)           # un-numbered ## belongs to §3
        self.assertNotIn("purpose text", out)
        self.assertIn("not printed", out)
        self.assertIn("§1", out)
        c, out, _ = ns(NOTE, "decision list", "nonsense")
        self.assertIn("decision text", out)
        self.assertIn("not in the note: nonsense", out)

    def test_phase_map(self):
        c, out, _ = ns(NOTE, "--phase", "P2", env=ENV)
        self.assertEqual(c, 0)
        self.assertIn("header", out)
        self.assertIn("Status: draft", out)
        self.assertIn("rules text", out)
        self.assertIn("purpose text", out)
        self.assertNotIn("flows text", out)
        c, out, _ = ns(NOTE, "--phase", "dispatcher", env=ENV)
        self.assertIn("flows text", out)
        c, out, _ = ns(NOTE, "--phase", OLD_P3, env=ENV)       # COMPAT mapping to P3
        self.assertEqual(c, 0)
        self.assertIn("decision text", out)

    def test_ranges(self):
        c, out, _ = ns(NOTE, "4", "--ranges")
        self.assertEqual(c, 0)
        self.assertRegex(out, r"Read .*note\.md offset=\d+ limit=\d+")
        self.assertNotIn("flows text", out)

    def test_nothing_found_is_a_violation_not_a_pass(self):
        c, out, err = ns(NOTE, "nonsense")
        self.assertEqual(c, 2)
        self.assertIn("not in the note", out)

    def test_missing_inputs(self):
        c, _, err = ns(str(FX / "none.md"), "--toc")
        self.assertEqual(c, 4)
        self.assertIn("does not exist", err)
        c, _, err = ns(NOTE, "--phase", "P2", env={"QA_FEATURE_FLOW_SKILL_MD": str(FX / "missing-skill.md")})
        self.assertEqual(c, 4)
        c, _, err = ns(NOTE, "--phase", "P6", env=ENV)         # no such row in the map
        self.assertEqual(c, 4)
        self.assertIn("no row", err)

    def test_usage(self):
        self.assertEqual(ns()[0], 64)
        self.assertEqual(ns(NOTE, "--phase")[0], 64)
        c, out, _ = ns("--help")
        self.assertEqual(c, 0)
        self.assertIn("exit codes", out)


if __name__ == "__main__":
    unittest.main()
