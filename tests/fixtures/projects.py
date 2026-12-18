"""Projects: a folder with quality-runner.toml, in pytest's tmp_path."""
from __future__ import annotations

import itertools
import logging
import os

import pytest
from helpers import BASE_TOML, git, make_project

log = logging.getLogger("qr.tests")


@pytest.fixture
def project(tmp_path):
    """Factory: a new project folder per call (`project()`, `project(extra_toml)`), each under this test's tmp_path."""
    counter = itertools.count(1)

    def build(extra: str = "", base: str = BASE_TOML, name: str | None = None):
        root = make_project(os.path.realpath(tmp_path / (name or f"project-{next(counter)}")), extra, base)
        log.info("project %s", root)
        return root
    return build


@pytest.fixture
def root(project):
    """One project with the base config - for tests that need a single plain project."""
    return project()


@pytest.fixture
def repos_project(project):
    """Factory: a project whose [[repos.list]] names local git repositories, each with an `origin` remote.

    repos_project({"api": "git@github.com:acme/orders-api.git"}) -> root with ./api (role "backend" for the first,
    "frontend" for the rest).
    """
    def build(remotes: dict[str, str]):
        entries = "".join(f'\n[[repos.list]]\nname = "{name}"\npath = "./{name}"\nrole = "{"backend" if number == 0 else "frontend"}"\n'
                          for number, name in enumerate(remotes))
        root = project(entries)
        for name, url in remotes.items():
            (root / name).mkdir()
            git(root / name, "init", "-q")
            git(root / name, "remote", "add", "origin", url)
        return root
    return build


@pytest.fixture
def tmp_root(tmp_path):
    """This test's tmp_path with symlinks resolved (config discovery compares real paths)."""
    return tmp_path.resolve()


@pytest.fixture
def nested_dir(tmp_root):
    """tmp_root/a/b - a folder two levels below where a config may be put."""
    path = tmp_root / "a" / "b"
    path.mkdir(parents=True)
    return path


@pytest.fixture
def bare_dir(tmp_path):
    """An empty folder with no quality-runner.toml in it or below it."""
    path = tmp_path / "no-project"
    path.mkdir()
    return path


@pytest.fixture
def config_for(project):
    """Factory: the loaded `_config.Config` of a new project with this extra config."""
    import _config

    def load(extra: str = ""):
        return _config.load(str(project(extra) / "quality-runner.toml"))
    return load
