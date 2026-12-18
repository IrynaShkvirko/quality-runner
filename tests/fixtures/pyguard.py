"""An old Python for the version-guard tests, and a project / a plain folder to run the entry points in."""
from __future__ import annotations

import pytest
from support.pyguard import OldPython, find_old_python

OLD_PYTHON, OLD_VERSION = find_old_python()


@pytest.fixture(params=["simulated", pytest.param("real", marks=pytest.mark.skipif(
    not OLD_PYTHON, reason="no Python older than 3.12 found ($QA_OLD_PYTHON, /usr/bin/python3, python3.8-3.11)"))])
def old_python(request, tmp_path):
    """Each test runs twice: with the required version raised (simulated) and under a real old interpreter."""
    home = tmp_path / "home"
    if request.param == "simulated":
        return OldPython("simulated", home)
    return OldPython("real", home, OLD_PYTHON, OLD_VERSION)


@pytest.fixture
def plain_folder(tmp_path):
    folder = tmp_path / "plain"
    folder.mkdir()
    return folder
