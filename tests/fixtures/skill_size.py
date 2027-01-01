"""A small skill folder to measure."""
from __future__ import annotations

import pytest
from helpers import write


@pytest.fixture
def sized_skill(tmp_path):
    """Factory: a skill whose SKILL.md has this many words, one per line."""
    def build(words: int):
        write(tmp_path / "SKILL.md", "word\n" * words)
        return tmp_path
    return build
