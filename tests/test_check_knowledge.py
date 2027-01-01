"""check-knowledge.py: project knowledge saved from Phase 2 answers, and the 📚 block of a passed gate."""
from helpers import replaced, run_script

GATE_SOURCE = "P2 gate · PROJ-12 · 2026-12-11"
SECOND_ROW = " |\n| PERM-orders-2"


def test_good_files_and_note_pass(knowledge):
    code, _, err = knowledge.check(note=knowledge.note_text)

    assert code == 0, err
    assert "2 invariant(s) · 2 permission(s) · confirmed 3" in err


def test_no_knowledge_yet_is_fine(knowledge):
    assert run_script("check-knowledge.py", [], cwd=knowledge.root)[0] == 0


def test_superseded_target_must_exist_and_source_needs_gate_and_date(knowledge):
    code, _, err = knowledge.check(
        invariants=replaced(
            knowledge.invariants,
            ("superseded by INV-orders-2", "superseded by INV-orders-9"),
            (GATE_SOURCE, "the PM said so"),
        )
    )

    assert code == 2
    assert "INV-orders-1: superseded by INV-orders-9, which does not exist" in err
    assert "INV-orders-2: Source must name the gate and a date" in err


def test_duplicate_ids(knowledge):
    code, _, err = knowledge.check(
        permissions=knowledge.permissions + "| PERM-orders-1 | Viewer | rename an order | allowed "
        "| module orders | confirmed | human answer · P2 gate · PROJ-13 · 2026-12-12 |\n"
    )

    assert code == 2
    assert "PERM-orders-1 is used twice" in err


def test_conflicting_permissions(knowledge):
    code, _, err = knowledge.check(
        permissions=knowledge.permissions + "| PERM-orders-3 | viewer | Rename an order | allowed "
        "| module orders | confirmed | human answer · P2 gate · PROJ-13 · 2026-12-12 |\n"
    )

    assert code == 2
    assert "PERM-orders-3 and PERM-orders-1 are both confirmed" in err


def test_bad_status_and_decision(knowledge):
    permissions = replaced(
        knowledge.permissions,
        ("| denied |", "| nope |"),
        (
            f"| confirmed | human answer · {GATE_SOURCE}{SECOND_ROW}",
            f"| maybe | human answer · {GATE_SOURCE}{SECOND_ROW}",
        ),
    )
    code, _, err = knowledge.check(permissions=permissions)

    assert code == 2
    assert "decision `nope`" in err
    assert "status `maybe`" in err


def test_gate_not_passed_means_no_block_needed(knowledge):
    note = replaced(knowledge.note_text, ("- [x] P2", "- [ ] P2")).split("**📚")[0]

    assert knowledge.check(note=note)[0] == 0


def test_passed_gate_needs_the_block(knowledge):
    code, _, err = knowledge.check(note=knowledge.note_text.split("**📚")[0])

    assert code == 2
    assert "no `**📚 Knowledge from the P2 gate:**` block (3 escalated item(s)" in err


def test_passed_gate_needs_a_disposition_for_every_escalated_item(knowledge):
    code, _, err = knowledge.check(
        note=replaced(knowledge.note_text, ("3. not saved: feature-specific (only this ticket's migration)\n", ""))
    )

    assert code == 2
    assert "no disposition for escalated item(s) 3" in err


def test_named_ids_must_exist(knowledge):
    code, _, err = knowledge.check(note=replaced(knowledge.note_text, ("saved: PERM-orders-1", "saved: PERM-orders-7")))

    assert code == 2
    assert "names PERM-orders-7, which is not in the knowledge files" in err


def test_named_ids_must_name_the_feature(knowledge):
    permissions = replaced(
        knowledge.permissions, (f"{GATE_SOURCE}{SECOND_ROW}", f"P2 gate · PROJ-99 · 2026-12-11{SECOND_ROW}"), count=1
    )
    code, _, err = knowledge.check(permissions=permissions, note=knowledge.note_text)

    assert code == 2
    assert "PERM-orders-1 does not name PROJ-12 in its Source" in err


def test_a_disposition_must_be_one_of_the_forms(knowledge):
    code, _, err = knowledge.check(
        note=replaced(knowledge.note_text, ("2. saved: PERM-orders-1", "2. probably save it"))
    )

    assert code == 2
    assert "`2. probably save it` is not" in err
