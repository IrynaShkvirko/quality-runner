#!/usr/bin/env python3
"""One test case at a time: show, list, write a verdict — with bounded output.

A test-case file can be very large; reading it in ranges and with grep, and writing verdicts through an editor that
first demands a full read, floods the context. This script takes only the needed cases from the file and writes the
verdict in place: what reaches the context is a case section or one confirmation line.

  tc.py toc  FILE [--open]                one line per case: id · lines · Static/Live mark · title (`--open`: only
                                          cases without a closing, counted like `check-tc-verdicts.py`)
  tc.py show FILE ID|GROUP... [--no-verdicts] [--max N]
                                          case sections verbatim: `TC-5.1`, group `TC-5.*`, or `5`; beyond N
                                          characters (default 20000) the rest is named, not dropped silently
  tc.py verdict FILE ID --live|--static|--ios [--replace] [--text "…" | stdin]
                                          the `**Live verdict:**` / `**Static verdict:**` / `**Live verdict (iOS):**`
                                          block of a case: absent — insert after the case's last verdict (or before
                                          `---`); present — refused, replaced only with `--replace`; prints one
                                          JSON line
  tc.py fixtures                          positive and negative control on a temporary file

The verdict text is a first line "mark + phrase", then lines `  • Observed: …` / `  • Evidence: …`; the script adds
the `**… verdict:**` prefix itself if it is missing.

Output: `toc` and `show` are readers — their stdout is the requested text; `verdict` and `fixtures` print JSON.
Exit codes: 0 done · 2 case not found / empty or malformed verdict / refusal to overwrite / no cases ·
4 test-case file missing or unreadable · 64 usage error. This script needs no config file.
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common  # noqa: E402

from _tc import ANY_HEAD, cases  # noqa: E402 - the parser lives in lib/_tc.py
KINDS = {"--live": "**Live verdict:**", "--static": "**Static verdict:**", "--ios": "**Live verdict (iOS):**"}
VERDICT_LINE = re.compile(r"^\*\*(?:Static|Live) verdict(?: \(iOS\))?:\*\*")


class Reject(Exception):
    """The request cannot be carried out (case missing, bad verdict, refusal to overwrite). Exit code 2."""


def blocks(sec):
    """Verdict blocks of a section: {prefix: (start, end)} — from a `**… verdict:**` line to the blank line."""
    out = {}
    for i, line in enumerate(sec):
        match = VERDICT_LINE.match(line)
        if match:
            end = i + 1
            while end < len(sec) and sec[end].strip() and not VERDICT_LINE.match(sec[end]) and sec[end].strip() != "---":
                end += 1
            out[match.group(0)] = (i, end)
    return out


def mark(sec, prefix):
    block = blocks(sec).get(prefix)
    if not block:
        return "-"
    rest = sec[block[0]][len(prefix):].strip()
    return rest.split()[0] if rest else "?"


def open_ids(text):
    """Cases without a closing — by THE SAME formula as the Phase 5 close-out gate (`check-tc-verdicts.py`): the
    section up to the next `### TC-`; a closing is `**Live verdict:` / `Deferred reason` / `**Static verdict:** ✅`."""
    parts = re.split(r"\n#{3,4} (TC-[0-9A-Z]+\.[0-9]+[a-z]?)\b", text)
    sec = {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}
    return {case_id for case_id, body in sec.items() if not (re.search(r"\*\*Live verdict:", body) or "Deferred reason" in body
                                               or "**Static verdict:** ✅" in body)}


def load(path):
    return _common.read_text(path, "test-case file").split("\n")


def select(all_cases, keys):
    ids = [case[0] for case in all_cases]
    want, missing = [], []
    for key in keys:
        key = key.strip()
        if re.fullmatch(r"\d+", key):
            key = f"TC-{key}.*"
        if key.endswith(".*"):
            hit = [i for i in ids if i.startswith(key[:-1])]
        else:
            hit = [i for i in ids if i == key]
        if not hit:
            missing.append(key)
        want += [found for found in hit if found not in want]
    return want, missing


def cmd_toc(args):
    lines = load(args.file)
    all_cases = cases(lines)
    left = open_ids("\n".join(lines)) if args.open else None
    shown = 0
    for tid, title, start, end in all_cases:
        sec = lines[start:end]
        if args.open and tid not in left:
            continue
        shown += 1
        short_title = title if len(title) <= 70 else title[:69] + "…"
        print(f"{tid} · {start + 1}-{end} · S {mark(sec, KINDS['--static'])} · L {mark(sec, KINDS['--live'])} · {short_title}")
    scope = "without a closing" if args.open else "total"
    print(f"— cases {scope}: {shown} of {len(all_cases)} · {args.file}")
    if not all_cases:
        _common.info(f"{args.file}: no `### TC-…` cases found")
        return _common.EXIT_VIOLATION
    return 0


def cmd_show(args):
    lines = load(args.file)
    by_id = {case[0]: case for case in cases(lines)}
    want, missing = select(list(by_id.values()), args.keys)
    used, cut = 0, []
    for tid in want:
        _, _, start, end = by_id[tid]
        sec = lines[start:end]
        if args.no_verdicts:
            drop = set()
            for block_start, block_end in blocks(sec).values():
                drop.update(range(block_start, block_end))
            sec = [line for i, line in enumerate(sec) if i not in drop]
        while sec and not sec[-1].strip():
            sec.pop()
        body = "\n".join(sec)
        if used and used + len(body) > args.max:
            cut.append(tid)
            continue
        used += len(body)
        print(f"[{args.file}:{start + 1}-{end}]")
        print(body)
        print()
    if cut:
        print(f"WARNING not shown (over --max {args.max} characters): {', '.join(cut)} — request them in a separate call")
    if missing:
        print(f"ERROR not in the file: {', '.join(missing)}")
    return _common.EXIT_VIOLATION if missing and not want else 0


def cmd_verdict(args):
    chosen = [kind_flag for kind_flag in KINDS if getattr(args, kind_flag[2:])]
    if len(chosen) != 1:
        raise _common.UsageError("exactly one of --live | --static | --ios")
    kind = chosen[0]
    prefix = KINDS[kind]
    text = args.text if args.text is not None else sys.stdin.read()
    verdict_lines = [line.rstrip() for line in text.strip("\n").split("\n")]
    while verdict_lines and not verdict_lines[-1].strip():
        verdict_lines.pop()
    if not verdict_lines or not verdict_lines[0].strip():
        raise Reject("empty verdict")
    if any(ANY_HEAD.match(line) or line.strip() == "---" for line in verdict_lines):
        raise Reject("the verdict contains a heading or `---`: it is no longer a block of one case")
    if not verdict_lines[0].startswith(prefix):
        if VERDICT_LINE.match(verdict_lines[0]):
            raise Reject(f"a block of another kind ({VERDICT_LINE.match(verdict_lines[0]).group(0)}), but the flag is {kind}")
        verdict_lines[0] = f"{prefix} {verdict_lines[0].strip()}"
    verdict_lines = [verdict_lines[0]] + [line if line.startswith(" ") else "  " + line for line in verdict_lines[1:] if line.strip()]
    lines = load(args.file)
    by_id = {case[0]: case for case in cases(lines)}
    tid = args.id
    if tid not in by_id:
        raise Reject(f"{tid}: no such case in {args.file}")
    _, _, start, end = by_id[tid]
    sec = lines[start:end]
    verdict_blocks = blocks(sec)
    if prefix in verdict_blocks and not args.replace:
        raise Reject(f"{tid}: {prefix.strip('*:')} already exists (line {start + verdict_blocks[prefix][0] + 1}) — replace only with "
                     "--replace (the iOS delta is a separate --ios, not a replacement)")
    if prefix in verdict_blocks:
        block_start, block_end = verdict_blocks[prefix]
        new = sec[:block_start] + verdict_lines + sec[block_end:]
        insert_at, what = start + block_start, "replaced"
    else:
        if verdict_blocks:
            pos = max(block_end for _, block_end in verdict_blocks.values())
            new = sec[:pos] + ["", ""] + verdict_lines + sec[pos:]
            insert_at = start + pos + 2
        else:
            stop = len(sec)
            while stop > 1 and not sec[stop - 1].strip():
                stop -= 1
            if stop > 1 and sec[stop - 1].strip() == "---":
                kind_flag = stop - 1
                while kind_flag > 1 and not sec[kind_flag - 1].strip():
                    kind_flag -= 1
                new = sec[:kind_flag] + ["", ""] + verdict_lines + [""] + sec[stop - 1:]
                insert_at = start + kind_flag + 2
            else:
                new = sec[:stop] + ["", ""] + verdict_lines + [""] + sec[stop:]
                insert_at = start + stop + 2
        what = "inserted"
    out = lines[:start] + new + lines[end:]
    folder = os.path.dirname(os.path.abspath(args.file))
    descriptor, tmp = tempfile.mkstemp(dir=folder, prefix=".tc-", suffix=".md")
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write("\n".join(out))
    os.chmod(tmp, os.stat(args.file).st_mode & 0o777)        # mkstemp gives 0600 — the file keeps its mode
    os.replace(tmp, args.file)
    _common.emit({"tool": "tc", "status": what, "case": tid, "verdict": prefix.strip("*:"),
                  "lines": [insert_at + 1, insert_at + len(verdict_lines)], "file": args.file})
    return 0


FIX = """# Test cases

## 1. Group

### TC-1.1 No verdicts
**Steps:**
1. step

---

### TC-1.2 With static
**Steps:**
1. step

**Static verdict:** 🟡 Partly
  • Why: x

---

### TC-1.3 With static and live
**Static verdict:** 🟡 Partly
  • Why: y

**Live verdict:** ✅ Confirmed (dev, 2026-09-26)
  • Evidence: old

---

```
### TC-9.9 inside a code block — not a case
```

### Mobile group
#### TC-2.1 Mobile case
**Steps:** 1
#### TC-2.2 Second
**Static verdict:** ✅ Closed statically
"""


def fixtures():
    import contextlib
    import io
    folder = tempfile.mkdtemp()
    tc_file = os.path.join(folder, "t.md")

    def run(*run_args, stdin=None, keep=False):
        if not keep:
            Path(tc_file).write_text(FIX, encoding="utf-8")
        out = io.StringIO()
        old = sys.stdin
        if stdin is not None:
            sys.stdin = io.StringIO(stdin)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                try:
                    code = dispatch([run_args[0], tc_file] + list(run_args[1:]))
                except (Reject, _common.UsageError, _common.InputError):
                    code = 2
        finally:
            sys.stdin = old
        return code, out.getvalue(), Path(tc_file).read_text(encoding="utf-8")

    def sec(text, tid):
        lines = text.split("\n")
        for case_id, _, start, end in cases(lines):
            if case_id == tid:
                return "\n".join(lines[start:end])
        return ""

    checks = []
    code, out, _ = run("toc")
    checks.append(("toc: 5 cases, TC-9.9 in code is not one", code == 0 and "cases total: 5 of 5" in out and "TC-9.9" not in out))
    code, out, _ = run("toc", "--open")
    checks.append(("toc --open: TC-1.1, 1.2, 2.1", code == 0 and "1.1 ·" in out and "1.2 ·" in out and "2.1 ·" in out
                   and "1.3 ·" not in out and "2.2 ·" not in out))
    code, out, _ = run("show", "TC-1.2")
    checks.append(("show one: only its section", code == 0 and "With static" in out and "No verdicts" not in out))
    code, out, _ = run("show", "1")
    checks.append(("show group 1: three cases", out.count("[") == 3 and "TC-2.1" not in out))
    code, out, _ = run("show", "TC-2.1")
    checks.append(("show a ####-case: boundary at the next ####", code == 0 and "Mobile case" in out and "Second" not in out))
    code, out, _ = run("show", "1", "--max", "10")
    checks.append(("show --max: the rest by name", "not shown" in out and "TC-1.2" in out.split("not shown")[1]))
    code, out, _ = run("show", "TC-1.3", "--no-verdicts")
    checks.append(("show --no-verdicts drops verdict blocks", code == 0 and "verdict" not in out))
    code, out, _ = run("show", "TC-7.7")
    checks.append(("show of a missing case -> exit 2", code == 2 and "not in the file" in out))
    code, out, file_text = run("verdict", "TC-1.1", "--live", "--text", "🔴 Not confirmed\n• Evidence: a")
    section = sec(file_text, "TC-1.1")
    checks.append(("verdict into a case without verdicts — before ---", code == 0 and '"inserted"' in out
                   and section.rstrip().endswith("---") and "**Live verdict:** 🔴 Not confirmed\n  • Evidence: a" in section))
    code, out, file_text = run("verdict", "TC-1.2", "--live", "--text", "✅ Yes")
    section = sec(file_text, "TC-1.2")
    checks.append(("verdict after static", code == 0 and section.index("**Static verdict:**") < section.index("**Live verdict:** ✅ Yes")))
    rc0, _, text_before = run("verdict", "TC-1.3", "--live", "--text", "🟣 New")
    checks.append(("existing live without --replace -> exit 2, file intact", rc0 == 2 and text_before == FIX))
    code, out, file_text = run("verdict", "TC-1.3", "--live", "--replace", "--text", "🟣 New\n  • Evidence: new")
    section = sec(file_text, "TC-1.3")
    checks.append(("verdict replaces the existing live", code == 0 and '"replaced"' in out and "old" not in section and "New" in section
                   and section.count("**Live verdict:**") == 1 and "**Static verdict:** 🟡" in section))
    checks.append(("rest of the file unchanged", file_text.replace(section, "") == FIX.replace(sec(FIX, "TC-1.3"), "")))
    code, out, file_text = run("verdict", "TC-1.3", "--ios", stdin="✅ iOS too\n")
    section = sec(file_text, "TC-1.3")
    checks.append(("verdict --ios from stdin next to live", code == 0 and "**Live verdict (iOS):** ✅ iOS too" in section
                   and "**Live verdict:** ✅" in section))
    code, _, file_text = run("verdict", "TC-1.1", "--live", "--text", "  ")
    checks.append(("empty verdict -> exit 2, file intact", code == 2 and file_text == FIX))
    code, _, file_text = run("verdict", "TC-1.1", "--live", "--text", "✅ x\n### TC-1.9 foreign")
    checks.append(("heading in the verdict -> exit 2", code == 2 and file_text == FIX))
    code, _, file_text = run("verdict", "TC-1.1", "--live", "--text", "**Static verdict:** ✅ x")
    checks.append(("block of another kind -> exit 2", code == 2 and file_text == FIX))
    code, _, file_text = run("verdict", "TC-7.7", "--live", "--text", "✅ x")
    checks.append(("verdict for a missing case -> exit 2", code == 2 and file_text == FIX))
    ok = sum(bool(passed) for _, passed in checks)
    for name, good in checks:
        _common.info(f"{'PASS' if good else 'FAIL'} {name}")
    bad = [name for name, passed in checks if not passed]
    _common.emit({"tool": "tc", "mode": "fixtures", "checks": len(checks), "passed": ok, "failed": bad})
    return 0 if ok == len(checks) else _common.EXIT_VIOLATION


def build_parser():
    parser = _common.make_parser("tc.py", __doc__, "tc.py {toc,show,verdict,fixtures} ... [--config FILE]")
    sub = parser.add_subparsers(dest="cmd", required=True, parser_class=_common.Parser)
    toc_cmd = sub.add_parser("toc", help="list cases")
    toc_cmd.add_argument("file")
    toc_cmd.add_argument("--open", action="store_true")
    show_cmd = sub.add_parser("show", help="print case sections")
    show_cmd.add_argument("file")
    show_cmd.add_argument("keys", nargs="+", metavar="ID|GROUP")
    show_cmd.add_argument("--no-verdicts", action="store_true")
    show_cmd.add_argument("--max", type=int, default=20000)
    verdict_cmd = sub.add_parser("verdict", help="insert or replace a verdict block")
    verdict_cmd.add_argument("file")
    verdict_cmd.add_argument("id")
    for kind in KINDS:
        verdict_cmd.add_argument(kind, action="store_true")
    verdict_cmd.add_argument("--replace", action="store_true")
    verdict_cmd.add_argument("--text")
    sub.add_parser("fixtures", help="positive and negative control on a temp file")
    return parser


def dispatch(argv):
    args = build_parser().parse_args(argv)
    if args.cmd == "fixtures":
        return fixtures()
    return {"toc": cmd_toc, "show": cmd_show, "verdict": cmd_verdict}[args.cmd](args)


def main(argv):
    _, argv = _common.split_config_arg(argv)
    try:
        return dispatch(argv)
    except Reject as error:
        _common.info(f"tc.py: {error}")
        return _common.EXIT_VIOLATION


if __name__ == "__main__":
    _common.run(main)
