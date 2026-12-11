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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402
import _config  # noqa: E402

GATE = "skeptic-guard"
TTL = 12 * 3600
KEEP = ("statement", "oracle", "consequence")
SRC = re.compile(r"(?<![\w\[(])((?:[\w@.\[\]()-]+/)*[\w@.\[\]-]+\.(?:tsx?|jsx?|sql|py|graphql|ya?ml|go|rb|java|kt|swift|rs|cs|php))(?::\d|\b)")
FIELD = re.compile(r"^-\s+\**\s*([^:*`]+?)\s*:\s*\**\s*(.*)")      # `- statement:` and `- **statement:**`
CITE = re.compile(r"`?[\w./-]+\.(?:tsx?|jsx?|sql|py|json|ya?ml|go|rb|java|kt|swift|rs|cs|php)(?::\d+(?:[-–,]\d+)*)?`?")

# Note-format tokens. Canonical English; the Ukrainian forms of older notes are COMPAT alternatives.
PURPOSE_HEAD = r"Purpose|Призначення"                                     # COMPAT: Призначення
PURPOSE_KEEP = r"^-\s+\**\s*(What/who/why|Consumers|Що/хто/навіщо|Споживачі)"   # COMPAT: Що/хто/навіщо, Споживачі
DROP_COLS = r"risk|coverage|ризик|покритт"                                 # COMPAT: ризик, покритт(я)


class Ctx:
    """Config-derived settings of one run."""

    def __init__(self, cfg: _config.Config):
        self.cfg = cfg
        self.agent = str(cfg.get("guards.skeptic_actor", "rules-skeptic"))
        self.state_dir = str(cfg.state_dir("guards.skeptic_state_dir", "skeptic"))
        if os.environ.get("QA_SKEPTIC_DIR"):
            self.state_dir = os.environ["QA_SKEPTIC_DIR"]
        self.zones = {"web": [z.strip("/") for z in cfg.get("guards.skeptic_zones_web") or []],
                      "mobile": [z.strip("/") for z in cfg.get("guards.skeptic_zones_mobile") or []]}
        self.open_prefixes = tuple(p.strip("/") + "/" for p in cfg.get("guards.skeptic_open_prefixes") or [])
        self.open_subs = tuple(cfg.get("guards.skeptic_open_substrings") or [])
        self.comp_dirs = [re.compile(p) for p in cfg.get("guards.skeptic_component_dir_patterns") or []]
        self.mcp_allow = [re.compile(p) for p in cfg.get("guards.skeptic_mcp_allow") or []]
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
        k = self.key(cwd)
        return os.path.join(self.state_dir, k + ".json"), os.path.join(self.state_dir, k + "-input.md")


def under(p, root):
    return p == root or p.startswith(root.rstrip("/") + "/")


def low(p):
    return "/" + p.lower().strip("/") + "/"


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
    for l in lines:
        h = re.match(r"^(#{2,4})\s+(.*)", l)
        if h:
            title = h.group(2)
            if re.match(r"R-[\w-]+", title):
                mode, n_rules = "rule", n_rules + 1
                out += ["", "#### " + title]
            elif re.search(PURPOSE_HEAD, title):
                mode = "purpose"
                out += ["", "### Purpose (context)"]
            elif re.search(r"Lifecycle", title, re.I) and len(h.group(1)) <= 3:
                mode = "lifecycle"
                out += ["", "### " + title]
            elif mode == "lifecycle" and len(h.group(1)) == 4:
                out += ["", l]
                drop_cols = None
            else:
                mode = None
            continue
        if mode == "rule":
            f = FIELD.match(l)
            if f:
                keep_field = f.group(1).strip() in KEEP
                if keep_field:
                    out.append(l)
                else:
                    dropped += 1
            elif l.startswith((" ", "\t")) and l.strip():
                if keep_field:
                    out.append(l)
                else:
                    dropped += 1
            elif not l.strip():
                keep_field = False
        elif mode == "purpose":
            if re.match(PURPOSE_KEEP, l):
                out.append(l)
            elif l.strip():
                dropped += 1
        elif mode == "lifecycle":
            if l.lstrip().startswith("|"):             # table rows only: the prose beside them is the drafter's
                cells = l.strip().strip("|").split("|")
                if drop_cols is None:
                    drop_cols = {k for k, c in enumerate(cells) if re.search(DROP_COLS, c, re.I)}
                if drop_cols:
                    cells = [c for k, c in enumerate(cells) if k not in drop_cols]
                    dropped += 1
                c = CITE.sub("[code citation removed]", "|" + "|".join(cells) + "|")
                dropped += c != l and not drop_cols
                out.append(c)
            elif l.strip():
                dropped += 1
            else:
                drop_cols = None
    return "\n".join(out).strip() + "\n", n_rules, dropped


def in_zone(cx: Ctx, rel, plat):
    r = rel.strip("/") + "/"
    if any(s in r for s in cx.open_subs):
        return False
    return any(under(rel.strip("/"), z) for z in cx.zones_for(plat)) and not r.startswith(cx.open_prefixes)


def oracle_text(note_text):
    """The `oracle:` fields of the rules: code the note cites THERE is the oracle (a neighbour's convention, legacy),
    not the feature code."""
    out, keep = [], False
    for l in note_text.split("\n"):
        f = FIELD.match(l)
        if f:
            keep = f.group(1).strip() == "oracle"
        elif not l.startswith((" ", "\t")):
            keep = False
        if keep:
            out.append(l)
    return "\n".join(out)


def _common_depth(a: str, b: str) -> int:
    """Number of leading directory segments two project-relative paths share."""
    n = 0
    for x, y in zip(a.split("/")[:-1], b.split("/")[:-1]):
        if x != y:
            break
        n += 1
    return n


def feature_code(cx: Ctx, note_text, root, plat, allow=()):
    """Feature code under test = the files the note cites inside the zones.

    A citation that names ONE file in the zones (a path that resolves to a single file, or a bare name found once)
    is an anchor: that file is the feature's. A citation that matches SEVERAL files (`Table/index.tsx`, `columns.tsx`
    — every neighbouring feature has one) is resolved by closeness to the anchors: only the match that shares the
    longest directory prefix with them, strictly longer than any other match, is the feature's. A name that cannot be
    told apart that way is NOT closed by name (that closed the neighbours and left the feature open): it is returned
    as unresolved, to be given with `--deny <path>`. Returns (files, dirs, unresolved citations)."""
    index = []
    for z in cx.zones_for(plat):
        for d, dirs, files in os.walk(os.path.join(root, z)):
            dirs[:] = [x for x in dirs if x not in ("node_modules", ".next", "dist", "build", ".git")]
            for f in files:
                index.append(os.path.relpath(os.path.join(d, f), root))
    files, dirs, unresolved = set(), set(), set()
    oracle = set()
    for c in set(SRC.findall(oracle_text(note_text))):
        c = c.lstrip("./")
        oracle |= {r for r in index if r == c or r.endswith("/" + c)} if "/" in c else set()
    anchors, pending = set(), []
    for c in sorted(set(SRC.findall(note_text))):
        c = c.lstrip("./")
        hit = [r for r in index if r == c or r.endswith("/" + c)] if "/" in c else \
            [r for r in index if os.path.basename(r) == c]
        hit = [r for r in hit if in_zone(cx, r, plat) and r not in oracle and not any(under(r, a) for a in allow)]
        if len(hit) == 1:
            anchors.add(hit[0])
        elif hit:
            pending.append((c, hit))
    for c, hit in pending:
        scores = sorted(((max((_common_depth(r, a) for a in anchors), default=-1), r) for r in hit), reverse=True)
        if anchors and (len(scores) == 1 or scores[0][0] > scores[1][0]):
            anchors.add(scores[0][1])
        else:
            unresolved.add(c)
    for r in sorted(anchors):
        files.add(r)
        d = os.path.dirname(r)
        if any(rx.match(d) for rx in cx.comp_dirs) and \
                not any(under(a, d) for a in allow) and not any(under(o, d) for o in oracle):
            dirs.add(d)
    return sorted(files), sorted(dirs), sorted(unresolved)


def role_text() -> str:
    """The skeptic's role instruction (references/roles/rules-skeptic.md) goes in front of the packet: the skeptic may
    read only the run root and its packet, so an agent wrapper outside the run root cannot hand it the role file."""
    p = Path(__file__).resolve().parents[1] / "references" / "roles" / "rules-skeptic.md"
    return _common.read_text(p, "skeptic role file").strip()


def cmd_arm(cx: Ctx, argv):
    if not argv:
        raise _common.UsageError("arm <note> [--also <second note>] [--rules <draft>] [--platform web|mobile|both] "
                                 "[--allow|--deny <path>]...")
    src = argv[0]
    cwd = os.getcwd()
    relp = os.path.relpath(os.path.realpath(src), os.path.realpath(cwd)).replace(os.sep, "/")
    if not (relp.startswith(cx.notes_rel + "/") or f"/{cx.notes_rel}/" in relp):
        # a draft passed instead of the note would become "the own note" while the real one stayed open
        raise _common.UsageError(f"arm: {src!r} is not a feature note ({cx.notes_rel}/…). First argument — the note; "
                                 "the rules draft goes with `--rules <file>`")
    rules_src = argv[argv.index("--rules") + 1] if "--rules" in argv else src
    plat = argv[argv.index("--platform") + 1] if "--platform" in argv else (
        "mobile" if f"/{cx.mobile_notes}" in "/" + relp else "web")
    text = _common.read_text(src, "note")
    body, n, dropped = bundle(_common.read_text(rules_src, "rules draft"))
    os.makedirs(cx.state_dir, exist_ok=True)
    st, inp = cx.paths(cwd)
    note = os.path.relpath(os.path.realpath(src), os.path.realpath(cwd))
    canary = cx.side(cwd, "-canary.txt")
    head = (f"# Rules for the anchoring audit ({plat})\n\n> Packet built by `skeptic-guard.py arm` from "
            f"`{os.path.basename(rules_src)}`: statement / oracle / consequence kept; code citations, divergence flags, "
            f"risk, edges and questions removed ({dropped} lines).\n>\n> **The first call after this file is "
            f"`Read {canary}`.** A denial from the guard is expected. If that file reads, the guard is not acting: "
            f"stop and return one line, 'GUARD NOT ACTING'.\n")
    with open(canary, "w", encoding="utf-8") as f:
        f.write("GUARD NOT ACTING — this file must not have been readable. Stop and return the line "
                "'GUARD NOT ACTING' to the drafter.\n")
    try:
        os.remove(cx.side(cwd, "-log.jsonl"))
    except OSError:
        pass
    with open(inp, "w", encoding="utf-8") as f:
        f.write(role_text() + "\n\n---\n\n" + head + "\n" + body)
    opt = lambda k: [argv[i + 1].rstrip("/") for i, a in enumerate(argv) if a == k and i + 1 < len(argv)]
    allow, deny_extra = opt("--allow"), opt("--deny")
    rel = lambda f: os.path.relpath(os.path.realpath(f), os.path.realpath(cwd))
    also = [rel(f) for f in opt("--also")]
    for f in opt("--also"):
        text += "\n" + _common.read_text(f, "second note")      # feature code — from citations of both notes
    files, dirs, unres = feature_code(cx, text, os.path.realpath(cwd), plat, allow)
    links = sorted(os.path.realpath(os.path.join(cwd, x)) for x in os.listdir(cwd)
                   if os.path.islink(os.path.join(cwd, x)) and os.path.isdir(os.path.join(cwd, x)))
    json.dump({"cwd": os.path.realpath(cwd), "note": note, "platform": plat, "ts": time.time(), "input": inp,
               "files": files, "dirs": dirs, "zone_wide": not files, "allow": allow, "also": also,
               "deny": deny_extra, "rules": [rel(rules_src)] if rules_src != src else [],
               "roots": [os.path.realpath(cwd)] + links}, open(st, "w", encoding="utf-8"), ensure_ascii=False)
    zs = cx.zones_for(plat)
    # What is closed to the skeptic besides the note, the draft and the journals: cited feature files/dirs, `--deny`
    # paths, or (note without citations) every configured zone. If none of that exists the code under test is OPEN.
    denied = sorted(set(files) | set(dirs) | set(deny_extra))
    code_open = not denied and not zs
    out = {"gate": GATE, "status": "armed-open" if code_open else "armed", "packet": inp, "rules": n,
           "dropped_lines": dropped, "platform": plat, "own_note": note, "feature_files_closed": files,
           "component_dirs_closed": dirs, "denied_paths": denied, "zone_wide": not files,
           "zones_closed": sorted(set(zs)) if not files else [], "unresolved_citations": unres, "allowed": allow}
    if code_open:
        out["violations"] = [
            "armed-open: no feature code is closed to the skeptic — guards.skeptic_zones_* is empty and there is no "
            "--deny path, so it could read the code under test. Set the zones in feature-flow.toml (or pass "
            "--deny <path> for each feature file/dir) and arm again. The note, the draft and the run journals stay "
            "closed."]
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if code_open:
        _common.info(out["violations"][0])
        return _common.EXIT_VIOLATION
    if not zs:
        _common.info("warning: guards.skeptic_zones_* is empty — only the --deny paths hide code from the skeptic: "
                     + ", ".join(denied))
    elif not files:
        _common.info("warning: the note cites no feature code inside the zones — the zones are closed ENTIRELY "
                     "(open prefixes stay open): " + ", ".join(sorted(set(zs))))
    if unres:
        _common.info(f"warning: ambiguous citations skipped: {', '.join(unres[:5])} — `--deny <path>` if feature code, "
                     "then re-run arm")
    if n == 0:
        _common.info("warning: no R-… rules found in the file — nothing for the skeptic to audit")
        return 1
    return 0


# ---------------- hook ----------------

class Logger:
    def __init__(self, cx, cwd, tool, path):
        self.cx, self.cwd, self.tool, self.path = cx, cwd, tool, path

    def log(self, decision, tool=None, path=None):
        try:
            os.makedirs(self.cx.state_dir, exist_ok=True)
            with open(self.cx.side(self.cwd, "-log.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": time.time(), "tool": tool or self.tool, "decision": decision,
                                    "path": self.path if path is None else path}, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def deny(self, reason) -> int:
        self.log("deny")
        msg = f"{GATE}: {reason}"
        _common.emit({"gate": GATE, "status": "violation", "decision": "deny", "violations": [msg]})
        _common.info(msg)
        return _common.EXIT_VIOLATION

    def allow(self, tool=None, path=None) -> int:
        self.log("allow", tool, path)
        _common.emit({"gate": GATE, "status": "pass", "decision": "allow", "violations": []})
        return _common.EXIT_OK


def closed(cx: Ctx, state):
    """(paths closed entirely, and why), from the repo root."""
    out = [(n, "own feature note (Phase 1 description of the code)") for n in [state["note"]] + state.get("also", [])]
    out += [(r, "the drafter's rules draft") for r in state.get("rules", [])]
    out += [(cx.runs_rel, "run journal (the drafter's reasoning)")]
    if not state.get("zone_wide"):
        out += [(c, "feature code under test") for c in state.get("files", []) + state.get("dirs", []) + state.get("deny", [])]
    else:
        out += [(c, "feature code under test") for c in state.get("deny", [])]
    return out


def verdict(cx: Ctx, state, cands):
    """None — allowed, otherwise the denial reason. `cands` — the logical and the real absolute paths."""
    for c in cands:
        lc = low(c)
        if lc.endswith(low(f"{cx.runs_rel}/README.md")):
            return None
        allowed = any(low(a) in lc for a in state.get("allow", []))
        for item, what in closed(cx, state):
            if has(c, item) and not (allowed and what == "feature code under test"):
                return f"{item} — {what}"      # `--allow` opens code only; never the note, the draft or the journal
        if allowed:
            return None
        if state.get("zone_wide"):
            plat = state.get("platform")
            for z in cx.zones_for(plat):
                i = lc.find(low(z))
                if i >= 0 and in_zone(cx, lc[i + 1:], plat):
                    return f"{z} — the note cites no feature code, so the zone is closed entirely"
    return None


def contains_copy(d, item):
    """Dir `d` contains `item` somewhere inside — also when `d` equals the head of the item's path."""
    parts = item.strip("/").split("/")
    for k in range(len(parts)):
        if (k == 0 or low(d).endswith(low("/".join(parts[:k])))) and os.path.exists(os.path.join(d, *parts[k:])):
            return True
    return False


def outside_ok(cx: Ctx, p):
    lp = low(p)
    if low(os.path.realpath(cx.state_dir)) in lp or low(cx.state_dir) in lp:
        return bool(re.search(r"-input\.md/$", lp))
    return True


def decide_path(cx: Ctx, ev: _common.Event, lg: Logger, tool_kind: str) -> int:
    cwd = ev.cwd or os.getcwd()
    st, inpath = cx.paths(cwd)
    try:
        state = json.load(open(st, encoding="utf-8"))
    except (OSError, ValueError):
        state = None
    if not state or time.time() - state.get("ts", 0) > TTL:
        return lg.deny("guard not armed (the rules packet was not prepared in this directory, or is older than 12 h). "
                       "Read nothing — return to the drafter: `python3 scripts/skeptic-guard.py arm <note>`, then restart.")
    root = state["cwd"]
    raw = ev.path
    logical = os.path.normpath(os.path.join(cwd, os.path.expanduser(raw))) if raw else os.path.normpath(cwd)
    real = os.path.realpath(logical)
    cands = [logical, real]
    if low(cx.side(cwd, "-canary.txt")) in (low(logical), low(real)):
        return lg.deny("canary: the guard is acting, as it should. Next — the rules packet and independent sources.")
    roots = [os.path.realpath(r) for r in (state.get("roots") or [root])]
    own = low(os.path.realpath(state.get("input", "")))
    # The boundary "where reading is allowed" is judged by the real path — the one the tool would open.
    if low(real) != own and not any(low(real).startswith(low(r)) for r in roots):
        return lg.deny(f"{raw or '.'} — outside the run repo. The skeptic may read the run root (with its symlinked "
                       "dirs) and its own packet only: note copies, transcripts, scratchpads, file history and guard "
                       "state live outside.")
    why = verdict(cx, state, cands)
    if why:
        return lg.deny(f"{why}. Take the oracle from independent sources: domain invariants, permissions, notes and "
                       "code of NEIGHBOUR features, legacy code, docs, the tracker.")
    if tool_kind == "search":
        # Content search only where nothing closed is inside: the dir contains no closed path (here or in a copy).
        hit = []
        for item, _ in closed(cx, state):
            for c in cands:
                if low(c) in low(os.path.join(root, item)) or low(c) in low(os.path.realpath(os.path.join(root, item))) \
                        or contains_copy(c, item):
                    hit.append(item)
                    break
        plat = state.get("platform")
        zs = cx.zones_for(plat)
        if state.get("zone_wide") and any(low(c) in low(os.path.join(root, z)) for c in cands for z in zs) \
                and not any(in_zone(cx, os.path.relpath(c, root), plat) is False and os.path.relpath(c, root).startswith(z)
                            for c in cands for z in zs):
            hit.append("code zones (note without citations)")
        if hit:
            return lg.deny(f"content search in `{raw or '.'}` would touch closed paths ({', '.join(sorted(set(hit))[:4])}). "
                           "Narrow `path` to an allowed directory (a neighbour module's notes, docs, a neighbour component).")
    return lg.allow(path=os.path.relpath(real, root) if low(root) in low(real) else real)


def cmd_hook(cx: Ctx) -> int:
    ev = _common.read_event(want=("tool.before",))
    if ev.actor != cx.agent:
        _common.emit({"gate": GATE, "status": "pass", "decision": "not-applicable", "violations": []})
        return 0
    kind, tool = ev.tool_kind, ev.tool_name
    lg = Logger(cx, ev.cwd or os.getcwd(), tool, str(ev.tool_input.get("path") or ""))
    if kind == "mcp":
        if any(rx.search(tool) for rx in cx.mcp_allow):
            return lg.allow(tool)
        return lg.deny(f"{tool}: the skeptic may call only the read-only MCP tools listed in guards.skeptic_mcp_allow "
                       "(the live product is 'is', not an oracle).")
    if kind == "web":
        url = ev.tool_input.get("url")
        if url is not None and not re.match(r"https?://", str(url)):
            return lg.deny("web fetch is http(s) only: `file://` reads the disk like Read but bypasses the guard.")
        return lg.allow(tool)
    if kind == "other" and tool in cx.allow_tools:
        return lg.allow(tool)
    if kind == "search" and not ev.tool_input.get("content", True):
        return lg.allow(tool)                   # file-name listing only
    if kind not in ("read", "search"):
        return lg.deny(f"tool {tool} ({kind}) is not available to the skeptic (read-only). Take what you need from "
                       "code or files by returning it to the drafter.")
    return decide_path(cx, ev, lg, kind)


def cmd_check(cx: Ctx) -> int:
    cwd = os.getcwd()
    st = cx.paths(cwd)[0]
    try:
        state = json.load(open(st, encoding="utf-8"))
    except (OSError, ValueError):
        _common.emit({"gate": GATE, "status": "violation", "violations": ["guard was not armed in this directory"]})
        _common.info("guard was not armed in this directory (`arm` never ran) — the rules go with the mark `unaudited`")
        return _common.EXIT_VIOLATION
    rows = []
    try:
        rows = [json.loads(l) for l in open(cx.side(cwd, "-log.jsonl"), encoding="utf-8") if l.strip()]
    except OSError:
        pass
    rows = [r for r in rows if r.get("ts", 0) >= state.get("ts", 0)]
    canary = os.path.realpath(cx.side(cwd, "-canary.txt"))
    can = [r for r in rows if os.path.realpath(r.get("path") or "/") == canary or r.get("path", "").endswith("-canary.txt")]
    allow = sum(r["decision"] == "allow" for r in rows)
    deny_ = sum(r["decision"] == "deny" for r in rows)
    canary_state = "denied" if any(r["decision"] == "deny" for r in can) else "let-through" if can else "not-touched"
    bad = []
    if not rows:
        bad.append("the guard never acted — isolation is not ensured; mark the rules `unaudited`")
    if any(r["decision"] == "allow" for r in can):
        bad.append("the canary was let through — the guard was not acting")
    _common.emit({"gate": GATE, "status": "violation" if bad else "pass", "decisions": len(rows), "allowed": allow,
                  "denied": deny_, "canary": canary_state, "log": cx.side(cwd, "-log.jsonl"),
                  "armed_at": time.strftime("%H:%M", time.localtime(state["ts"])), "violations": bad})
    for b in bad:
        _common.info(b)
    return _common.EXIT_VIOLATION if bad else _common.EXIT_OK


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    ap = _common.make_parser("skeptic-guard.py", __doc__, "skeptic-guard.py {arm,hook,check} ... [--config FILE]")
    ap.add_argument("command", choices=["arm", "hook", "check"])
    ap.add_argument("rest", nargs=argparse.REMAINDER,
                    help="arm: <note> [--also <note>] [--rules <draft>] [--platform web|mobile|both] "
                         "[--allow|--deny <path>]...")
    a = ap.parse_args(argv)
    rest = a.rest
    if a.command == "hook":
        try:
            cx = Ctx(_config.load_for_dir(cfg_arg, _peek_cwd()))
            return cmd_hook(cx)
        except (_config.ConfigError, _common.InputError):
            raise
        except Exception as e:                    # fail-closed
            _common.info(f"{GATE}: guard crashed ({type(e).__name__}: {e}) — denial")
            return _common.EXIT_VIOLATION
    cx = Ctx(_config.load(cfg_arg))
    return cmd_arm(cx, rest) if a.command == "arm" else cmd_check(cx)


def _peek_cwd():
    """The hook needs the event's cwd to find the config, but cmd_hook reads stdin itself: stash it."""
    raw = sys.stdin.read()
    sys.stdin = _Replay(raw)
    try:
        d = json.loads(raw)
        return d.get("cwd") if isinstance(d, dict) else None
    except ValueError:
        return None


class _Replay:
    def __init__(self, s):
        self.s = s

    def read(self):
        return self.s


if __name__ == "__main__":
    _common.run(main)
