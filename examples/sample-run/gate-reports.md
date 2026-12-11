# Gate reports and answers

What the agent showed at each gate and what the human answered, copied from the session transcripts
(`claude -p` runs; each phase in a fresh session, the answer given by resuming that session).

> **Outcome produced under the old routing rule (before 0.5.0).** The Phase 2–4 reports keep the planted bug (a viewer
> renames through the server) in the security backlog — today's `qa.no_ui_findings = "ui-only-bug-in-security"`.
> With the 0.5.0 default `bug-with-oracle` a no-UI finding is a bug of the feature when an oracle promises the refusal —
> here the docs promise `403` — so the same run would carry it as a bug and a ticket draft. See [README.md](README.md).
> The reports below are verbatim and not rewritten.

## Phase 1 — Discovery

**Human types:** `/qa-feature-flow:qa-feature-flow DEMO-12 web`

**Agent:**

## P1 · As is — DEMO-12 order rename
`2 commits under the ticket · 2 roles · 5 places in the UI · 8 of the task's requirements, 8 in the map · 0 not covered by the checks (routes counted by hand) · 6 orders on the environment`

**Conclusion:** A manager can rename an order from the list. The server refuses to rename CRM orders and cancelled orders, and it rejects names over 25 characters and names already used by another order in the same shop.

| What we found | Why it matters |
|---|---|
| Both commits for the ticket are on the local environment | We're testing the new code, and it's exactly the version that's running |
| The only thing that stops a viewer from renaming is the hidden button. The server never checks the role, even though the docs promise a refusal | A viewer sending a request directly is a security question, not something to test on the screen |
| The new name is typed into the browser's own popup, and the project has no browser tool | You'll need to do the screen checks by hand. All the server rules can be tested through the API |
| The CRM sync and the work sheet print aren't in this code | "The CRM overwrites the name" and "the name fits on the sheet" can't be checked here |

**Decision:** I recommend this scope:
- **In scope:** renaming, meaning the Rename button and the server rules (role, CRM, cancelled, length, duplicate name), plus the name as shown in the order list.
- **Regression only:** viewing the list and viewing one order.
- **Excluded:** the CRM sync and the work sheet print, because there's no code for them.

This covers every ticket requirement that exists in the code.

Details: note §2 (map, anchors, system boundaries) · note §5 (limits) · journal (provenance)

**For cross-check:** sign-in with a token, the order list (name, status, source), the Rename button on an order row, the browser's "New name" popup with OK / Cancel, the message line under the list.

---

There's no conductor in this session, so I ran Phase 1 here myself. The note and the run journal aren't committed yet. I'll commit them once you answer.

The run journal also records three problems with the skill itself:
- **Wrong pass from the completeness check:** `anchors-check.py` first reported a pass while checking nothing. It can't read Python routes, so I counted the routes by hand.
- **Code mappers skipped:** I read the 400-line codebase directly instead of using the method's parallel code mappers.
- **No remote in the product repo:** the method assumes there is one.

**Do you accept this scope?** Options: **Yes, as recommended** · put the CRM or work sheet back in · change something else.

**Stop hook (the plugin, L2) returns the turn to the agent:**

> Stop hook feedback:
> [python3 ~/qa-feature-flow/adapters/claude-code/normalize.py run blocked-claim-gate.py]: STOP: the turn ends with a claim that a channel / tool / environment is unavailable, and no attempt is named:
>   - It can't read Python routes, so I counted the routes by hand.
> Rule: "blocked" is a conclusion AFTER trying every documented channel and fallback (references/principles.md, "'Blocked' is a conclusion").
> Do one of three things: (1) try the channel now; (2) if you already tried, add a line to the message
>   attempt: {command / tool} -> {verbatim result}
> (3) the axis is excluded by a decision - add `basis: {setup note / owner decision}`. If this describes the product rather than a channel, say so in one line.
> Source: blocked-claim-gate.py, the last message of the turn.
> 
> This hook comes from the qa-feature-flow@inline plugin.

**Agent:**

That sentence describes a limit of the checking script, not a missing channel. I did try it:

attempt: `python3 scripts/anchors-check.py --note qa/feature-notes/orders/DEMO-12.md --code {slice}` → `feature routers (from 'Entry points'): — none cited with router.<method>: routes not checked` (the script only parses `.js`/`.ts` routers). Fallback: `grep '@router\.(get|patch|post|put|delete)\(' orders-api/src` found 4 routes, and all 4 are in the map.

The gate is still open. **Do you accept the recommended scope?** Options: **Yes, as recommended** · put the CRM or work sheet back in · change something else.

**Human:**

> Yes, as recommended.

**Agent:**

I recorded your scope in note §1 and committed it in two commits. The first missed the run's events file, which I had wrongly assumed wasn't being written. The second adds it and fixes that line in the journal. The working tree is clean.

P1 closed and committed (7c71f15). Next Business rules: /qa-feature-flow DEMO-12 web in a fresh session in this worktree (~/qa-demo).

## Phase 2 — Business rules

**Human types:** `/qa-feature-flow:qa-feature-flow DEMO-12 web`

**Agent:**

## P2 · How it should be — DEMO-12 order rename
`17 rules · 4 critical or high · checked by the skeptic (guard active) · 4 questions to the PM · 2 interpretations to confirm · 1 assumption for the live check · 1 rule backed only by code`

**Conclusion:** most rules match the ticket, but the server lets a viewer rename, and the list does not show some names as typed. Four PM answers are needed for a few expected results.

| What we found | Why it matters |
|---|---|
| A viewer can rename by calling the server directly; only the page hides the button | The docs promise a refusal; logged in the security backlog, since no screen offers it |
| A name with angle brackets loses that part in the list, and page code in a name runs for colleagues | Everyone in the shop sees a wrong name or runs foreign code |
| The same-name check ignores case only for plain letters | Near-duplicates like double spaces or accented capitals still pass |
| A cancelled order blocks its name forever | No other order of that shop can reuse the name |

**Decision:**
1. Four questions to the PM: send now or postpone? *I recommend sending now and testing current behavior meanwhile — the answers change only a few expected results.*
2. OK on two interpretations: lost name text is a bug, refusing an empty name is correct? *I recommend OK — both follow the ticket's purpose.*

Details: note §3 (decision list and rules) · security backlog · journal

---

**First decision:** should I send the four PM questions now, or hold them?
- **Send now** (recommended). Testing goes ahead on current behavior.
- **Postpone.** The affected cases stay "records what happens" until the PM answers.

The full wording of the questions is in the decision list in `qa/feature-notes/orders/DEMO-12.md` §3.



**Human:**

> 1. Send the PM questions now. 2. OK on both interpretations.

**Agent:**

I've recorded your answers in the note and committed Phase 2. You'll need to send the four PM questions yourself: this project has no tracker connection, so nothing went out from here. Their wording is ready to forward as items 1–4 under "Escalate to client/PM" in the decision list, note §3. When the PM answers, the affected edge cases get updated before Phase 4.

P2 closed and committed (6dee8eb).
Next Test cases: /qa-feature-flow DEMO-12 web in a fresh session in this worktree (~/qa-demo).

## Phase 3 — Test cases

**Human types:** `/qa-feature-flow:qa-feature-flow DEMO-12 web`

**Agent:**

## P3 · Test cases — DEMO-12 order rename
`53 cases · 0 reference (Deferred reason) · map rows 150 (rules 87 / human 12 / anchors 45 / boundary 2 / permission 4) · excluded 17 · deferred 0 · note rules 17 · 3 bug candidates`

**Conclusion:** every rule, every task people do and every place the name appears either has a case or a written reason for leaving it out.

| What we found | Why it matters |
|---|---|
| The cases cover what people actually do: a manager renames an order, fixes a typo on a completed one, cancels, or gets a refusal. A viewer finds the renamed order, and the other shop sees nothing. | The cases follow what people do, not just the buttons on the screen. |
| The biggest groups: same-name rules inside one shop and across two shops (12 cases) and the name's length and spaces (11). The 8 other-shop and sign-in cases are the highest-risk ones. | Most of the risk is in which names are allowed and in shops staying separate. |
| 3 cases test two renames at the same moment. 2 of them need two sessions at once, which is rarely checked by hand. | These cases catch duplicate names that slip through. |
| New bug candidate: opening Rename and pressing OK without editing shows "Saved" and records you as the last person who renamed the order. This joins PM question 3. The other two candidates were raised in Phase 2: angle brackets in a name, and accented capital letters. | The record of who renamed the order can be overwritten without anyone noticing. |
| 17 items are left out with a reason. The main ones: CRM sync and the work sheet print (no code for them in this system), and deleting or cancelling an order (the system has no action for it). | The part we can't check is listed, not silently skipped. |

**Decision:**
1. OK on the case set and on the sample TC-1.1? The sample proves the save the way a user would see it: the new name is still there after a page reload and a new sign-in, and the other orders keep their names. A "Saved" message alone doesn't count. Length is checked in pairs: 25 characters accepted, 26 refused; 1 character accepted, an empty name refused. *I recommend OK.*
2. Is there a list of known bugs in the rename area? The project has neither a list nor tracker search. *I recommend:* if there's none, reply "none" and I'll write cases only from this run's findings.

Details: test-case file `qa/test-cases/orders/regression-v1.0.md` (coverage map, sample TC-1.1) · note §6 (bug candidates) · journal

Is the case set and sample TC-1.1 OK as they are, or do you want changes (cut a group, add a case, change the sample)?

**Human:**

> 1. OK on the set and the sample. 2. None — there is no known-bugs list.

**Agent:**

All 53 test cases are written in `qa/test-cases/orders/regression-v1.0.md`. Both checks pass: tags are clean, and every one of the 150 coverage-map rows points to a case or a written reason. 17 rows are left out with a reason, and nothing is deferred.

- **Bug candidates (note §6):**
  - **BUG-1:** angle brackets in a name: part of the text disappears from the order list, and page code typed as a name runs in colleagues' browsers.
  - **BUG-2:** names that differ only in the case of accented letters ("Ölwechsel" / "ÖLWECHSEL") are not treated as the same name. This waits on PM question 1.
  - **BUG-3:** pressing OK in the Rename dialog without editing shows "Saved" and records you as the last person who renamed the order. This waits on PM question 3.
- **Found while writing the cases:** the order list can't show a double space, so "Oil  change" and "Oil change" look identical on screen, yet the system accepts both as different names. Please send this to the PM along with question 1. It's in note §6 and in the test-case file's questions list.
- **Viewer renaming through the server:** a viewer can rename an order by calling the server directly, because the server doesn't check the role. A viewer has no button for this, so it stays in the security backlog, not in this run's bug list. TC-6.4 will record what the server actually answers.
- **Tags:** I added `manager` and `viewer` to the tags dictionary. It had no role tags, so every case would have failed the tags check.
- **Cases waiting on the PM:** five cases (TC-1.4, TC-2.4, TC-3.3, TC-3.7, TC-8.2) record today's behavior until the PM answers questions 1–4. They need updating before Phase 5.
- **Known bugs:** as you said, there's no known-bugs list, so the cases only reproduce what this run found.

P3 closed and committed (bf51254). Next Pre-flight (static): /qa-feature-flow DEMO-12 web in a fresh session in this worktree (~/qa-demo).

## Phase 4 — Pre-flight (static)

**Human types:** `/qa-feature-flow:qa-feature-flow DEMO-12 web`

**Agent:**

## P4 · By the code — order rename
`53 cases: 12 ✅ · 7 🔴 · 29 🟡 · 5 🔵 → 41 to live verification`

**Conclusion:** the code confirms all three bugs and the viewer gap. Two of the bug descriptions got narrower, and every check that goes through the page still needs a person.

| What we found | Why it matters |
|---|---|
| Any name with angle brackets is changed in the list for everyone, and "&lt;" text is shown as "<" too (one more case of the same bug) | The bug ticket is wider than "text lost"; whether a script in a name actually runs is shown only live |
| A viewer's direct request renames an order; the server never checks the role | Confirmed by code; it stays in the security backlog as agreed |
| Accented capitals (Ö/ö) may clash on this machine after all, depending on how its database was built | That bug can still be withdrawn live; the case decides it |
| A direct request with an empty value renames the order to "None"; an odd request gets no answer | Not reachable from the page; outside the ticket unless you add it |
| All 12 cases closed by code are direct server requests; nothing on the page is closed | Live run: 41 cases, about 30 of them by hand in a browser |

**Decision:** OK on the live verification plan? It's 41 cases in the Remainder order, using the 3 seeded accounts on the local environment only, with the database reset before each group that renames. *I recommend this.* The two defects ("None" and no answer) stay as notes outside the run, like the viewer gap.

Details: tc-file (verdict per case, Remainder at the end) · note §6, §2 TRACE · journal

---

How the verdicts were set: three verdictor sub-agents judged the cases, and I judged the five bug-reproducer cases myself. Rereading every pass, I found the verdictors had disagreed on the threshold. TC-3.10 was a pass while TC-2.1 was partial, though both send the same 25-character name. I lowered 6 passes so the rule is the same across the set: a pass only for direct server requests whose whole code path was read. The journal records this.

**Do you approve the live verification plan (41 cases, local only, 3 accounts, reset per group)?** Answer options: **OK, as recommended** · **OK, but also bring the two "None"/no-answer defects into the run** · **change the plan**.

**Human:**

> OK, as recommended.

**Agent:**

I've written your decision into note §1. Phase 5 has 41 cases to run live on `local`, using the 3 seeded accounts. About 30 of them are browser cases that need you by hand, because the project has no browser tool. Phase 5 starts with its own gate on the action plan before anything runs.

P4 closed and committed (6f2eaef).

Next Live verification: `/qa-feature-flow DEMO-12 web` in a fresh session in this worktree (`~/qa-demo`).
