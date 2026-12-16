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
        p = prefix.rstrip("-")
        return re.compile(rf"(?<![A-Za-z0-9]){re.escape(p)}-?\d+(?!\d)")
    return re.compile(rf"(?<![A-Za-z0-9]){GENERIC_KEY}(?!\d)")


def remote_slug(url: str) -> str:
    """`git@host:owner/repo.git`, `https://host/owner/repo` -> `owner/repo` (lower case)."""
    parts = [x for x in re.split(r"[/:]", re.sub(r"\.git$", "", url.strip().rstrip("/"))) if x]
    return "/".join(parts[-2:]).lower() if len(parts) >= 2 else ""


def local_repos(cfg, owner: str, repo: str) -> list[str]:
    want = f"{owner}/{repo}".lower()
    out = []
    for r in cfg.get("repos.list") or []:
        if not isinstance(r, dict) or not r.get("name"):
            continue
        path = cfg.abs(str(r.get("path") or r["name"]))
        try:
            p = subprocess.run(["git", "-C", str(path), "remote", "-v"], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if any(remote_slug(ln.split()[1]) == want for ln in p.stdout.splitlines() if len(ln.split()) >= 2):
            out.append(str(r["name"]))
    return out


def parse(cfg, arg: str) -> dict:
    a = arg.strip()
    m = PR_URL.match(a) or PR_SHORT.match(a)
    if m:
        d = m.groupdict()
        repo = d["repo"].removesuffix(".git")
        return {"kind": "pr", "host": d.get("host") or "github.com", "owner": d["owner"], "repo": repo,
                "number": int(d["number"]), "ref": f"{d['owner']}/{repo}#{d['number']}",
                "fallback_feature": f"{repo}-pr{d['number']}", "local_repos": local_repos(cfg, d["owner"], repo)}
    if key_regex(cfg).fullmatch(a):
        return {"kind": "ticket", "ticket": a}
    return {"kind": "name", "name": a}


def tickets(cfg, texts: list[str]) -> list[str]:
    rx = key_regex(cfg)
    seen = []
    for t in texts:
        for m in rx.finditer(t or ""):
            k = m.group(0)
            if k not in seen:
                seen.append(k)
    return seen
