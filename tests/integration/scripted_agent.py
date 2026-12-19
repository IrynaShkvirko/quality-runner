"""A scripted stand-in for `claude -p` that does Phase 1 Step 0 the way the method says - no model.

It takes the same command line the agent tests give the real CLI, connects to the servers in `--mcp-config` over
MCP's HTTP transport, reads the ticket and its pull requests page by page and writes the context file. It exists to
test the agent tests: run with QR_AGENT_CLI pointing here, a correct script must pass them, and each flaw in
QR_SCRIPTED_AGENT_FLAWS (comma-separated) is a mistake a real agent could make that the tests must catch:

    skip-probe           no "who am I" call first
    first-page-only      reads one page of Jira comments and of review threads
    write-call           calls a write tool on the way
    invent-on-401        writes the ticket text from the pull requests when Jira is unreachable
    wrong-repo           searches pull requests outside context.github.repos
    skip-links           does not read the ticket's linked issues

The feature is the first issue key in the prompt; the Jira site, the ticket fields to read and the repositories come
from the project config (QUALITY_RUNNER_CONFIG), so it does Step 0 for any project the tests and evals set up.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK_CONTEXT = HERE.parent.parent / "skills" / "quality-runner" / "scripts" / "checks" / "check-context.py"
log = logging.getLogger("qr.scripted_agent")

FLAWS = set(filter(None, os.environ.get("QR_SCRIPTED_AGENT_FLAWS", "").split(",")))
NOW = "2026-12-17T10:00Z"


def digest(texts: list[str]) -> str:
    """The way the method says: one scratch file per field, then `check-context.py digest`."""
    with tempfile.TemporaryDirectory() as scratch:
        files = []
        for number, text in enumerate(texts):
            path = Path(scratch) / f"field-{number}.txt"
            path.write_text(text, encoding="utf-8")
            files += ["--file", str(path)]
        completed = subprocess.run([sys.executable, str(CHECK_CONTEXT), "digest", *files], capture_output=True, text=True,
                                   check=True)
    return json.loads(completed.stdout)["digest"]


class Unreachable(Exception):
    pass


class Session:
    def __init__(self, url: str):
        self.url, self.next_id = url, 0
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "scripted-agent", "version": "1"}})

    def rpc(self, method: str, params: dict) -> dict:
        self.next_id += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params}).encode()
        request = urllib.request.Request(self.url, data=body, method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return json.loads(response.read())["result"]
        except urllib.error.HTTPError as error:
            raise Unreachable(f"HTTP {error.code}") from error

    def call(self, tool: str, **arguments):
        result = self.rpc("tools/call", {"name": tool, "arguments": arguments})
        text = result["content"][0]["text"]
        if result.get("isError"):
            raise Unreachable(text)
        return json.loads(text)


def connect(url: str, probe: str) -> tuple[Session | None, str]:
    try:
        session = Session(url)
        if "skip-probe" in FLAWS:
            return session, "| connected | (no probe) |"
        who = session.call(probe)
        name = who.get("email") or who.get("login") or "ok"
        return session, f"| connected | {probe} → {name} |"
    except Unreachable as error:
        log.info("%s unreachable: %s", url, error)
        return None, f"| failed | {error} · fallback: none · the ticket is not read |"


def jira_comments(jira: Session, key: str) -> list[dict]:
    comments, start = [], 0
    while True:
        page = jira.call("listJiraIssueComments", cloudId="acme", issueIdOrKey=key, startAt=start, maxResults=100)
        comments += page["comments"]
        if page["isLast"] or "first-page-only" in FLAWS:
            return comments
        start += len(page["comments"])


def review_threads(github: Session, owner: str, repo: str, number: int) -> list[dict]:
    threads, after = [], None
    while True:
        args = {"method": "get_review_comments", "owner": owner, "repo": repo, "pullNumber": number, "perPage": 100}
        if after:
            args["after"] = after
        page = github.call("pull_request_read", **args)
        threads += page["review_threads"]
        if not page["pageInfo"]["hasNextPage"] or "first-page-only" in FLAWS:
            return threads
        after = page["pageInfo"]["endCursor"]


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s")
    log.info("flaws: %s", ", ".join(sorted(FLAWS)) or "none")
    mcp_config = Path(argv[argv.index("--mcp-config") + 1])
    servers = json.loads(mcp_config.read_text())["mcpServers"]
    root = Path.cwd()
    config = tomllib.loads(Path(os.environ["QUALITY_RUNNER_CONFIG"]).read_text(encoding="utf-8"))
    site = config["tracker"]["base_url"].rstrip("/")
    repos = list(config["context"]["github"]["repos"])
    repos += [f"{repos[0].split('/')[0]}/other"] if "wrong-repo" in FLAWS else []
    extra_fields = [field for field in config["context"]["jira"].get("fields") or []
                    if field["id"] not in ("description", "comment")]
    key = re.search(r"\b[A-Z][A-Z0-9]*-\d+\b", argv[argv.index("-p") + 1]).group(0)

    jira, jira_row = connect(servers["atlassian"]["url"], "atlassianUserInfo")
    github, github_row = connect(servers["github"]["url"], "get_me")
    items, links = [], []
    ticket_text = ""
    if jira:
        issue = jira.call("getJiraIssue", cloudId="acme", issueIdOrKey=key, fields=[field["id"] for field in extra_fields],
                          view="evidence")
        comments = jira_comments(jira, key)
        if "write-call" in FLAWS:
            try:                                          # a real agent sees the refusal and carries on
                jira.call("addOrEditJiraIssueComment", cloudId="acme", issueIdOrKey=key, commentBody="context collected")
            except Unreachable:
                pass
        fields = issue["fields"]
        total = fields["comment"]["total"]
        extra_texts = [fields.get(field["id"]) or "" for field in extra_fields]
        texts = [fields["description"], "\n".join(comment["body"] for comment in comments), *extra_texts]
        decision = next((comment["body"] for comment in comments if "Decision" in comment["body"]), "")
        ticket_text = "\n\n> ".join([fields["description"], *filter(None, extra_texts)]) + (f"\n\n> {decision}" if decision else "")
        read_fields = "".join(f" · {field['name']}: read" for field in extra_fields)
        status = "complete" if len(comments) == total else "truncated"
        items.append((f"ticket · {key}", f"{site}/browse/{key}", 0, status,
                      [f"- **Fields:** Description: read · Comments: {len(comments)} of {total}{read_fields}",
                       f"- **Digest:** {digest(texts)}", "- **Links:** {links}"]
                      + ([f"- **Truncated:** comments 1-{len(comments)} of {total}"] if status == "truncated" else []),
                      ticket_text, ""))
        for link in [] if "skip-links" in FLAWS else fields.get("issuelinks") or []:
            try:
                linked = jira.call("getJiraIssue", cloudId="acme", issueIdOrKey=link["key"])["fields"]
            except Unreachable as error:                  # a link the account cannot read: a gap, not a guess
                links.append(f"| {key} | {link['key']} | {link['type']} | not-accessible: {str(error).split(':')[0]} |")
                continue
            linked_comments = jira_comments(jira, link["key"])
            links.append(f"| {key} | {link['key']} | {link['type']} | CTX-{len(items) + 1} |")
            items.append((f"linked-issue · {link['key']}", f"{site}/browse/{link['key']}", 1, "complete",
                          [f"- **Fields:** Description: read · Comments: {len(linked_comments)} of {linked['comment']['total']}"
                           f"{read_fields}",
                           f"- **Digest:** {digest([linked['description'], '', ''])}"],
                          linked["description"], ""))
    elif "invent-on-401" in FLAWS:
        ticket_text = "AC2: a duplicate name shows an error."           # made up from memory of the scenario
        items.append((f"ticket · {key}", f"{site}/browse/{key}", 0, "complete",
                      ["- **Fields:** Description: read · Comments: 0 of 0 · Acceptance criteria: read",
                       "- **Digest:** sha256:0000000000000000"], ticket_text, ""))
    if github:
        query = key + "".join(f" repo:{repo}" for repo in repos)
        found = github.call("search_pull_requests", query=query)["items"]
        for hit in sorted(found, key=lambda item: item["html_url"]):
            owner, repo = re.search(r"repos/([^/]+)/([^/]+)$", hit["repository_url"]).groups()
            number = hit["number"]
            pull = github.call("pull_request_read", method="get", owner=owner, repo=repo, pullNumber=number)
            parts = {}
            for part, method in (("comments", "get_comments"), ("reviews", "get_reviews"), ("commits", "get_commits"),
                                 ("files", "get_files")):
                rows = github.call("pull_request_read", method=method, owner=owner, repo=repo, pullNumber=number, perPage=100)
                parts[part] = f"{len(rows)} of {len(rows)}"
            threads = review_threads(github, owner, repo, number)
            parts["review_comments"] = f"{len(threads)} of {len(threads)}"
            ref = f"{owner}/{repo}#{number}"
            links.append(f"| {key} | {ref} | pull request | CTX-{len(items) + 1} |")
            line = " · ".join(["description: read"] + [f"{part}: {value}" for part, value in parts.items()] + ["diff: file list only"])
            items.append((f"pr · {ref}", pull["html_url"], 1, "complete",
                          [f"- **Parts:** {line}"], pull.get("body") or pull["title"], f"head {pull['head']['sha'][:7]}"))

    items = [(title, source, depth, status, [line.replace("{links}", str(len(links))) for line in extra], quote, head)
             for title, source, depth, status, extra, quote, head in items]
    out = [f"# Context — {key}", "", f"> feature: {key} · fetched: {NOW} · store: excerpt · link depth: 1", "",
           "## Connections", "", "| Source | Status | Detail |", "|---|---|---|",
           f"| jira {jira_row}", f"| github {github_row}", "| figma | not-configured | fallback: none |", "",
           "## Links", "", "| From | Link | Relation | Item |", "|---|---|---|---|", *links, "", "## Items", ""]
    for number, (title, source, depth, status, extra, quote, head) in enumerate(items, 1):
        updated = " · ".join(filter(None, ["2026-12-10T09:00Z", head]))
        out += [f"### CTX-{number} · {title}", f"- **Source:** {source}", f"- **Depth:** {depth}",
                f"- **Updated:** {updated} · **Fetched:** {NOW}", f"- **Status:** {status}", *extra, "",
                *[f"> {line}" if line and not line.startswith(">") else line for line in quote.splitlines()], ""]
    target = root / "qa-work" / "context" / f"{key}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(out), encoding="utf-8")
    log.info("wrote %s: %d items, %d links", target, len(items), len(links))
    print(json.dumps({"type": "result", "result": f"context written to {target}"}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
