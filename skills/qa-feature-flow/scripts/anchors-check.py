#!/usr/bin/env python3
"""Check the completeness of the Phase 1 anchors against the code.

WHY. The Phase 1 gate asked the human to confirm "anchor completeness", which a tester without code knowledge cannot
judge. In a pilot a session named a table but listed none of its 15 columns — and "OK" at the gate let that pass.

WHAT IT DOES — a CLOSURE CHECK. It takes what the map itself named as its own and mechanically lists everything the
code has for it:
  * the feature's OWN tables = those with a heading in "Fields" + those the feature's routers INSERT into. Columns
    and constraints come from the migrations: SQL `*/up.sql` (CREATE TABLE + ALTER in directory order) or Alembic
    revisions `*.py` (`op.create_table` / `add_column` / `alter_column` / `drop_column` / constraints and their
    `drop_constraint` / `drop_index` by name, Postgres default names included — in `down_revision` order, read as
    text, never imported). A column WITH a constraint
    (PK / NOT NULL / FK / UNIQUE / CHECK / DEFAULT) that is not in "Fields" is uncovered. Columns without
    constraints are not required (Phase 1 Step 3: "validated fields + DB constraints");
  * SHARED tables (mentioned only as `table.field`) — only checks that the named column exists;
  * routes = `router.<method>(path)` (.js/.ts) and `@router.<method>(path)` / `@app.route(path, methods=[…])`
    (Python) in the cited router files. A route that is not among the REST anchors is uncovered.
WHAT IT DOES NOT CATCH (and prints so): a surface the map did not mention at all — for that, compare with the task's
commits (task-commits-check.py). Edge tables (mentioned only under integration edges) are not required.

  anchors-check.py --note NOTE.md --code DIR

  --note   the feature note (with an "Anchors" block and an "Entry points" sub-block)
  --code   a directory holding the repositories (a checkout of the slice under test). The backend repository is the
           `[[repos.list]]` entry with role `backend`, found at DIR/<its path>; the migrations live in
           `repos.migrations_dir` (default `migrations`) and the sources in `repos.source_dir` (default `src`) inside it.

Exit codes: 0 nothing uncovered · 2 something uncovered (listed) · 3 config missing or no backend repository in
`[[repos.list]]` · 4 nothing to check against (no Anchors block, no SQL or Alembic migrations, or 0 router files parsed from
'Entry points') — there is no verdict, which is not "complete" · 64 usage error.
"""
from __future__ import annotations

import ast
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402
import _config  # noqa: E402

GATE = "anchors-check"

# ---- anchors block of the note. Canonical English names; the Ukrainian names of older notes are COMPAT alternatives. ----
SECTIONS = {
    "entry": r"Entry points|Точки входу",
    "states": r"States|Стани",
    "fields": r"Fields|Поля",
    "perm": r"Permission|Права",
    "edges": r"Integration|Інтеграційн",
    "ui": r"UI[ -]affordances?|UI-афорданс",
}
HEAD = re.compile(
    r"^\s*(?:#{2,4}\s+)?(?:-\s+)?(?:\*\*)?\s*"
    r"(?:(?:Anchor\s*|Якір\s*|Я)?\d+\s*[.)·—–-]\s*|[①②③④⑤⑥]\s*)?(?:\*\*)?\s*"
    r"(?P<name>" + "|".join(SECTIONS.values()) + r")", re.M)
REST = re.compile(r"\b(GET|POST|PUT|PATCH|DELETE)\s+`?(/[^\s`),;]*)")
ABSENT = re.compile(r"\babsent\b|\bmissing\b|\bnone\b|відсутн|немає|\bнема\b")   # COMPAT: Ukrainian absence words


def anchors_block(text):
    m = re.search(r"^###\s+(?:Anchors|Якорі).*$", text, re.M)
    if not m:
        return None
    rest = text[m.end():]
    end = re.search(r"^##\s", rest, re.M)
    return rest[: end.start()] if end else rest


def split_sections(block):
    # Only the FIRST heading of each sub-block counts; a later match of the name inside the text is content.
    heads, seen = [], set()
    for h in HEAD.finditer(block):
        key = next(k for k, v in SECTIONS.items() if re.match(v, h.group("name")))
        if key not in seen:
            seen.add(key)
            heads.append((key, h))
    out = {}
    for i, (key, h) in enumerate(heads):
        out[key] = block[h.end(): heads[i + 1][1].start() if i + 1 < len(heads) else len(block)]
    return out


def norm_path(p):
    p = re.sub(r":\w+", ":p", p.strip().rstrip("/"))
    p = re.sub(r"\[\.{0,3}\w+\]", ":p", p)
    p = re.sub(r"\{\w+\}", ":p", p)        # `/report/{id}` is the same page
    p = re.sub(r"<(?:\w+:)?\w+>", ":p", p)  # Flask `/report/<int:id>`
    return p.lower() or "/"


def rest_set(sec):
    """Routes the map names as its own: `METHOD /path` anywhere in the section except on `Excluded:` lines (a route
    named only to exclude it is excluded, not covered)."""
    kept = "\n".join(l for l in sec.splitlines() if not EXCL.search(l))
    return {(m.group(1), norm_path(m.group(2))) for m in REST.finditer(kept)}


# An excluded route in the form the check prints: `METHOD /path` or `METHOD /path (path/to/router.py)`.
ROUTE_TICK = re.compile(r"^\s*(GET|POST|PUT|PATCH|DELETE)\s+(/\S*)(?:\s+\(([^)]+)\))?\s*$", re.I)


def route_excluded(route, router_rel, excl):
    """Is (method, path) of the router file `router_rel` named in an `Excluded:` line with a reason? A tick may carry
    the file in parentheses (then it must be this router) or omit it; a bare path (no method) excludes every method."""
    m, p = route
    for tick in excl:
        t = ROUTE_TICK.match(tick)
        if t:
            same_file = not t.group(3) or norm_rel(router_rel).endswith(norm_rel(t.group(3)))
            if same_file and rest_match((m, norm_path(p)), (t.group(1).upper(), norm_path(t.group(2)))):
                return True
        elif tick.strip().startswith("/") and norm_path(tick) == norm_path(p):
            return True
    return False


def norm_rel(path):
    return path.strip().replace(os.sep, "/").lstrip("./")


def rest_match(a, b):  # a path without the router mount prefix: match by suffix
    return a[0] == b[0] and (a[1].endswith(b[1]) or b[1].endswith(a[1]))


def split_segments(s):
    """Segments split at `;`, `·` and `,` — only outside backticks and parentheses (a parenthesis may hold a
    historical name of the field, which is not a column)."""
    segs, cur, depth, tick = [], "", 0, False
    for ch in s:
        if ch == "`":
            tick = not tick
        elif not tick and ch == "(":
            depth += 1
        elif not tick and ch == ")":
            depth = max(0, depth - 1)
        elif not tick and depth == 0 and ch in ";·,":
            segs.append(cur)
            cur = ""
            continue
        cur += ch
        if not tick and depth == 0 and cur.endswith(". "):     # end of sentence is a boundary too
            segs.append(cur)
            cur = ""
    return segs + [cur]


def first_field(segment):
    """Field(s) of the first backtick span of a segment — a LIST. `a_by/at` expands to a_by, a_at."""
    if ABSENT.search(segment):                    # "`org_id` — absent" is not a field
        return []
    t = re.search(r"`([^`]+)`", segment)
    if not t or re.search(r"\.\w+:\d", t.group(1)):
        return []
    head = t.group(1).split()[0] if t.group(1).split() else ""
    sl = re.fullmatch(r"([a-z_][a-z0-9_]*)/([a-z_][a-z0-9_]*)", head)
    if sl:
        a, b = sl.groups()
        b_full = b if ("_" in b or len(b) > 3 or "_" not in a) else a.rsplit("_", 1)[0] + "_" + b
        return [a, b_full]
    if "/" in t.group(1):
        return []
    w = re.match(r"([a-z_][a-z0-9_]*)\b(?!\.)", t.group(1))
    return [w.group(1)] if w else []


def field_sets(sec, known=()):
    """Tables (headings) and fields named in "Fields". A table heading is a top-level line `- `table`: …`; a NESTED line
    of that shape also is one when `table` is a table of the schema (`known`) and the line is not inside another
    table's column list — otherwise a map that nests its tables under a bullet is silently not checked at all."""
    tables, fields, cur, cur_indent, nested = set(), set(), None, 0, set()
    for line in sec.splitlines():
        for d in re.findall(r"`([a-z][a-z0-9_]+)\.([a-z_][a-z0-9_]*)`", line):      # `table.field` anywhere
            fields.add(f"{d[0]}.{d[1]}")
        t = re.match(r"^\s*-\s+`([a-z][a-z0-9_]+)`[^`:(]*(?:\([^)]*\))?[^`:]*:\s*(.*)$", line)
        indent = len(line) - len(line.lstrip())
        top = not re.match(r"^\s{2,}", line)
        if t and (top or (t.group(1) in known and (cur is None or indent <= cur_indent))):
            cur, cur_indent = t.group(1), indent
            if not top:
                nested.add(cur)
            tables.add(cur)
            for s in split_segments(t.group(2)):
                for f in first_field(s):
                    fields.add(f"{cur}.{f}")
            continue
        if re.match(r"^-\s", line):            # another top-level item — the table ended
            cur = None
            continue
        if cur and re.match(r"^\s{2,}[^-\s]", line):          # continuation of the table's field line
            for s in split_segments(line):
                for f in first_field(s):
                    fields.add(f"{cur}.{f}")
            continue
        if cur and re.match(r"^\s{2,}-\s+`", line):
            outside = re.sub(r"`[^`]*`", lambda mm: "\0" * len(mm.group(0)), line)
            cut = re.search(r"\s[—–+]\s|\(", outside)
            head = line[: cut.start()] if cut else line
            for tick in re.findall(r"`([^`]+)`", head):
                w = re.match(r"([a-z_][a-z0-9_]*)\b", tick)
                if w:
                    fields.add(f"{cur}.{w.group(1)}")
    # `headed` — only tables with a heading line: this is what tells OWN from SHARED tables.
    return {"tables": tables | {f.split(".", 1)[0] for f in fields}, "headed": set(tables), "fields": fields,
            "nested": nested}


# ---- schema from migrations --------------------------------------------------------------------------------------
ID = r'"?([A-Za-z_][A-Za-z0-9_]*)"?'
QNAME = rf'(?:"?\w+"?\.)?{ID}'
# Not columns: constraint lines and definition continuations inside CREATE TABLE.
NOT_COL = {"constraint", "primary", "foreign", "unique", "check", "exclude", "like", "on", "references",
           "deferrable", "initially", "not", "default", "using", "with"}
TAGS = (("pk", r"\bprimary\s+key\b"), ("nn", r"\bnot\s+null\b"), ("default", r"\bdefault\b"),
        ("unique", r"\bunique\b"), ("check", r"\bcheck\b"), ("fk", r"\breferences\b"))


def col_tags(definition):
    return {t for t, rx in TAGS if re.search(rx, definition, re.I)}


def top_level_split(body):
    """Top-level commas (outside parentheses and quotes) — the boundary of an ALTER clause / CREATE line."""
    parts, cur, depth, q = [], "", 0, None
    for ch in body:
        if q:
            q = None if ch == q else q
        elif ch in "'\"":
            q = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        cur += ch
    return parts + [cur]


def table_constraint(clause, cols):
    """`[CONSTRAINT n] PRIMARY KEY|UNIQUE|FOREIGN KEY (a, b)` / `CHECK (expr)` -> column tags."""
    m = re.search(r"\b(primary\s+key|unique|foreign\s+key)\s*\(([^)]*)\)", clause, re.I)
    if m:
        tag = {"p": "pk", "u": "unique", "f": "fk"}[m.group(1)[0].lower()]
        for c in re.findall(r'"?([A-Za-z_]\w*)"?', m.group(2)):
            cols.setdefault(c.lower(), set()).add(tag)
        return True
    m = re.search(r"\bcheck\s*\((.*)\)", clause, re.I | re.S)
    if m:
        for c in re.findall(r"[A-Za-z_]\w*", m.group(1)):
            if c.lower() in cols:
                cols[c.lower()].add("check")
        return True
    return False


def schema(migrations_root: str):
    """Columns of each table with their DB constraints after all migrations, in order. Two formats: SQL files
    `*/up.sql` (directory order) and Alembic revisions `*.py` (order of the `down_revision` chain). SQL wins when both
    are present. Returns (tables, number of migration files, format: sql | alembic | none)."""
    files = []
    for dp, _, fs in os.walk(migrations_root):
        if "up.sql" in fs:
            files.append(os.path.join(dp, "up.sql"))
    files.sort(key=lambda p: os.path.basename(os.path.dirname(p)))
    tables = {}
    if files:
        for f in files:
            apply_sql(tables, Path(f).read_text(errors="ignore"))
        return tables, len(files), "sql"
    revs, named = alembic_revisions(migrations_root), {}
    for _, fn in revs:
        apply_alembic(tables, fn, named)
    return tables, len(revs), ("alembic" if revs else "none")


def apply_sql(tables, sql):
    """Apply the DDL of one SQL text (CREATE / ALTER / DROP TABLE) to `tables` in place."""
    sql = re.sub(r"--[^\n]*", "", sql)
    events = []
    for m in re.finditer(rf"create\s+table\s+(?:if\s+not\s+exists\s+)?{QNAME}\s*\((.*?)\n\s*\)\s*;", sql, re.I | re.S):
        events.append((m.start(), "create", m.group(1).lower(), m.group(2)))
    for m in re.finditer(rf"alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?{QNAME}\s+(.*?);", sql, re.I | re.S):
        events.append((m.start(), "alter", m.group(1).lower(), m.group(2)))
    for m in re.finditer(rf"drop\s+table\s+(?:if\s+exists\s+)?{QNAME}", sql, re.I):
        events.append((m.start(), "drop", m.group(1).lower(), ""))
    for _, kind, t, body in sorted(events):
        if kind == "drop":
            tables.pop(t, None)
            continue
        cols = tables.setdefault(t, {})
        for clause in top_level_split(body):
            c = clause.strip()
            if kind == "create":
                if re.match(r"(constraint|primary|foreign|unique|check|exclude)\b", c, re.I):
                    table_constraint(c, cols)
                    continue
                w = re.match(rf"{ID}\s", c + " ")
                if w and w.group(1).lower() not in NOT_COL:
                    cols[w.group(1).lower()] = col_tags(c[w.end():])
                continue
            a = re.match(rf"add\s+column\s+(if\s+not\s+exists\s+)?{ID}(.*)", c, re.I | re.S)
            if a:
                # `ADD COLUMN IF NOT EXISTS` on an existing column is a no-op: the earlier definition stays.
                if not (a.group(1) and a.group(2).lower() in cols):
                    cols[a.group(2).lower()] = col_tags(a.group(3))
                continue
            r = re.match(rf"rename\s+column\s+{ID}\s+to\s+{ID}", c, re.I)
            if r:
                if r.group(1).lower() in cols:
                    cols[r.group(2).lower()] = cols.pop(r.group(1).lower())
                continue
            d = re.match(rf"drop\s+column\s+(?:if\s+exists\s+)?{ID}", c, re.I)
            if d:
                cols.pop(d.group(1).lower(), None)
                continue
            al = re.match(rf"alter\s+column\s+{ID}\s+(set|drop)\s+(not\s+null|default)", c, re.I)
            if al and al.group(1).lower() in cols:
                tag = "nn" if "null" in al.group(3).lower() else "default"
                (cols[al.group(1).lower()].add if al.group(2).lower() == "set" else cols[al.group(1).lower()].discard)(tag)
                continue
            if re.match(r"add\s+", c, re.I):
                table_constraint(c, cols)


# ---- Alembic revisions (Python): read with `ast`, never imported or run -----------------------------------------
def _const(node):
    """A literal argument (str, bool, None, number, list/tuple of them) or None when it is an expression."""
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None


def _callee(node):
    """`sa.Column(...)` -> 'Column', `op.add_column(...)` -> 'add_column', `Column(...)` -> 'Column'."""
    f = node.func
    return f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")


def _kw(call, name):
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return None


def _names(node):
    v = _const(node)
    if isinstance(v, str):
        return [v]
    return [x for x in v if isinstance(x, str)] if isinstance(v, (list, tuple)) else []


def alembic_column(call):
    """`sa.Column("name", Type, sa.ForeignKey(...), nullable=False, primary_key=True, server_default=..., unique=True)`
    -> (name, tags). `default=` is a client-side default, not a DB constraint, so it is not a tag."""
    if not call.args or not isinstance(_const(call.args[0]), str):
        return None, set()
    tags = set()
    if _const(_kw(call, "nullable") or ast.Constant(True)) is False:
        tags.add("nn")
    if _const(_kw(call, "primary_key") or ast.Constant(False)) is True:
        tags.add("pk")
    if _const(_kw(call, "unique") or ast.Constant(False)) is True:
        tags.add("unique")
    sd = _kw(call, "server_default")
    if sd is not None and not (isinstance(sd, ast.Constant) and sd.value is None):
        tags.add("default")
    if any(isinstance(a, ast.Call) and _callee(a) == "ForeignKey" for a in call.args[1:]):
        tags.add("fk")
    return _const(call.args[0]).lower(), tags


def _table_constraint_call(call, cols):
    kind = _callee(call)
    tag = {"PrimaryKeyConstraint": "pk", "UniqueConstraint": "unique", "ForeignKeyConstraint": "fk"}.get(kind)
    if tag:
        names = _names(call.args[0]) if kind == "ForeignKeyConstraint" and call.args else \
            [n for a in call.args for n in _names(a)]
        for c in names:
            cols.setdefault(c.lower(), set()).add(tag)
    elif kind == "CheckConstraint" and call.args and isinstance(_const(call.args[0]), str):
        for c in re.findall(r"[A-Za-z_]\w*", _const(call.args[0])):
            if c.lower() in cols:
                cols[c.lower()].add("check")


def _op_calls(stmts, batch=None):
    """(table-or-None, op name, call) in source order; `with op.batch_alter_table("t") as b:` binds `b` to "t"."""
    for st in stmts:
        if isinstance(st, ast.With):
            bound = dict(batch or {})
            for item in st.items:
                ce = item.context_expr
                if isinstance(ce, ast.Call) and _callee(ce) == "batch_alter_table" and ce.args \
                        and isinstance(item.optional_vars, ast.Name) and isinstance(_const(ce.args[0]), str):
                    bound[item.optional_vars.id] = _const(ce.args[0])
            yield from _op_calls(st.body, bound)
        elif isinstance(st, (ast.If, ast.For, ast.Try)):
            yield from _op_calls(getattr(st, "body", []), batch)
        elif isinstance(st, ast.Expr) and isinstance(st.value, ast.Call) and isinstance(st.value.func, ast.Attribute):
            owner = st.value.func.value
            if isinstance(owner, ast.Name) and owner.id == "op":
                yield None, st.value.func.attr, st.value
            elif isinstance(owner, ast.Name) and batch and owner.id in batch:
                yield batch[owner.id], st.value.func.attr, st.value


# Constraint names Postgres gives when the migration names none: `{table}_pkey`, `{table}_{cols}_fkey`,
# `{table}_{cols}_key` (unique), `{table}_{cols}_check`. A drop by such a name is resolved through them.
DEFAULT_CNAME = {"pk": "{t}_pkey", "fk": "{t}_{c}_fkey", "unique": "{t}_{c}_key", "check": "{t}_{c}_check"}
TABLE_ARG = {"create_primary_key": 1, "create_unique_constraint": 1, "create_check_constraint": 1,
             "create_foreign_key": 1, "create_index": 1, "drop_constraint": 1, "drop_index": 1}


def _cname(node):
    """A constraint or index name: a literal, or `op.f("name")`."""
    if isinstance(node, ast.Call) and _callee(node) == "f" and node.args:
        node = node.args[0]
    v = _const(node) if node is not None else None
    return v if isinstance(v, str) else None


def _register(named, t, cname, tag, cols):
    """Remember which columns a constraint covers, under its own name or the default one."""
    cols = [c.lower() for c in cols]
    if not cols:
        return
    key = (cname or DEFAULT_CNAME[tag].format(t=t, c="_".join(cols))).lower()
    old_tag, old_cols = named.get((t, key), (tag, []))
    named[(t, key)] = (tag, old_cols + [c for c in cols if c not in old_cols])


def _drop_named(tables, named, t, cname, type_):
    """`drop_constraint` / `drop_index`: take the constraint's tag off its columns, unless another constraint of the
    same kind still covers the column. An unknown name with no default-name match is left alone (the tag stays: at
    worst a column is asked for that no longer needs it)."""
    cols = tables.get(t, {})
    hit = named.pop((t, cname.lower()), None)
    if hit is None:
        for tag, fmt in DEFAULT_CNAME.items():
            if type_ and {"foreignkey": "fk", "unique": "unique", "primary": "pk", "check": "check"}.get(type_) != tag:
                continue
            if tag == "pk" and cname.lower() == fmt.format(t=t, c=""):
                hit = ("pk", [c for c, tg in cols.items() if "pk" in tg])
                break
            head, tail = f"{t}_", fmt.format(t="", c="")[1:]
            if cname.lower().startswith(head) and cname.lower().endswith(tail):
                c = cname.lower()[len(head):-len(tail)]
                if c in cols:
                    hit = (tag, [c])
                    break
    if hit is None:
        return
    tag, hcols = hit
    still = {c for (tt, _), (tg, cs) in named.items() if tt == t and tg == tag for c in cs}
    for c in hcols:
        if c in cols and c not in still:
            cols[c].discard(tag)


def apply_alembic(tables, upgrade_fn, named=None):
    """Apply the `op.*` calls of one revision's `upgrade()` to `tables` in place. `named` carries constraint names
    across revisions, so a later `drop_constraint` / `drop_index` takes the right tag off. `op.execute("<SQL>")` with
    a literal string goes through the SQL reader; anything built at run time is not seen."""
    named = {} if named is None else named
    for bound, name, call in _op_calls(upgrade_fn.body):
        args = list(call.args)
        if name == "execute":
            if args and isinstance(_const(args[0]), str):
                apply_sql(tables, _const(args[0]) + ";")
            continue
        if name == "rename_table":
            old, new = (_const(args[0]), _const(args[1])) if len(args) >= 2 else (None, None)
            if isinstance(old, str) and isinstance(new, str) and old.lower() in tables:
                tables[new.lower()] = tables.pop(old.lower())
                for (tt, cn) in [k for k in named if k[0] == old.lower()]:
                    named[(new.lower(), cn)] = named.pop((tt, cn))
            continue
        # The table argument: `table_name=` when given; else positional (first for most ops, second for the ops that
        # start with a constraint or index name); the batch table for `batch_op.*`.
        pos = TABLE_ARG.get(name, 0)
        cname = _cname(args[0]) if pos == 1 and args else _cname(_kw(call, "constraint_name") or _kw(call, "index_name"))
        if bound is not None:
            table, rest = bound, (args[1:] if pos == 1 else args)
        else:
            tname = _const(_kw(call, "table_name")) if _kw(call, "table_name") is not None else \
                (_const(args[pos]) if len(args) > pos else None)
            if not isinstance(tname, str):
                continue
            table, rest = tname, args[pos + 1:]
        t = table.lower()
        if name == "drop_table":
            tables.pop(t, None)
            for k in [k for k in named if k[0] == t]:
                named.pop(k)
            continue
        if name in ("drop_constraint", "drop_index"):
            if cname:
                _drop_named(tables, named, t, cname, _const(_kw(call, "type_")) if name == "drop_constraint" else
                            "unique")
            continue
        cols = tables.setdefault(t, {})
        if name in ("create_table", "add_column"):
            parts = rest if name == "create_table" else rest[:1]
            for a in parts:
                if isinstance(a, ast.Call) and _callee(a) == "Column":
                    c, tags = alembic_column(a)
                    if c:
                        cols[c] = tags
                        for tag in tags & {"pk", "fk", "unique"}:
                            _register(named, t, None, tag, [c])
                elif isinstance(a, ast.Call) and name == "create_table":
                    _table_constraint_call(a, cols)
                    kind = {"PrimaryKeyConstraint": "pk", "UniqueConstraint": "unique",
                            "ForeignKeyConstraint": "fk"}.get(_callee(a))
                    if kind:
                        ccols = _names(a.args[0]) if kind == "fk" and a.args else [n for x in a.args for n in _names(x)]
                        _register(named, t, _cname(_kw(a, "name")), kind, ccols)
        elif name == "drop_column":
            c = _const(rest[0]) if rest else None
            if isinstance(c, str):
                cols.pop(c.lower(), None)
                for k, (tg, cs) in list(named.items()):
                    if k[0] == t and c.lower() in cs:
                        named[k] = (tg, [x for x in cs if x != c.lower()])
        elif name == "alter_column":
            c = _const(rest[0]) if rest else _const(_kw(call, "column_name") or ast.Constant(None))
            if not isinstance(c, str) or c.lower() not in cols:
                continue
            c = c.lower()
            nn = _kw(call, "nullable")
            if nn is not None and isinstance(_const(nn), bool):
                (cols[c].discard if _const(nn) else cols[c].add)("nn")
            sd = _kw(call, "server_default")
            if sd is not None:
                (cols[c].discard if isinstance(sd, ast.Constant) and sd.value is None else cols[c].add)("default")
            new = _const(_kw(call, "new_column_name") or ast.Constant(None))
            if isinstance(new, str):
                cols[new.lower()] = cols.pop(c)
                for k, (tg, cs) in list(named.items()):
                    if k[0] == t and c in cs:
                        named[k] = (tg, [new.lower() if x == c else x for x in cs])
        elif name in ("create_primary_key", "create_unique_constraint", "create_index", "create_foreign_key"):
            if name == "create_index" and _const(_kw(call, "unique") or ast.Constant(False)) is not True:
                continue
            if name == "create_foreign_key":
                # (name, source, referent, local_cols, remote_cols): the local columns follow the referent table.
                names = _names(rest[1]) if len(rest) > 1 else _names(_kw(call, "local_cols") or ast.Constant(None))
            else:
                names = _names(rest[0]) if rest else _names(_kw(call, "columns") or ast.Constant(None))
            tag = {"create_primary_key": "pk", "create_unique_constraint": "unique", "create_index": "unique",
                   "create_foreign_key": "fk"}[name]
            for c in names:
                cols.setdefault(c.lower(), set()).add(tag)
            _register(named, t, cname, tag, names)
        elif name == "create_check_constraint":
            expr = _const(rest[0]) if rest else None
            if isinstance(expr, str):
                hit = [c for c in re.findall(r"[A-Za-z_]\w*", expr) if c.lower() in cols]
                for c in hit:
                    cols[c.lower()].add("check")
                _register(named, t, cname, "check", hit)


def alembic_revisions(migrations_root: str):
    """Alembic revision files under the folder, as (path, upgrade FunctionDef), in `down_revision` chain order (a
    merge revision comes after all its parents; ties by file name). Files are parsed, never imported."""
    found = {}
    for dp, _, fs in os.walk(migrations_root):
        for fn in sorted(fs):
            if not fn.endswith(".py") or fn.startswith("__"):
                continue
            path = os.path.join(dp, fn)
            try:
                tree = ast.parse(Path(path).read_text(errors="ignore"), filename=path)
            except SyntaxError:
                continue
            rev, down, up = None, None, None
            for node in tree.body:
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    for tg in targets:
                        if isinstance(tg, ast.Name) and tg.id == "revision":
                            rev = _const(node.value)
                        elif isinstance(tg, ast.Name) and tg.id == "down_revision":
                            down = _const(node.value)
                elif isinstance(node, ast.FunctionDef) and node.name == "upgrade":
                    up = node
            if isinstance(rev, str) and up is not None:
                parents = [down] if isinstance(down, str) else [d for d in (down or ()) if isinstance(d, str)]
                found[rev] = (path, up, parents)
    order, done = [], set()
    pending = sorted(found, key=lambda r: os.path.basename(found[r][0]))
    while pending:
        ready = [r for r in pending if all(p in done or p not in found for p in found[r][2])]
        if not ready:                                    # a cycle: keep file-name order for the rest
            ready = pending[:1]
        r = ready[0]
        order.append((found[r][0], found[r][1]))
        done.add(r)
        pending.remove(r)
    return order


# ---- routers and written tables ----------------------------------------------------------------------------------
def cited_files(sec, backend_root):
    """Files cited in the sub-block (by name/suffix) that exist in the backend repository."""
    out = set()
    for p in re.findall(r"`([^`\s]+\.(?:js|ts|py))(?::[\d,\- ]+)?`", sec) + re.findall(r"`([\w./-]+\.(?:js|ts|py)):", sec):
        base = os.path.basename(p)
        for dp, dirs, fs in os.walk(backend_root):
            dirs[:] = [d for d in dirs if d not in ("node_modules", ".git", "migrations")]
            if base in fs:
                full = os.path.join(dp, base)
                if full.endswith(p.lstrip("./")) or "/" not in p:
                    out.add(full)
    return out


ROUTER_VAR = re.compile(r"\b(?:const|let|var)\s+(\w+)\s*=\s*(?:express\s*\.\s*)?Router\s*\(")


# Python decorator routes: `@router.get("/p")`, `@app.patch("/p")` (FastAPI / a hand-made route table) and
# `@app.route("/p", methods=["GET", "POST"])` (Flask: GET when `methods` is absent).
PY_VERB = re.compile(r"^[ \t]*@\s*\w+(?:\.\w+)*\s*\.\s*(get|post|put|patch|delete)\s*\(\s*['\"](/[^'\"]*)['\"]", re.I | re.M)
PY_ROUTE = re.compile(r"^[ \t]*@\s*\w+(?:\.\w+)*\s*\.\s*route\s*\(\s*['\"](/[^'\"]*)['\"]([^)]*)\)", re.I | re.M)
PY_METHODS = re.compile(r"methods\s*=\s*[\[(]([^\])]*)[\])]", re.I)


def routes_in(src):
    """`<var>.<method>('path'` for EVERY variable created by `Router()`, not only `router`; plus Python decorators."""
    names = set(ROUTER_VAR.findall(src)) | {"router"}
    rx = re.compile(rf"\b(?:{'|'.join(map(re.escape, names))})\s*\.\s*(get|post|put|patch|delete)\s*\(\s*['\"`]([^'\"`]+)['\"`]", re.I)
    out = list(rx.findall(src)) + PY_VERB.findall(src)
    for path, rest in PY_ROUTE.findall(src):
        m = PY_METHODS.search(rest)
        for verb in (re.findall(r"['\"](\w+)['\"]", m.group(1)) if m else ["GET"]):
            out.append((verb, path))
    return out


IMPORT = re.compile(r"""(?:from|require\()\s*['"](\.{1,2}/[^'"]+)['"]""")


def imported_modules(path):
    """Modules the router file imports by a relative path (one level): services often write to the DB instead of
    the router."""
    out, base = [], os.path.dirname(path)
    for rel in IMPORT.findall(open(path, errors="ignore").read()):
        stem = os.path.normpath(os.path.join(base, rel))
        for cand in (stem, stem + ".js", stem + ".ts", os.path.join(stem, "index.js"), os.path.join(stem, "index.ts")):
            if os.path.isfile(cand):
                out.append(cand)
                break
    return out


WRITE = re.compile(r"\b(?:insert\s+into|update|delete\s+from)\s+(?:\"?public\"?\.)?\"?([a-z_][a-z0-9_]*)\"?", re.I)
KNEX = re.compile(r"\b(?:knex|trx|db)\(\s*['\"]([a-z_][a-z0-9_]*)['\"]\s*\)", re.I)
INSERT_SQL = re.compile(r"\binsert\s+into\s+(?:\"?public\"?\.)?\"?([a-z_][a-z0-9_]*)\"?", re.I)


def _chain(src, m):
    lines = src[m.end():].split("\n")
    chain = lines[0]
    for ln in lines[1:]:
        if not ln.lstrip().startswith("."):
            break
        chain += "\n" + ln
    return chain


def inserted_tables(src):
    """Tables the file INSERTS into — the feature owns the entity. An UPDATE of a shared table gives no ownership."""
    out = {t.lower() for t in INSERT_SQL.findall(src)}
    for m in KNEX.finditer(src):
        if re.search(r"\.\s*(?:insert|upsert)\s*\(", _chain(src, m)):
            out.add(m.group(1).lower())
    return out


def written_tables(src):
    """Tables the file WRITES to: raw SQL and query-builder chains (rest of the line + continuation lines `.x`)."""
    out = {t.lower() for t in WRITE.findall(src)}
    for m in KNEX.finditer(src):
        if re.search(r"\.\s*(?:insert|update|del|delete|upsert)\s*\(", _chain(src, m)):
            out.add(m.group(1).lower())
    return out


REASON = re.compile(r"\s[—–-]\s|\bbecause\b|\breason\b|\bdue to\b|\bбо\b|\bпричин|\bчерез\b", re.I)   # COMPAT: Ukrainian reason words (бо, причин, через)
EXCL = re.compile(r"\bexclu(?:ded?|sion)\b|\bвиключ", re.I)       # COMPAT alternative: виключ(ено)


def exclusions(block):
    """Lines "Excluded: `x` — reason" in the anchors block -> (ticks with a reason, lines without a reason, all
    named ticks). An exclusion without a reason is not an exclusion. The reason may itself hold backticked fragments
    (`— covered by `GET /api/x``): only the ticks BEFORE the reason separator are excluded items."""
    ok, bare, named = set(), [], set()
    for line in block.splitlines():
        if not EXCL.search(line):
            continue
        masked = re.sub(r"`[^`]*`", lambda m: " " * len(m.group(0)), line)     # a separator inside ticks is no separator
        kw = EXCL.search(masked)
        sep = REASON.search(masked, kw.end())
        head = line[: sep.start()] if sep else line
        ticks = re.findall(r"`([^`]+)`", head[kw.end():])
        named |= set(ticks)
        if ticks and sep:
            ok |= set(ticks)
        elif ticks:
            bare.append(line.strip()[:120])
    return ok, bare, named


def backend_repo(cfg: _config.Config, code: str) -> Path:
    repos = cfg.get("repos.list") or []
    if not isinstance(repos, list) or not repos:
        raise _config.ConfigError("repos.list is empty: declare the repositories as [[repos.list]] tables "
                                  "(name, path, role) in feature-flow.toml")
    be = [r for r in repos if isinstance(r, dict) and str(r.get("role", "")).lower() == "backend"]
    if not be:
        raise _config.ConfigError("repos.list has no entry with role = \"backend\"")
    return Path(code) / str(be[0].get("path") or be[0].get("name") or "backend")


def analyse(cfg, note_path, code):
    note = _common.read_text(note_path, "note")
    be = backend_repo(cfg, code)
    mig = be / str(cfg.get("repos.migrations_dir", "migrations"))
    blk = anchors_block(note)
    secs = split_sections(blk) if blk else {}
    if "entry" not in secs:
        raise _common.InputError("the note has no 'Anchors' block with 'Entry points' — there is no verdict")
    if not be.is_dir():
        raise _common.InputError(
            f"backend repository {be} does not exist: --code is the folder that HOLDS the repositories (the run folder "
            f"or a slice of it), and the `backend` row's path ({be.relative_to(code) if be.is_relative_to(code) else be}) "
            "is joined to it — there is no verdict")
    if not mig.is_dir():
        raise _common.InputError(f"migrations directory {mig} does not exist (repos.migrations_dir) — there is no verdict")
    tables, nmig, mig_format = schema(str(mig))
    if not nmig:
        raise _common.InputError(
            f"no migrations this script can read under {mig} (SQL `*/up.sql` or Alembic revisions `*.py`) — there is "
            "no verdict. Other schema sources (an ORM schema file, Django/Rails migrations) are checked by hand at the "
            "Phase 1 gate; say so in the gate report")

    src_root = be / str(cfg.get("repos.source_dir", "src"))
    routers = {f: routes_in(open(f, errors="ignore").read())
               for f in cited_files(secs["entry"], str(src_root if src_root.is_dir() else be))}
    routers = {f: r for f, r in routers.items() if r}
    note_rest = rest_set(secs["entry"])
    fs = field_sets(secs.get("fields", ""), known=set(tables))
    note_fields = fs["fields"]
    # Three kinds of tables: OWN (heading in "Fields" or inserted into by the feature's routers) -> completeness;
    # SHARED (mentioned only as `table.field`) -> only "the named column exists"; edge tables -> out of scope.
    headed = {t for t in fs["headed"] if t in tables}
    inserted = set()
    scanned = set(routers)
    for f in routers:
        scanned |= set(imported_modules(f))
    for f in scanned:
        src = open(f, errors="ignore").read()
        inserted |= {t for t in inserted_tables(src) if t in tables}
    own_all = headed | inserted
    dotted = {f.split(".")[0] for f in note_fields if f.split(".")[0] in tables}
    shared = dotted - own_all
    nested = sorted(fs["nested"] & headed)
    rep = {"note": note_path, "code": code, "migrations": nmig, "migrations_format": mig_format,
           "tables_in_schema": len(tables),
           "nested_table_headings": nested,
           "routers": [os.path.relpath(f, code) for f in sorted(routers)],
           "own_tables": {"heading": sorted(headed), "inserted_by_routers": sorted(inserted), "scanned_files": len(scanned)},
           "shared_tables": sorted(shared)}
    if not routers:
        # Routes are half of what this gate checks. With no router file parsed, "0 uncovered" would only mean "looked
        # at nothing" — that is no verdict, never a pass.
        raise _common.InputError(
            "no router file was cited in 'Entry points' or none of the cited files holds a route the script can "
            "read (.js/.ts `router.<method>(path)`, Python `@router.<method>(path)` / `@app.route(path)`) — routes "
            f"cannot be checked, so there is no verdict (which is not 'complete'). Tables recognised: own "
            f"{sorted(own_all) or '-'}, shared {sorted(shared) or '-'}. Cite the router files as "
            "`path/to/routes.py:LINE` in 'Entry points', or check the routes by hand and say so.")

    excl, bare, excl_named = exclusions(blk)
    note_fields = {f for f in note_fields if f not in excl_named}     # named in an exclusion is not "covered"
    gaps, n_excl, lines, miss_out = 0, 0, [], {"routes": [], "columns": [], "shared_columns": []}
    for f, routes in sorted(routers.items()):
        miss = sorted({(m.upper(), p) for m, p in routes
                       if not any(rest_match((m.upper(), norm_path(p)), r) for r in note_rest)})
        ex = [x for x in miss if route_excluded(x, os.path.relpath(f, code), excl)]
        miss = [x for x in miss if x not in ex]
        lines.append(f"  routes {os.path.relpath(f, code)}: in code {len(set(routes))} · covered in map "
                     f"{len(set(routes)) - len(miss) - len(ex)}" + (f" · excluded with reason {len(ex)}" if ex else ""))
        for m, p in miss:
            lines.append(f"      ✗ {m} {p}")
            miss_out["routes"].append(f"{m} {p} ({os.path.relpath(f, code)})")
        gaps += len(miss)
        n_excl += len(ex)
    for t in sorted(own_all):
        constrained = sorted(c for c, tg in tables[t].items() if tg)
        free = sorted(c for c, tg in tables[t].items() if not tg)
        have = {f.split(".", 1)[1] for f in note_fields if f.startswith(t + ".")}
        ex = [c for c in constrained if c not in have and f"{t}.{c}" in excl]
        miss = [c for c in constrained if c not in have and c not in ex]
        tag = "" if t in headed else "  ! routers insert into this table but 'Fields' has no heading for it"
        lines.append(f"  fields {t} (own): with constraints {len(constrained)} · in map "
                     f"{len(constrained) - len(miss) - len(ex)}" + (f" · excluded with reason {len(ex)}" if ex else "")
                     + f" · without constraints {len(free)} (not required, in map {len([c for c in free if c in have])}){tag}")
        if miss:
            lines.append("      ✗ " + ", ".join(c + " [" + "/".join(sorted(tables[t][c])) + "]" for c in miss))
            miss_out["columns"] += [f"{t}.{c}" for c in miss]
        gaps += len(miss)
        n_excl += len(ex)
    if bare:
        lines.append(f"  ! exclusions WITHOUT a reason (not counted): {len(bare)}")
        lines += [f"      · {b}" for b in bare]
    for t in sorted(shared):
        named = sorted(f.split(".", 1)[1] for f in note_fields if f.startswith(t + "."))
        bad = [c for c in named if c not in tables[t]]
        lines.append(f"  fields {t} (shared): named {named} · missing from migrations: {bad or 'none'}")
        miss_out["shared_columns"] += [f"{t}.{c}" for c in bad]
        gaps += len(bad)
    rep.update(uncovered=miss_out, excluded_with_reason=n_excl, exclusions_without_reason=bare,
               not_verified=NOT_VERIFIED)
    return rep, lines, gaps


# What is NOT checked is printed always, so that "0 uncovered" is not read as "anchors complete".
NOT_VERIFIED = ("data-layer operations · states · permissions · integration edges · UI affordances · "
                "validation-schema names (they are not columns) · DDL outside the migrations · DDL built at run time "
                "inside an Alembic revision · surfaces the map did not mention at all (use task-commits-check.py for those)")


def main(argv):
    cfg_arg, argv = _common.split_config_arg(argv)
    ap = _common.make_parser("anchors-check.py", __doc__, "anchors-check.py --note NOTE.md --code DIR [--config FILE]")
    ap.add_argument("--note", required=True, help="feature note with an Anchors block")
    ap.add_argument("--code", required=True, help="directory holding the repositories (checkout of the slice)")
    a = ap.parse_args(argv)
    cfg = _config.load(cfg_arg)
    rep, lines, gaps = analyse(cfg, a.note, a.code)
    _common.info(f"source: note {a.note} · code {a.code} · migrations {rep['migrations']} "
                 f"({rep['migrations_format']}) · tables in schema "
                 f"{rep['tables_in_schema']}")
    _common.info(f"feature routers (from 'Entry points'): {rep['routers'] or '— none cited with router.<method>: routes not checked'}")
    _common.info(f"tables: own — heading {rep['own_tables']['heading'] or '-'}, inserted by routers and their modules "
                 f"({rep['own_tables']['scanned_files']} files) {rep['own_tables']['inserted_by_routers'] or '-'} · "
                 f"shared {rep['shared_tables'] or '-'}")
    if rep["nested_table_headings"]:
        _common.info(f"  note: table heading(s) nested under another bullet, read as own tables: "
                     f"{rep['nested_table_headings']}")
    for l in lines:
        _common.info(l)
    _common.info("  NOT checked mechanically: " + NOT_VERIFIED)
    uncovered = rep["uncovered"]
    viol = [f"uncovered route: {x}" for x in uncovered["routes"]] + \
           [f"uncovered column with a constraint: {x}" for x in uncovered["columns"]] + \
           [f"shared column missing from migrations: {x}" for x in uncovered["shared_columns"]]
    code = _common.EXIT_VIOLATION if gaps else _common.EXIT_OK
    _common.emit({"gate": GATE, "status": "violation" if viol else "pass", "violations": viol, **rep})
    return code


if __name__ == "__main__":
    _common.run(main)
