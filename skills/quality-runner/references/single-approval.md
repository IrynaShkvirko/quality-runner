# Single approval (`gates: single-approval`)

Which gates are always asked is in `SKILL.md` "Single approval". This file says how the others pass, how the work is reviewed and how the run closes.

**P1→P2, P3→P4, P4→P5 and P5→P6 pass without asking**, only when all of these hold:
- every check the phase file names, and `check-gate-report.py` on the phase's report, exit `0`;
- nothing waits for the human: no question or decision (🔴 / 🟢 / `REQUIRES CLARIFICATION`), no quarantined text, no
  context gap, no environment that does not fit, no budget decision, no `PROD-OVERRIDE`, no coverage-map row
  `deferred(…, by: pending)`.
Anything else → ask the gate as in `every-phase`. In doubt → ask.

**Independent review.** After Phase 3 and after the last card of Phase 5, the `work-reviewer` reviews the work before
the gate (`references/roles/briefs.md` §"Review — work reviewer"); `scripts/checks/check-review.py` must pass, and the
web server runs it too. A batch boundary inside Phase 5 is not reviewed.

**One closing OK.** Phase 6 drafts everything first and asks once. This replaces the one-bug-at-a-time gate, the
separate yes for the summary comment and the first-time question before publishing (`phases/6-report.md` Steps 6, 7
and Closure).
1. Before asking, create nothing outside the repository. Run the duplicate searches. Write the drafts file, next to the
   writes file (`tracker.write_log` with `.drafts.md` in place of `.md`): one `## BUG-{N} · {title}` section per new bug
   with the exact final ticket (Step 6, "Creating through MCP", point 2), `## Summary comment` with the exact text, and
   `## Publish` with the targets. Leave out what the run does not do. Build the run report and write its two sections.
2. Ask the closing gate once. Its `**Decision:**` items are numbered: each bug with its severity, then the comment,
   then each publish target. Under them: `Approve files and posts all of the above as drafted; or name numbers.` The
   question offers *Accept all recommendations* and *Change some (say which)*, and `Details:` names the drafts file.
3. After the answer, file and post exactly the accepted drafts, without asking again. Only a ticket id the draft could
   not know yet (`BUG-{N}` → the created key) and the report's link are filled in. An item the human changed: show its
   new text and ask about it alone. A failed create is still asked about.
4. `check-writes.py --feature {feature} --drafted` must pass: every write has its draft. The drafts
   file goes into the `P6:` commit.

**How a phase passes on its own** — it is never recorded as the human's answer:
1. No `GATE-OPEN`, no `ask_owner`, and no `**Decision:**` line: the hooks read any of them as a gate waiting.
2. Append `<!-- GATE-AUTO phase=P{N} session={session} -->` to the run journal, and the report's text under
   `## P{N} passed automatically`.
3. Note §1: `- [x] P{N} — passed automatically {date}, not reviewed by a human: {what the checks covered}`.
4. Commit and end with the session end message, saying in one line that the phase passed automatically.
The approval and the final report list the phases that passed this way; the human may send any of them back.
