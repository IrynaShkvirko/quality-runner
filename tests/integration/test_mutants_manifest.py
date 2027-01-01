"""mutants.json covers every integration test and still applies to the code.

check_mutants.py runs the mutants (slow: it copies the repository per mutant). These tests are the fast part that
keeps the manifest honest on every run: a new integration test without a mutant fails here, and so does a mutant whose
`old` text no longer occurs exactly once after the code it targets was changed.
"""
import pytest
from helpers import REPO

from integration import check_mutants

MUTANTS = check_mutants.load()


def test_every_integration_test_has_a_mutant():
    tests = check_mutants.integration_tests()
    covered = {check_mutants.function_id(mutant["test"]) for mutant in MUTANTS}

    assert sorted(tests - covered) == [], "add a mutant to mutants.json for these tests"
    assert sorted(covered - tests) == [], "mutants for tests that do not exist"


def test_mutant_ids_are_unique():
    ids = [mutant["id"] for mutant in MUTANTS]

    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("mutant", MUTANTS, ids=[mutant["id"] for mutant in MUTANTS])
def test_every_mutant_is_complete_and_applies_once(mutant):
    assert mutant.get("why") and mutant.get("expect"), "a mutant names what it breaks and the failure it expects"
    assert ("file" in mutant) != ("env" in mutant), "a mutant is a code edit or an agent flaw, not both"
    if "file" in mutant:
        text = (REPO / mutant["file"]).read_text(encoding="utf-8")
        assert mutant["old"] != mutant["new"]
        assert text.count(mutant["old"]) == 1, f"`old` must occur exactly once in {mutant['file']}"
