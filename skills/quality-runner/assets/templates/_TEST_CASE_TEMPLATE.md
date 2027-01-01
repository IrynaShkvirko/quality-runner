# {Module name} — {test type}

> Version: vX.Y
> Type: smoke / regression / integration / e2e
> Created: YYYY-MM-DD
> Updated: YYYY-MM-DD

> **A test-case file is knowledge (a tool), not a run journal.** Here — the oracle (the expected correct behavior) and
> the coverage map; **the run's verdict goes into the run file** (`cfg.qa.runs`). Summary tables, counters and coverage
> statuses are not written here: they duplicate the accounting.
> The `**Static verdict:**` / `**Live verdict:**` line under a specific case stays here: it is addressed to the human who
> reads exactly this case, and the phase has nowhere else to say "what I did with it".
> Machine-checked: the coverage map (`scripts/cases/check-coverage-map.py`, Phase 3); that a case is closed
> (`scripts/cases/check-tc-verdicts.py`, Phase 5 Step 6.6: `Live verdict`, `Deferred reason` or `Static verdict: ✅`); the
> completeness of `Static verdict` after Phase 4 is checked by `scripts/cases/insert-static-verdicts.py` (Phase 4 Step 4).
> The number of cases is not duplicated anywhere: it is counted from this file (`### TC-`), so it is always true.
> Headings, field labels and markers below are fixed English strings (skill `references/markers.md`); the content is
> written in `cfg.project.language`.

## Links

- Feature note: `{cfg.qa.feature_notes}`
- Permissions matrix: `cfg.truth.permissions_matrix`
- Tags dictionary: `cfg.qa.tags`

---

## Principles of this set

- Every case is self-contained — preconditions describe everything needed to reproduce it from scratch
- Step format — hybrid: the first line = the action (test data inline), the next lines with `-` = expectations for this
  step. Several expectations — each on its own line
- Test data — realistic (a real-looking company name, a valid identifier of the right format), not placeholders
  `test1` / `123`
- Names of buttons, fields, statuses — from the real code / UI, not invented: from the screen and mode (create / edit /
  view) where the person will see them
- The expected result = **what the person sees** + **the trace in the data**. What the person sees — in the steps, in the
  screen's language: visible / hidden / disabled, the text of a toast or banner, a status, a value in a field. The trace
  in the data — the state that remains after the action, in business language ("the report is saved with the period
  01–15.09, after a reload it is in the list"); which channel reads it (state read, REST, reload) is decided by Phase 5,
  so the trace's reading channel is not written into the case. A toast is not a trace: it disappears. The expectation
  aims at the consequence for the person, not at the internal mechanism (client cache libraries, endpoint names); the
  server response is written only where it is the subject itself (a permission case "the server refuses with 403" for
  an action with a bypassable client gate)
- "Expected final result" at the end of a case does not duplicate the step expectations. Here — the trace in the data and
  the integration consequences: where the entity appears / changes on other pages, what other roles see, how it affects
  cross-feature views (lists, filters, progress bars). An action that changes data always leaves a trace, so it always
  has the block; omit it only when the case changes nothing and there are no consequences elsewhere
- Permission cases — check against `cfg.truth.permissions_matrix` (`none` → against the human's answer on the Phase 2
  decision list; unanswered → `REQUIRES CLARIFICATION`). If the role does NOT have the right — the case checks
  that the action is blocked (button hidden / disabled, redirect, 403)
- `REQUIRES CLARIFICATION` — for expectations we really do not know, instead of inventing them
- Scope — by PRODUCT OWNERSHIP, not by the age of the code. A feature of our product is in scope even if technically it
  rests on old infrastructure (a legacy table or routes) — that is an implementation detail. Another product (an old
  third-party integration with its own entities) is out of scope. Telling them apart — per `cfg.truth.legacy_marker`
  and the Phase 1 scope decision (plus the project's optional cheatsheet `{cfg.qa.cheatsheets}/legacy-vs-current.md`,
  if kept). "Legacy code" ≠ "another product".
- `Notes:` — an optional block at the end of a case for links to related bugs (with the feature note named),
  REQUIRES CLARIFICATION at the level of the whole case, or context about the current state of the system
- Tags are set from the `cfg.qa.tags` dictionary. A mismatch with the header fields (`Type`, `Behavior`, `Role`) is not
  allowed — fields and tags must match

---

## Coverage map

> The form is for `scripts/cases/check-coverage-map.py`. Every "Cases" cell — `TC-X[, TC-Y]` (a `### TC-X` heading exists in this
> file) · `excluded: <reason>` · `deferred(YYYY-MM-DD, <reason>, by: <ticket, name, P3 gate or pending>)`. Empty — an error.
> Axes and techniques by feature type — skill `phases/3-design.md` "Test design model". A sub-table the feature does
> not have (no fields with a boundary, no rules for a decision table, no lifecycle) — the line `not applicable` under the
> heading instead of the table.

**Feature type:** CRUD | process | hub · **Note:** `{cfg.qa.feature_notes}/{…}.md`

### Rules
| Rule | Technique | Cases |
|---|---|---|
| R-XXX-01 | equivalence classes | TC-1.1, TC-1.2 |
| R-XXX-01/e1 | boundary values | TC-1.3 |
| R-XXX-02 | — | excluded: {reason} |

### Human tasks
| Task (who · what · why) | Scenario | Cases |
|---|---|---|
| Manager · prints the order report · to hand it to the customer | main | TC-2.1 |

### Anchors
| Anchor | Element | Cases |
|---|---|---|
| A1 | `POST /api/…` | TC-1.5 |

### Boundary values
| Field | Boundary | At boundary | Beyond boundary | Cases |
|---|---|---|---|---|
| Report name | ≤25 characters | 25 | 26 | TC-3.1, TC-3.2 |

### Decision tables
#### R-XXX-07 — {name}
| Condition | 1 | 2 | 3 |
|---|---|---|---|
| {condition A} | T | T | F |
| {condition B} | T | F | — |
| **Action** | {…} | {…} | {…} |
| **Case** | TC-4.1 | TC-4.2 | excluded: {reason} |

### Permission sweep
> A row — a protected action (each of its instances separately), columns — the permission flags of the role model, in a
> cell — the gate condition from the code. No protected actions — `not applicable`.

| Action | {flag 1} | {flag 2} | Cases |
|---|---|---|---|
| Delete report | gate (client) | — | TC-6.1, TC-6.2 |

### Transitions
> Process only (the note has a Lifecycle). Every `T*` from the note — ≥1 row; sneak — `sneak:{class} T*`. A note without
> transition ids — the key `From→To`, and there are no fewer rows with it than such arcs in the note (six `SN→SN` — six
> rows).

| Arc | Set | Cases |
|---|---|---|
| T1 | 0-switch | TC-5.1 |
| T1 | guard | TC-5.2 |
| sneak:double T2 | sneak | TC-5.3 |

---

### Second platform
> Mobile only — form and formula: skill `references/3-mobile-sets.md` §"Gate: number and reverse check".

## Cases

### TC-X.Y {Case title in cfg.project.language}

**Priority:** Critical / High / Medium / Low
**Severity:** critical / major / normal / minor
**Type:** smoke / regression / integration / e2e / exploratory / security / performance
**Behavior:** positive / negative / edge-case / permission / validation
**Role:** {a role from cfg.roles} / Public

> Tags — only from the `cfg.qa.tags` dictionary. Mandatory: Module, Test type, Behavior, Role.
> Optional: View, Sub-feature, Integration, Special markers.
> If a new tag is needed — first add it to the dictionary with a justification.

> ### 📱 Mobile sets — the same header, no exceptions
> The header of a mobile case is **identical** to this one: five fields on separate lines, tags without quotes.
> Adding service fields to the heading (`Channel`, `Rules`, `Transition`, `Environment`, `Platform` in one line with `·`)
> is **forbidden** — the case is read by a developer, not by the author of the run.
> Mobile specifics live in two places and nowhere else:
> - **environment and platform** — as the FIRST item of `Preconditions`:
>   `- Environment: **stage** · Platform: **shared**` (or `**iOS-delta**`, when the case has a platform delta);
> - **the hardware layer** the case runs into (camera, GPS, push, file system) — a `Preconditions` line
>   `- Hardware layer: {camera / …}`, only when there is one. The channel level (`C1`/`C2`/`C3`) is not written into the
>   case: the Phase 5 card chooses it (skill `references/mobile-layer.md` §6).
>
> **The rule and the lifecycle transition** (`R-XXX-NN`, `T9`) do **not** go into the case — they live in the coverage
> map (section above). Traceability is needed by the author of the set, not by the executor.
>
> Reason for the rule: service fields in the heading make the case unreadable for the executor.

**Tags:** {module}, {test-type}, {behavior}, {role}[, {view}][, {sub-feature}][, {integration}][, {special-marker}]

**Preconditions:**
- Who is signed in (role)
- What state of the system / data is needed
- Which entities are created in advance, with concrete values

**Steps:**
1. [Action with inline test data if any]
   - Expectation for this step
   - A second expectation if any
2. ...

**Expected final result:**
- Trace in the data: what remains after the action — in business language (Phase 5 chooses the reading channel)
- Cross-feature implications: where the entity appears / changes on other pages
- What other roles see (if relevant)
- Integration consequences on the visible UI (progress bars, counters, filters)

**Notes:** {optional — links to related bugs, REQUIRES CLARIFICATION, context}

---

## Checklist before the run

> What the set needs in order to start; cases refer to it rather than repeat it. How to provide it (seed, roles and
> permission flags, channel) — the Phase 5 plan.

- Environment: {environment, slice / branch, feature flags}
- Data: {entities and states that must exist}
- Access: {roles and accounts the cases need}

## Questions to PM / dev

> All `REQUIRES CLARIFICATION` from all cases and the coverage map — in one list, each with a link to the case or rule.

- [ ] {question} — TC-X.Y / R-XXX-NN
