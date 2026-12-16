#!/usr/bin/env python3
"""Check the project knowledge saved from Phase 2 answers, and that every escalated answer of a gate got a disposition.

WHY. A human answer at the Phase 2 gate settles a rule for one run; saved as project knowledge it settles it for the
next runs too, so the human is not asked the same question again. Saved knowledge steers future runs, so it must stay
traceable (who decided, in which run, when), must never be silently rewritten (a change supersedes, a removal
retires), and a gate answer must never be dropped without a decision whether to keep it.

  check-knowledge.py [--note NOTE --feature KEY]
    Files in `qa.knowledge` (missing files = no knowledge yet, not an error):
      * invariants.md — `### INV-<scope>-<n> · <title>` entries with Scope, Statement, Status, Source;
      * permissions.md — table `| Id | Role | Action | Decision | Scope | Status | Source |`, Id `PERM-<scope>-<n>`,
        Decision allowed / denied / conditional: <condition>;
      * ids unique; Status `confirmed`, `superseded by <id>` (an existing id, not itself) or `retired: <reason>`;
        Source names the gate and a date (YYYY-MM-DD); two confirmed permission rows for the same role, action and
        scope are a conflict.
    With --note: once note §1 shows the Phase 2 gate passed (`- [x] P2`), the note has a
    `**📚 Knowledge from the P2 gate:**` block with one numbered line per 🔴 escalated item: `saved: <id>` ·
    `kept: <id>` · `superseded: <old id> → <new id>` · `retired: <id>` · `not saved: <reason>`; every id named exists,
    and a `saved` / new id's Source names KEY.

Exit codes: 0 pass · 2 violation · 3 config · 4 note missing · 64 usage · 1 internal error.
"""
from __future__ import annotations

import re

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config
import _md

GATE = "check-knowledge"
INV_HEAD = re.compile(r"^### (INV-[a-z0-9-]+-\d+) · (.+?)\s*$", re.M)
PERM_ID = re.compile(r"^PERM-[a-z0-9-]+-\d+$")
ANY_ID = r"(?:INV|PERM)-[a-z0-9-]+-\d+"
STATUS = re.compile(rf"^(confirmed|superseded by ({ANY_ID})|retired:\s*\S.*)$")
DECISION = re.compile(r"^(allowed|denied|conditional:\s*\S.*)$")
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
BLOCK = re.compile(r"^\*\*📚 Knowledge from the P2 gate:\*\*\s*$", re.M)
LINE = re.compile(rf"^(\d+)\.\s+(saved:\s*({ANY_ID})|kept:\s*({ANY_ID})|superseded:\s*({ANY_ID})\s*→\s*({ANY_ID})"
                  rf"|retired:\s*({ANY_ID})|not saved:\s*\S.*)\s*$")
RED_START = re.compile(r"^\*\*🔴[^\n]*$", re.M)
NEXT_BLOCK = re.compile(r"^(?:\*\*(?:🟢|🧪|✅|📋|📚)|#{2,3}\s)", re.M)
ITEM = re.compile(r"^\d+\.\s+\*\*", re.M)


def fields(chunk: str) -> dict[str, str]:
    return {m.group(1).lower(): m.group(2).strip() for m in re.finditer(r"^-\s+\*\*([A-Za-z ]+):\*\*\s*(.*)$", chunk, re.M)}


def load(cfg) -> tuple[dict, list[str]]:
    """{id: {"kind", "status", "source", ...}}, problems."""
    probs: list[str] = []
    kb: dict[str, dict] = {}
    base = cfg.path("qa.knowledge")
    inv = base / "invariants.md"
    if inv.is_file():
        text = inv.read_text(encoding="utf-8")
        heads = list(INV_HEAD.finditer(text))
        for i, h in enumerate(heads):
            chunk = text[h.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
            f, iid = fields(chunk), h.group(1)
            if iid in kb:
                probs.append(f"invariants: {iid} is used twice")
            kb[iid] = {"kind": "invariant", **f}
            for need in ("scope", "statement", "status", "source"):
                if not f.get(need):
                    probs.append(f"invariants: {iid} has no **{need.capitalize()}:**")
    perm = base / "permissions.md"
    active: dict[tuple, str] = {}
    if perm.is_file():
        for r in _md.table_rows(perm.read_text(encoding="utf-8")):
            if len(r) < 7:
                probs.append(f"permissions: row `{' | '.join(r)}` needs 7 cells")
                continue
            pid, role, action, decision, scope, status, source = r[:7]
            if not PERM_ID.match(pid):
                probs.append(f"permissions: id `{pid}` is not PERM-<scope>-<n>")
            if pid in kb:
                probs.append(f"permissions: {pid} is used twice")
            kb[pid] = {"kind": "permission", "status": status, "source": source, "role": role, "action": action}
            if not DECISION.match(decision):
                probs.append(f"permissions: {pid} decision `{decision}` is not allowed / denied / conditional: …")
            if status == "confirmed":
                k = (role.lower(), action.lower(), scope.lower())
                if k in active:
                    probs.append(f"permissions: {pid} and {active[k]} are both confirmed for {role} · {action} · {scope} "
                                 f"— supersede one")
                active[k] = pid
    for iid, e in kb.items():
        m = STATUS.match(e.get("status", ""))
        if not m:
            probs.append(f"{iid}: status `{e.get('status', '')}` is not confirmed / superseded by <id> / retired: <reason>")
        elif m.group(2):
            if m.group(2) == iid:
                probs.append(f"{iid}: superseded by itself")
            elif m.group(2) not in kb:
                probs.append(f"{iid}: superseded by {m.group(2)}, which does not exist")
        src = e.get("source", "")
        if "gate" not in src.lower() or not DATE.search(src):
            probs.append(f"{iid}: Source must name the gate and a date (human answer · P2 gate · <feature> · YYYY-MM-DD)")
    return kb, probs


def check_note(kb: dict, note: str, feature: str) -> list[str]:
    text = _common.read_text(note, "note")
    if not re.search(r"^- \[x\] P2\b", text, re.M):
        return []                                    # the Phase 2 gate has not been answered yet
    probs = []
    rs = RED_START.search(text)
    n_red = 0
    if rs:
        tail = text[rs.end():]
        nb = NEXT_BLOCK.search(tail)
        n_red = len(ITEM.findall(tail[: nb.start()] if nb else tail))
    bm = BLOCK.search(text)
    if not bm:
        if n_red:
            probs.append(f"the Phase 2 gate is passed, but the note has no `**📚 Knowledge from the P2 gate:**` block "
                         f"({n_red} escalated item(s) need a disposition)")
        return probs
    tail = text[bm.end():]
    nb = NEXT_BLOCK.search(tail)
    lines = [l.strip() for l in (tail[: nb.start()] if nb else tail).splitlines() if re.match(r"^\s*\d+\.", l)]
    seen = set()
    for l in lines:
        m = LINE.match(l)
        if not m:
            probs.append(f"📚 block: `{l}` is not saved: / kept: / superseded: a → b / retired: / not saved: <reason>")
            continue
        seen.add(int(m.group(1)))
        for gid in (m.group(3), m.group(4), m.group(5), m.group(6), m.group(7)):
            if gid and gid not in kb:
                probs.append(f"📚 block: item {m.group(1)} names {gid}, which is not in the knowledge files")
        for new in (m.group(3), m.group(6)):
            if new and new in kb and feature not in kb[new].get("source", ""):
                probs.append(f"📚 block: item {m.group(1)}: {new} does not name {feature} in its Source")
    missing = [str(i) for i in range(1, n_red + 1) if i not in seen]
    if missing:
        probs.append(f"📚 block: no disposition for escalated item(s) {', '.join(missing)}")
    return probs


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    p = _common.make_parser("check-knowledge.py", __doc__, "check-knowledge.py [--note NOTE --feature KEY]")
    p.add_argument("--note")
    p.add_argument("--feature")
    a = p.parse_args(argv)
    if bool(a.note) != bool(a.feature):
        raise _common.UsageError("--note and --feature go together")
    cfg = _config.load(cfg_arg)
    kb, probs = load(cfg)
    if a.note:
        probs += check_note(kb, a.note, a.feature)
    inv = sum(1 for e in kb.values() if e["kind"] == "invariant")
    conf = sum(1 for e in kb.values() if e.get("status") == "confirmed")
    _common.info(f"knowledge: {inv} invariant(s) · {len(kb) - inv} permission(s) · confirmed {conf} · problems {len(probs)}")
    return _common.verdict(GATE, probs, invariants=inv, permissions=len(kb) - inv, confirmed=conf)


if __name__ == "__main__":
    _common.run(main)
