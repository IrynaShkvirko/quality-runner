#!/usr/bin/env python3
"""Shape of the report shown at a phase gate - the skeleton `assets/output/_gate-report.md`.

At a gate the human decides; they should not read code. The skeleton fixes the form, this script measures it so the
form is held by a mechanism, not by prose. Models copy the examples verbatim, so the examples in the templates
pass the same check as a live report.

A report runs from its `## P<n> …` heading to the next `## ` or the end. It measures:
  * a line of figures right under the heading - one code span;
  * a **Conclusion:**, a table `| What we found | Why it matters |`, a **Decision:**, a `Details:` line;
  * 1-5 table rows (no upper limit in Phase 5 and Phase 6: a row per failure / bug);
  * main part <= 15 non-empty lines and <= 1500 characters (without the table separator, the "For cross-check"
    block and the `Context gaps:` / `Context freshness:` / `Tokens:` / `Security:` lines, which are copied from a script and grow with
    the gaps; in Phase 6 decision items beyond the first do not count - decisions are itemised);
  * no code addresses (`file.ext:NN`) and no jargon labels (static-fail, needs-runtime, R-XXX-NN, ...);
  * Phase 1 only: a `Context gaps:` line - the line `check-context.py check` prints (`none`, the gaps, or
    `no context file - <reason>`), so a source that did not connect or an item not read fully is never silent;
  * Phases 2-6: a `Context freshness:` line - the line `check-context.py fresh` prints at the start of the phase
    (`unchanged since …`, the changes, or `no context file`), so a ticket edit or a new push is never silent;
  * every phase: a `Tokens:` line - the line `run-events.py usage {journal} --phase P<n>` prints (the phase and the
    run, the API-equivalent cost, a budget warning; `Tokens: not recorded - …` when there is nothing to count), so
    what a phase spent is never silent;
  * every phase: a `Security:` line - the line `check-injection.py line` prints (quarantine, code suspects, blocked
    hosts and commands), so what the run kept out or refused is never silent;
  * Phase 6 only: a `Module matrix:` line (what happens to the module coverage matrix at closure, or why it is
    skipped) - without it the closure step was dropped from the report in a real run - and a `Security backlog:`
    line (the no-UI findings this run sent there, `0` when none), so the backlog is never silent.
It does NOT judge whether the text is understandable or the numbers true - the human reads that.

  check-gate-report.py                       the `<example>` blocks of the templates in assets/output/
  check-gate-report.py --file MD             reports in a markdown file (e.g. a saved gate report)
  check-gate-report.py --transcript JSONL    measurement only: long agent messages in a transcript (exit 0)

The template directory is `assets/output/` of the skill; if it is missing the script exits 4 (it never skips).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common

SKILL = Path(__file__).resolve().parents[2]
OUTPUT = SKILL / "assets" / "output"
MAX_LINES = 15
MAX_CHARS = 1500
from _wording import FILE_LINE, JARGON  # noqa: E402 - shared with run-report.py

# Document tokens.
CONCLUSION = ("**Conclusion:**",)
DECISION = ("**Decision:**",)
DETAILS = ("Details:",)
MODULE_MATRIX = ("Module matrix:",)
SECURITY_BACKLOG = ("Security backlog:",)
CROSS_CHECK = ("**For cross-check",)
CONTEXT_GAPS = ("Context gaps:",)
CONTEXT_FRESH = ("Context freshness:",)
TOKENS = ("Tokens:",)
SECURITY = ("Security:",)
TABLE_HEAD = re.compile(r"^\|\s*(?:What (?:we found|was found)\s*\|\s*Why it matters)\s*\|")
# Report heading: `## P5 …`.
HEADING = re.compile(r"^## (P[1-6])\b")
OPEN_ROWS = ("P5", "P6")        # phases without an upper limit on table rows


def phase_of(head: str) -> str:
    match = HEADING.match(head)
    if not match:
        return "?"
    return match.group(1)


def split_reports(text: str) -> list[list[str]]:
    reps, cur = [], None
    for line in text.splitlines():
        if line.startswith("## "):
            if cur:
                reps.append(cur)
            cur = [line] if HEADING.match(line) else None
        elif cur is not None:
            cur.append(line)
    if cur:
        reps.append(cur)
    return reps


def has(nonempty: list[str], forms: tuple[str, ...]) -> bool:
    return any(line.startswith(form) for line in nonempty for form in forms)


def check(lines: list[str]):
    head = lines[0].strip()
    phase = phase_of(head)
    main = []
    for line in lines[1:]:
        if any(line.startswith(form) for form in CROSS_CHECK):
            break
        main.append(line)
    nonempty = [line for line in main if line.strip()]
    probs = []
    if not nonempty or not re.fullmatch(r"`[^`]+`", nonempty[0].strip()):
        probs.append("no line of figures under the heading (one code span)")
    if not has(nonempty, CONCLUSION):
        probs.append("no **Conclusion:**")
    if not has(nonempty, DECISION):
        probs.append("no **Decision:**")
    if not has(nonempty, DETAILS):
        probs.append("no `Details:` line")
    if phase == "P1" and not has(nonempty, CONTEXT_GAPS):
        probs.append("no `Context gaps:` line (Phase 1: copy the line check-context.py prints - `Context gaps: none`, "
                     "the gaps, or `Context gaps: no context file - <reason>`)")
    if phase in ("P2", "P3", "P4", "P5", "P6") and not has(nonempty, CONTEXT_FRESH):
        probs.append("no `Context freshness:` line (Phases 2-6: copy the line check-context.py fresh printed at the "
                     "start of the phase, or `Context freshness: no context file`)")
    if phase != "?" and not has(nonempty, TOKENS):
        probs.append("no `Tokens:` line (every phase: copy the line `run-events.py usage {journal} --phase "
                     f"{phase}` prints, or `Tokens: not recorded - <reason>`)")
    if phase != "?" and not has(nonempty, SECURITY):
        probs.append("no `Security:` line (every phase: copy the line `check-injection.py line --feature {feature} "
                     "--journal {journal}` prints)")
    if phase == "P6" and not has(nonempty, MODULE_MATRIX):
        probs.append("no `Module matrix:` line (Phase 6: updated at closure / skipped with the reason)")
    if phase == "P6" and not has(nonempty, SECURITY_BACKLOG):
        probs.append("no `Security backlog:` line (Phase 6: the no-UI findings sent there, `0` when none)")
    t_start = next((i for i, line in enumerate(nonempty) if TABLE_HEAD.match(line)), None)
    rows = 0
    if t_start is None:
        probs.append("no table `| What we found | Why it matters |`")
    else:
        for line in nonempty[t_start + 1:]:
            if not line.startswith("|"):
                break
            if re.fullmatch(r"\|[\s|:-]+\|", line.strip()):
                continue
            rows += 1
        if rows < 1 or (rows > 5 and phase not in OPEN_ROWS):
            probs.append(f"table rows {rows}, expected 1-5")
    counted = [line for line in nonempty if not re.fullmatch(r"\|[\s|:-]+\|", line.strip())
               and not any(line.startswith(form) for form in CONTEXT_GAPS + CONTEXT_FRESH + TOKENS + SECURITY)]
    if phase == "P6":
        items = [line for line in counted if re.match(r"\d+\.\s", line)]
        counted = [line for line in counted if line not in items[1:]]
    count, chars = len(counted), sum(len(line) for line in counted)
    if count > MAX_LINES:
        probs.append(f"main part {count} lines > {MAX_LINES}")
    if chars > MAX_CHARS:
        probs.append(f"main part {chars} characters > {MAX_CHARS}")
    text = "\n".join(lines)
    for pattern, what in ((FILE_LINE, "code address"), (JARGON, "jargon")):
        hits = sorted(set(pattern.findall(text)))
        if hits:
            probs.append(f"{what}: {', '.join(hits[:5])}")
    return head, f"{count} lines · {chars} characters", probs


def report(sources, label: str) -> int:
    found, total = [], 0
    for name, text in sources:
        for rep in split_reports(text):
            total += 1
            head, size, probs = check(rep)
            _common.info(f"  {'✅' if not probs else '❌'} {name} · {head} · {size}")
            found += [f"{name} · {head}: {problem}" for problem in probs]
    _common.info(f"source: {label}; reports {total}; limit {MAX_LINES} lines / {MAX_CHARS} characters")
    if total == 0:
        found = ["no report `## P<n> …` found"]
    return _common.verdict("check-gate-report", found, reports=total, source=label)


def examples() -> int:
    if not OUTPUT.is_dir():
        raise _common.InputError(f"template directory {OUTPUT} does not exist - cannot check the examples")
    src = []
    for path in sorted(OUTPUT.glob("*.md")):
        for i, example in enumerate(re.findall(r"<example>\n(.*?)</example>", path.read_text(encoding="utf-8"), re.S), 1):
            src.append((f"{path.name}#{i}", example))
    if not src:
        raise _common.InputError(f"no `<example>` blocks in {OUTPUT}/*.md - nothing to check")
    return report(src, f"<example> blocks in {OUTPUT.name}/*.md ({len(src)})")


def transcript(path: str) -> int:
    """Measurement, not a verdict: long agent text messages (>= 10 lines) in a JSONL transcript."""
    text = _common.read_text(path, "transcript")
    _common.info("lines · characters · file:line addresses · blocks (figures/Conclusion/table/Decision) · start")
    report_no = 0
    for line in text.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if record.get("type") != "assistant":
            continue
        for block in (record.get("message") or {}).get("content", []) or []:
            if not (isinstance(block, dict) and block.get("type") == "text"):
                continue
            block_text = block["text"]
            lines = block_text.splitlines()
            if len(lines) < 10:
                continue
            report_no += 1
            blocks = "".join("+" if ok else "-" for ok in (
                any(re.fullmatch(r"`[^`]+`", line.strip()) for line in lines[:3]),
                any(form in block_text for form in CONCLUSION), any(TABLE_HEAD.match(line) for line in lines),
                any(form in block_text for form in DECISION)))
            _common.info(f"  {len(lines):4} · {len(block_text):5} · {len(FILE_LINE.findall(block_text)):3} · {blocks} · "
                         f"{block_text[:70].replace(chr(10), ' | ')}")
    _common.info(f"source: {path}; agent messages >= 10 lines: {report_no}")
    _common.emit({"gate": "check-gate-report", "status": "pass", "mode": "transcript", "long_messages": report_no})
    return _common.EXIT_OK


def main(argv: list[str]) -> int:
    _, argv = _common.split_config_arg(argv)      # no project paths needed; --config accepted for uniformity
    parser = _common.make_parser("check-gate-report.py", __doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--file", metavar="MD", help="check the reports in this markdown file")
    mode.add_argument("--transcript", metavar="JSONL", help="measure long agent messages in a transcript")
    args = parser.parse_args(argv)
    if args.file:
        return report([(Path(args.file).name, _common.read_text(args.file, "report file"))], args.file)
    if args.transcript:
        return transcript(args.transcript)
    return examples()


if __name__ == "__main__":
    _common.run(main)
