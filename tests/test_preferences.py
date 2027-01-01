"""preferences.py: the owner's personal style file."""
import pytest
from helpers import run_json

SCRIPT = "preferences.py"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("QUALITY_RUNNER_HOME", str(tmp_path))
    return tmp_path


def test_no_file_is_an_empty_answer(home, project):
    code, result, err = run_json(SCRIPT, [], cwd=project())

    assert (code, result["preferences"], result["cut"]) == (0, "", False), err


def test_the_file_is_printed_and_a_long_one_is_cut(home, project):
    (home / "USER.md").write_text("Short answers, tables for lists.\n", encoding="utf-8")
    _, short, _ = run_json(SCRIPT, [], cwd=project())
    (home / "USER.md").write_text("a" * 2500, encoding="utf-8")
    _, long, _ = run_json(SCRIPT, [], cwd=project())

    assert short["preferences"] == "Short answers, tables for lists." and short["cut"] is False
    assert len(long["preferences"]) == 2000 and long["cut"] is True
