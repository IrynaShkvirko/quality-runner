"""check-knowledge.py: project knowledge saved from Phase 2 answers, and the 📚 block of a passed gate."""
import tempfile
import unittest

from helpers import make_project, run_script

SCRIPT = "check-knowledge.py"
INV = """# Domain invariants — demo

### INV-orders-1 · An order name is unique within an organization
- **Scope:** module orders
- **Statement:** Two orders of one organization cannot have the same name.
- **Status:** superseded by INV-orders-2
- **Source:** human answer · P2 gate · PROJ-10 · 2026-11-02

### INV-orders-2 · An order name is unique within a shop
- **Scope:** module orders
- **Statement:** Two orders of one shop cannot have the same name, ignoring letter case.
- **Status:** confirmed
- **Source:** human answer · P2 gate · PROJ-12 · 2026-12-11
"""
PERM = """# Permissions — demo

| Id | Role | Action | Decision | Scope | Status | Source |
|---|---|---|---|---|---|---|
| PERM-orders-1 | Viewer | rename an order | denied | module orders | confirmed | human answer · P2 gate · PROJ-12 · 2026-12-11 |
| PERM-orders-2 | Manager | rename an order | conditional: own shop only | module orders | confirmed | human answer · P2 gate · PROJ-12 · 2026-12-11 |
"""
NOTE = """## 1. Progress
### Done
- [x] P1 — gate passed 2026-12-10: scope as recommended
- [x] P2 — gate passed 2026-12-11: answers below

## 3. Define

**🔴 Escalate to client/PM:**
1. **Is the name unique per shop or per organization?** *Legacy says:* … Disposition: 🔴 residual
2. **May a viewer rename?** *Legacy silent:* query: `rename` Disposition: 🔴 residual
3. **Should a cancelled order keep its name?** *Legacy silent:* query: `cancel` Disposition: 🔴 residual

**📚 Knowledge from the P2 gate:**
1. superseded: INV-orders-1 → INV-orders-2
2. saved: PERM-orders-1
3. not saved: feature-specific (only this ticket's migration)

### Rules
"""


class Knowledge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make_project(self.tmp.name)
        self.knowledge_dir = self.root / "qa-work" / "knowledge"
        self.knowledge_dir.mkdir(parents=True)
        self.note = self.root / "note.md"

    def run_on(self, inv=INV, perm=PERM, note=None):
        (self.knowledge_dir / "invariants.md").write_text(inv, encoding="utf-8")
        (self.knowledge_dir / "permissions.md").write_text(perm, encoding="utf-8")
        args = []
        if note is not None:
            self.note.write_text(note, encoding="utf-8")
            args = ["--note", str(self.note), "--feature", "PROJ-12"]
        return run_script(SCRIPT, args, cwd=self.root)

    def test_good_files_and_note_pass(self):
        code, _, err = self.run_on(note=NOTE)
        self.assertEqual(code, 0, err)
        self.assertIn("2 invariant(s) · 2 permission(s) · confirmed 3", err)

    def test_no_knowledge_yet_is_fine(self):
        (self.knowledge_dir / "invariants.md").unlink(missing_ok=True)
        self.assertEqual(run_script(SCRIPT, [], cwd=self.root)[0], 0)

    def test_superseded_target_must_exist_and_source_needs_gate_and_date(self):
        code, _, err = self.run_on(inv=INV.replace("superseded by INV-orders-2", "superseded by INV-orders-9")
                                   .replace("P2 gate · PROJ-12 · 2026-12-11", "the PM said so"))
        self.assertEqual(code, 2)
        self.assertIn("INV-orders-1: superseded by INV-orders-9, which does not exist", err)
        self.assertIn("INV-orders-2: Source must name the gate and a date", err)

    def test_duplicate_ids_and_conflicting_permissions(self):
        dup = PERM + "| PERM-orders-1 | Viewer | rename an order | allowed | module orders | confirmed | human answer · P2 gate · PROJ-13 · 2026-12-12 |\n"
        code, _, err = self.run_on(perm=dup)
        self.assertEqual(code, 2)
        self.assertIn("PERM-orders-1 is used twice", err)
        conflict = PERM + "| PERM-orders-3 | viewer | Rename an order | allowed | module orders | confirmed | human answer · P2 gate · PROJ-13 · 2026-12-12 |\n"
        code, _, err = self.run_on(perm=conflict)
        self.assertEqual(code, 2)
        self.assertIn("PERM-orders-3 and PERM-orders-1 are both confirmed", err)

    def test_bad_status_and_decision(self):
        code, _, err = self.run_on(perm=PERM.replace("| denied |", "| nope |").replace("| confirmed | human answer · P2 gate · PROJ-12 · 2026-12-11 |\n| PERM-orders-2", "| maybe | human answer · P2 gate · PROJ-12 · 2026-12-11 |\n| PERM-orders-2"))
        self.assertEqual(code, 2)
        self.assertIn("decision `nope`", err)
        self.assertIn("status `maybe`", err)

    def test_gate_not_passed_means_no_block_needed(self):
        note = NOTE.replace("- [x] P2", "- [ ] P2").split("**📚")[0]
        self.assertEqual(self.run_on(note=note)[0], 0)

    def test_passed_gate_needs_a_disposition_for_every_escalated_item(self):
        code, _, err = self.run_on(note=NOTE.split("**📚")[0])
        self.assertEqual(code, 2)
        self.assertIn("no `**📚 Knowledge from the P2 gate:**` block (3 escalated item(s)", err)
        code, _, err = self.run_on(note=NOTE.replace("3. not saved: feature-specific (only this ticket's migration)\n", ""))
        self.assertEqual(code, 2)
        self.assertIn("no disposition for escalated item(s) 3", err)

    def test_named_ids_must_exist_and_name_the_feature(self):
        code, _, err = self.run_on(note=NOTE.replace("saved: PERM-orders-1", "saved: PERM-orders-7"))
        self.assertEqual(code, 2)
        self.assertIn("names PERM-orders-7, which is not in the knowledge files", err)
        code, _, err = self.run_on(perm=PERM.replace("P2 gate · PROJ-12 · 2026-12-11 |\n| PERM-orders-2", "P2 gate · PROJ-99 · 2026-12-11 |\n| PERM-orders-2", 1), note=NOTE)
        self.assertEqual(code, 2)
        self.assertIn("PERM-orders-1 does not name PROJ-12 in its Source", err)
        code, _, err = self.run_on(note=NOTE.replace("2. saved: PERM-orders-1", "2. probably save it"))
        self.assertEqual(code, 2)
        self.assertIn("`2. probably save it` is not", err)


if __name__ == "__main__":
    unittest.main()
