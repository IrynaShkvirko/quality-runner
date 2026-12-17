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
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(body)
        chunk = body[h.end():end]
        fields = {}
        for m in FIELD.finditer(chunk):
            fields.setdefault(m.group(1).strip().lower(), m.group(2).strip())
        # `- **Updated:** x · **Fetched:** y` keeps the second field on the same line
        for m in re.finditer(r"\*\*([A-Za-z ]+):\*\*\s*([^·\n]*)", chunk):
            fields.setdefault(m.group(1).strip().lower(), m.group(2).strip())
        quote = "\n".join(l[1:].strip() for l in chunk.splitlines() if l.startswith(">"))
        out.append({"id": h.group(1), "kind": h.group(2), "ref": h.group(3), "f": fields, "quote": quote})
    return out


def jira_read(cfg) -> str:
    v = str(cfg.get("context.jira.read") or "none").strip()
    if v == "tracker":
        v = str(cfg.get("tracker.read") or "none").strip()
    return v or "none"


def names_in(line: str, names: list[str]) -> list[str]:
    """Configured names not mentioned as `name:` in a `**Fields:**` / `**Parts:**` line (case-blind)."""
    low = line.lower()
    return [n for n in names if not re.search(r"(?:^|[·,;])\s*" + re.escape(n.lower()) + r"\s*:", low)]


def check_file(cfg, path: Path) -> tuple[list[str], dict]:
    text = _common.read_text(path, "context file")
    probs: list[str] = []
    sec = sections(text)

    hm = HEADER.search(text)
    if not hm:
        probs.append("no header line `> feature: … · fetched: … · store: …`")
    store = hm.group(1) if hm else str(cfg.get("context.store") or "excerpt")
    want_store = str(cfg.get("context.store") or "excerpt")
    if hm and store != want_store:
        probs.append(f"header says store: {store}, the config says context.store = {want_store}")
    head_line = text[hm.start():text.find("\n", hm.start())] if hm else ""
    entry = ENTRY_PR.search(head_line)
    nt = NO_TICKET.search(head_line)
    no_ticket = None
    if nt:
        no_ticket = nt.group(1).strip().strip("()").strip()
        if not no_ticket:
            probs.append("header `ticket: none` without the reason in brackets (e.g. `ticket: none (human confirmed)`)")

    # connections
    conns, conn_detail = {}, {}
    if "Connections" not in sec:
        probs.append("no `## Connections` section")
    else:
        for r in table_rows(sec["Connections"]):
            if len(r) < 2:
                continue
            src, st = r[0].lower(), r[1].lower()
            detail = r[2] if len(r) > 2 else ""
            conns[src] = st
            if st not in CONN_STATUSES:
                probs.append(f"Connections: {src}: status `{r[1]}` is not one of {', '.join(CONN_STATUSES)}")
            elif st in ("failed", "not-configured") and "fallback:" not in detail.lower():
                probs.append(f"Connections: {src} {st} without a `fallback:` (human / none) and what it means for the "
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
    fields_cfg = [str(x.get("name")) for x in (cfg.get("context.jira.fields") or []) if isinstance(x, dict) and x.get("name")]
    parts_cfg = [str(x) for x in (cfg.get("context.github.parts") or [])]
    depth_limit = int(cfg.get("context.link_depth", 1) or 0)
    max_chars = int(cfg.get("context.excerpt_chars", 1500) or 0)
    counts = {s: 0 for s in STATUSES}
    for it in items:
        iid, f = it["id"], it["f"]
        if iid in ids:
            probs.append(f"{iid}: the id is used twice")
        ids[iid] = it
        if it["kind"] not in KINDS:
            probs.append(f"{iid}: kind `{it['kind']}` is not one of {', '.join(KINDS)}")
        if not f.get("source"):
            probs.append(f"{iid}: no **Source:**")
        st = (f.get("status") or "").split()[0].lower() if f.get("status") else ""
        if st not in STATUSES:
            probs.append(f"{iid}: **Status:** `{f.get('status', '')}` is not one of {', '.join(STATUSES)}")
            continue
        counts[st] += 1
        need = {"truncated": "truncated", "not-accessible": "error", "skipped": "reason"}.get(st)
        if need and not f.get(need):
            probs.append(f"{iid}: status {st} without **{need.capitalize()}:** (say exactly what is missing and why)")
        if st in ("complete", "truncated"):
            if not f.get("updated"):
                probs.append(f"{iid}: no **Updated:** (the source's last-update time; C4 freshness compares it)")
            if it["kind"] in DIGEST_KINDS and not DIGEST.search(f.get("digest", "")):
                probs.append(f"{iid}: no **Digest:** sha256:… (check-context.py digest over its "
                             f"{'texts and states' if it['kind'] == 'design' else 'fields and comments'}; the freshness "
                             f"check compares it)")
            if it["kind"] == "design" and not f.get("design"):
                probs.append(f"{iid}: no **Design:** line (texts: N · states: … · components: N)")
            if it["kind"] in ISSUE_KINDS:
                if not f.get("fields"):
                    probs.append(f"{iid}: no **Fields:** line (configured: {', '.join(fields_cfg)})")
                else:
                    miss = names_in(f["fields"], fields_cfg)
                    if miss:
                        probs.append(f"{iid}: **Fields:** does not account for {', '.join(miss)} (read / empty / missing / N of M)")
            if it["kind"] == "pr":
                if not HEAD_SHA.search(f.get("updated", "")):
                    probs.append(f"{iid}: **Updated:** of a pull request needs `head <sha>` (the head commit read)")
                if not f.get("parts"):
                    probs.append(f"{iid}: no **Parts:** line (configured: {', '.join(parts_cfg)})")
                else:
                    miss = names_in(f["parts"], parts_cfg)
                    if miss:
                        probs.append(f"{iid}: **Parts:** does not account for {', '.join(miss)}")
        if store == "links" and it["quote"]:
            probs.append(f"{iid}: store = links keeps no quoted text")
        if store == "excerpt" and max_chars and len(it["quote"]) > max_chars:
            probs.append(f"{iid}: excerpt {len(it['quote'])} characters > context.excerpt_chars = {max_chars}")
    if entry and not any(it["kind"] == "pr" and it["ref"].strip() == entry.group(1) for it in items):
        probs.append(f"the run started from {entry.group(1)} (header `entry: pr`), but no `pr` item has that ref")
    max_frames = int(cfg.get("context.figma.max_frames", 10) or 0)
    read_designs = [it for it in items if it["kind"] == "design" and (it["f"].get("status") or "").split()[:1] in (["complete"], ["truncated"])]
    if max_frames and len(read_designs) > max_frames:
        probs.append(f"{len(read_designs)} designs read > context.figma.max_frames = {max_frames}: mark the rest skipped")
    max_items = int(cfg.get("context.max_items", 60) or 0)
    if max_items and len(items) > max_items:
        probs.append(f"{len(items)} items > context.max_items = {max_items}: mark the rest skipped with the reason")

    # freshness log (written from Phase 2 on)
    for r in table_rows(sec.get("Freshness", "")):
        if len(r) < 4:
            probs.append(f"Freshness: row `{' | '.join(r)}` needs 4 cells: Checked | Phase | Result | Decision")
        elif (r[3].split() or [""])[0] not in DECISIONS:
            probs.append(f"Freshness: decision `{r[3]}` is not one of {', '.join(DECISIONS)}")

    # links
    if "Links" not in sec:
        probs.append("no `## Links` section (write `| From | Link | Relation | Item |` even when it is empty)")
    rows = table_rows(sec.get("Links", ""))
    from_count: dict[str, int] = {}
    link_gaps: list[str] = []
    for r in rows:
        if len(r) < 4:
            probs.append(f"Links: row `{' | '.join(r)}` needs 4 cells: From | Link | Relation | Item")
            continue
        frm, link, item = r[0], r[1], r[3]
        if not r[2].lower().startswith("design"):        # design links found in text are not the source's links
            from_count[frm] = from_count.get(frm, 0) + 1
        il = item.lower()
        if re.fullmatch(r"CTX-\d+", item):
            if item not in ids:
                probs.append(f"Links: {link} points to {item}, which is not an item")
        elif not (il.startswith("skipped:") and il[8:].strip()) and not (il.startswith("not-accessible:") and il[15:].strip()):
            probs.append(f"Links: {link} has no item and no stated reason (`CTX-n`, `skipped: …` or `not-accessible: …`)")
        else:
            word, _, why = item.partition(":")
            link_gaps.append(f"{link} {word.strip().lower()} (linked from {frm} as \"{r[2] or 'link'}\": {why.strip()})")
    for it in items:
        st = (it["f"].get("status") or "").split()[0].lower() if it["f"].get("status") else ""
        if it["kind"] not in ISSUE_KINDS or st not in ("complete", "truncated"):
            continue
        try:
            depth = int(re.match(r"\d+", it["f"].get("depth", "")).group(0))
        except AttributeError:
            probs.append(f"{it['id']}: no **Depth:** (0 for the ticket)")
            continue
        if depth >= depth_limit:
            continue
        m = re.match(r"\d+", it["f"].get("links", ""))
        if not m:
            probs.append(f"{it['id']}: no **Links:** N (the number of links the source reports for {it['ref']})")
            continue
        got = from_count.get(it["ref"], 0)
        if got != int(m.group(0)):
            probs.append(f"{it['id']}: the source reports {m.group(0)} link(s) for {it['ref']}, the Links table has {got} row(s) from it")

    # no secrets, no code
    for n, line in enumerate(text.splitlines(), 1):
        if TOKEN.search(line):
            probs.append(f"line {n}: token-shaped text — remove it (the value is not printed here)")
    if DIFF_HUNK.search(text):
        probs.append("a diff hunk (`@@ -a,b +c,d @@`) is in the file: record the diff as a file list, never as code "
                     "(the Phase 2 skeptic reads this file)")

    gaps = []
    if no_ticket is not None:
        gaps.append(f"no ticket ({no_ticket or 'no reason given'}): Phase 2 has no source outside the code — rules from "
                    "the PR text and the code stay code-only")
    gaps += [f"{s} {conns[s]} ({conn_detail.get(s) or 'no detail'})" for s in SOURCES if conns.get(s) and conns[s] != "connected"]
    for it in items:
        st = (it["f"].get("status") or "").split()[0].lower() if it["f"].get("status") else ""
        if st and st != "complete":
            why = it["f"].get({"truncated": "truncated", "not-accessible": "error", "skipped": "reason"}.get(st, ""), "")
            gaps.append(f"{it['id']} {st} ({it['kind']} {it['ref']}: {why or 'no reason given'})")
    gaps += link_gaps
    summary = {"items": len(items), **{k.replace("-", "_"): v for k, v in counts.items()},
               "connections": conns, "links": len(rows), "gaps": gaps, "gaps_line": gaps_line(gaps)}
    return probs, summary


def gaps_line(gaps: list[str]) -> str:
    """The one line the Phase 1 gate report and note §5 carry verbatim."""
    return "Context gaps: " + (" · ".join(gaps) if gaps else "none")


def digest_text(texts: list[str]) -> str:
    norm = [re.sub(r"\s+", " ", unicodedata.normalize("NFC", t)).strip() for t in texts]
    return "sha256:" + hashlib.sha256("\n\x1e\n".join(norm).encode("utf-8")).hexdigest()[:16]


def pr_files(cfg, ref: str, old: str, new: str):
    """Files changed between two PR heads in the local clone of the PR's repository; None when it cannot tell."""
    m = re.match(r"([\w.-]+/[\w.-]+)#\d+", ref.strip())
    if not m:
        return None
    want = m.group(1).lower()
    for r in cfg.get("repos.list") or []:
        if not isinstance(r, dict) or not r.get("name"):
            continue
        path = str(cfg.abs(str(r.get("path") or r["name"])))
        try:
            rv = subprocess.run(["git", "-C", path, "remote", "-v"], capture_output=True, text=True, timeout=30)
            if not any(remote_slug(ln.split()[1]) == want for ln in rv.stdout.splitlines() if len(ln.split()) >= 2):
                continue
            d = subprocess.run(["git", "-C", path, "diff", "--name-only", old, new], capture_output=True, text=True,
                               timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return [x for x in d.stdout.splitlines() if x.strip()] if d.returncode == 0 else None
    return None


def rules_citing(note_text: str, ids: list[str]) -> dict[str, list[str]]:
    out = {i: [] for i in ids}
    for block in re.split(r"^(?=#### )", note_text, flags=re.M):
        m = re.match(r"#### (R-[\w-]+)", block)
        if not m:
            continue
        for i in ids:
            if re.search(rf"\b{re.escape(i)}\b", block):
                out[i].append(m.group(1))
    return out


def fresh(cfg, path: Path, current_path: str, note_path: str | None) -> tuple[list[str], dict]:
    text = _common.read_text(path, "context file")
    try:
        cur = json.loads(_common.read_text(current_path, "current observations"))
    except ValueError as e:
        raise _common.InputError(f"--current {current_path}: not valid JSON ({e})") from e
    hm = HEADER.search(text)
    fetched = re.search(r"fetched:\s*(\S+)", text[hm.start():] if hm else "")
    fetched = fetched.group(1) if fetched else "the first read"
    items = items_of(sections(text).get("Items", ""))
    ci, nc = cur.get("items") or {}, cur.get("not_checked") or {}
    probs, changes, known, unchecked = [], [], [], []
    changed_ids, files_changed = [], {}
    for it in items:
        f, iid = it["f"], it["id"]
        st = (f.get("status") or "").split()[0].lower() if f.get("status") else ""
        if st not in ("complete", "truncated") or it["kind"] not in DIGEST_KINDS + ("pr",):
            continue
        if iid in nc:
            unchecked.append(f"{iid} not checked ({nc[iid]})")
            continue
        if iid not in ci:
            probs.append(f"{iid}: not in the current observations and not in not_checked — every read item is checked")
            continue
        c = ci[iid]
        accepted = (f.get("accepted") or "").split("·")[0].strip().removeprefix("head").strip()
        if it["kind"] == "pr":
            m = HEAD_SHA.search(f.get("updated", ""))
            old, new = (m.group(1) if m else ""), str(c.get("head") or "").strip()
            if new and not SHA.fullmatch(new):           # it reaches `git diff`: `--output=<file>` would write a file
                probs.append(f"{iid}: the current `head` is not a commit id (hex, 7-40 characters)")
                continue
            if not new:
                probs.append(f"{iid}: the current observation has no `head`")
            elif old and not (old.startswith(new) or new.startswith(old)):
                if accepted and (accepted.startswith(new) or new.startswith(accepted)):
                    known.append(f"{iid} head {new[:7]} (known change, continuing on the snapshot)")
                else:
                    files = pr_files(cfg, it["ref"], old, new)
                    files_changed[iid] = files
                    n = f"{len(files)} files" if files is not None else "files: fetch the PR to list them"
                    changes.append(f"{iid} new commits {old[:7]} → {new[:7]} ({n})")
                    changed_ids.append(iid)
        else:
            m = DIGEST.search(f.get("digest", ""))
            old, new = (m.group(0) if m else ""), str(c.get("digest") or "").strip()
            if not new:
                probs.append(f"{iid}: the current observation has no `digest`")
            elif old and new != old:
                if accepted and accepted == new:
                    known.append(f"{iid} content (known change, continuing on the snapshot)")
                else:
                    changes.append(f"{iid} content changed")
                    changed_ids.append(iid)
            lm = re.match(r"\d+", f.get("links", "")) if it["kind"] != "design" else None
            if lm and c.get("links") is not None and int(c["links"]) != int(lm.group(0)):
                changes.append(f"{iid} links {lm.group(0)} → {c['links']}")
                changed_ids.append(iid)
    for n in cur.get("new") or []:
        changes.append(f"new {n.get('kind', 'item')} {n.get('ref', '?')}")
    impact = {}
    if note_path:
        impact = rules_citing(_common.read_text(note_path, "note"), list(dict.fromkeys(changed_ids)))
        changes = [c + (f" (rules {', '.join(impact[c.split()[0]])})" if impact.get(c.split()[0]) else "")
                   for c in changes]
    parts = changes + known + unchecked
    line = "Context freshness: " + (" · ".join(parts) if parts else f"unchanged since {fetched}")
    return probs, {"changes": changes, "known": known, "not_checked": unchecked, "rules": impact,
                   "files": files_changed, "freshness_line": line, "checked": cur.get("checked"),
                   "phase": cur.get("phase")}


def env_values(names: list[str]) -> dict[str, str]:
    return {n: os.environ[n] for n in names if os.environ.get(n)}


def check_secrets(cfg, extra: list[str]) -> tuple[list[str], dict]:
    probs: list[str] = []
    names = [str(x) for x in (cfg.get("context.secret_env") or [])]
    missing = [n for n in names if not os.environ.get(n)]
    for n in missing:
        probs.append(f"environment variable {n} is not set (context.secret_env); set it in your shell or in a "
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
            d = cfg.base_dir(key)
            if d.is_dir():
                files += sorted(p for p in d.rglob("*.md") if not p.name.startswith("_") and p not in files)
        except _config.ConfigError:
            pass
    runs = cfg.path("qa.runs")
    if runs.is_dir():
        files += sorted(runs.glob("*.md"))
    files += [Path(x) for x in extra]
    scanned = 0
    for p in files:
        if not p.is_file():
            raise _common.InputError(f"--file {p} does not exist")
        scanned += 1
        text = p.read_text(encoding="utf-8", errors="replace")
        rel = cfg.rel(p)
        for n, line in enumerate(text.splitlines(), 1):
            for name, val in values.items():
                if len(val) >= 8 and val in line:
                    probs.append(f"{rel}:{n}: the value of {name} is written here literally — replace it with ${{{name}}}")
            if TOKEN.search(line):
                probs.append(f"{rel}:{n}: token-shaped text (the value is not printed) — move it to an environment variable")
        if p.name == ".mcp.json":
            try:
                servers = (json.loads(text) or {}).get("mcpServers") or {}
            except ValueError:
                probs.append(f"{rel}: not valid JSON")
                servers = {}
            for sname, s in servers.items():
                hdrs = (s or {}).get("headers") or {}
                for h, v in hdrs.items():
                    if h.lower() in ("authorization", "x-api-key", "api-key") and "${" not in str(v):
                        probs.append(f"{rel}: server `{sname}` header {h} is a literal value — use a ${{VAR}} reference")
                for k, v in ((s or {}).get("env") or {}).items():
                    if re.search(r"token|secret|key|pat|password", k, re.I) and v and "${" not in str(v):
                        probs.append(f"{rel}: server `{sname}` env {k} is a literal value — use a ${{VAR}} reference")
    return probs, {"env_names": names, "env_missing": missing, "files_scanned": scanned}
