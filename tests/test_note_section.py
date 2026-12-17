import unittest

from helpers import FIXTURES, run_script

FIXTURE_DIR = FIXTURES / "note-section"
NOTE = str(FIXTURE_DIR / "note.md")
ENV = {"QUALITY_RUNNER_SKILL_MD": str(FIXTURE_DIR / "SKILL.md")}


def note_section(*args, env=None):
    return run_script("note-section.py", list(args), env=env)


class NoteSection(unittest.TestCase):
    def test_toc_ignores_headings_in_code_blocks(self):
        code, out, _ = note_section(NOTE, "--toc")
        self.assertEqual(code, 0)
        self.assertIn("1. Purpose", out)
        self.assertIn("  Entry points", out)
        self.assertNotIn("not a heading", out)

    def test_sections_by_number_and_title_and_left_out_report(self):
        code, out, _ = note_section(NOTE, "3")
        self.assertEqual(code, 0)
        self.assertIn("rules text", out)
        self.assertIn("decision text", out)           # un-numbered ## belongs to §3
        self.assertNotIn("purpose text", out)
        self.assertIn("not printed", out)
        self.assertIn("§1", out)
        code, out, _ = note_section(NOTE, "decision list", "nonsense")
        self.assertIn("decision text", out)
        self.assertIn("not in the note: nonsense", out)

    def test_phase_map(self):
        code, out, _ = note_section(NOTE, "--phase", "P2", env=ENV)
        self.assertEqual(code, 0)
        self.assertIn("header", out)
        self.assertIn("Status: draft", out)
        self.assertIn("rules text", out)
        self.assertIn("purpose text", out)
        self.assertNotIn("flows text", out)
        code, out, _ = note_section(NOTE, "--phase", "dispatcher", env=ENV)
        self.assertIn("flows text", out)

    def test_ranges(self):
        code, out, _ = note_section(NOTE, "4", "--ranges")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"Read .*note\.md offset=\d+ limit=\d+")
        self.assertNotIn("flows text", out)

    def test_nothing_found_is_a_violation_not_a_pass(self):
        code, out, err = note_section(NOTE, "nonsense")
        self.assertEqual(code, 2)
        self.assertIn("not in the note", out)

    def test_missing_inputs(self):
        code, _, err = note_section(str(FIXTURE_DIR / "none.md"), "--toc")
        self.assertEqual(code, 4)
        self.assertIn("does not exist", err)
        code, _, err = note_section(NOTE, "--phase", "P2", env={"QUALITY_RUNNER_SKILL_MD": str(FIXTURE_DIR / "missing-skill.md")})
        self.assertEqual(code, 4)
        code, _, err = note_section(NOTE, "--phase", "P6", env=ENV)         # no such row in the map
        self.assertEqual(code, 4)
        self.assertIn("no row", err)

    def test_usage(self):
        self.assertEqual(note_section()[0], 64)
        self.assertEqual(note_section(NOTE, "--phase")[0], 64)
        code, out, _ = note_section("--help")
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)


if __name__ == "__main__":
    unittest.main()
