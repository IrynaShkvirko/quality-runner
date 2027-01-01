"""The skill's instruction files stay within their size limits."""
import json

import pytest
from helpers import DATA, REPO
from support.skill_size import problems

SKILLS = REPO / "skills"
LIMITS = json.loads((DATA / "skill-size" / "limits.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("skill", sorted(path.name for path in SKILLS.iterdir() if path.is_dir()))
def test_skill_files_are_within_their_limits(skill):
    assert problems(SKILLS / skill, LIMITS.get(skill, {})) == []


def test_every_limit_belongs_to_a_skill():
    assert set(LIMITS) <= {path.name for path in SKILLS.iterdir()}


@pytest.mark.parametrize(("words", "limit", "said"), [
    (300, 300, None), (100, 300, None), (301, 300, "over its limit"), (99, 300, "lower the limit")])
def test_word_limit(sized_skill, words, limit, said):
    found = problems(sized_skill(words), {"words": {"SKILL.md": limit}})

    assert len(found) == (1 if said else 0)
    assert not said or said in found[0]


@pytest.mark.parametrize(("limits", "said"), [
    ({}, "no limit"),
    ({"words": {"SKILL.md": 10, "phases/gone.md": 10}}, "no file"),
    ({"words": {"SKILL.md": 10}, "lines": {"SKILL.md": 9}}, "10 lines, over its limit of 9"),
])
def test_missing_entries_and_line_limit(sized_skill, limits, said):
    found = problems(sized_skill(10), limits)

    assert len(found) == 1
    assert said in found[0]
