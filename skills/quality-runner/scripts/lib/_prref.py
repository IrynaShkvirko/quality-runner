"""Pull-request references and ticket keys - the logic behind pr-ref.py and run-args.py.

  key_regex(cfg)            the ticket key pattern: tracker.ticket_branch_pattern, else tracker.prefix + digits,
                            else the common ABC-123 form
  parse(cfg, arg)           {"kind": "pr" | "ticket" | "name", …} - see pr-ref.py
  tickets(cfg, texts)       ticket keys found in texts, in order of first appearance, without duplicates
  remote_slug(url)          a git remote -> owner/repo
  local_repos(cfg, o, r)    the [[repos.list]] names whose git remote is o/r
"""
from __future__ import annotations

import re
import subprocess

PR_URL = re.compile(r"^https?://(?P<host>[^/\s]+)/(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)/pulls?/(?P<number>\d+)(?:[/?#].*)?$")
PR_SHORT = re.compile(r"^(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)#(?P<number>\d+)$")
GENERIC_KEY = r"[A-Z][A-Z0-9]+-\d+"


def key_regex(cfg) -> re.Pattern:
    pat = cfg.value("tracker.ticket_branch_pattern")
    if pat:
        return re.compile(str(pat))
    prefix = cfg.value("tracker.prefix")
    if prefix:
        stem = prefix.rstrip("-")
        return re.compile(rf"(?<![A-Za-z0-9]){re.escape(stem)}-?\d+(?!\d)")
    return re.compile(rf"(?<![A-Za-z0-9]){GENERIC_KEY}(?!\d)")


def remote_slug(url: str) -> str:
    """`git@host:owner/repo.git`, `https://host/owner/repo` -> `owner/repo` (lower case)."""
    parts = [part for part in re.split(r"[/:]", re.sub(r"\.git$", "", url.strip().rstrip("/"))) if part]
    return "/".join(parts[-2:]).lower() if len(parts) >= 2 else ""


def local_repos(cfg, owner: str, repo: str) -> list[str]:
    want = f"{owner}/{repo}".lower()
    out = []
    for repo_row in cfg.get("repos.list") or []:
        if not isinstance(repo_row, dict) or not repo_row.get("name"):
            continue
        path = cfg.abs(str(repo_row.get("path") or repo_row["name"]))
        try:
            remotes = subprocess.run(["git", "-C", str(path), "remote", "-v"], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if any(remote_slug(remote_line.split()[1]) == want for remote_line in remotes.stdout.splitlines() if len(remote_line.split()) >= 2):
            out.append(str(repo_row["name"]))
    return out


def parse(cfg, arg: str) -> dict:
    text = arg.strip()
    match = PR_URL.match(text) or PR_SHORT.match(text)
    if match:
        groups = match.groupdict()
        repo = groups["repo"].removesuffix(".git")
        return {"kind": "pr", "host": groups.get("host") or "github.com", "owner": groups["owner"], "repo": repo,
                "number": int(groups["number"]), "ref": f"{groups['owner']}/{repo}#{groups['number']}",
                "fallback_feature": f"{repo}-pr{groups['number']}", "local_repos": local_repos(cfg, groups["owner"], repo)}
    if key_regex(cfg).fullmatch(text):
        return {"kind": "ticket", "ticket": text}
    return {"kind": "name", "name": text}


def tickets(cfg, texts: list[str]) -> list[str]:
    pattern = key_regex(cfg)
    seen = []
    for text in texts:
        for match in pattern.finditer(text or ""):
            key = match.group(0)
            if key not in seen:
                seen.append(key)
    return seen
