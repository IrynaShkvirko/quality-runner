# Machine-read markers and fixed strings

Scripts in `scripts/` find their way through run artifacts by fixed strings: section headings, field labels,
HTML comments in the run journal. This file lists every such string. Write them **verbatim, in English**, whatever
`cfg.project.language` is: prose around them may be in any language, the strings themselves may not.
A translated or reworded marker is invisible to the script that looks for it, and the gate it feeds passes or
fails for the wrong reason.

When a phase file shows a marker, the form here wins if the two ever differ.

## Contents
- Phase numbers
- Placeholders
- Run journal: file, frontmatter, item lines
- Phase 5 markers in the run journal
- Gate markers in the run journal
- Conductor and closing lines
- Gate report
- Feature note: headings and section keys
- Decision list (Phase 2)
- Test-case file: fields, verdicts, coverage map
- Live cards and evidence
- Phase 6 report
- Skeptic and verdictor returns
- Other verbatim labels
- Claims of "blocked"

## Phase numbers

| Phase | Name | Prose | Short / marker |
|---|---|---|---|
| 1 | Explore | Phase 1 | `P1` |
| 2 | Define | Phase 2 | `P2` |
| 3 | Design | Phase 3 | `P3` |
| 4 | Verify (static) | Phase 4 | `P4` |
| 5 | Execute | Phase 5 | `P5` |
| 6 | Report (terminal) | Phase 6 | `P6` |

- A gate between phases: `P1→P2` (prose: "the Phase 1 → Phase 2 gate").
- A commit made at a gate starts its subject with the phase: `P{N}: {what was done}`. Run-event tooling splits
  events by phase from these subjects.
- Script names do not carry phase numbers (`live-stop-gate.py`, not a numbered name), so renumbering phases never
  breaks a script.

## Placeholders

`{feature}` · `{platform}` (`web` | `mobile` | `both`) · `{module}` (kebab-case, from `cfg.qa.modules`) ·
`{note}` (path of the feature note) · `{journal}` (path of the run journal) · `{tc-file}` (path of the test-case file) ·
`{run}` (journal file name without `.md`) · `{session}` (session id) · `{sha}` · `{date}` (`YYYY-MM-DD`).
Inside HTML-comment markers the same values may be written `<id>` (= `{session}`) and `<N>` (= a number); the
scripts read the value, not the brackets.

**Where `{session}` comes from.** Never guess it: the gate hooks match the markers against the session id of the hook
event, so a made-up id switches them off silently. In Claude Code the plugin prints it at session start and again
after a compaction: `[qa-feature-flow] session id: <id>`. The Codex adapter prints the same line from its
`SessionStart` hook (Codex adds the hook's stdout to the context; again after a compaction; sub-agents share the
parent's id). The Cursor adapter returns it as `additional_context` from `sessionStart` (the id is Cursor's
`conversation_id`); where `sessionStart` does not run (CLI, cloud agents) it adds the line after the first tool call,
and again after a compaction. Other agents: the id the agent exposes for the session; an agent that exposes none —
pick one id for the session, write it in the journal's first line and use it everywhere (the gates are run by hand
there, with the same `--session`).

## Run journal: file, frontmatter, item lines

- File: `{cfg.qa.runs}/{YYYY-MM-DD}-{module}-{platform}.md`; events file next to it: `{run}.events.jsonl`.
- Frontmatter keys are flat, one per line, no inline comment (the parser reads `^([a-z_]+):\s*(.+)$`):
  `date` · `modules` · `platform` · `os` (`android` | `ios` | `both`) · `env` · `build` · `slice_frontend` ·
  `slice_backend` · `phases` (e.g. `[P1, P2, P3, P4, P5, P6]`) · `status` (`closed` | `provisional` | `in-progress`) ·
  `subdomain` · `channel` · `depth` (`owned-deep` | `touched-shallow`) · `basis` (`legacy` | `spec` | `impl-docs` |
  `impl-code` | `no-legacy`) · `basis_independent` · `test_cases` (`{module: N}`) · `bugs` · `gaps` · `oracles`.
- A continuation session's first line in the journal: `[P{N}][resume] session={session}`.
- Item tag: `[P1]` … `[P6]` or a principle tag (`[anchor-coverage]`, `[declared≠runtime]`, …; full list in the
  run journal template).
- Who caught it: `origin: human-gate` | `origin: self-flag`.
- Severity to the skill: `blocker` | `friction` | `nit`.
- Unripe item: `⚠️ unverified` plus one reason: `no evidence` | `cost unknown` | `no address`.
- Counters printed at the P5→P6 gate, also when zero: `⚠️ unverified: N` · `❌ not executed: N`.
- Closing-time edit list: `**Method edits from this run:**`; an item that is not filed: `not filing: {what} — {reason}`.

## Phase 5 markers in the run journal

HTML comments, invisible when rendered. `scripts/live-stop-gate.py` and `scripts/live-executor-guard.py` read them.

```
<!-- P5-PLAN session=<id> cards=<N> -->              Step 3, right after the human's OK (a next-batch session: the remainder)
<!-- P5-CARD session=<id> n=<N> -->                  Step 4, before the report on a card
<!-- P5-DISPATCHER session=<id> n=<N> reason="human: …" -->   the main agent drives the device itself (card with the human)
<!-- P5-DISPATCHER session=<id> n=<N> reason="flaky: …" -->   … or while debugging unstable behaviour
<!-- P5-CLOSED session=<id> -->                      Step 7, after the OK at the P5→P6 gate, every planned card reported
<!-- P5-ABORTED session=<id> reason="…" -->          any other end of the phase; reason is mandatory
```

**CLOSED or ABORTED — one rule.** `P5-CLOSED` means the phase is complete: the P5→P6 gate passed **and** every card
of the last `P5-PLAN` has its `P5-CARD`. Every other end is `P5-ABORTED` with a reason — a stop condition, a batch
boundary, an external cause, and also the human closing the phase **with cards left**, even when that decision is
the OK at the P5→P6 gate (`reason="human: closed incomplete at the P5→P6 gate, CARD-4…8 left by hand"`). The cards
left go to the Phase 6 "Left by hand" block. `live-stop-gate.py` prints the same rule.

Open = a `P5-PLAN` exists and neither `P5-CLOSED` nor `P5-ABORTED` follows it for the same session.

`P5-ABORTED` reasons: `reason="condition N: …"` (a stop condition of Phase 5 "When to stop") ·
`reason="batch boundary {k}: context {X}k, next CARD-{c}"`.

Card report line in the journal (the stop gate counts executed cards by it):
`CARD-N {title} — executed {k}/{n} · ✅{a} 🟡{b} 🔴{c} 🟣{d} ⚪{e} ❌{f} · ⚠️ unverified {g}`, followed by the lines
`findings: …` and `what went wrong: …`. Note §1 "Where we stopped" at a batch boundary:
`P5 · batch {k}: CARD-a…b executed; next CARD-c`. Without a stop gate: the journal line `stop-gate: none`.
A card the human executed: `executed by: human`.

Test data created in Phase 5 carries the marker `<prefix>{YYYYMMDD}-` in names or emails (`<prefix>` = `channels.test_data_prefix`, default `QA-LIVE-`).

## Gate markers in the run journal

`scripts/gate-wait-hook.py` reads them together with the harness-recorded events. An open gate in the events — a
structured question, or a text gate recognised by the gate-report form (`**Decision:**` plus `Details:` / `## P{N} ·`,
§"Gate report") with no later human prompt — blocks whatever the markers say; otherwise the last marker of the session
decides (a `GATE-OPEN` marker can add a wait, never remove one the harness recorded).

```
<!-- GATE-OPEN session=<id> -->      right before asking the human the gate question
<!-- GATE-CLOSED session=<id> -->    first action after the human's answer
```

While the last marker of the session is `GATE-OPEN`, writes to `cfg.qa.feature_notes` and `cfg.qa.test_cases` are
refused (exit `2`); the run journal itself stays writable.

## Conductor and closing lines

| Where | Exact form |
|---|---|
| Brief of a phase session | `Conductor: {session}` |
| Conductor relays a gate answer | `Human answer to gate P{N}:` followed by the human's words in quotes |
| Conductor relays a question | `Human question:` followed by the human's words in quotes |
| Phase session's closing line | `P{N} closed and committed ({sha}).` |
| Phase 5 batch boundary | `P5 · batch {k} committed ({sha}). Next CARD-{c}…` |
| Closing line without a conductor | `Next {phase name}: {the command that started this run} in a fresh session in this worktree ({path}).` — the command verbatim, as typed (e.g. `/qa-feature-flow:qa-feature-flow DEMO-12 web` with the plugin) |

## Gate report

Checked by `scripts/check-gate-report.py`.

- Heading: `## P{N} · {phase name in plain words} — {feature}`.
- Numbers line: one code span, numbers separated by ` · `.
- `**Conclusion:**` one sentence.
- Table header: `| What we found | Why it matters |`, 3–5 rows.
- `**Decision:**` numbered questions, each with `*I recommend …*`.
- Last line: `Details: {note §N · tc-file · journal}`.
- Phase 6 only, before `Details:`: `Security backlog: N — {entries this run added}` (`Security backlog: 0` when none),
  then `Module matrix: {the row updated at closure | skipped — reason}`.
- Optional block below the report: `**For cross-check**`.

## Feature note: headings and section keys

`scripts/note-section.py` addresses sections by number (`1` … `7`) or by these subsection names. Do not rename them.

```
> Created: YYYY-MM-DD
> Updated: YYYY-MM-DD
> Status: 🔄 in progress / ⏸ paused / ✅ done
> Run: `{journal}` · Web note (mobile only): {path}

## 1. Progress — what was done and where we stopped
### Done
### Where we stopped
### Next
## 2. Where it lives in the code
### Explore fixations
### Drift                      (only when the slice shows drift)
### Actual behavior
### System boundaries
### Interacts with / depends on
### Anchors (full list — carrier of completeness, input to Phase 3)
## 3. Define (Phase 2 — validated oracle for Phase 3)
### 🔍 Decision list (the human validates judgments, not text)
### Purpose (feature purpose)
### Rules
### Lifecycle
## 4. Relevant test flows
### How it works in essence (process narrative)
### User flows
### Edge cases to check
### What not to check in this feature
## 5. Insights
### Development view
### Business view
### Testing view
### Environment defects
### Knowledge limits
## 6. Bugs found / questions
### Suspected bugs
### Questions to PM / devs (CL)
## 7. Artifacts
### Live execution log
```

Section keys for `note-section.py {note} {key}`: `Explore fixations` · `Actual behavior` · `System boundaries` ·
`Anchors` · `Decision list` · `Purpose` · `Rules` · `Lifecycle` · `Environment defects` · `Knowledge limits` ·
`Live execution log`.

Line forms inside the note:

- §1 Done: `- [x] P{N} — gate passed {date}: {what the human decided — content, not "OK"}`;
  Phase 5: `- [ ] P5 — card plan {date}: {permission for actions} · gate P5→P6 {date}: {decision on findings}`;
  Phase 6: `- [ ] P6 — closed {date}: {dispositions}`.
- Explore fixations: `Spec:` · `Platform:` · `Source of truth:` · `Scope (ownership):` ·
  `Feature type: {CRUD | process | hub} — {one sign: why}` · `Slice: BE {sha} ({env target}) · FE {sha} ({branch}) · drift {ahead/behind}` ·
  `Docs:`. Provenance one-liner: `slice BE {sha} · FE {sha} · drift 0/0`.
- Anchors: `Mechanical checks (Phase 1 Step 3a):` then the six sets — `Entry points` · `States + transitions` ·
  `Fields + constraints` · `Permission surface (role × action)` · `Integration edges` · `UI affordances`.
  On mobile a seventh: `Native surface`. Anchor ids in the coverage map: `A1` … `A7` (in this order).
  An anchor deliberately left out: `` Excluded: `{element}` — {reason} `` (the element in backticks exactly as the check
  prints it; a reason is mandatory, a bare exclusion is not counted). Scope put out of the run is named with
  `touched-shallow` or `out of scope` plus folder/component names, so `task-commits-check.py` can match it.
- Drift subsection of §2 (right after "Explore fixations"), when the slice shows drift: `### Drift`.
- Check outputs the phases quote: `⚠️ SCOPE BOUNDARY` (`task-commits-check.py`) · `not checked mechanically:`
  (`anchors-check.py`).
- Rule id: `R-{FEATURE}-NN` (`FEATURE` = 2–5 capital letters). Rule fields: `statement` · `evidence` ·
  `oracle` (`corroborated` | `candidate` | `code-only`) · `consequence` · `risk` · `↯oracle≠is` · `edges` · `questions`.
  Edge intent inside `edges:`: `Edge Case #N — …`.
- Knowledge limits: `docs drift:`.
- Environment defects line: `{ticket/note} · what exactly is broken · which cases it affects`.
- Suspected bug: `BUG-N: …` with `technique: {…}` and, when net-new, `REQUIRES DISCOVERY UPDATE`.
- Cross-cutting marker of the unknown: `REQUIRES CLARIFICATION`.

## Decision list (Phase 2)

Checked by `scripts/check-decision-list.py`.

- `**🟢 You can decide (QA) — ✓bug / ✓design:**`
- `**🔴 Escalate to client/PM:**` followed by items `1. **…**`
- Inside a 🔴 item: `*Legacy says:` (with a quote of the predecessor code) or `*Legacy silent:` (with `query:` and the
  named query that found nothing), and a `Disposition` line. Disposition values: `🟢 transfer regression` ·
  `🟢 not a divergence` · `🟢 new in the current implementation, deliberate` · `🔴 residual`; categories
  `new (intended?)` · `faithful-bug-port` · `forward policy` · `business "why"` · `legacy silent/dead`.
- `**🧪 Decided on an empirical assumption:**` — ends the 🔴 block; its items carry the tag `assumption`
  (Phase 5 reads them).
- Purpose subsection lines that `scripts/skeptic-guard.py arm` keeps for the skeptic: `- What/who/why:` ·
  `- Consumers:` · `- Edges (FK):`.
- Lifecycle table columns: `From→To` · `Event(channel)` · `Actor(+permission)` · `Guard` · `Side-effects` ·
  `Invariants-after` · `Oracle-tag` · `Risk·Coverage` (`arm` drops the risk/coverage columns).

## Skeptic and verdictor returns

- `skeptic-guard.py arm` status: `armed` (exit `0`) · `armed-open` (exit `2`: no feature file closed — do not launch).
- Skeptic canary: if the first read after the package succeeds, the skeptic returns exactly `GUARD NOT ACTIVE`.
- Skeptic return: per rule `## R-{id}  {title}` with `verdict: confirmed | lower → candidate | lower → code-only |
  rephrase ("is", not "should")`, `source:`, `why:`; then `## New sources (only the drafter may raise the level)` ·
  `## Missed rules (independent sources require them, the package lacks them)` ·
  `## Lifecycle (if the package has transition tables)` · `## Guard refusals and unverified`.
- Phase 4 verdictor file `{scratch folder}/static-{group}.md`: `### TC-…` blocks starting with `**Static verdict:**`, then
  `## Not judged` · `## Net-new static-fail` · `## REQUIRES CASE REWORD`.

## Test-case file: fields, verdicts, coverage map

Checked by `scripts/check-coverage-map.py`, `check-tc-tags.py`, `check-tc-verdicts.py`, `insert-static-verdicts.py`, `tc.py`.

- Header line: `> Created: YYYY-MM-DD`; link to the note: `**Note:** \`{note}\``.
- Coverage map: `## Coverage map`, subsections `### Rules` · `### Human tasks` · `### Anchors` · `### Boundary values` ·
  `### Decision tables` · `### Permission sweep` · `### Transitions` · `### Second platform`; the column with case ids is
  `Cases` (in decision tables — the row `**Case**`).
  A cell holds `TC-X.Y`, `excluded: <reason>` or `deferred(YYYY-MM-DD, <reason>)`; `n/a` where a row does not apply.
  Boundary values need both `at boundary` and `beyond boundary` (columns `At boundary` · `Beyond boundary`). Decision
  table cells: `T` / `F`. The map's header line: `**Feature type:** CRUD | process | hub · **Note:** \`{note}\``.
  A sub-table the feature does not have: the line `not applicable` under its heading.
- Case: `### TC-X.Y {title}` (mobile-only cases may use `####`). Fields: `**Priority:**` · `**Severity:**` ·
  `**Type:**` · `**Behavior:**` · `**Role:**` · `**Tags:**` · `**Preconditions:**` · `**Steps:**` ·
  `**Expected final result:**` · `**Notes:**`. File header lines: `> Version:` · `> Type:` · `> Created:` · `> Updated:`.
  Closing sections: `## Checklist before the run` · `## Questions to PM / dev`.
- Verdict blocks: `**Static verdict:**` (Phase 4) · `**Live verdict:**` · `**Live verdict (iOS):**` · `Deferred reason:`.
  Lines under a verdict: `• Why:` · `• Action:` · `• Evidence:`.
- Rules axis: an edge intent row `R-XXX-NN/eK`; a rule covered by another row `excluded: covers R-…`. Transitions
  column `Arc`.
- Second platform (mobile): table `| Platform trait | Cases |`; an untouched trait —
  `excluded: no case touches it, because <reason>`; the number line `**Number:**` in the form
  `Critical+High = N · platform cases outside them = M · total N+M of T`.
- Phase 4 static verdict, the first line after `**Static verdict:**` — leading emoji + phrase (the scripts read the
  emoji; the phrase is in `cfg.project.language`; English forms): `✅ Can be skipped in the manual run` ·
  `🔵 Must be run live` · `🟡 Partial — the runtime part live` · `🔴 Code shows a bug — BUG-N`; a reproducer inherited
  from Phase 3 adds `(inherited from P3)` and the line `mechanism: {what exactly the code does} ({file:line})`.
- Phase 4 TRACE line: `boundary {description} ({where it came from, declared type}) → cleared: {quote} |
  static-fail: {quote} | needs-runtime: {why unknown}`. A case whose wording blocks a verdict: `REQUIRES CASE REWORD`.
- Phase 4 end block: `## Remainder — recommended manual order`.
- Mobile: a case line `Parity:` only where behavior diverges between platforms; §9 verdict labels
  `iOS-delta: shell/layout slice` · `shared, verified on Android`.
- Static labels: `static-pass` · `static-fail` · `needs-runtime` · `partial`. Live labels: see
  [5-verdicts.md](5-verdicts.md); buckets `✅ 🟡 🔴 🟣 ⚪ ❌`.

## Live cards and evidence

- Card fields: `CARD-N: {title}` · `Role:` (with `flags:` inside when permissions matter) · `Entry fact:` ·
  `Preconditions/data: … | state-before: …` · `Steps:` · `Gesture:` · `Observe:`; input lines
  `input: {value} · method: {…} · available on: {…}`. `Covers:` belongs to the dispatcher's copy only.
- Executor report: `CARD-N · observed` or `CARD-N · blocked: <reason>` with reason `precondition-unmet` | `infra` |
  `tool` | `harness` | `out-of-card`; lines `role:` · `entry fact:` · `action N:` · `observation:` · `attempt:` ·
  `cleanup:`; evidence `source: {screenshot|dump|log|API response} · taken: {…}`.
- Absence claims: `not in {table/surface} · query: {…} · found: {N} rows · org: {…}` · `not in the tree (dump {file})` ·
  `not in the registry ({file}:{line}, build {sha})` · `not in the code ({path}, read in full)` ·
  `not on the screenshot ({file})`.
- The executor brief carries no forecast. These labels must not appear in it: `Expected` · `Expected result` ·
  `Covers` · `Forecast`, nor `BUG-N`, static verdicts, or a path to the test-case file, note or journal
  (`scripts/live-executor-guard.py` refuses the launch).
- Environment passport on every `⚪ blocked-*` verdict: `⚪ blocked-{kind} · env: {os}/{env} · gitSha {…} · builtAt {…}`
  (`scripts/check-blocked-freshness.py`).

## Phase 6 report

- Block headings, in this order: `🐞 Bugs` · `✅ Passed live` · `🟢 Confirmed statically (pre-flight)` ·
  `🖐 Left by hand` · `🔧 Skill run gaps` · `🔭 Vision verdict`.
- Bug table, UI reachability: `✅ UI` · `🟠 UI exists / REST proof` · `🔑 no UI · oracle` · `🔑 no UI · code` ·
  `⛔ no UI`. The three no-UI labels follow `qa.no_ui_findings` ([config.md](config.md) "No-UI findings"): `🔑` = routed
  to the bugs (with an oracle quote, or "from code, to confirm"), `⛔` = routed to the security backlog.
- "Left by hand" classes: `❌ debt` · `non-automatable` · `⚪ environment`.
- Bug micro-block slots: `**Steps (UI):**` (for `🔑`: `**Steps (request):**` plus a `**Control:**` line) · `**Expected:**` · `**Actual:**` · `**Divergence:** step N — …` ·
  `**Narrows:**`; the expected line carries `Basis: {legacy behavior | docs | permissions matrix | ticket | team decision}`.
- Journal items: `✅ held` · `⚠️ friction`; `→ candidate edit:`; `**Phases without remarks (completeness):**`;
  `📱 Mobile delta`.

## Other verbatim labels

- Rule label when the skeptic did not run or its guard did not act: `unaudited`.
- Phase 5 production exception block: `PROD-OVERRIDE` ([5-host-contract.md](5-host-contract.md)).
- Run-journal block: `**Provenance**`; note §7 block inside "Live execution log": `Card plan`.
- Executor report flag when the card brief leaked a forecast: `not blind`.
- Discovery fixation spec line: `parent: {ticket} / subtasks: N read`.
- Note §2 map subsections built by Phase 1 to fit the feature (`### Backend`, `### Frontend`, …) are not keys.

## Claims of "blocked"

A turn that ends saying a channel, tool or environment is unavailable carries one of
(`scripts/blocked-claim-gate.py`):

- `attempt: {command / tool} → {verbatim result}`
- `basis: {config key or owner decision that excludes this axis}`
