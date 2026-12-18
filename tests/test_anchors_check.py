"""anchors-check.py: the feature note's Anchors map covers every route and constrained column of the code slice."""
import json
import shutil

import pytest
from fixtures.repos import ANCHORS
from helpers import load_module, make_project, replaced, run_json, run_script, script, write

SCRIPT = "anchors-check.py"
REPOS = (ANCHORS / "project.toml").read_text()


def check(code_slice, note, root=None):
    note_path = note if not isinstance(note, str) else ANCHORS / note
    return run_json(SCRIPT, ["--note", str(note_path), "--code", str(code_slice.code)], cwd=root or code_slice.root)


def test_complete_map_passes(code_slice):
    code, result, err = check(code_slice, "note-covered.md")

    assert code == 0, err
    assert result["status"] == "pass"
    assert result["own_tables"]["heading"] == ["orders"]
    assert result["shared_tables"] == ["orgs"]
    assert "NOT checked mechanically" in err                 # the blind-spot line is always printed


def test_gaps_are_a_violation_with_names(code_slice):
    code, result, _ = check(code_slice, "note-gaps.md")

    assert code == 2
    assert result["status"] == "violation"
    assert "DELETE /orders/:id (backend/src/routes/orders.js)" in " ".join(result["uncovered"]["routes"])
    # constrained columns missing from "Fields": org_id (nn/fk), priority (nn/default)
    assert sorted(result["uncovered"]["columns"]) == ["orders.org_id", "orders.priority"]
    assert result["uncovered"]["shared_columns"] == ["orgs.missing_col"]


def test_exclusion_needs_a_reason(code_slice):
    code, result, err = check(code_slice, "note-excluded.md")

    assert code == 0, err
    assert result["excluded_with_reason"] == 2


def test_exclusion_reason_may_hold_backticked_text(code_slice):
    # the reason itself carries `…` fragments: only the ticks before the separator are excluded items
    code, result, err = check(code_slice, "note-excluded-ticks.md")

    assert code == 0, err
    assert result["excluded_with_reason"] == 2
    assert result["exclusions_without_reason"] == []


def test_nested_table_heading_is_still_checked(code_slice):
    # `orders` sits under a bullet: it used to be invisible (exit 0 without looking at its columns)
    code, result, err = check(code_slice, "note-nested-table.md")

    assert code == 2, err
    assert result["own_tables"]["heading"] == ["orders"]
    assert result["nested_table_headings"] == ["orders"]
    assert sorted(result["uncovered"]["columns"]) == ["orders.org_id", "orders.priority"]
    assert "nested under another bullet" in err


def test_no_anchors_block_is_input_error(code_slice):
    code, _, err = check(code_slice, "note-no-anchors.md")

    assert code == 4
    assert "Anchors" in err


def test_python_decorator_routes_are_read(code_slice):
    code_slice.use_python_routers()
    code, result, err = check(code_slice, "note-py-covered.md")

    assert code == 0, err
    assert result["routers"] == ["backend/src/routes_orders.py"]
    assert "in code 6" in err                   # 3 verbs + POST/PUT of `route(methods=…)` + default-GET `route`


def test_python_route_missing_from_the_map_is_a_violation(code_slice):
    code_slice.use_python_routers()
    code, result, _ = check(code_slice, "note-py-gaps.md")

    assert code == 2
    assert sorted(item.split(" (")[0] for item in result["uncovered"]["routes"]) == \
        ["GET /health", "PUT /orders/<int:order_id>/archive"]


def test_excluded_routes_in_printed_form_are_excluded_not_covered(code_slice):
    # `Excluded:` lines sit inside "Entry points": a route named only there must count as excluded, not as mapped, and
    # the form the check prints (`METHOD /path (file)`) must match.
    code_slice.use_python_routers()
    code, result, err = check(code_slice, "note-py-excluded-printed.md")

    assert code == 2, err
    assert result["excluded_with_reason"] == 3
    assert "in code 6 · covered in map 2 · excluded with reason 3" in err
    # excluded under another router's file name: still uncovered here
    assert [item.split(" (")[0] for item in result["uncovered"]["routes"]] == ["DELETE /orders/{order_id}"]


def test_a_note_citing_no_router_is_no_verdict(code_slice):
    code, result, err = check(code_slice, "note-no-router.md")

    assert code == 4, err
    assert result == {}
    assert "no verdict" in err


def test_a_router_without_readable_routes_is_no_verdict(code_slice):
    code_slice.use_python_routers()
    write(code_slice.code / "backend" / "src" / "routes_orders.py", "def handler():\n    return 1\n")
    code, _, err = check(code_slice, "note-py-covered.md")

    assert code == 4, err
    assert "no verdict" in err


def test_alembic_revisions_are_read_in_chain_order(code_slice):
    # File names sort the revisions in the wrong order; down_revision decides. The schema after both revisions:
    # priority (renamed from prio, nn+default), a unique index on title, a column added by op.execute SQL, a column
    # added inside batch_alter_table, `note` dropped, and `tmp` with a client-side default only (no tag).
    code_slice.use_alembic()
    code, result, err = check(code_slice, "note-covered.md")

    assert code == 2, err
    assert (result["migrations"], result["migrations_format"]) == (2, "alembic")
    assert sorted(result["uncovered"]["columns"]) == ["orders.legacy_code", "orders.title"]
    assert result["uncovered"]["shared_columns"] == []            # orgs.locale exists (batch_alter_table)
    assert result["uncovered"]["routes"] == []


def test_alembic_map_with_every_constrained_column_passes(code_slice):
    code_slice.use_alembic()
    note = write(
        code_slice.root / "note.md",
        replaced((ANCHORS / "note-covered.md").read_text(), ("`priority`", "`priority`; `title`; `legacy_code`")),
    )
    code, _, err = run_script(SCRIPT, ["--note", str(note), "--code", str(code_slice.code)], cwd=code_slice.root)

    assert code == 0, err
    assert "(alembic)" in err


def test_alembic_drops_take_the_tag_off_at_gate_level(code_slice):
    code_slice.use_alembic()
    shutil.copy(ANCHORS / "alembic-drops" / "0d_drops.py", code_slice.code / "backend" / "migrations")
    code, result, err = check(code_slice, "note-covered.md")

    # title (unique index dropped) and legacy_code (column dropped) are no longer required
    assert code == 0, err
    assert result["migrations"] == 3


@pytest.mark.parametrize(
    ("table", "column", "tags"),
    [
        ("orders", "org_id", {"nn"}),  # FK dropped by its default name, NOT NULL stays
        ("orders", "title", set()),  # unique index dropped
        ("orgs", "name", set()),  # batch create + drop
        ("orders", "id", {"pk"}),  # the unknown drop changed nothing
    ],
)
def test_alembic_drops_take_the_tag_off_per_column(code_slice, table, column, tags):
    code_slice.use_alembic()
    shutil.copy(ANCHORS / "alembic-drops" / "0d_drops.py", code_slice.code / "backend" / "migrations")
    tables, _, _ = load_module(script(SCRIPT), "anchors_check").schema(str(code_slice.code / "backend" / "migrations"))

    assert tables[table][column] == tags


def test_alembic_drops_keep_what_another_constraint_still_covers(code_slice):
    code_slice.use_alembic()
    shutil.copy(ANCHORS / "alembic-drops" / "0d_drops.py", code_slice.code / "backend" / "migrations")
    orders = load_module(script(SCRIPT), "anchors_check").schema(str(code_slice.code / "backend" / "migrations"))[0][
        "orders"
    ]

    assert "legacy_code" not in orders
    assert "unique" in orders["priority"]  # uq_prio dropped, uq_prio_status still covers it
    assert "unique" in orders["status"]


def test_unknown_migration_format_is_no_verdict(code_slice):
    shutil.rmtree(code_slice.code / "backend" / "migrations")
    write(code_slice.code / "backend" / "migrations" / "0001_initial.py", "class Migration:\n    operations = []\n")
    code, _, err = check(code_slice, "note-covered.md")

    assert code == 4, err
    assert "checked by hand" in err


def test_missing_note_is_input_error(code_slice):
    assert check(code_slice, "none.md")[0] == 4


def test_missing_migrations_is_input_error(code_slice):
    shutil.rmtree(code_slice.code / "backend" / "migrations")
    code, _, err = check(code_slice, "note-covered.md")

    assert code == 4
    assert "migrations" in err


@pytest.mark.parametrize(
    ("config", "message"),
    [
        (None, None),  # no quality-runner.toml
        ("", "repos.list"),
        ('[[repos.list]]\nname = "web"\npath = "web"\nrole = "frontend"\n', "backend"),
    ],
    ids=["no-config", "no-repos", "no-backend-repo"],
)
def test_config_errors(code_slice, tmp_path, config, message):
    root = tmp_path / "other"
    root.mkdir()
    if config is not None:
        make_project(root, config)
    code, _, err = check(code_slice, "note-covered.md", root=root)

    assert code == 3
    if message:
        assert message in err


def test_custom_dirs_via_config(project):
    root = project(
        replaced(REPOS, ('path = "backend"', 'path = "srv"')) + '\n[repos]\nmigrations_dir = "db"\nsource_dir = "app"\n'
    )
    code_dir = root / "slice"
    shutil.copytree(ANCHORS / "backend" / "migrations", code_dir / "srv" / "db")
    shutil.copytree(ANCHORS / "backend" / "src", code_dir / "srv" / "app")
    note = write(
        root / "note.md", replaced((ANCHORS / "note-covered.md").read_text(), ("backend/src/routes", "srv/app/routes"))
    )
    exit_code, out, err = run_script(SCRIPT, ["--note", str(note), "--code", str(code_dir)], cwd=root)

    assert exit_code == 0, err
    assert json.loads(out)["routers"] == ["srv/app/routes/orders.js"]


def test_usage_and_help(code_slice):
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert run_script(SCRIPT, ["--note", "x"], cwd=code_slice.root)[0] == 64
    assert code == 0
    assert "exit codes" in out
