import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, REPO, make_project, run_script

FX = FIXTURES / "anchors-check"
REPOS = """
[[repos.list]]
name = "api"
path = "backend"
role = "backend"
"""


class AnchorsCheck(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self._td.name).resolve(), REPOS)
        self.code = self.root / "slice"
        shutil.copytree(FX / "backend", self.code / "backend")

    def tearDown(self):
        self._td.cleanup()

    def check(self, note, root=None):
        c, out, err = run_script("anchors-check.py", ["--note", str(FX / note), "--code", str(self.code)],
                                 cwd=root or self.root)
        return c, (json.loads(out) if out.strip() else {}), err

    def test_complete_map_passes(self):
        c, r, err = self.check("note-covered.md")
        self.assertEqual(c, 0, err)
        self.assertEqual(r["status"], "pass")
        self.assertEqual(r["own_tables"]["heading"], ["orders"])
        self.assertEqual(r["shared_tables"], ["orgs"])
        self.assertIn("NOT checked mechanically", err)          # the blind-spot line is always printed

    def test_gaps_are_a_violation_with_names(self):
        c, r, err = self.check("note-gaps.md")
        self.assertEqual(c, 2)
        self.assertEqual(r["status"], "violation")
        self.assertIn("DELETE /orders/:id (backend/src/routes/orders.js)", " ".join(r["uncovered"]["routes"]))
        # constrained columns missing from "Fields": org_id (nn/fk), priority (nn/default)
        self.assertEqual(sorted(r["uncovered"]["columns"]), ["orders.org_id", "orders.priority"])
        self.assertEqual(r["uncovered"]["shared_columns"], ["orgs.missing_col"])

    def test_exclusion_needs_a_reason(self):
        c, r, err = self.check("note-excluded.md")
        self.assertEqual(c, 0, err)
        self.assertEqual(r["excluded_with_reason"], 2)

    def test_exclusion_reason_may_hold_backticked_text(self):
        # the reason itself carries `…` fragments: only the ticks before the separator are excluded items
        c, r, err = self.check("note-excluded-ticks.md")
        self.assertEqual(c, 0, err)
        self.assertEqual(r["excluded_with_reason"], 2)
        self.assertEqual(r["exclusions_without_reason"], [])

    def test_nested_table_heading_is_still_checked(self):
        # `orders` sits under a bullet: it used to be invisible (exit 0 without looking at its columns)
        c, r, err = self.check("note-nested-table.md")
        self.assertEqual(c, 2, err)
        self.assertEqual(r["own_tables"]["heading"], ["orders"])
        self.assertEqual(r["nested_table_headings"], ["orders"])
        self.assertEqual(sorted(r["uncovered"]["columns"]), ["orders.org_id", "orders.priority"])
        self.assertIn("nested under another bullet", err)

    def test_no_anchors_block_is_input_error(self):
        c, r, err = self.check("note-no-anchors.md")
        self.assertEqual(c, 4)
        self.assertIn("Anchors", err)

    def python_backend(self):
        """Swap the JS routers of the fixture backend for the Python ones (decorator routes)."""
        shutil.rmtree(self.code / "backend" / "src")
        shutil.copytree(FX / "py-src", self.code / "backend" / "src")

    def test_python_decorator_routes_are_read(self):
        self.python_backend()
        c, r, err = self.check("note-py-covered.md")
        self.assertEqual(c, 0, err)
        self.assertEqual(r["routers"], ["backend/src/routes_orders.py"])
        self.assertIn("in code 6", err)               # 3 verbs + POST/PUT of `route(methods=…)` + default-GET `route`

    def test_python_route_missing_from_the_map_is_a_violation(self):
        self.python_backend()
        c, r, err = self.check("note-py-gaps.md")
        self.assertEqual(c, 2)
        self.assertEqual(sorted(x.split(" (")[0] for x in r["uncovered"]["routes"]),
                         ["GET /health", "PUT /orders/<int:order_id>/archive"])

    def test_excluded_routes_in_printed_form_are_excluded_not_covered(self):
        # `Excluded:` lines sit inside "Entry points": a route named only there must count as excluded, not as
        # mapped, and the form the check prints (`METHOD /path (file)`) must match.
        self.python_backend()
        c, r, err = self.check("note-py-excluded-printed.md")
        self.assertEqual(c, 2, err)
        self.assertEqual(r["excluded_with_reason"], 3)
        self.assertIn("in code 6 · covered in map 2 · excluded with reason 3", err)
        # excluded under another router's file name: still uncovered here
        self.assertEqual([x.split(" (")[0] for x in r["uncovered"]["routes"]], ["DELETE /orders/{order_id}"])

    def test_zero_routers_is_no_verdict_never_a_pass(self):
        # the note cites no router file at all
        c, r, err = self.check("note-no-router.md")
        self.assertEqual(c, 4, err)
        self.assertEqual(r, {})
        self.assertIn("no verdict", err)
        # the note cites a file, but it holds no route the script can read
        self.python_backend()
        (self.code / "backend" / "src" / "routes_orders.py").write_text("def handler():\n    return 1\n")
        c, r, err = self.check("note-py-covered.md")
        self.assertEqual(c, 4, err)
        self.assertIn("no verdict", err)

    def test_demo_app_python_routes_are_checked(self):
        demo = REPO / "examples" / "demo-app"
        note = REPO / "examples" / "sample-run" / "qa" / "feature-notes" / "orders" / "DEMO-12.md"
        c, out, err = run_script("anchors-check.py", ["--config", str(demo / "feature-flow.toml"), "--note", str(note),
                                                      "--code", str(demo)], cwd=demo)
        self.assertEqual(c, 0, err)
        r = json.loads(out)
        self.assertEqual(r["routers"], ["orders-api/src/routes_orders.py", "orders-api/src/routes_rename.py"])
        self.assertIn("in code 3 · covered in map 3", err)
        self.assertIn("in code 1 · covered in map 1", err)

    def alembic_backend(self):
        shutil.rmtree(self.code / "backend" / "migrations")
        shutil.copytree(FX / "alembic", self.code / "backend" / "migrations")

    def test_alembic_revisions_are_read_in_chain_order(self):
        # File names sort the revisions in the wrong order; down_revision decides. The schema after both revisions:
        # priority (renamed from prio, nn+default), a unique index on title, a column added by op.execute SQL, a
        # column added inside batch_alter_table, `note` dropped, and `tmp` with a client-side default only (no tag).
        self.alembic_backend()
        c, r, err = self.check("note-covered.md")
        self.assertEqual(c, 2, err)
        self.assertEqual(r["migrations"], 2)
        self.assertEqual(r["migrations_format"], "alembic")
        self.assertEqual(sorted(r["uncovered"]["columns"]), ["orders.legacy_code", "orders.title"])
        self.assertEqual(r["uncovered"]["shared_columns"], [])          # orgs.locale exists (batch_alter_table)
        self.assertEqual(r["uncovered"]["routes"], [])

    def test_alembic_map_with_every_constrained_column_passes(self):
        self.alembic_backend()
        note = self.root / "note.md"
        note.write_text((FX / "note-covered.md").read_text()
                        .replace("`priority`", "`priority`; `title`; `legacy_code`"))
        c, out, err = run_script("anchors-check.py", ["--note", str(note), "--code", str(self.code)], cwd=self.root)
        self.assertEqual(c, 0, err)
        self.assertIn("(alembic)", err)

    def test_alembic_drops_take_the_tag_off(self):
        self.alembic_backend()
        shutil.copy(FX / "alembic-drops" / "0d_drops.py", self.code / "backend" / "migrations")
        # Gate level: title (unique index dropped) and legacy_code (column dropped) are no longer required.
        c, r, err = self.check("note-covered.md")
        self.assertEqual(c, 0, err)
        self.assertEqual(r["migrations"], 3)
        # Column level, through the script's own reader.
        import importlib.util
        spec = importlib.util.spec_from_file_location("anchors_check", REPO / "skills" / "qa-feature-flow" / "scripts"
                                                      / "anchors-check.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        tables, n, fmt = mod.schema(str(self.code / "backend" / "migrations"))
        orders, orgs = tables["orders"], tables["orgs"]
        self.assertEqual(orders["org_id"], {"nn"})                        # FK dropped by its default name, NOT NULL stays
        self.assertEqual(orders["title"], set())                          # unique index dropped
        self.assertNotIn("legacy_code", orders)
        self.assertIn("unique", orders["priority"])                       # uq_prio dropped, uq_prio_status still covers it
        self.assertIn("unique", orders["status"])
        self.assertEqual(orgs["name"], set())                             # batch create + drop
        self.assertEqual(orders["id"], {"pk"})                            # the unknown drop changed nothing

    def test_unknown_migration_format_is_no_verdict(self):
        shutil.rmtree(self.code / "backend" / "migrations")
        (self.code / "backend" / "migrations").mkdir()
        (self.code / "backend" / "migrations" / "0001_initial.py").write_text("class Migration:\n    operations = []\n")
        c, r, err = self.check("note-covered.md")
        self.assertEqual(c, 4, err)
        self.assertIn("checked by hand", err)

    def test_missing_note_and_migrations(self):
        c, _, err = run_script("anchors-check.py", ["--note", str(FX / "none.md"), "--code", str(self.code)], cwd=self.root)
        self.assertEqual(c, 4)
        shutil.rmtree(self.code / "backend" / "migrations")
        c, r, err = self.check("note-covered.md")
        self.assertEqual(c, 4)
        self.assertIn("migrations", err)

    def test_config_errors(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.check("note-covered.md", root=Path(d))[0], 3)           # no feature-flow.toml
        with tempfile.TemporaryDirectory() as d:
            make_project(d)                                                              # no repos.list
            c, _, err = self.check("note-covered.md", root=Path(d))
            self.assertEqual(c, 3)
            self.assertIn("repos.list", err)
        with tempfile.TemporaryDirectory() as d:
            make_project(d, '[[repos.list]]\nname = "web"\npath = "web"\nrole = "frontend"\n')
            c, _, err = self.check("note-covered.md", root=Path(d))
            self.assertEqual(c, 3)
            self.assertIn("backend", err)

    def test_custom_dirs_via_config(self):
        with tempfile.TemporaryDirectory() as d:
            make_project(d, REPOS.replace('path = "backend"', 'path = "srv"')
                         + '\n[repos]\nmigrations_dir = "db"\nsource_dir = "app"\n')
            code = Path(d) / "slice"
            shutil.copytree(FX / "backend" / "migrations", code / "srv" / "db")
            shutil.copytree(FX / "backend" / "src", code / "srv" / "app")
            note = Path(d) / "note.md"             # the router is cited under its real path in this layout
            note.write_text((FX / "note-covered.md").read_text().replace("backend/src/routes", "srv/app/routes"))
            c, out, err = run_script("anchors-check.py", ["--note", str(note), "--code", str(code)], cwd=d)
            self.assertEqual(c, 0, err)
            self.assertEqual(json.loads(out)["routers"], ["srv/app/routes/orders.js"])

    def test_usage_and_help(self):
        self.assertEqual(run_script("anchors-check.py", ["--note", "x"], cwd=self.root)[0], 64)
        c, out, _ = run_script("anchors-check.py", ["--help"])
        self.assertEqual(c, 0)
        self.assertIn("exit codes", out)


if __name__ == "__main__":
    unittest.main()
