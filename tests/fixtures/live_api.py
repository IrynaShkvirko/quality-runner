"""A local login API and a project whose env, roles and channels point at it."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest
from factories import events
from factories.configs import live_channels
from helpers import run_script, write
from support.http_server import LoginApi


@pytest.fixture
def login_api():
    api = LoginApi()
    yield api
    api.stop()


@pytest.fixture
def other_api():
    """A second API on another host name for the redirect test (reach it as localhost, not 127.0.0.1)."""
    api = LoginApi()
    yield api
    api.stop()


@dataclass
class LiveProject:
    root: Path
    home: Path
    api: LoginApi

    @property
    def env(self) -> dict:
        return {"QUALITY_RUNNER_HOME": str(self.home)}

    def configure(self, **channels) -> None:
        (self.root / "quality-runner.toml").write_text((self.root / "quality-runner.toml").read_text().split("\n[envs]")[0]
                                                       + live_channels(self.api.url, **channels))

    def run(self, script: str, *args: str):
        return run_script(script, list(args), cwd=self.root, env=self.env)

    def guard(self, tool_kind: str, name: str, tool_input: dict, actor: str = "main"):
        event = events.tool_before(self.root, name, tool_kind, tool_input, actor=actor, session_id="s")
        return run_script("security-guard.py", ["hook"], stdin=event, cwd=self.root, env=self.env)


@pytest.fixture
def live_api_project(project, tmp_path, login_api):
    """A project at the login API: admin's email and password (s3cret) in qa-work/.env.qa; tokens cached under `home`."""
    root = project(live_channels(login_api.url))
    write(root / "qa-work/.env.qa", "QA_ADMIN_EMAIL=admin@x.test\nQA_ADMIN_PASS=s3cret\n")
    return LiveProject(root, tmp_path / "home", login_api)
