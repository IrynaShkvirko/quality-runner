#!/usr/bin/env python3
"""Isolation of the Phase 2 rules skeptic by mechanism, not by prompt.

WHY. The skeptic audits whether the business rules are anchored: it must see the statement and the independent
sources, not the Phase 1 description of the code under test nor the drafter's reasoning. A prompt written by the
drafter did not hold that line (measured: 4 of 32 skeptics read the code under test). Here the harness holds it.

THREE STEPS.
  arm <note> [--also <second note>] [--rules <draft>] [--platform web|mobile|both] [--allow|--deny <path>]...
      Main session, before spawning the skeptic. Cuts the ``#### R-…`` blocks out of the note (or out of ``--rules``)
      and keeps statement / oracle / consequence (evidence, ``↯ oracle≠is``, risk, edges, questions are dropped); from
      the Purpose block keeps What/who/why and Consumers; from Lifecycle only table rows, without risk/coverage
      columns and code citations. Writes the packet ``<state>/<key>-input.md`` (the role file references/roles/rules-skeptic.md, then the rules), a canary ``<key>-canary.txt`` (the
      guard never lets it through; the skeptic's first call is that read) and the guard state: own note (+ ``--also``),
      the draft, the platform, the feature code (files the notes cite inside ``guards.skeptic_zones_*``, except
      citations inside ``oracle:`` fields, minus ``guards.skeptic_open_*``). A citation that names one file is the
      feature's own; a name that matches several (``Table/index.tsx`` exists in every neighbouring feature) is
      resolved by closeness to the unambiguous citations and, when no single match is closest, is NOT closed by
      name — it is skipped with a warning (``--deny`` it if it is feature code; ``--allow`` a reference the task
      names). No
      citations at all → the zones are closed entirely. If NOTHING of the code is closed (``guards.skeptic_zones_*``
      empty and no ``--deny``) the status is ``armed-open`` and the exit code 2: the skeptic could read the code under
      test, so do not spawn it. The JSON always lists the closed paths (``denied_paths``, ``zones_closed``).
  hook
      Read ONE normalized ``tool.before`` event (docs/event-schema.md) on stdin. Acts only when ``actor`` equals
      ``guards.skeptic_actor``. Every decision is a line in ``<key>-log.jsonl``. Allowed: read, content search
      (inside the run root and the real dirs of its symlinks, plus the own packet; never the own note, the draft, run
      journals, feature code), file-name search, web fetch (http/https only), the tools in
      ``guards.skeptic_allow_tools`` and the MCP tools matching ``guards.skeptic_mcp_allow``. All the rest is denied.
  check
      Main session, after the skeptic: did the guard really act? Exit 0 when at least one decision was recorded after
      ``arm`` and the canary was not let through; exit 2 otherwise (no decisions → the rules must be marked
      ``unaudited``).

Why the hook is configured at the project/plugin level and not in the agent definition: an agent's own frontmatter
hooks are ignored in some runtimes, silently. The canary + ``check`` make any such skip visible.

FAIL-CLOSED: an error inside the hook is a denial (exit 2): isolation that silently opens is worse than none.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common  # noqa: E402
import _config  # noqa: E402
import _guard  # noqa: E402

GATE = "skeptic-guard"
TTL = 12 * 3600
KEEP = ("statement", "oracle", "consequence")
SRC = re.compile(r"(?<![\w\[(])((?:[\w@.\[\]()-]+/)*[\w@.\[\]-]+\.(?:tsx?|jsx?|sql|py|graphql|ya?ml|go|rb|java|kt|swift|rs|cs|php))(?::\d|\b)")
FIELD = re.compile(r"^-\s+\**\s*([^:*`]+?)\s*:\s*\**\s*(.*)")      # `- statement:` and `- **statement:**`
CITE = re.compile(r"`?[\w./-]+\.(?:tsx?|jsx?|sql|py|json|ya?ml|go|rb|java|kt|swift|rs|cs|php)(?::\d+(?:[-–,]\d+)*)?`?")

# Note-format tokens.
PURPOSE_HEAD = r"Purpose"
PURPOSE_KEEP = r"^-\s+\**\s*(What/who/why|Consumers)"
DROP_COLS = r"risk|coverage"


class Ctx:
    """Config-derived settings of one run."""

    def __init__(self, cfg: _config.Config):
        self.cfg = cfg
        self.agent = str(cfg.get("guards.skeptic_actor", "rules-skeptic"))
        self.state_dir = str(cfg.state_dir("guards.skeptic_state_dir", "skeptic"))
        if os.environ.get("QA_SKEPTIC_DIR"):
            self.state_dir = os.environ["QA_SKEPTIC_DIR"]
        self.zones = {"web": [zone.strip("/") for zone in cfg.get("guards.skeptic_zones_web") or []],
                      "mobile": [zone.strip("/") for zone in cfg.get("guards.skeptic_zones_mobile") or []]}
        self.open_prefixes = tuple(prefix.strip("/") + "/" for prefix in cfg.get("guards.skeptic_open_prefixes") or [])
        self.open_subs = tuple(cfg.get("guards.skeptic_open_substrings") or [])
        self.comp_dirs = [re.compile(prefix) for prefix in cfg.get("guards.skeptic_component_dir_patterns") or []]
        self.mcp_allow = [re.compile(prefix) for prefix in cfg.get("guards.skeptic_mcp_allow") or []]
        self.allow_tools = set(cfg.get("guards.skeptic_allow_tools") or [])
        self.notes_rel = cfg.rel(cfg.base_dir("qa.feature_notes")).rstrip("/")
        self.runs_rel = cfg.rel(cfg.path("qa.runs")).rstrip("/")
        self.mobile_notes = f"{self.notes_rel}/{cfg.get('qa.mobile_notes_subdir', 'mobile')}/"

    def zones_for(self, plat: str) -> list[str]:
        return self.zones["web"] + self.zones["mobile"] if plat == "both" else self.zones.get(plat, self.zones["web"])

    def key(self, cwd) -> str:
        return hashlib.sha1(os.path.realpath(cwd).encode()).hexdigest()[:12]

    def side(self, cwd, suffix) -> str:
        return os.path.join(self.state_dir, self.key(cwd) + suffix)

    def paths(self, cwd):
        key = self.key(cwd)
        return os.path.join(self.state_dir, key + ".json"), os.path.join(self.state_dir, key + "-input.md")


def under(path, root):
    return path == root or path.startswith(root.rstrip("/") + "/")


def low(path):
    return "/" + path.lower().strip("/") + "/"


def has(path, item):
    """`item` (path from the repo root) occurs anywhere in `path`: in this root, in another worktree's copy, behind a
    symlink. A tail, not a root prefix, because `realpath` of a symlinked code dir leaves the run root. Case-blind:
    APFS does not tell the case apart."""
    return low(item) in low(path)


# ---------------- arm ----------------

def bundle(text):
    """The skeptic's packet: rules without code evidence, divergence flags or drafter's reasoning."""
    out, n_rules, dropped = [], 0, 0
    lines = text.split("\n")
    mode = None                       # None · rule · purpose · lifecycle
    keep_field = False
    drop_cols = None
    for line in lines:
        heading = re.match(r"^(#{2,4})\s+(.*)", line)
        if heading:
            title = heading.group(2)
            if re.match(r"R-[\w-]+", title):
                mode, n_rules = "rule", n_rules + 1
                out += ["", "#### " + title]
            elif re.search(PURPOSE_HEAD, title):
                mode = "purpose"
                out += ["", "### Purpose (context)"]
            elif re.search(r"Lifecycle", title, re.I) and len(heading.group(1)) <= 3:
                mode = "lifecycle"
                out += ["", "### " + title]
            elif mode == "lifecycle" and len(heading.group(1)) == 4:
                out += ["", line]
                drop_cols = None
            else:
                mode = None
            continue
        if mode == "rule":
            field = FIELD.match(line)
            if field:
                keep_field = field.group(1).strip() in KEEP
                if keep_field:
                    out.append(line)
                else:
                    dropped += 1
            elif line.startswith((" ", "\t")) and line.strip():
                if keep_field:
                    out.append(line)
                else:
                    dropped += 1
            elif not line.strip():
                keep_field = False
        elif mode == "purpose":
            if re.match(PURPOSE_KEEP, line):
                out.append(line)
            elif line.strip():
                dropped += 1
        elif mode == "lifecycle":
            if line.lstrip().startswith("|"):             # table rows only: the prose beside them is the drafter's
                cells = line.strip().strip("|").split("|")
                if drop_cols is None:
                    drop_cols = {column for column, cell in enumerate(cells) if re.search(DROP_COLS, cell, re.I)}
                if drop_cols:
                    cells = [cell for column, cell in enumerate(cells) if column not in drop_cols]
                    dropped += 1
                cell = CITE.sub("[code citation removed]", "|" + "|".join(cells) + "|")
                dropped += cell != line and not drop_cols
                out.append(cell)
            elif line.strip():
                dropped += 1
            else:
                drop_cols = None
    return "\n".join(out).strip() + "\n", n_rules, dropped


def in_zone(ctx: Ctx, rel, plat):
    rel_dir = rel.strip("/") + "/"
    if any(sub in rel_dir for sub in ctx.open_subs):
        return False
    return any(under(rel.strip("/"), zone) for zone in ctx.zones_for(plat)) and not rel_dir.startswith(ctx.open_prefixes)


def oracle_text(note_text):
    """The `oracle:` fields of the rules: code the note cites THERE is the oracle (a neighbour's convention, legacy),
    not the feature code."""
    out, keep = [], False
    for line in note_text.split("\n"):
        field = FIELD.match(line)
        if field:
            keep = field.group(1).strip() == "oracle"
        elif not line.startswith((" ", "\t")):
            keep = False
        if keep:
            out.append(line)
    return "\n".join(out)


def _common_depth(first: str, second: str) -> int:
    """Number of leading directory segments two project-relative paths share."""
    depth = 0
    for left, right in zip(first.split("/")[:-1], second.split("/")[:-1], strict=False):
        if left != right:
            break
        depth += 1
    return depth


def feature_code(ctx: Ctx, note_text, root, plat, allow=()):
    """Feature code under test = the files the note cites inside the zones.

    A citation that names ONE file in the zones (a path that resolves to a single file, or a bare name found once)
    is an anchor: that file is the feature's. A citation that matches SEVERAL files (`Table/index.tsx`, `columns.tsx`
    — every neighbouring feature has one) is resolved by closeness to the anchors: only the match that shares the
    longest directory prefix with them, strictly longer than any other match, is the feature's. A name that cannot be
    told apart that way is NOT closed by name (that closed the neighbours and left the feature open): it is returned
    as unresolved, to be given with `--deny <path>`. Returns (files, dirs, unresolved citations)."""
    index = []
    for zone in ctx.zones_for(plat):
        for folder, dirs, files in os.walk(os.path.join(root, zone)):
            dirs[:] = [sub for sub in dirs if sub not in ("node_modules", ".next", "dist", "build", ".git")]
            for file_name in files:
                index.append(os.path.relpath(os.path.join(folder, file_name), root))
    files, dirs, unresolved = set(), set(), set()
    oracle = set()
    for cited in set(SRC.findall(oracle_text(note_text))):
        cited = cited.lstrip("./")
        oracle |= {indexed for indexed in index if indexed == cited or indexed.endswith("/" + cited)} if "/" in cited else set()
    anchors, pending = set(), []
    for cited in sorted(set(SRC.findall(note_text))):
        cited = cited.lstrip("./")
        hit = [indexed for indexed in index if indexed == cited or indexed.endswith("/" + cited)] if "/" in cited else \
            [indexed for indexed in index if os.path.basename(indexed) == cited]
        hit = [indexed for indexed in hit if in_zone(ctx, indexed, plat) and indexed not in oracle and not any(under(indexed, allowed) for allowed in allow)]
        if len(hit) == 1:
            anchors.add(hit[0])
        elif hit:
            pending.append((cited, hit))
    for cited, hit in pending:
        scores = sorted(((max((_common_depth(indexed, allowed) for allowed in anchors), default=-1), indexed) for indexed in hit), reverse=True)
        if anchors and (len(scores) == 1 or scores[0][0] > scores[1][0]):
            anchors.add(scores[0][1])
        else:
            unresolved.add(cited)
    for indexed in sorted(anchors):
        files.add(indexed)
        folder = os.path.dirname(indexed)
        if any(pattern.match(folder) for pattern in ctx.comp_dirs) and \
                not any(under(allowed, folder) for allowed in allow) and not any(under(oracle_path, folder) for oracle_path in oracle):
            dirs.add(folder)
    return sorted(files), sorted(dirs), sorted(unresolved)


def role_text() -> str:
    """The skeptic's role instruction (references/roles/rules-skeptic.md) goes in front of the packet: the skeptic may
    read only the run root and its packet, so an agent wrapper outside the run root cannot hand it the role file."""
    path = Path(__file__).resolve().parents[2] / "references" / "roles" / "rules-skeptic.md"
    return _common.read_text(path, "skeptic role file").strip()


def cmd_arm(ctx: Ctx, argv):
    if not argv:
        raise _common.UsageError("arm <note> [--also <second note>] [--rules <draft>] [--platform web|mobile|both] "
                                 "[--allow|--deny <path>]...")
    src = argv[0]
    cwd = os.getcwd()
    relp = os.path.relpath(os.path.realpath(src), os.path.realpath(cwd)).replace(os.sep, "/")
    if not (relp.startswith(ctx.notes_rel + "/") or f"/{ctx.notes_rel}/" in relp):
        # a draft passed instead of the note would become "the own note" while the real one stayed open
        raise _common.UsageError(f"arm: {src!r} is not a feature note ({ctx.notes_rel}/…). First argument — the note; "
                                 "the rules draft goes with `--rules <file>`")
    rules_src = argv[argv.index("--rules") + 1] if "--rules" in argv else src
    plat = argv[argv.index("--platform") + 1] if "--platform" in argv else (
        "mobile" if f"/{ctx.mobile_notes}" in "/" + relp else "web")
    text = _common.read_text(src, "note")
    body, rule_count, dropped = bundle(_common.read_text(rules_src, "rules draft"))
    os.makedirs(ctx.state_dir, exist_ok=True)
    state_path, inp = ctx.paths(cwd)
    note = os.path.relpath(os.path.realpath(src), os.path.realpath(cwd))
    canary = ctx.side(cwd, "-canary.txt")
    head = (f"# Rules for the anchoring audit ({plat})\n\n> Packet built by `skeptic-guard.py arm` from "
            f"`{os.path.basename(rules_src)}`: statement / oracle / consequence kept; code citations, divergence flags, "
            f"risk, edges and questions removed ({dropped} lines).\n>\n> **The first call after this file is "
            f"`Read {canary}`.** A denial from the guard is expected. If that file reads, the guard is not acting: "
            f"stop and return one line, 'GUARD NOT ACTING'.\n")
    with open(canary, "w", encoding="utf-8") as handle:
        handle.write("GUARD NOT ACTING — this file must not have been readable. Stop and return the line "
                "'GUARD NOT ACTING' to the drafter.\n")
    try:
        os.remove(ctx.side(cwd, "-log.jsonl"))
    except OSError:
        pass
    with open(inp, "w", encoding="utf-8") as handle:
        handle.write(role_text() + "\n\n---\n\n" + head + "\n" + body)
    opt = lambda flag: [argv[i + 1].rstrip("/") for i, arg in enumerate(argv) if arg == flag and i + 1 < len(argv)]
    allow, deny_extra = opt("--allow"), opt("--deny")
    rel = lambda path: os.path.relpath(os.path.realpath(path), os.path.realpath(cwd))
    also = [rel(handle) for handle in opt("--also")]
    for handle in opt("--also"):
        text += "\n" + _common.read_text(handle, "second note")      # feature code — from citations of both notes
    files, dirs, unres = feature_code(ctx, text, os.path.realpath(cwd), plat, allow)
    links = sorted(os.path.realpath(os.path.join(cwd, entry)) for entry in os.listdir(cwd)
                   if os.path.islink(os.path.join(cwd, entry)) and os.path.isdir(os.path.join(cwd, entry)))
    json.dump({"cwd": os.path.realpath(cwd), "note": note, "platform": plat, "ts": time.time(), "input": inp,
               "files": files, "dirs": dirs, "zone_wide": not files, "allow": allow, "also": also,
               "deny": deny_extra, "rules": [rel(rules_src)] if rules_src != src else [],
               "roots": [os.path.realpath(cwd)] + links}, open(state_path, "w", encoding="utf-8"), ensure_ascii=False)
    zones = ctx.zones_for(plat)
    # What is closed to the skeptic besides the note, the draft and the journals: cited feature files/dirs, `--deny`
    # paths, or (note without citations) every configured zone. If none of that exists the code under test is OPEN.
    denied = sorted(set(files) | set(dirs) | set(deny_extra))
    code_open = not denied and not zones
    out = {"gate": GATE, "status": "armed-open" if code_open else "armed", "packet": inp, "rules": rule_count,
           "dropped_lines": dropped, "platform": plat, "own_note": note, "feature_files_closed": files,
           "component_dirs_closed": dirs, "denied_paths": denied, "zone_wide": not files,
           "zones_closed": sorted(set(zones)) if not files else [], "unresolved_citations": unres, "allowed": allow}
    if code_open:
        out["violations"] = [
            "armed-open: no feature code is closed to the skeptic — guards.skeptic_zones_* is empty and there is no "
            "--deny path, so it could read the code under test. Set the zones in quality-runner.toml (or pass "
            "--deny <path> for each feature file/dir) and arm again. The note, the draft and the run journals stay "
            "closed."]
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if code_open:
        _common.info(out["violations"][0])
        return _common.EXIT_VIOLATION
    if not zones:
        _common.info("warning: guards.skeptic_zones_* is empty — only the --deny paths hide code from the skeptic: "
                     + ", ".join(denied))
    elif not files:
        _common.info("warning: the note cites no feature code inside the zones — the zones are closed ENTIRELY "
                     "(open prefixes stay open): " + ", ".join(sorted(set(zones))))
    if unres:
        _common.info(f"warning: ambiguous citations skipped: {', '.join(unres[:5])} — `--deny <path>` if feature code, "
                     "then re-run arm")
    if rule_count == 0:
        _common.info("warning: no R-… rules found in the file — nothing for the skeptic to audit")
        return 1
    return 0


# ---------------- hook ----------------

class Logger:
    def __init__(self, ctx, cwd, tool, path):
        self.ctx, self.cwd, self.tool, self.path = ctx, cwd, tool, path

    def log(self, decision, tool=None, path=None):
        try:
            os.makedirs(self.ctx.state_dir, exist_ok=True)
            with open(self.ctx.side(self.cwd, "-log.jsonl"), "a", encoding="utf-8") as handle:
                handle.write(json.dumps({"ts": time.time(), "tool": tool or self.tool, "decision": decision,
                                    "path": self.path if path is None else path}, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def deny(self, reason) -> int:
        self.log("deny")
        return _guard.answer(GATE, _guard.Verdict.deny(f"{GATE}: {reason}", decision="deny"))

    def allow(self, tool=None, path=None) -> int:
        self.log("allow", tool, path)
        return _guard.answer(GATE, _guard.Verdict.allow(decision="allow"))


def closed(ctx: Ctx, state):
    """(paths closed entirely, and why), from the repo root."""
    out = [(note, "own feature note (Phase 1 description of the code)") for note in [state["note"]] + state.get("also", [])]
    out += [(draft, "the drafter's rules draft") for draft in state.get("rules", [])]
    out += [(ctx.runs_rel, "run journal (the drafter's reasoning)")]
    if not state.get("zone_wide"):
        out += [(code_path, "feature code under test") for code_path in state.get("files", []) + state.get("dirs", []) + state.get("deny", [])]
    else:
        out += [(code_path, "feature code under test") for code_path in state.get("deny", [])]
    return out


def verdict(ctx: Ctx, state, cands):
    """None — allowed, otherwise the denial reason. `cands` — the logical and the real absolute paths."""
    for candidate in cands:
        lowered = low(candidate)
        if lowered.endswith(low(f"{ctx.runs_rel}/README.md")):
            return None
        allowed = any(low(allowed) in lowered for allowed in state.get("allow", []))
        for item, what in closed(ctx, state):
            if has(candidate, item) and not (allowed and what == "feature code under test"):
                return f"{item} — {what}"      # `--allow` opens code only; never the note, the draft or the journal
        if allowed:
            return None
        if state.get("zone_wide"):
            plat = state.get("platform")
            for zone in ctx.zones_for(plat):
                i = lowered.find(low(zone))
                if i >= 0 and in_zone(ctx, lowered[i + 1:], plat):
                    return f"{zone} — the note cites no feature code, so the zone is closed entirely"
    return None


def contains_copy(folder, item):
    """Dir `d` contains `item` somewhere inside — also when `d` equals the head of the item's path."""
    parts = item.strip("/").split("/")
    for index in range(len(parts)):
        if (index == 0 or low(folder).endswith(low("/".join(parts[:index])))) and os.path.exists(os.path.join(folder, *parts[index:])):
            return True
    return False


def outside_ok(ctx: Ctx, path):
    lowered = low(path)
    if low(os.path.realpath(ctx.state_dir)) in lowered or low(ctx.state_dir) in lowered:
        return bool(re.search(r"-input\.md/$", lowered))
    return True


def decide_path(ctx: Ctx, event: _common.Event, logger: Logger, tool_kind: str) -> int:
    cwd = event.cwd or os.getcwd()
    state_path, inpath = ctx.paths(cwd)
    try:
        state = json.load(open(state_path, encoding="utf-8"))
    except (OSError, ValueError):
        state = None
    if not state or time.time() - state.get("ts", 0) > TTL:
        return logger.deny("guard not armed (the rules packet was not prepared in this directory, or is older than 12 h). "
                       "Read nothing — return to the drafter: `python3 scripts/guards/skeptic-guard.py arm <note>`, then restart.")
    root = state["cwd"]
    raw = event.path
    logical = os.path.normpath(os.path.join(cwd, os.path.expanduser(raw))) if raw else os.path.normpath(cwd)
    real = os.path.realpath(logical)
    cands = [logical, real]
    if low(ctx.side(cwd, "-canary.txt")) in (low(logical), low(real)):
        return logger.deny("canary: the guard is acting, as it should. Next — the rules packet and independent sources.")
    roots = [os.path.realpath(root_path) for root_path in (state.get("roots") or [root])]
    own = low(os.path.realpath(state.get("input", "")))
    # The boundary "where reading is allowed" is judged by the real path — the one the tool would open.
    if low(real) != own and not any(low(real).startswith(low(root_path)) for root_path in roots):
        return logger.deny(f"{raw or '.'} — outside the run repo. The skeptic may read the run root (with its symlinked "
                       "dirs) and its own packet only: note copies, transcripts, scratchpads, file history and guard "
                       "state live outside.")
    why = verdict(ctx, state, cands)
    if why:
        return logger.deny(f"{why}. Take the oracle from independent sources: domain invariants, permissions, notes and "
                       "code of NEIGHBOUR features, legacy code, docs, the tracker.")
    if tool_kind == "search":
        # Content search only where nothing closed is inside: the dir contains no closed path (here or in a copy).
        hit = []
        for item, _ in closed(ctx, state):
            for candidate in cands:
                if low(candidate) in low(os.path.join(root, item)) or low(candidate) in low(os.path.realpath(os.path.join(root, item))) \
                        or contains_copy(candidate, item):
                    hit.append(item)
                    break
        plat = state.get("platform")
        zones = ctx.zones_for(plat)
        if state.get("zone_wide") and any(low(candidate) in low(os.path.join(root, zone)) for candidate in cands for zone in zones) \
                and not any(in_zone(ctx, os.path.relpath(candidate, root), plat) is False and os.path.relpath(candidate, root).startswith(zone)
                            for candidate in cands for zone in zones):
            hit.append("code zones (note without citations)")
        if hit:
            return logger.deny(f"content search in `{raw or '.'}` would touch closed paths ({', '.join(sorted(set(hit))[:4])}). "
                           "Narrow `path` to an allowed directory (a neighbour module's notes, docs, a neighbour component).")
    return logger.allow(path=os.path.relpath(real, root) if low(root) in low(real) else real)


def cmd_hook(ctx: Ctx) -> int:
    event = _common.read_event(want=("tool.before",))
    if event.actor != ctx.agent:
        return _guard.answer(GATE, _guard.Verdict.allow(decision="not-applicable"))
    kind, tool = event.tool_kind, event.tool_name
    logger = Logger(ctx, event.cwd or os.getcwd(), tool, str(event.tool_input.get("path") or ""))
    if kind == "mcp":
        if any(pattern.search(tool) for pattern in ctx.mcp_allow):
            return logger.allow(tool)
        return logger.deny(f"{tool}: the skeptic may call only the read-only MCP tools listed in guards.skeptic_mcp_allow "
                       "(the live product is 'is', not an oracle).")
    if kind == "web":
        url = event.tool_input.get("url")
        if url is not None and not re.match(r"https?://", str(url)):
            return logger.deny("web fetch is http(s) only: `file://` reads the disk like Read but bypasses the guard.")
        return logger.allow(tool)
    if kind == "other" and tool in ctx.allow_tools:
        return logger.allow(tool)
    if kind == "search" and not event.tool_input.get("content", True):
        return logger.allow(tool)                   # file-name listing only
    if kind not in ("read", "search"):
        return logger.deny(f"tool {tool} ({kind}) is not available to the skeptic (read-only). Take what you need from "
                       "code or files by returning it to the drafter.")
    return decide_path(ctx, event, logger, kind)


def cmd_check(ctx: Ctx) -> int:
    cwd = os.getcwd()
    state_path = ctx.paths(cwd)[0]
    try:
        state = json.load(open(state_path, encoding="utf-8"))
    except (OSError, ValueError):
        _common.emit({"gate": GATE, "status": "violation", "violations": ["guard was not armed in this directory"]})
        _common.info("guard was not armed in this directory (`arm` never ran) — the rules go with the mark `unaudited`")
        return _common.EXIT_VIOLATION
    rows = []
    try:
        rows = [json.loads(line) for line in open(ctx.side(cwd, "-log.jsonl"), encoding="utf-8") if line.strip()]
    except OSError:
        pass
    rows = [row for row in rows if row.get("ts", 0) >= state.get("ts", 0)]
    canary = os.path.realpath(ctx.side(cwd, "-canary.txt"))
    can = [row for row in rows if os.path.realpath(row.get("path") or "/") == canary or row.get("path", "").endswith("-canary.txt")]
    allow = sum(row["decision"] == "allow" for row in rows)
    deny_ = sum(row["decision"] == "deny" for row in rows)
    canary_state = "denied" if any(row["decision"] == "deny" for row in can) else "let-through" if can else "not-touched"
    bad = []
    if not rows:
        bad.append("the guard never acted — isolation is not ensured; mark the rules `unaudited`")
    if any(row["decision"] == "allow" for row in can):
        bad.append("the canary was let through — the guard was not acting")
    _common.emit({"gate": GATE, "status": "violation" if bad else "pass", "decisions": len(rows), "allowed": allow,
                  "denied": deny_, "canary": canary_state, "log": ctx.side(cwd, "-log.jsonl"),
                  "armed_at": time.strftime("%H:%M", time.localtime(state["ts"])), "violations": bad})
    for problem in bad:
        _common.info(problem)
    return _common.EXIT_VIOLATION if bad else _common.EXIT_OK


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("skeptic-guard.py", __doc__, "skeptic-guard.py {arm,hook,check} ... [--config FILE]")
    parser.add_argument("command", choices=["arm", "hook", "check"])
    parser.add_argument("rest", nargs=argparse.REMAINDER,
                    help="arm: <note> [--also <note>] [--rules <draft>] [--platform web|mobile|both] "
                         "[--allow|--deny <path>]...")
    args = parser.parse_args(argv)
    rest = args.rest
    if args.command == "hook":
        try:
            ctx = Ctx(_config.load_for_dir(cfg_arg, _peek_cwd()))
            return cmd_hook(ctx)
        except (_config.ConfigError, _common.InputError):
            raise
        except Exception as error:                    # fail-closed
            _common.info(f"{GATE}: guard crashed ({type(error).__name__}: {error}) — denial")
            return _common.EXIT_VIOLATION
    ctx = Ctx(_config.load(cfg_arg))
    return cmd_arm(ctx, rest) if args.command == "arm" else cmd_check(ctx)


def _peek_cwd():
    """The hook needs the event's cwd to find the config, but cmd_hook reads stdin itself: stash it."""
    raw = sys.stdin.read()
    sys.stdin = _Replay(raw)
    try:
        data = json.loads(raw)
        return data.get("cwd") if isinstance(data, dict) else None
    except ValueError:
        return None


class _Replay:
    def __init__(self, source):
        self.source = source

    def read(self):
        return self.source


if __name__ == "__main__":
    _common.run(main)
