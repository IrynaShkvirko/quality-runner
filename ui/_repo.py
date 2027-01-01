"""The project's git repository and branch, as the web app names them."""
from __future__ import annotations

import re
import subprocess

import _config


def git(cfg: _config.Config, *arguments: str) -> str:
    """One line of the project's git, or '' outside a repository and without git."""
    try:
        done = subprocess.run(["git", *arguments], cwd=cfg.root, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def current_branch(cfg: _config.Config) -> str:
    return git(cfg, "branch", "--show-current")


def repository(cfg: _config.Config) -> tuple[str, str]:
    """``owner/name`` of the origin remote and its web page, which only GitHub has here. Both '' without a remote.
    Only the last two parts of the address are kept, so a token written into it is never shown."""
    remote = git(cfg, "remote", "get-url", "origin")
    found = re.search(r"([^/:@]+/[^/:@]+?)(?:\.git)?/?$", remote)
    if not found:
        return "", ""
    github = re.match(r"(?:(?:https|ssh)://(?:[^/@]*@)?|[^/@]+@)github\.com[:/]", remote)
    return found.group(1), f"https://github.com/{found.group(1)}" if github else ""


def label(cfg: _config.Config) -> str:
    """``owner/name``, else the configured project name, else the project folder."""
    name = str(cfg.get("project.name") or "")
    return repository(cfg)[0] or (cfg.root.name if not name or name.startswith("{") else name)
