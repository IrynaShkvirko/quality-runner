"""The context file (Phase 1 Step 0) as data: its check, the freshness comparison and the secrets check - the
logic behind check-context.py, importable by other scripts (run-report.py reads the `Context gaps:` line through it).

  check_file(cfg, path) -> (problems, summary)          summary["gaps_line"] = the `Context gaps:` line
  fresh(cfg, path, current_json, note) -> (problems, summary)
  check_secrets(cfg, extra_env) -> (problems, summary)
  digest_text(texts) / items_of(body) / gaps_line(gaps)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess

import unicodedata
from pathlib import Path

import _common
import _config
import _md

from _prref import remote_slug  # noqa: E402 - one definition (PR references)

GATE = "check-context"
STATUSES = ("complete", "truncated", "not-accessible", "skipped")
CONN_STATUSES = ("connected", "failed", "not-configured")
ISSUE_KINDS = ("ticket", "parent", "epic", "subtask", "linked-issue")
KINDS = ISSUE_KINDS + ("remote-link", "pr", "design")
SOURCES = ("jira", "github", "figma")
DIGEST_KINDS = ISSUE_KINDS + ("design",)
ITEM_HEAD = re.compile(r"^### (CTX-\d+) · ([a-z-]+) · (.+?)\s*$", re.M)
FIELD = re.compile(r"^-\s+\*\*([A-Za-z ]+):\*\*\s*(.*)$", re.M)
ENTRY_PR = re.compile(r"·\s*entry:\s*pr\s+([\w.-]+/[\w.-]+#\d+)")
NO_TICKET = re.compile(r"·\s*ticket:\s*none\b\s*([^·\n]*)")
HEAD_SHA = re.compile(r"\bhead\s+([0-9a-f]{7,40})\b")
SHA = re.compile(r"[0-9a-f]{7,40}")
DIGEST = re.compile(r"sha256:([0-9a-f]{16,64})\b")
# The **Digest:** line holds exactly what `check-context.py digest` prints: one `sha256:` and 16 lowercase hex digits.
DIGEST_VALUE = re.compile(r"sha256:[0-9a-f]{16}")
DECISIONS = ("unchanged", "continue-snapshot", "refresh", "back-to-P1", "back-to-P2", "back-to-P3", "back-to-P4", "back-to-P5")
HEADER = re.compile(r"^>\s*feature:\s*\S.*·\s*fetched:\s*\S+.*·\s*store:\s*(excerpt|full|links)\b", re.M)
SECTION = re.compile(r"^## (.+?)\s*$", re.M)
# Token shapes (GitHub, Atlassian, GitLab, Slack, JWT, Stripe-style, OpenAI-style) and a literal bearer value.
TOKEN = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|ATATT[A-Za-z0-9_\-=]{20,}"
                   r"|glpat-[A-Za-z0-9_\-]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}|sk-[A-Za-z0-9_\-]{20,}"
                   r"|(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{10,}|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,})"
                   r"|Bearer\s+(?!\$\{)[A-Za-z0-9._~+/\-]{16,}")
DIFF_HUNK = re.compile(r"^>?\s*@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@", re.M)


sections = _md.sections
table_rows = _md.table_rows

def items_of(body: str) -> list[dict]:
    heads = list(ITEM_HEAD.finditer(body))
    out = []
    for i, head in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(body)
        chunk = body[head.end():end]
        fields = {}
        for field in FIELD.finditer(chunk):
            fields.setdefault(field.group(1).strip().lower(), field.group(2).strip())
        # `- **Updated:** x · **Fetched:** y` keeps the second field on the same line
        for field in re.finditer(r"\*\*([A-Za-z ]+):\*\*\s*([^·\n]*)", chunk):
            fields.setdefault(field.group(1).strip().lower(), field.group(2).strip())
        quote = "\n".join(line[1:].strip() for line in chunk.splitlines() if line.startswith(">"))
        out.append({"id": head.group(1), "kind": head.group(2), "ref": head.group(3), "f": fields, "quote": quote})
    return out


def jira_read(cfg) -> str:
    value = str(cfg.get("context.jira.read") or "none").strip()
    if value == "tracker":
        value = str(cfg.get("tracker.read") or "none").strip()
    return value or "none"


def names_in(line: str, names: list[str]) -> list[str]:
    """Configured names not mentioned as `name:` in a `**Fields:**` / `**Parts:**` line (case-blind)."""
    low = line.lower()
    return [name for name in names if not re.search(r"(?:^|[·,;])\s*" + re.escape(name.lower()) + r"\s*:", low)]


def check_file(cfg, path: Path) -> tuple[list[str], dict]:
    text = _common.read_text(path, "context file")
    probs: list[str] = []
    sec = sections(text)

    header = HEADER.search(text)
    if not header:
        probs.append("no header line `> feature: … · fetched: … · store: …`")
    store = header.group(1) if header else str(cfg.get("context.store") or "excerpt")
    want_store = str(cfg.get("context.store") or "excerpt")
    if header and store != want_store:
        probs.append(f"header says store: {store}, the config says context.store = {want_store}")
    head_line = text[header.start():text.find("\n", header.start())] if header else ""
    entry = ENTRY_PR.search(head_line)
    no_ticket_match = NO_TICKET.search(head_line)
    no_ticket = None
    if no_ticket_match:
        no_ticket = no_ticket_match.group(1).strip().strip("()").strip()
        if not no_ticket:
            probs.append("header `ticket: none` without the reason in brackets (e.g. `ticket: none (human confirmed)`)")

    # connections
    conns, conn_detail = {}, {}
    if "Connections" not in sec:
        probs.append("no `## Connections` section")
    else:
        for row in table_rows(sec["Connections"]):
            if len(row) < 2:
                continue
            src, status = row[0].lower(), row[1].lower()
            detail = row[2] if len(row) > 2 else ""
            conns[src] = status
            if status not in CONN_STATUSES:
                probs.append(f"Connections: {src}: status `{row[1]}` is not one of {', '.join(CONN_STATUSES)}")
            elif status in ("failed", "not-configured") and "fallback:" not in detail.lower():
                probs.append(f"Connections: {src} {status} without a `fallback:` (human / none) and what it means for the "
                             f"run in Detail")
            conn_detail[src] = detail
    enabled = {"jira": jira_read(cfg), "github": str(cfg.get("context.github.read") or "none"),
               "figma": str(cfg.get("context.figma.read") or "none")}
    for src in SOURCES:
        if src not in conns:
            how = f"its read is `{enabled[src]}`" if enabled[src] != "none" else "write `not-configured · fallback: …`"
            probs.append(f"Connections: no row for `{src}` ({how}) — every source gets a row, so a missing one is stated")

    # items
    items = items_of(sec.get("Items", ""))
    if "Items" not in sec or not items:
        probs.append("no items under `## Items` (`### CTX-n · <kind> · <ref>`)")
    ids = {}
    fields_cfg = [str(field.get("name")) for field in (cfg.get("context.jira.fields") or []) if isinstance(field, dict) and field.get("name")]
    parts_cfg = [str(field) for field in (cfg.get("context.github.parts") or [])]
    depth_limit = int(cfg.get("context.link_depth", 1) or 0)
    max_chars = int(cfg.get("context.excerpt_chars", 1500) or 0)
    counts = {source: 0 for source in STATUSES}
    for ctx_item in items:
        iid, fields = ctx_item["id"], ctx_item["f"]
        if iid in ids:
            probs.append(f"{iid}: the id is used twice")
        ids[iid] = ctx_item
        if ctx_item["kind"] not in KINDS:
            probs.append(f"{iid}: kind `{ctx_item['kind']}` is not one of {', '.join(KINDS)}")
        if not fields.get("source"):
            probs.append(f"{iid}: no **Source:**")
        status = (fields.get("status") or "").split()[0].lower() if fields.get("status") else ""
        if status not in STATUSES:
            probs.append(f"{iid}: **Status:** `{fields.get('status', '')}` is not one of {', '.join(STATUSES)}")
            continue
        counts[status] += 1
        need = {"truncated": "truncated", "not-accessible": "error", "skipped": "reason"}.get(status)
        if need and not fields.get(need):
            probs.append(f"{iid}: status {status} without **{need.capitalize()}:** (say exactly what is missing and why)")
        if status in ("complete", "truncated"):
            if not fields.get("updated"):
                probs.append(f"{iid}: no **Updated:** (the source's last-update time; C4 freshness compares it)")
            digest = fields.get("digest", "").strip()
            if ctx_item["kind"] in DIGEST_KINDS and not digest:
                probs.append(f"{iid}: no **Digest:** sha256:… (check-context.py digest over its "
                             f"{'texts and states' if ctx_item['kind'] == 'design' else 'fields and comments'}; the freshness "
                             f"check compares it)")
            elif ctx_item["kind"] in DIGEST_KINDS and not DIGEST_VALUE.fullmatch(digest):
                probs.append(f"{iid}: **Digest:** `{digest[:40]}` is not one value as check-context.py digest prints it "
                             f"(sha256: and 16 lowercase hex digits, nothing else)")
            if ctx_item["kind"] == "design" and not fields.get("design"):
                probs.append(f"{iid}: no **Design:** line (texts: N · states: … · components: N)")
            if ctx_item["kind"] in ISSUE_KINDS:
                if not fields.get("fields"):
                    probs.append(f"{iid}: no **Fields:** line (configured: {', '.join(fields_cfg)})")
                else:
                    miss = names_in(fields["fields"], fields_cfg)
                    if miss:
                        probs.append(f"{iid}: **Fields:** does not account for {', '.join(miss)} (read / empty / missing / N of M)")
            if ctx_item["kind"] == "pr":
                if not HEAD_SHA.search(fields.get("updated", "")):
                    probs.append(f"{iid}: **Updated:** of a pull request needs `head <sha>` (the head commit read)")
                if not fields.get("parts"):
                    probs.append(f"{iid}: no **Parts:** line (configured: {', '.join(parts_cfg)})")
                else:
                    miss = names_in(fields["parts"], parts_cfg)
                    if miss:
                        probs.append(f"{iid}: **Parts:** does not account for {', '.join(miss)}")
        if store == "links" and ctx_item["quote"]:
            probs.append(f"{iid}: store = links keeps no quoted text")
        if store == "excerpt" and max_chars and len(ctx_item["quote"]) > max_chars:
            probs.append(f"{iid}: excerpt {len(ctx_item['quote'])} characters > context.excerpt_chars = {max_chars}")
    if entry and not any(ctx_item["kind"] == "pr" and ctx_item["ref"].strip() == entry.group(1) for ctx_item in items):
        probs.append(f"the run started from {entry.group(1)} (header `entry: pr`), but no `pr` item has that ref")
    max_frames = int(cfg.get("context.figma.max_frames", 10) or 0)
    read_designs = [ctx_item for ctx_item in items if ctx_item["kind"] == "design" and (ctx_item["f"].get("status") or "").split()[:1] in (["complete"], ["truncated"])]
    if max_frames and len(read_designs) > max_frames:
        probs.append(f"{len(read_designs)} designs read > context.figma.max_frames = {max_frames}: mark the rest skipped")
    max_items = int(cfg.get("context.max_items", 60) or 0)
    if max_items and len(items) > max_items:
        probs.append(f"{len(items)} items > context.max_items = {max_items}: mark the rest skipped with the reason")

    # freshness log (written from Phase 2 on)
    for row in table_rows(sec.get("Freshness", "")):
        if len(row) < 4:
            probs.append(f"Freshness: row `{' | '.join(row)}` needs 4 cells: Checked | Phase | Result | Decision")
        elif (row[3].split() or [""])[0] not in DECISIONS:
            probs.append(f"Freshness: decision `{row[3]}` is not one of {', '.join(DECISIONS)}")

    # links
    if "Links" not in sec:
        probs.append("no `## Links` section (write `| From | Link | Relation | Item |` even when it is empty)")
    rows = table_rows(sec.get("Links", ""))
    from_count: dict[str, int] = {}
    link_gaps: list[str] = []
    for row in rows:
        if len(row) < 4:
            probs.append(f"Links: row `{' | '.join(row)}` needs 4 cells: From | Link | Relation | Item")
            continue
        frm, link, item = row[0], row[1], row[3]
        if not row[2].lower().startswith("design"):        # design links found in text are not the source's links
            from_count[frm] = from_count.get(frm, 0) + 1
        item_lower = item.lower()
        if re.fullmatch(r"CTX-\d+", item):
            if item not in ids:
                probs.append(f"Links: {link} points to {item}, which is not an item")
        elif not (item_lower.startswith("skipped:") and item_lower[8:].strip()) and not (item_lower.startswith("not-accessible:") and item_lower[15:].strip()):
            probs.append(f"Links: {link} has no item and no stated reason (`CTX-n`, `skipped: …` or `not-accessible: …`)")
        else:
            word, _, why = item.partition(":")
            link_gaps.append(f"{link} {word.strip().lower()} (linked from {frm} as \"{row[2] or 'link'}\": {why.strip()})")
    for ctx_item in items:
        status = (ctx_item["f"].get("status") or "").split()[0].lower() if ctx_item["f"].get("status") else ""
        if ctx_item["kind"] not in ISSUE_KINDS or status not in ("complete", "truncated"):
            continue
        try:
            depth = int(re.match(r"\d+", ctx_item["f"].get("depth", "")).group(0))
        except AttributeError:
            probs.append(f"{ctx_item['id']}: no **Depth:** (0 for the ticket)")
            continue
        if depth >= depth_limit:
            continue
        links_match = re.match(r"\d+", ctx_item["f"].get("links", ""))
        if not links_match:
            probs.append(f"{ctx_item['id']}: no **Links:** N (the number of links the source reports for {ctx_item['ref']})")
            continue
        got = from_count.get(ctx_item["ref"], 0)
        if got != int(links_match.group(0)):
            probs.append(f"{ctx_item['id']}: the source reports {links_match.group(0)} link(s) for {ctx_item['ref']}, the Links table has {got} row(s) from it")

    # no secrets, no code
    for line_no, line in enumerate(text.splitlines(), 1):
        if TOKEN.search(line):
            probs.append(f"line {line_no}: token-shaped text — remove it (the value is not printed here)")
    if DIFF_HUNK.search(text):
        probs.append("a diff hunk (`@@ -a,b +c,d @@`) is in the file: record the diff as a file list, never as code "
                     "(the Phase 2 skeptic reads this file)")

    gaps = []
    if no_ticket is not None:
        gaps.append(f"no ticket ({no_ticket or 'no reason given'}): Phase 2 has no source outside the code — rules from "
                    "the PR text and the code stay code-only")
    gaps += [f"{source} {conns[source]} ({conn_detail.get(source) or 'no detail'})" for source in SOURCES if conns.get(source) and conns[source] != "connected"]
    for ctx_item in items:
        status = (ctx_item["f"].get("status") or "").split()[0].lower() if ctx_item["f"].get("status") else ""
        if status and status != "complete":
            why = ctx_item["f"].get({"truncated": "truncated", "not-accessible": "error", "skipped": "reason"}.get(status, ""), "")
            gaps.append(f"{ctx_item['id']} {status} ({ctx_item['kind']} {ctx_item['ref']}: {why or 'no reason given'})")
    gaps += link_gaps
    summary = {"items": len(items), **{status_name.replace("-", "_"): count for status_name, count in counts.items()},
               "connections": conns, "links": len(rows), "gaps": gaps, "gaps_line": gaps_line(gaps)}
    return probs, summary


def gaps_line(gaps: list[str]) -> str:
    """The one line the Phase 1 gate report and note §5 carry verbatim."""
    return "Context gaps: " + (" · ".join(gaps) if gaps else "none")


def digest_text(texts: list[str]) -> str:
    norm = [re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip() for text in texts]
    return "sha256:" + hashlib.sha256("\n\x1e\n".join(norm).encode("utf-8")).hexdigest()[:16]


def pr_files(cfg, ref: str, old: str, new: str):
    """Files changed between two PR heads in the local clone of the PR's repository; None when it cannot tell."""
    ref_match = re.match(r"([\w.-]+/[\w.-]+)#\d+", ref.strip())
    if not ref_match:
        return None
    want = ref_match.group(1).lower()
    for repo in cfg.get("repos.list") or []:
        if not isinstance(repo, dict) or not repo.get("name"):
            continue
        path = str(cfg.abs(str(repo.get("path") or repo["name"])))
        try:
            remotes = subprocess.run(["git", "-C", path, "remote", "-v"], capture_output=True, text=True, timeout=30)
            if not any(remote_slug(remote_line.split()[1]) == want for remote_line in remotes.stdout.splitlines() if len(remote_line.split()) >= 2):
                continue
            diff = subprocess.run(["git", "-C", path, "diff", "--name-only", old, new], capture_output=True, text=True,
                               timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return [file_name for file_name in diff.stdout.splitlines() if file_name.strip()] if diff.returncode == 0 else None
    return None


def rules_citing(note_text: str, ids: list[str]) -> dict[str, list[str]]:
    out = {i: [] for i in ids}
    for block in re.split(r"^(?=#### )", note_text, flags=re.M):
        match = re.match(r"#### (R-[\w-]+)", block)
        if not match:
            continue
        for i in ids:
            if re.search(rf"\b{re.escape(i)}\b", block):
                out[i].append(match.group(1))
    return out


def fresh(cfg, path: Path, current_path: str, note_path: str | None) -> tuple[list[str], dict]:
    text = _common.read_text(path, "context file")
    try:
        cur = json.loads(_common.read_text(current_path, "current observations"))
    except ValueError as error:
        raise _common.InputError(f"--current {current_path}: not valid JSON ({error})") from error
    header = HEADER.search(text)
    fetched = re.search(r"fetched:\s*(\S+)", text[header.start():] if header else "")
    fetched = fetched.group(1) if fetched else "the first read"
    items = items_of(sections(text).get("Items", ""))
    current_items, not_checked = cur.get("items") or {}, cur.get("not_checked") or {}
    probs, changes, known, unchecked = [], [], [], []
    changed_ids, files_changed = [], {}
    for item in items:
        fields, iid = item["f"], item["id"]
        status = (fields.get("status") or "").split()[0].lower() if fields.get("status") else ""
        if status not in ("complete", "truncated") or item["kind"] not in DIGEST_KINDS + ("pr",):
            continue
        if iid in not_checked:
            unchecked.append(f"{iid} not checked ({not_checked[iid]})")
            continue
        if iid not in current_items:
            probs.append(f"{iid}: not in the current observations and not in not_checked — every read item is checked")
            continue
        change = current_items[iid]
        accepted = (fields.get("accepted") or "").split("·")[0].strip().removeprefix("head").strip()
        if item["kind"] == "pr":
            sha_match = HEAD_SHA.search(fields.get("updated", ""))
            old, new = (sha_match.group(1) if sha_match else ""), str(change.get("head") or "").strip()
            if new and not SHA.fullmatch(new):           # it reaches `git diff`: `--output=<file>` would write a file
                probs.append(f"{iid}: the current `head` is not a commit id (hex, 7-40 characters)")
                continue
            if not new:
                probs.append(f"{iid}: the current observation has no `head`")
            elif old and not (old.startswith(new) or new.startswith(old)):
                if accepted and (accepted.startswith(new) or new.startswith(accepted)):
                    known.append(f"{iid} head {new[:7]} (known change, continuing on the snapshot)")
                else:
                    files = pr_files(cfg, item["ref"], old, new)
                    files_changed[iid] = files
                    note = f"{len(files)} files" if files is not None else "files: fetch the PR to list them"
                    changes.append(f"{iid} new commits {old[:7]} → {new[:7]} ({note})")
                    changed_ids.append(iid)
        else:
            sha_match = DIGEST.search(fields.get("digest", ""))
            old, new = (sha_match.group(0) if sha_match else ""), str(change.get("digest") or "").strip()
            if not new:
                probs.append(f"{iid}: the current observation has no `digest`")
            elif old and new != old:
                if accepted and accepted == new:
                    known.append(f"{iid} content (known change, continuing on the snapshot)")
                else:
                    changes.append(f"{iid} content changed")
                    changed_ids.append(iid)
            links_match = re.match(r"\d+", fields.get("links", "")) if item["kind"] != "design" else None
            if links_match and change.get("links") is not None and int(change["links"]) != int(links_match.group(0)):
                changes.append(f"{iid} links {links_match.group(0)} → {change['links']}")
                changed_ids.append(iid)
    for note in cur.get("new") or []:
        changes.append(f"new {note.get('kind', 'item')} {note.get('ref', '?')}")
    impact = {}
    if note_path:
        impact = rules_citing(_common.read_text(note_path, "note"), list(dict.fromkeys(changed_ids)))
        changes = [change + (f" (rules {', '.join(impact[change.split()[0]])})" if impact.get(change.split()[0]) else "")
                   for change in changes]
    parts = changes + known + unchecked
    line = "Context freshness: " + (" · ".join(parts) if parts else f"unchanged since {fetched}")
    return probs, {"changes": changes, "known": known, "not_checked": unchecked, "rules": impact,
                   "files": files_changed, "freshness_line": line, "checked": cur.get("checked"),
                   "phase": cur.get("phase")}


def env_values(names: list[str]) -> dict[str, str]:
    return {name: os.environ[name] for name in names if os.environ.get(name)}


def check_secrets(cfg, extra: list[str]) -> tuple[list[str], dict]:
    probs: list[str] = []
    names = [str(env_name) for env_name in (cfg.get("context.secret_env") or [])]
    missing = [var_name for var_name in names if not os.environ.get(var_name)]
    for var_name in missing:
        probs.append(f"environment variable {var_name} is not set (context.secret_env); set it in your shell or in a "
                     f"gitignored env file — never in the config or .mcp.json")
    values = env_values(names)
    files: list[Path] = []
    mcp = cfg.root / ".mcp.json"
    if mcp.is_file():
        files.append(mcp)
    if cfg.file:
        files.append(Path(cfg.file))
    for key in ("context.file", "tracker.write_log"):
        try:
            folder = cfg.base_dir(key)
            if folder.is_dir():
                files += sorted(path for path in folder.rglob("*.md") if not path.name.startswith("_") and path not in files)
        except _config.ConfigError:
            pass
    runs = cfg.path("qa.runs")
    if runs.is_dir():
        files += sorted(runs.glob("*.md"))
    files += [Path(extra_path) for extra_path in extra]
    scanned = 0
    for path in files:
        if not path.is_file():
            raise _common.InputError(f"--file {path} does not exist")
        scanned += 1
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = cfg.rel(path)
        for line_no, line in enumerate(text.splitlines(), 1):
            for name, val in values.items():
                if len(val) >= 8 and val in line:
                    probs.append(f"{rel}:{line_no}: the value of {name} is written here literally — replace it with ${{{name}}}")
            if TOKEN.search(line):
                probs.append(f"{rel}:{line_no}: token-shaped text (the value is not printed) — move it to an environment variable")
        if path.name == ".mcp.json":
            try:
                servers = (json.loads(text) or {}).get("mcpServers") or {}
            except ValueError:
                probs.append(f"{rel}: not valid JSON")
                servers = {}
            for sname, server in servers.items():
                hdrs = (server or {}).get("headers") or {}
                for header, value in hdrs.items():
                    if header.lower() in ("authorization", "x-api-key", "api-key") and "${" not in str(value):
                        probs.append(f"{rel}: server `{sname}` header {header} is a literal value — use a ${{VAR}} reference")
                for var, value in ((server or {}).get("env") or {}).items():
                    if re.search(r"token|secret|key|pat|password", var, re.I) and value and "${" not in str(value):
                        probs.append(f"{rel}: server `{sname}` env {var} is a literal value — use a ${{VAR}} reference")
    return probs, {"env_names": names, "env_missing": missing, "files_scanned": scanned}
