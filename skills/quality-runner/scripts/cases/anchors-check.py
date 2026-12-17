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

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common  # noqa: E402
import _config  # noqa: E402

GATE = "anchors-check"

# ---- anchors block of the note. ----
SECTIONS = {
    "entry": r"Entry points",
    "states": r"States",
    "fields": r"Fields",
    "perm": r"Permission",
    "edges": r"Integration",
    "ui": r"UI[ -]affordances?",
}
HEAD = re.compile(
    r"^\s*(?:#{2,4}\s+)?(?:-\s+)?(?:\*\*)?\s*"
    r"(?:(?:Anchor\s*)?\d+\s*[.)·—–-]\s*|[①②③④⑤⑥]\s*)?(?:\*\*)?\s*"
    r"(?P<name>" + "|".join(SECTIONS.values()) + r")", re.M)
REST = re.compile(r"\b(GET|POST|PUT|PATCH|DELETE)\s+`?(/[^\s`),;]*)")
ABSENT = re.compile(r"\babsent\b|\bmissing\b|\bnone\b")


def anchors_block(text):
    match = re.search(r"^###\s+Anchors.*$", text, re.M)
    if not match:
        return None
    rest = text[match.end():]
    end = re.search(r"^##\s", rest, re.M)
    return rest[: end.start()] if end else rest


def split_sections(block):
    # Only the FIRST heading of each sub-block counts; a later match of the name inside the text is content.
    heads, seen = [], set()
    for heading in HEAD.finditer(block):
        key = next(section_key for section_key, pattern in SECTIONS.items() if re.match(pattern, heading.group("name")))
        if key not in seen:
            seen.add(key)
            heads.append((key, heading))
    out = {}
    for i, (key, heading) in enumerate(heads):
        out[key] = block[heading.end(): heads[i + 1][1].start() if i + 1 < len(heads) else len(block)]
    return out


def norm_path(path):
    path = re.sub(r":\w+", ":p", path.strip().rstrip("/"))
    path = re.sub(r"\[\.{0,3}\w+\]", ":p", path)
    path = re.sub(r"\{\w+\}", ":p", path)        # `/report/{id}` is the same page
    path = re.sub(r"<(?:\w+:)?\w+>", ":p", path)  # Flask `/report/<int:id>`
    return path.lower() or "/"


def rest_set(sec):
    """Routes the map names as its own: `METHOD /path` anywhere in the section except on `Excluded:` lines (a route
    named only to exclude it is excluded, not covered)."""
    kept = "\n".join(line for line in sec.splitlines() if not EXCL.search(line))
    return {(match.group(1), norm_path(match.group(2))) for match in REST.finditer(kept)}


# An excluded route in the form the check prints: `METHOD /path` or `METHOD /path (path/to/router.py)`.
ROUTE_TICK = re.compile(r"^\s*(GET|POST|PUT|PATCH|DELETE)\s+(/\S*)(?:\s+\(([^)]+)\))?\s*$", re.I)


def route_excluded(route, router_rel, excl):
    """Is (method, path) of the router file `router_rel` named in an `Excluded:` line with a reason? A tick may carry
    the file in parentheses (then it must be this router) or omit it; a bare path (no method) excludes every method."""
    method, path = route
    for tick in excl:
        tick_match = ROUTE_TICK.match(tick)
        if tick_match:
            same_file = not tick_match.group(3) or norm_rel(router_rel).endswith(norm_rel(tick_match.group(3)))
            if same_file and rest_match((method, norm_path(path)), (tick_match.group(1).upper(), norm_path(tick_match.group(2)))):
                return True
        elif tick.strip().startswith("/") and norm_path(tick) == norm_path(path):
            return True
    return False


def norm_rel(path):
    return path.strip().replace(os.sep, "/").lstrip("./")


def rest_match(route, note_route):  # a path without the router mount prefix: match by suffix
    return route[0] == note_route[0] and (route[1].endswith(note_route[1]) or note_route[1].endswith(route[1]))


def split_segments(text):
    """Segments split at `;`, `·` and `,` — only outside backticks and parentheses (a parenthesis may hold a
    historical name of the field, which is not a column)."""
    segs, cur, depth, tick = [], "", 0, False
    for char in text:
        if char == "`":
            tick = not tick
        elif not tick and char == "(":
            depth += 1
        elif not tick and char == ")":
            depth = max(0, depth - 1)
        elif not tick and depth == 0 and char in ";·,":
            segs.append(cur)
            cur = ""
            continue
        cur += char
        if not tick and depth == 0 and cur.endswith(". "):     # end of sentence is a boundary too
            segs.append(cur)
            cur = ""
    return segs + [cur]


def first_field(segment):
    """Field(s) of the first backtick span of a segment — a LIST. `a_by/at` expands to a_by, a_at."""
    if ABSENT.search(segment):                    # "`org_id` — absent" is not a field
        return []
    tick_match = re.search(r"`([^`]+)`", segment)
    if not tick_match or re.search(r"\.\w+:\d", tick_match.group(1)):
        return []
    head = tick_match.group(1).split()[0] if tick_match.group(1).split() else ""
    slash_match = re.fullmatch(r"([a-z_][a-z0-9_]*)/([a-z_][a-z0-9_]*)", head)
    if slash_match:
        first, second = slash_match.groups()
        b_full = second if ("_" in second or len(second) > 3 or "_" not in first) else first.rsplit("_", 1)[0] + "_" + second
        return [first, b_full]
    if "/" in tick_match.group(1):
        return []
    word_match = re.match(r"([a-z_][a-z0-9_]*)\b(?!\.)", tick_match.group(1))
    return [word_match.group(1)] if word_match else []


def field_sets(sec, known=()):
    """Tables (headings) and fields named in "Fields". A table heading is a top-level line `- `table`: …`; a NESTED line
    of that shape also is one when `table` is a table of the schema (`known`) and the line is not inside another
    table's column list — otherwise a map that nests its tables under a bullet is silently not checked at all."""
    tables, fields, cur, cur_indent, nested = set(), set(), None, 0, set()
    for line in sec.splitlines():
        for dotted in re.findall(r"`([a-z][a-z0-9_]+)\.([a-z_][a-z0-9_]*)`", line):      # `table.field` anywhere
            fields.add(f"{dotted[0]}.{dotted[1]}")
        line_match = re.match(r"^\s*-\s+`([a-z][a-z0-9_]+)`[^`:(]*(?:\([^)]*\))?[^`:]*:\s*(.*)$", line)
        indent = len(line) - len(line.lstrip())
        top = not re.match(r"^\s{2,}", line)
        if line_match and (top or (line_match.group(1) in known and (cur is None or indent <= cur_indent))):
            cur, cur_indent = line_match.group(1), indent
            if not top:
                nested.add(cur)
            tables.add(cur)
            for segment in split_segments(line_match.group(2)):
                for field in first_field(segment):
                    fields.add(f"{cur}.{field}")
            continue
        if re.match(r"^-\s", line):            # another top-level item — the table ended
            cur = None
            continue
        if cur and re.match(r"^\s{2,}[^-\s]", line):          # continuation of the table's field line
            for segment in split_segments(line):
                for field in first_field(segment):
                    fields.add(f"{cur}.{field}")
            continue
        if cur and re.match(r"^\s{2,}-\s+`", line):
            outside = re.sub(r"`[^`]*`", lambda tick: "\0" * len(tick.group(0)), line)
            cut = re.search(r"\s[—–+]\s|\(", outside)
            head = line[: cut.start()] if cut else line
            for tick in re.findall(r"`([^`]+)`", head):
                word_match = re.match(r"([a-z_][a-z0-9_]*)\b", tick)
                if word_match:
                    fields.add(f"{cur}.{word_match.group(1)}")
    # `headed` — only tables with a heading line: this is what tells OWN from SHARED tables.
    return {"tables": tables | {field.split(".", 1)[0] for field in fields}, "headed": set(tables), "fields": fields,
            "nested": nested}


# ---- schema from migrations --------------------------------------------------------------------------------------
IDENT = r'"?([A-Za-z_][A-Za-z0-9_]*)"?'
QNAME = rf'(?:"?\w+"?\.)?{IDENT}'
# Not columns: constraint lines and definition continuations inside CREATE TABLE.
NOT_COL = {"constraint", "primary", "foreign", "unique", "check", "exclude", "like", "on", "references",
           "deferrable", "initially", "not", "default", "using", "with"}
TAGS = (("pk", r"\bprimary\s+key\b"), ("nn", r"\bnot\s+null\b"), ("default", r"\bdefault\b"),
        ("unique", r"\bunique\b"), ("check", r"\bcheck\b"), ("fk", r"\breferences\b"))


def col_tags(definition):
    return {tag for tag, pattern in TAGS if re.search(pattern, definition, re.I)}


def top_level_split(body):
    """Top-level commas (outside parentheses and quotes) — the boundary of an ALTER clause / CREATE line."""
    parts, cur, depth, quote = [], "", 0, None
    for char in body:
        if quote:
            quote = None if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        cur += char
    return parts + [cur]


def table_constraint(clause, cols):
    """`[CONSTRAINT n] PRIMARY KEY|UNIQUE|FOREIGN KEY (a, b)` / `CHECK (expr)` -> column tags."""
    match = re.search(r"\b(primary\s+key|unique|foreign\s+key)\s*\(([^)]*)\)", clause, re.I)
    if match:
        tag = {"p": "pk", "u": "unique", "f": "fk"}[match.group(1)[0].lower()]
        for column in re.findall(r'"?([A-Za-z_]\w*)"?', match.group(2)):
            cols.setdefault(column.lower(), set()).add(tag)
        return True
    match = re.search(r"\bcheck\s*\((.*)\)", clause, re.I | re.S)
    if match:
        for column in re.findall(r"[A-Za-z_]\w*", match.group(1)):
            if column.lower() in cols:
                cols[column.lower()].add("check")
        return True
    return False


def schema(migrations_root: str):
    """Columns of each table with their DB constraints after all migrations, in order. Two formats: SQL files
    `*/up.sql` (directory order) and Alembic revisions `*.py` (order of the `down_revision` chain). SQL wins when both
    are present. Returns (tables, number of migration files, format: sql | alembic | none)."""
    files = []
    for dir_path, _, file_names in os.walk(migrations_root):
        if "up.sql" in file_names:
            files.append(os.path.join(dir_path, "up.sql"))
    files.sort(key=lambda path: os.path.basename(os.path.dirname(path)))
    tables = {}
    if files:
        for sql_file in files:
            apply_sql(tables, Path(sql_file).read_text(errors="ignore"))
        return tables, len(files), "sql"
    revs, named = alembic_revisions(migrations_root), {}
    for _, sql_path in revs:
        apply_alembic(tables, sql_path, named)
    return tables, len(revs), ("alembic" if revs else "none")


def apply_sql(tables, sql):
    """Apply the DDL of one SQL text (CREATE / ALTER / DROP TABLE) to `tables` in place."""
    sql = re.sub(r"--[^\n]*", "", sql)
    events = []
    for match in re.finditer(rf"create\s+table\s+(?:if\s+not\s+exists\s+)?{QNAME}\s*\((.*?)\n\s*\)\s*;", sql, re.I | re.S):
        events.append((match.start(), "create", match.group(1).lower(), match.group(2)))
    for match in re.finditer(rf"alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?{QNAME}\s+(.*?);", sql, re.I | re.S):
        events.append((match.start(), "alter", match.group(1).lower(), match.group(2)))
    for match in re.finditer(rf"drop\s+table\s+(?:if\s+exists\s+)?{QNAME}", sql, re.I):
        events.append((match.start(), "drop", match.group(1).lower(), ""))
    for _, kind, table, body in sorted(events):
        if kind == "drop":
            tables.pop(table, None)
            continue
        cols = tables.setdefault(table, {})
        for clause in top_level_split(body):
            clause_text = clause.strip()
            if kind == "create":
                if re.match(r"(constraint|primary|foreign|unique|check|exclude)\b", clause_text, re.I):
                    table_constraint(clause_text, cols)
                    continue
                word_match = re.match(rf"{IDENT}\s", clause_text + " ")
                if word_match and word_match.group(1).lower() not in NOT_COL:
                    cols[word_match.group(1).lower()] = col_tags(clause_text[word_match.end():])
                continue
            add_match = re.match(rf"add\s+column\s+(if\s+not\s+exists\s+)?{IDENT}(.*)", clause_text, re.I | re.S)
            if add_match:
                # `ADD COLUMN IF NOT EXISTS` on an existing column is a no-op: the earlier definition stays.
                if not (add_match.group(1) and add_match.group(2).lower() in cols):
                    cols[add_match.group(2).lower()] = col_tags(add_match.group(3))
                continue
            rename_match = re.match(rf"rename\s+column\s+{IDENT}\s+to\s+{IDENT}", clause_text, re.I)
            if rename_match:
                if rename_match.group(1).lower() in cols:
                    cols[rename_match.group(2).lower()] = cols.pop(rename_match.group(1).lower())
                continue
            drop_match = re.match(rf"drop\s+column\s+(?:if\s+exists\s+)?{IDENT}", clause_text, re.I)
            if drop_match:
                cols.pop(drop_match.group(1).lower(), None)
                continue
            alter_match = re.match(rf"alter\s+column\s+{IDENT}\s+(set|drop)\s+(not\s+null|default)", clause_text, re.I)
            if alter_match and alter_match.group(1).lower() in cols:
                tag = "nn" if "null" in alter_match.group(3).lower() else "default"
                (cols[alter_match.group(1).lower()].add if alter_match.group(2).lower() == "set" else cols[alter_match.group(1).lower()].discard)(tag)
                continue
            if re.match(r"add\s+", clause_text, re.I):
                table_constraint(clause_text, cols)


# ---- Alembic revisions (Python): read with `ast`, never imported or run -----------------------------------------
def _const(node):
    """A literal argument (str, bool, None, number, list/tuple of them) or None when it is an expression."""
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None


def _callee(node):
    """`sa.Column(...)` -> 'Column', `op.add_column(...)` -> 'add_column', `Column(...)` -> 'Column'."""
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else (func.id if isinstance(func, ast.Name) else "")


def _kw(call, name):
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    return None


def _names(node):
    value = _const(node)
    if isinstance(value, str):
        return [value]
    return [item for item in value if isinstance(item, str)] if isinstance(value, (list, tuple)) else []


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
    server_default = _kw(call, "server_default")
    if server_default is not None and not (isinstance(server_default, ast.Constant) and server_default.value is None):
        tags.add("default")
    if any(isinstance(arg, ast.Call) and _callee(arg) == "ForeignKey" for arg in call.args[1:]):
        tags.add("fk")
    return _const(call.args[0]).lower(), tags


def _table_constraint_call(call, cols):
    kind = _callee(call)
    tag = {"PrimaryKeyConstraint": "pk", "UniqueConstraint": "unique", "ForeignKeyConstraint": "fk"}.get(kind)
    if tag:
        names = _names(call.args[0]) if kind == "ForeignKeyConstraint" and call.args else \
            [name for arg in call.args for name in _names(arg)]
        for column in names:
            cols.setdefault(column.lower(), set()).add(tag)
    elif kind == "CheckConstraint" and call.args and isinstance(_const(call.args[0]), str):
        for column in re.findall(r"[A-Za-z_]\w*", _const(call.args[0])):
            if column.lower() in cols:
                cols[column.lower()].add("check")


def _op_calls(stmts, batch=None):
    """(table-or-None, op name, call) in source order; `with op.batch_alter_table("t") as b:` binds `b` to "t"."""
    for stmt in stmts:
        if isinstance(stmt, ast.With):
            bound = dict(batch or {})
            for item in stmt.items:
                context_expr = item.context_expr
                if isinstance(context_expr, ast.Call) and _callee(context_expr) == "batch_alter_table" and context_expr.args \
                        and isinstance(item.optional_vars, ast.Name) and isinstance(_const(context_expr.args[0]), str):
                    bound[item.optional_vars.id] = _const(context_expr.args[0])
            yield from _op_calls(stmt.body, bound)
        elif isinstance(stmt, (ast.If, ast.For, ast.Try)):
            yield from _op_calls(getattr(stmt, "body", []), batch)
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) and isinstance(stmt.value.func, ast.Attribute):
            owner = stmt.value.func.value
            if isinstance(owner, ast.Name) and owner.id == "op":
                yield None, stmt.value.func.attr, stmt.value
            elif isinstance(owner, ast.Name) and batch and owner.id in batch:
                yield batch[owner.id], stmt.value.func.attr, stmt.value


# Constraint names Postgres gives when the migration names none: `{table}_pkey`, `{table}_{cols}_fkey`,
# `{table}_{cols}_key` (unique), `{table}_{cols}_check`. A drop by such a name is resolved through them.
DEFAULT_CNAME = {"pk": "{t}_pkey", "fk": "{t}_{c}_fkey", "unique": "{t}_{c}_key", "check": "{t}_{c}_check"}
TABLE_ARG = {"create_primary_key": 1, "create_unique_constraint": 1, "create_check_constraint": 1,
             "create_foreign_key": 1, "create_index": 1, "drop_constraint": 1, "drop_index": 1}


def _cname(node):
    """A constraint or index name: a literal, or `op.f("name")`."""
    if isinstance(node, ast.Call) and _callee(node) == "f" and node.args:
        node = node.args[0]
    value = _const(node) if node is not None else None
    return value if isinstance(value, str) else None


def _register(named, table, cname, tag, cols):
    """Remember which columns a constraint covers, under its own name or the default one."""
    cols = [column.lower() for column in cols]
    if not cols:
        return
    key = (cname or DEFAULT_CNAME[tag].format(t=table, c="_".join(cols))).lower()
    old_tag, old_cols = named.get((table, key), (tag, []))
    named[(table, key)] = (tag, old_cols + [column for column in cols if column not in old_cols])


def _drop_named(tables, named, table, cname, type_):
    """`drop_constraint` / `drop_index`: take the constraint's tag off its columns, unless another constraint of the
    same kind still covers the column. An unknown name with no default-name match is left alone (the tag stays: at
    worst a column is asked for that no longer needs it)."""
    cols = tables.get(table, {})
    hit = named.pop((table, cname.lower()), None)
    if hit is None:
        for tag, fmt in DEFAULT_CNAME.items():
            if type_ and {"foreignkey": "fk", "unique": "unique", "primary": "pk", "check": "check"}.get(type_) != tag:
                continue
            if tag == "pk" and cname.lower() == fmt.format(t=table, c=""):
                hit = ("pk", [column for column, tags in cols.items() if "pk" in tags])
                break
            head, tail = f"{table}_", fmt.format(t="", c="")[1:]
            if cname.lower().startswith(head) and cname.lower().endswith(tail):
                column = cname.lower()[len(head):-len(tail)]
                if column in cols:
                    hit = (tag, [column])
                    break
    if hit is None:
        return
    tag, hcols = hit
    still = {column for (named_table, _), (tags, named_cols) in named.items() if named_table == table and tags == tag for column in named_cols}
    for column in hcols:
        if column in cols and column not in still:
            cols[column].discard(tag)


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
                for (named_table, constraint) in [named_key for named_key in named if named_key[0] == old.lower()]:
                    named[(new.lower(), constraint)] = named.pop((named_table, constraint))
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
        table_name = table.lower()
        if name == "drop_table":
            tables.pop(table_name, None)
            for named_key in [named_key for named_key in named if named_key[0] == table_name]:
                named.pop(named_key)
            continue
        if name in ("drop_constraint", "drop_index"):
            if cname:
                _drop_named(tables, named, table_name, cname, _const(_kw(call, "type_")) if name == "drop_constraint" else
                            "unique")
            continue
        cols = tables.setdefault(table_name, {})
        if name in ("create_table", "add_column"):
            parts = rest if name == "create_table" else rest[:1]
            for part in parts:
                if isinstance(part, ast.Call) and _callee(part) == "Column":
                    column, tags = alembic_column(part)
                    if column:
                        cols[column] = tags
                        for tag in tags & {"pk", "fk", "unique"}:
                            _register(named, table_name, None, tag, [column])
                elif isinstance(part, ast.Call) and name == "create_table":
                    _table_constraint_call(part, cols)
                    kind = {"PrimaryKeyConstraint": "pk", "UniqueConstraint": "unique",
                            "ForeignKeyConstraint": "fk"}.get(_callee(part))
                    if kind:
                        ccols = _names(part.args[0]) if kind == "fk" and part.args else [name for arg in part.args for name in _names(arg)]
                        _register(named, table_name, _cname(_kw(part, "name")), kind, ccols)
        elif name == "drop_column":
            column = _const(rest[0]) if rest else None
            if isinstance(column, str):
                cols.pop(column.lower(), None)
                for named_key, (con_tag, named_cols) in list(named.items()):
                    if named_key[0] == table_name and column.lower() in named_cols:
                        named[named_key] = (con_tag, [arg for arg in named_cols if arg != column.lower()])
        elif name == "alter_column":
            column = _const(rest[0]) if rest else _const(_kw(call, "column_name") or ast.Constant(None))
            if not isinstance(column, str) or column.lower() not in cols:
                continue
            column = column.lower()
            nullable = _kw(call, "nullable")
            if nullable is not None and isinstance(_const(nullable), bool):
                (cols[column].discard if _const(nullable) else cols[column].add)("nn")
            server_default = _kw(call, "server_default")
            if server_default is not None:
                (cols[column].discard if isinstance(server_default, ast.Constant) and server_default.value is None else cols[column].add)("default")
            new = _const(_kw(call, "new_column_name") or ast.Constant(None))
            if isinstance(new, str):
                cols[new.lower()] = cols.pop(column)
                for named_key, (con_tag, named_cols) in list(named.items()):
                    if named_key[0] == table_name and column in named_cols:
                        named[named_key] = (con_tag, [new.lower() if arg == column else arg for arg in named_cols])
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
            for column in names:
                cols.setdefault(column.lower(), set()).add(tag)
            _register(named, table_name, cname, tag, names)
        elif name == "create_check_constraint":
            expr = _const(rest[0]) if rest else None
            if isinstance(expr, str):
                hit = [column for column in re.findall(r"[A-Za-z_]\w*", expr) if column.lower() in cols]
                for column in hit:
                    cols[column.lower()].add("check")
                _register(named, table_name, cname, "check", hit)


def alembic_revisions(migrations_root: str):
    """Alembic revision files under the folder, as (path, upgrade FunctionDef), in `down_revision` chain order (a
    merge revision comes after all its parents; ties by file name). Files are parsed, never imported."""
    found = {}
    for dir_path, _, file_names in os.walk(migrations_root):
        for file_name in sorted(file_names):
            if not file_name.endswith(".py") or file_name.startswith("__"):
                continue
            path = os.path.join(dir_path, file_name)
            try:
                tree = ast.parse(Path(path).read_text(errors="ignore"), filename=path)
            except SyntaxError:
                continue
            rev, down, upgrade = None, None, None
            for node in tree.body:
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    for target in targets:
                        if isinstance(target, ast.Name) and target.id == "revision":
                            rev = _const(node.value)
                        elif isinstance(target, ast.Name) and target.id == "down_revision":
                            down = _const(node.value)
                elif isinstance(node, ast.FunctionDef) and node.name == "upgrade":
                    upgrade = node
            if isinstance(rev, str) and upgrade is not None:
                parents = [down] if isinstance(down, str) else [parent for parent in (down or ()) if isinstance(parent, str)]
                found[rev] = (path, upgrade, parents)
    order, done = [], set()
    pending = sorted(found, key=lambda rev_id: os.path.basename(found[rev_id][0]))
    while pending:
        ready = [rev_id for rev_id in pending if all(parent in done or parent not in found for parent in found[rev_id][2])]
        if not ready:                                    # a cycle: keep file-name order for the rest
            ready = pending[:1]
        rev_id = ready[0]
        order.append((found[rev_id][0], found[rev_id][1]))
        done.add(rev_id)
        pending.remove(rev_id)
    return order


# ---- routers and written tables ----------------------------------------------------------------------------------
def cited_files(sec, backend_root):
    """Files cited in the sub-block (by name/suffix) that exist in the backend repository."""
    out = set()
    for path in re.findall(r"`([^`\s]+\.(?:js|ts|py))(?::[\d,\- ]+)?`", sec) + re.findall(r"`([\w./-]+\.(?:js|ts|py)):", sec):
        base = os.path.basename(path)
        for dir_path, dirs, file_names in os.walk(backend_root):
            dirs[:] = [sub for sub in dirs if sub not in ("node_modules", ".git", "migrations")]
            if base in file_names:
                full = os.path.join(dir_path, base)
                if full.endswith(path.lstrip("./")) or "/" not in path:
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
    pattern = re.compile(rf"\b(?:{'|'.join(map(re.escape, names))})\s*\.\s*(get|post|put|patch|delete)\s*\(\s*['\"`]([^'\"`]+)['\"`]", re.I)
    out = list(pattern.findall(src)) + PY_VERB.findall(src)
    for path, rest in PY_ROUTE.findall(src):
        match = PY_METHODS.search(rest)
        for verb in (re.findall(r"['\"](\w+)['\"]", match.group(1)) if match else ["GET"]):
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


def _chain(src, match):
    lines = src[match.end():].split("\n")
    chain = lines[0]
    for line in lines[1:]:
        if not line.lstrip().startswith("."):
            break
        chain += "\n" + line
    return chain


def inserted_tables(src):
    """Tables the file INSERTS into — the feature owns the entity. An UPDATE of a shared table gives no ownership."""
    out = {table.lower() for table in INSERT_SQL.findall(src)}
    for match in KNEX.finditer(src):
        if re.search(r"\.\s*(?:insert|upsert)\s*\(", _chain(src, match)):
            out.add(match.group(1).lower())
    return out


def written_tables(src):
    """Tables the file WRITES to: raw SQL and query-builder chains (rest of the line + continuation lines `.x`)."""
    out = {table.lower() for table in WRITE.findall(src)}
    for match in KNEX.finditer(src):
        if re.search(r"\.\s*(?:insert|update|del|delete|upsert)\s*\(", _chain(src, match)):
            out.add(match.group(1).lower())
    return out


REASON = re.compile(r"\s[—–-]\s|\bbecause\b|\breason\b|\bdue to\b", re.I)
EXCL = re.compile(r"\bexclu(?:ded?|sion)\b", re.I)


def exclusions(block):
    """Lines "Excluded: `x` — reason" in the anchors block -> (ticks with a reason, lines without a reason, all
    named ticks). An exclusion without a reason is not an exclusion. The reason may itself hold backticked fragments
    (`— covered by `GET /api/x``): only the ticks BEFORE the reason separator are excluded items."""
    ok, bare, named = set(), [], set()
    for line in block.splitlines():
        if not EXCL.search(line):
            continue
        masked = re.sub(r"`[^`]*`", lambda tick: " " * len(tick.group(0)), line)     # a separator inside ticks is no separator
        keyword = EXCL.search(masked)
        sep = REASON.search(masked, keyword.end())
        head = line[: sep.start()] if sep else line
        ticks = re.findall(r"`([^`]+)`", head[keyword.end():])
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
                                  "(name, path, role) in quality-runner.toml")
    backend = [repo for repo in repos if isinstance(repo, dict) and str(repo.get("role", "")).lower() == "backend"]
    if not backend:
        raise _config.ConfigError("repos.list has no entry with role = \"backend\"")
    return Path(code) / str(backend[0].get("path") or backend[0].get("name") or "backend")


def analyse(cfg, note_path, code):
    note = _common.read_text(note_path, "note")
    backend = backend_repo(cfg, code)
    mig = backend / str(cfg.get("repos.migrations_dir", "migrations"))
    blk = anchors_block(note)
    secs = split_sections(blk) if blk else {}
    if "entry" not in secs:
        raise _common.InputError("the note has no 'Anchors' block with 'Entry points' — there is no verdict")
    if not backend.is_dir():
        raise _common.InputError(
            f"backend repository {backend} does not exist: --code is the folder that HOLDS the repositories (the run folder "
            f"or a slice of it), and the `backend` row's path ({backend.relative_to(code) if backend.is_relative_to(code) else backend}) "
            "is joined to it — there is no verdict")
    if not mig.is_dir():
        raise _common.InputError(f"migrations directory {mig} does not exist (repos.migrations_dir) — there is no verdict")
    tables, nmig, mig_format = schema(str(mig))
    if not nmig:
        raise _common.InputError(
            f"no migrations this script can read under {mig} (SQL `*/up.sql` or Alembic revisions `*.py`) — there is "
            "no verdict. Other schema sources (an ORM schema file, Django/Rails migrations) are checked by hand at the "
            "Phase 1 gate; say so in the gate report")

    src_root = backend / str(cfg.get("repos.source_dir", "src"))
    routers = {router_file: routes_in(open(router_file, errors="ignore").read())
               for router_file in cited_files(secs["entry"], str(src_root if src_root.is_dir() else backend))}
    routers = {router_file: routes for router_file, routes in routers.items() if routes}
    note_rest = rest_set(secs["entry"])
    field_info = field_sets(secs.get("fields", ""), known=set(tables))
    note_fields = field_info["fields"]
    # Three kinds of tables: OWN (heading in "Fields" or inserted into by the feature's routers) -> completeness;
    # SHARED (mentioned only as `table.field`) -> only "the named column exists"; edge tables -> out of scope.
    headed = {table for table in field_info["headed"] if table in tables}
    inserted = set()
    scanned = set(routers)
    for router_file in routers:
        scanned |= set(imported_modules(router_file))
    for router_file in scanned:
        src = open(router_file, errors="ignore").read()
        inserted |= {table for table in inserted_tables(src) if table in tables}
    own_all = headed | inserted
    dotted = {field.split(".")[0] for field in note_fields if field.split(".")[0] in tables}
    shared = dotted - own_all
    nested = sorted(field_info["nested"] & headed)
    rep = {"note": note_path, "code": code, "migrations": nmig, "migrations_format": mig_format,
           "tables_in_schema": len(tables),
           "nested_table_headings": nested,
           "routers": [os.path.relpath(router_file, code) for router_file in sorted(routers)],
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
    note_fields = {field for field in note_fields if field not in excl_named}     # named in an exclusion is not "covered"
    gaps, n_excl, lines, miss_out = 0, 0, [], {"routes": [], "columns": [], "shared_columns": []}
    for router_file, routes in sorted(routers.items()):
        miss = sorted({(method.upper(), path) for method, path in routes
                       if not any(rest_match((method.upper(), norm_path(path)), routes) for routes in note_rest)})
        excluded = [route for route in miss if route_excluded(route, os.path.relpath(router_file, code), excl)]
        miss = [route for route in miss if route not in excluded]
        lines.append(f"  routes {os.path.relpath(router_file, code)}: in code {len(set(routes))} · covered in map "
                     f"{len(set(routes)) - len(miss) - len(excluded)}" + (f" · excluded with reason {len(excluded)}" if excluded else ""))
        for method, path in miss:
            lines.append(f"      ✗ {method} {path}")
            miss_out["routes"].append(f"{method} {path} ({os.path.relpath(router_file, code)})")
        gaps += len(miss)
        n_excl += len(excluded)
    for table in sorted(own_all):
        constrained = sorted(column for column, tags in tables[table].items() if tags)
        free = sorted(column for column, tags in tables[table].items() if not tags)
        have = {field.split(".", 1)[1] for field in note_fields if field.startswith(table + ".")}
        excluded = [column for column in constrained if column not in have and f"{table}.{column}" in excl]
        miss = [column for column in constrained if column not in have and column not in excluded]
        tag = "" if table in headed else "  ! routers insert into this table but 'Fields' has no heading for it"
        lines.append(f"  fields {table} (own): with constraints {len(constrained)} · in map "
                     f"{len(constrained) - len(miss) - len(excluded)}" + (f" · excluded with reason {len(excluded)}" if excluded else "")
                     + f" · without constraints {len(free)} (not required, in map {len([column for column in free if column in have])}){tag}")
        if miss:
            lines.append("      ✗ " + ", ".join(column + " [" + "/".join(sorted(tables[table][column])) + "]" for column in miss))
            miss_out["columns"] += [f"{table}.{column}" for column in miss]
        gaps += len(miss)
        n_excl += len(excluded)
    if bare:
        lines.append(f"  ! exclusions WITHOUT a reason (not counted): {len(bare)}")
        lines += [f"      · {bare_line}" for bare_line in bare]
    for table in sorted(shared):
        named = sorted(field.split(".", 1)[1] for field in note_fields if field.startswith(table + "."))
        bad = [column for column in named if column not in tables[table]]
        lines.append(f"  fields {table} (shared): named {named} · missing from migrations: {bad or 'none'}")
        miss_out["shared_columns"] += [f"{table}.{column}" for column in bad]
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
    parser = _common.make_parser("anchors-check.py", __doc__, "anchors-check.py --note NOTE.md --code DIR [--config FILE]")
    parser.add_argument("--note", required=True, help="feature note with an Anchors block")
    parser.add_argument("--code", required=True, help="directory holding the repositories (checkout of the slice)")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    rep, lines, gaps = analyse(cfg, args.note, args.code)
    _common.info(f"source: note {args.note} · code {args.code} · migrations {rep['migrations']} "
                 f"({rep['migrations_format']}) · tables in schema "
                 f"{rep['tables_in_schema']}")
    _common.info(f"feature routers (from 'Entry points'): {rep['routers'] or '— none cited with router.<method>: routes not checked'}")
    _common.info(f"tables: own — heading {rep['own_tables']['heading'] or '-'}, inserted by routers and their modules "
                 f"({rep['own_tables']['scanned_files']} files) {rep['own_tables']['inserted_by_routers'] or '-'} · "
                 f"shared {rep['shared_tables'] or '-'}")
    if rep["nested_table_headings"]:
        _common.info(f"  note: table heading(s) nested under another bullet, read as own tables: "
                     f"{rep['nested_table_headings']}")
    for line in lines:
        _common.info(line)
    _common.info("  NOT checked mechanically: " + NOT_VERIFIED)
    uncovered = rep["uncovered"]
    viol = [f"uncovered route: {column}" for column in uncovered["routes"]] + \
           [f"uncovered column with a constraint: {column}" for column in uncovered["columns"]] + \
           [f"shared column missing from migrations: {column}" for column in uncovered["shared_columns"]]
    code = _common.EXIT_VIOLATION if gaps else _common.EXIT_OK
    _common.emit({"gate": GATE, "status": "violation" if viol else "pass", "violations": viol, **rep})
    return code


if __name__ == "__main__":
    _common.run(main)
