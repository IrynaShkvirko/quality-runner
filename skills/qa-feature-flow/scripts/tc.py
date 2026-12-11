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

import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402

HEAD = re.compile(r"^(#{3,4}) (TC-[0-9A-Z]+\.[0-9]+[a-z]?)\b\s*(.*)$")
ANY_HEAD = re.compile(r"^(#{1,4}) ")
KINDS = {"--live": "**Live verdict:**", "--static": "**Static verdict:**", "--ios": "**Live verdict (iOS):**"}
VERDICT_LINE = re.compile(r"^\*\*(?:Static|Live) verdict(?: \(iOS\))?:\*\*")


class Reject(Exception):
    """The request cannot be carried out (case missing, bad verdict, refusal to overwrite). Exit code 2."""


def cases(lines):
    """[(id, title, start, end)] — 0-based indexes, end exclusive."""
    out, fence = [], False
    heads = []
    for i, line in enumerate(lines):
        if line.startswith("```"):
            fence = not fence
        if not fence and ANY_HEAD.match(line):
            heads.append(i)
    for k, i in enumerate(heads):
        m = HEAD.match(lines[i])
        if not m:
            continue
        lvl = len(m.group(1))
        end = len(lines)
        for j in heads[k + 1:]:
            if len(ANY_HEAD.match(lines[j]).group(1)) <= lvl or HEAD.match(lines[j]):
                end = j
                break
        out.append((m.group(2), m.group(3).strip(), i, end))
    return out


def blocks(sec):
    """Verdict blocks of a section: {prefix: (start, end)} — from a `**… verdict:**` line to the blank line."""
    out = {}
    for i, line in enumerate(sec):
        m = VERDICT_LINE.match(line)
        if m:
            e = i + 1
            while e < len(sec) and sec[e].strip() and not VERDICT_LINE.match(sec[e]) and sec[e].strip() != "---":
                e += 1
            out[m.group(0)] = (i, e)
    return out


def mark(sec, prefix):
    b = blocks(sec).get(prefix)
    if not b:
        return "-"
    rest = sec[b[0]][len(prefix):].strip()
    return rest.split()[0] if rest else "?"


def open_ids(text):
    """Cases without a closing — by THE SAME formula as the Phase 5 close-out gate (`check-tc-verdicts.py`): the
    section up to the next `### TC-`; a closing is `**Live verdict:` / `Deferred reason` / `**Static verdict:** ✅`."""
    b = re.split(r"\n#{3,4} (TC-[0-9A-Z]+\.[0-9]+[a-z]?)\b", text)
    sec = {b[i]: b[i + 1] for i in range(1, len(b), 2)}
    return {t for t, s in sec.items() if not (re.search(r"\*\*Live verdict:", s) or "Deferred reason" in s
                                               or "**Static verdict:** ✅" in s)}


def load(path):
    return _common.read_text(path, "test-case file").split("\n")


def select(cs, keys):
    ids = [c[0] for c in cs]
    want, missing = [], []
    for k in keys:
        k = k.strip()
        if re.fullmatch(r"\d+", k):
            k = f"TC-{k}.*"
        if k.endswith(".*"):
            hit = [i for i in ids if i.startswith(k[:-1])]
        else:
            hit = [i for i in ids if i == k]
        if not hit:
            missing.append(k)
        want += [h for h in hit if h not in want]
    return want, missing


def cmd_toc(a):
    lines = load(a.file)
    cs = cases(lines)
    left = open_ids("\n".join(lines)) if a.open else None
    shown = 0
    for tid, title, s, e in cs:
        sec = lines[s:e]
        if a.open and tid not in left:
            continue
        shown += 1
        t = title if len(title) <= 70 else title[:69] + "…"
        print(f"{tid} · {s + 1}-{e} · S {mark(sec, KINDS['--static'])} · L {mark(sec, KINDS['--live'])} · {t}")
    scope = "without a closing" if a.open else "total"
    print(f"— cases {scope}: {shown} of {len(cs)} · {a.file}")
    if not cs:
        _common.info(f"{a.file}: no `### TC-…` cases found")
        return _common.EXIT_VIOLATION
    return 0


def cmd_show(a):
    lines = load(a.file)
    cs = {c[0]: c for c in cases(lines)}
    want, missing = select(list(cs.values()), a.keys)
    used, cut = 0, []
    for tid in want:
        _, _, s, e = cs[tid]
        sec = lines[s:e]
        if a.no_verdicts:
            drop = set()
            for b0, b1 in blocks(sec).values():
                drop.update(range(b0, b1))
            sec = [l for i, l in enumerate(sec) if i not in drop]
        while sec and not sec[-1].strip():
            sec.pop()
        body = "\n".join(sec)
        if used and used + len(body) > a.max:
            cut.append(tid)
            continue
        used += len(body)
        print(f"[{a.file}:{s + 1}-{e}]")
        print(body)
        print()
    if cut:
        print(f"WARNING not shown (over --max {a.max} characters): {', '.join(cut)} — request them in a separate call")
    if missing:
        print(f"ERROR not in the file: {', '.join(missing)}")
    return _common.EXIT_VIOLATION if missing and not want else 0


def cmd_verdict(a):
    chosen = [k for k in KINDS if getattr(a, k[2:])]
    if len(chosen) != 1:
        raise _common.UsageError("exactly one of --live | --static | --ios")
    kind = chosen[0]
    prefix = KINDS[kind]
    text = a.text if a.text is not None else sys.stdin.read()
    vl = [l.rstrip() for l in text.strip("\n").split("\n")]
    while vl and not vl[-1].strip():
        vl.pop()
    if not vl or not vl[0].strip():
        raise Reject("empty verdict")
    if any(ANY_HEAD.match(l) or l.strip() == "---" for l in vl):
        raise Reject("the verdict contains a heading or `---`: it is no longer a block of one case")
    if not vl[0].startswith(prefix):
        if VERDICT_LINE.match(vl[0]):
            raise Reject(f"a block of another kind ({VERDICT_LINE.match(vl[0]).group(0)}), but the flag is {kind}")
        vl[0] = f"{prefix} {vl[0].strip()}"
    vl = [vl[0]] + [l if l.startswith(" ") else "  " + l for l in vl[1:] if l.strip()]
    lines = load(a.file)
    cs = {c[0]: c for c in cases(lines)}
    tid = a.id
    if tid not in cs:
        raise Reject(f"{tid}: no such case in {a.file}")
    _, _, s, e = cs[tid]
    sec = lines[s:e]
    bs = blocks(sec)
    if prefix in bs and not a.replace:
        raise Reject(f"{tid}: {prefix.strip('*:')} already exists (line {s + bs[prefix][0] + 1}) — replace only with "
                     "--replace (the iOS delta is a separate --ios, not a replacement)")
    if prefix in bs:
        b0, b1 = bs[prefix]
        new = sec[:b0] + vl + sec[b1:]
        at, what = s + b0, "replaced"
    else:
        if bs:
            pos = max(b1 for _, b1 in bs.values())
            new = sec[:pos] + ["", ""] + vl + sec[pos:]
            at = s + pos + 2
        else:
            j = len(sec)
            while j > 1 and not sec[j - 1].strip():
                j -= 1
            if j > 1 and sec[j - 1].strip() == "---":
                k = j - 1
                while k > 1 and not sec[k - 1].strip():
                    k -= 1
                new = sec[:k] + ["", ""] + vl + [""] + sec[j - 1:]
                at = s + k + 2
            else:
                new = sec[:j] + ["", ""] + vl + [""] + sec[j:]
                at = s + j + 2
        what = "inserted"
    out = lines[:s] + new + lines[e:]
    d = os.path.dirname(os.path.abspath(a.file))
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tc-", suffix=".md")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    os.chmod(tmp, os.stat(a.file).st_mode & 0o777)        # mkstemp gives 0600 — the file keeps its mode
    os.replace(tmp, a.file)
    _common.emit({"tool": "tc", "status": what, "case": tid, "verdict": prefix.strip("*:"),
                  "lines": [at + 1, at + len(vl)], "file": a.file})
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
    d = tempfile.mkdtemp()
    f = os.path.join(d, "t.md")

    def run(*a, stdin=None, keep=False):
        if not keep:
            Path(f).write_text(FIX, encoding="utf-8")
        out = io.StringIO()
        old = sys.stdin
        if stdin is not None:
            sys.stdin = io.StringIO(stdin)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                try:
                    rc = dispatch([a[0], f] + list(a[1:]))
                except (Reject, _common.UsageError, _common.InputError):
                    rc = 2
        finally:
            sys.stdin = old
        return rc, out.getvalue(), Path(f).read_text(encoding="utf-8")

    def sec(text, tid):
        ls = text.split("\n")
        for t, _, s, e in cases(ls):
            if t == tid:
                return "\n".join(ls[s:e])
        return ""

    checks = []
    rc, out, _ = run("toc")
    checks.append(("toc: 5 cases, TC-9.9 in code is not one", rc == 0 and "cases total: 5 of 5" in out and "TC-9.9" not in out))
    rc, out, _ = run("toc", "--open")
    checks.append(("toc --open: TC-1.1, 1.2, 2.1", rc == 0 and "1.1 ·" in out and "1.2 ·" in out and "2.1 ·" in out
                   and "1.3 ·" not in out and "2.2 ·" not in out))
    rc, out, _ = run("show", "TC-1.2")
    checks.append(("show one: only its section", rc == 0 and "With static" in out and "No verdicts" not in out))
    rc, out, _ = run("show", "1")
    checks.append(("show group 1: three cases", out.count("[") == 3 and "TC-2.1" not in out))
    rc, out, _ = run("show", "TC-2.1")
    checks.append(("show a ####-case: boundary at the next ####", rc == 0 and "Mobile case" in out and "Second" not in out))
    rc, out, _ = run("show", "1", "--max", "10")
    checks.append(("show --max: the rest by name", "not shown" in out and "TC-1.2" in out.split("not shown")[1]))
    rc, out, _ = run("show", "TC-1.3", "--no-verdicts")
    checks.append(("show --no-verdicts drops verdict blocks", rc == 0 and "verdict" not in out))
    rc, out, _ = run("show", "TC-7.7")
    checks.append(("show of a missing case -> exit 2", rc == 2 and "not in the file" in out))
    rc, out, t = run("verdict", "TC-1.1", "--live", "--text", "🔴 Not confirmed\n• Evidence: a")
    s = sec(t, "TC-1.1")
    checks.append(("verdict into a case without verdicts — before ---", rc == 0 and '"inserted"' in out
                   and s.rstrip().endswith("---") and "**Live verdict:** 🔴 Not confirmed\n  • Evidence: a" in s))
    rc, out, t = run("verdict", "TC-1.2", "--live", "--text", "✅ Yes")
    s = sec(t, "TC-1.2")
    checks.append(("verdict after static", rc == 0 and s.index("**Static verdict:**") < s.index("**Live verdict:** ✅ Yes")))
    rc0, _, t0 = run("verdict", "TC-1.3", "--live", "--text", "🟣 New")
    checks.append(("existing live without --replace -> exit 2, file intact", rc0 == 2 and t0 == FIX))
    rc, out, t = run("verdict", "TC-1.3", "--live", "--replace", "--text", "🟣 New\n  • Evidence: new")
    s = sec(t, "TC-1.3")
    checks.append(("verdict replaces the existing live", rc == 0 and '"replaced"' in out and "old" not in s and "New" in s
                   and s.count("**Live verdict:**") == 1 and "**Static verdict:** 🟡" in s))
    checks.append(("rest of the file unchanged", t.replace(s, "") == FIX.replace(sec(FIX, "TC-1.3"), "")))
    rc, out, t = run("verdict", "TC-1.3", "--ios", stdin="✅ iOS too\n")
    s = sec(t, "TC-1.3")
    checks.append(("verdict --ios from stdin next to live", rc == 0 and "**Live verdict (iOS):** ✅ iOS too" in s
                   and "**Live verdict:** ✅" in s))
    rc, _, t = run("verdict", "TC-1.1", "--live", "--text", "  ")
    checks.append(("empty verdict -> exit 2, file intact", rc == 2 and t == FIX))
    rc, _, t = run("verdict", "TC-1.1", "--live", "--text", "✅ x\n### TC-1.9 foreign")
    checks.append(("heading in the verdict -> exit 2", rc == 2 and t == FIX))
    rc, _, t = run("verdict", "TC-1.1", "--live", "--text", "**Static verdict:** ✅ x")
    checks.append(("block of another kind -> exit 2", rc == 2 and t == FIX))
    rc, _, t = run("verdict", "TC-7.7", "--live", "--text", "✅ x")
    checks.append(("verdict for a missing case -> exit 2", rc == 2 and t == FIX))
    ok = sum(bool(g) for _, g in checks)
    for name, good in checks:
        _common.info(f"{'PASS' if good else 'FAIL'} {name}")
    bad = [n for n, g in checks if not g]
    _common.emit({"tool": "tc", "mode": "fixtures", "checks": len(checks), "passed": ok, "failed": bad})
    return 0 if ok == len(checks) else _common.EXIT_VIOLATION


def build_parser():
    ap = _common.make_parser("tc.py", __doc__, "tc.py {toc,show,verdict,fixtures} ... [--config FILE]")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=_common.Parser)
    t = sub.add_parser("toc", help="list cases")
    t.add_argument("file")
    t.add_argument("--open", action="store_true")
    s = sub.add_parser("show", help="print case sections")
    s.add_argument("file")
    s.add_argument("keys", nargs="+", metavar="ID|GROUP")
    s.add_argument("--no-verdicts", action="store_true")
    s.add_argument("--max", type=int, default=20000)
    v = sub.add_parser("verdict", help="insert or replace a verdict block")
    v.add_argument("file")
    v.add_argument("id")
    for k in KINDS:
        v.add_argument(k, action="store_true")
    v.add_argument("--replace", action="store_true")
    v.add_argument("--text")
    sub.add_parser("fixtures", help="positive and negative control on a temp file")
    return ap


def dispatch(argv):
    a = build_parser().parse_args(argv)
    if a.cmd == "fixtures":
        return fixtures()
    return {"toc": cmd_toc, "show": cmd_show, "verdict": cmd_verdict}[a.cmd](a)


def main(argv):
    _, argv = _common.split_config_arg(argv)
    try:
        return dispatch(argv)
    except Reject as e:
        _common.info(f"tc.py: {e}")
        return _common.EXIT_VIOLATION


if __name__ == "__main__":
    _common.run(main)
