# Gate report — shared skeleton

Every phase reads this at its gate step, together with its own `assets/output/{N}-*.md`.

At the gate the human makes a decision, not a code review. So the report gives the conclusion and the decision, while code
addresses, script output and full lists stay in the note, test-case file or journal — the report links to them.

## Form — up to 15 lines and ~1500 characters

The labels below are fixed strings ([markers.md](../../references/markers.md) §"Gate report"): write them in English
verbatim; everything else in `cfg.project.language`.

1. Heading: `## P{N} · {phase name in plain words} — {feature}`.
2. Numbers line — one code span, numbers separated by ` · `. Every number comes from script output or a phase counter
   and has a source in the note or journal.
3. **Conclusion:** one sentence — the answer to the phase question (the question is in the phase output file).
4. Table `| What we found | Why it matters |`, 3–5 rows. Left — a fact about the product in the user's words (screen,
   button, role, entity). Right — the consequence for the human or for testing. A cell is one sentence about one thing;
   lists and details go in the note.
5. **Decision:** numbered questions to the human; next to each — *I recommend …* and the reason in a few words. If there is
   one decision — no number.
6. The context line, copied verbatim from the script: Phase 1 — `Context gaps: …` (`check-context.py check`);
   Phases 2–6 — `Context freshness: …` (`check-context.py fresh`, run at the start of the phase). Under it, every
   phase — the tokens line: `python3 scripts/run/run-events.py usage {journal} --phase P{N}` prints `Tokens: …` (this
   phase and the run so far, the API-equivalent cost from `[pricing.models]`, a budget warning). Neither line counts
   toward the size limits. The tokens line counts up to the last turn that ended, so the gate turn itself is not in
   it; say "API-equivalent cost", never "cost" or "spend" alone — it is tokens × list prices, not a bill.
   **Over budget with `cfg.pricing.budget_action = "ask"`** (the script exits `2`): the budget is the first decision
   item — *go on to the next phase* / *stop the run here* — with the line's figures; the phase's own decisions follow.
   With `warn` the ⚠/⛔ in the line is the whole signal.
   Under it, every phase — the `Security:` line of `python3 scripts/checks/check-injection.py line --feature {feature}
   --journal {journal}`, verbatim (it does not count toward the size limits either). A pending quarantine never reaches
   a gate: it stopped the phase earlier.
7. Last line: `Details: {note, section N · tc-file · journal}`.

A **For cross-check** block under the report — only where the phase output file requires it.

**The message is the report** — from the `## P{N}` heading to the `Details:` line — the **For cross-check** block where
required, and the question. No introduction, no explanation after `Details:`, no decision said twice. What the human has
to know takes a table row; the rest goes into the note.

**A `single-approval` run** passes some gates without asking: `SKILL.md` "Single approval" says which and how.

**The question.** After the report ask it and end the turn; under a conductor too: the conductor shows the same report
and asks the same question.

- One decision: ask it; the options are its answers, your recommendation first.
- Several decisions, Phases 1–5: one question, "Accept all recommendations?", with the options *Accept all
  recommendations* and *Change some (say which)*. *Change some* with nothing named → ask which.
- Several decisions, Phase 6: each is approved by itself. Ask one at a time, in order, and offer no option that accepts
  them all; an answer that names several by number settles those. Append `GATE-CLOSED` after the last one. A
  `single-approval` run asks once instead ([SKILL.md](../../SKILL.md) "One closing OK").
- A budget decision (item 6) is asked first and by itself.

**Gate markers.** Right before asking, append to the run journal `<!-- GATE-OPEN session={session} -->`; as the first
action after the human's answer, append `<!-- GATE-CLOSED session={session} -->`. While a gate is open, the gate-wait
guard (`scripts/guards/gate-wait-hook.py`) blocks writes to the feature note and the test cases: an option typed by you is not
the human's answer. Where the plugin's event hooks run (L2), they record the gate too — a question tool (e.g. of
[conductor.md](../../references/conductor.md) §"Claude Code desktop") or, for a gate asked in plain text, this report's
fixed strings (`**Decision:**` and the `Details:` line): keep them verbatim, they are how the hook recognises a text gate
without relying on a question mark. A gate the hooks recorded stays open until the human's next message, whatever the
markers say; on hosts without hooks the markers are the only record of the gate, so never skip them.

## Check before showing

The form is checked by `scripts/checks/check-gate-report.py` (length, four blocks, code addresses), and the check runs
**before** the human sees the report, not after:

1. Write the report — from the `## P{N}` heading to the `Details:` line; the **For cross-check** block and the gate
   question stay outside — to a scratch file (outside the run folder, or a file you delete afterwards).
2. `python3 scripts/checks/check-gate-report.py --file {report file}`.
3. Exit `2` → the report breaks the form (most often: over 15 lines or ~1500 characters, a code address in the text,
   a missing block). Compress it — the explanation, never the inconvenient numbers (§"What must not be lost") — and
   check again. Show only a report that passes.
4. Exit `3` / `4` (no config, unreadable file) → show the report and say in one line under it that the form check
   could not run, and why.

A sample run showed reports of 1533–2395 characters in three phases of four when this step was not written
down: the limit holds only when the check runs first.

## Language

- `cfg.project.language`. Call each screen, button, field, entity, and role what that UI calls it, in the UI's own
  spelling and language. Do not translate those labels into the report language, and do not substitute a generic word.
- Write the way you would explain it to a manager who uses the product every day: "two orders can have the same name",
  "the server does not check the ban for User". A technical word you cannot avoid — with an explanation in parentheses.
- A number names what it counts: "33 cases live", "18 rules".
- Code addresses, script and field names, verdict labels, anchor and rule numbers — in the note, not here.

## After the human answers — first action

First append `<!-- GATE-CLOSED session={session} -->` to the run journal. Then update note §1 before any work of the
next phase (a new session continues from this §1):
- "Done": tick the phase line and append — `- [x] P{N} — gate passed {date}: {what the human decided — content, not "OK"}`;
- "Where we stopped" and "Next" — to the new phase.

Then — commit of the run files and the session end message (`SKILL.md` §"Session end message"): the next phase goes into a fresh session, started by the conductor
or, without one, by the human (`SKILL.md` §Start, step 5; except the Phase 5 plan gate, a gate with a return and the
Phase 6 closing — there the session keeps working or the run is over).

## What must not be lost when compressing

What is not verified, not executed or waits for the human stands in the numbers line or in the table — and a zero too,
if the phase counts it. Compress the explanation, not the inconvenient numbers.
