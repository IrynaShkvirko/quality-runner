# Phase 3 — Design

## Contents
- Phase role
- Input
- Test design model
  - Three coverage axes
  - Techniques — by feature type
  - Expected result — one definition for Phases 3–5
- Method
  - Step 1 — Gather input and feature type
  - Step 2 — Rules axis: a technique per rule
  - Step 3 — Human tasks axis: scenarios and transitions
  - Step 4 — Anchors axis: nothing lost
  - Step 5 — Check each expectation against the screen code → bug candidates
  - Step 6 — Route findings by the persona's UI path
  - Step 7 — Sample case and gate
  - Step 8 — Expand the remaining cases and check the output
- Output

## Phase role

Phase 3 designs coverage and writes cases. What should be — the Phase 2 rules (§3, "should"); what is — the Phase 1
map (§2, "is"); Phase 3 builds the "verify" between them: which checks would prove the feature behaves per the rule,
and where it already deviates from it. Discrepancies found during the check are this phase's bug candidates.

Phase 3 takes as given and does not re-derive: rules, their oracle level (`corroborated` / `candidate` /
`code-only`, glossary — [principles.md](../references/principles.md) "Glossary"), edge intents, `↯` flags, the
lifecycle model. Section 3 is owned by Phase 2; Phase 3 only reads it. The execution plan (role and permission flags,
seed, channel, input method, state reachability) is built by Phase 5 ([5-seeding.md](../references/5-seeding.md)); the
second-platform mobile set and the exploration track — [3-mobile-sets.md](../references/3-mobile-sets.md).

## Input
- Note — by section: `python3 scripts/cases/note-section.py {note} --phase P3` (§1–§6); again — only the needed subsection
  by key (`Anchors`, `Rules`, `Lifecycle`, `System boundaries`).
- The written TC file from then on — by case: `python3 scripts/cases/tc.py show {tc-file} TC-N.M` (a group — `N`); edit it
  in place.
- **§3 — Phase 2 rules** (rules axis) and **Lifecycle** (process features; the transitions sub-table of the tasks axis).
- **§2 — Phase 1 map:** actual behavior, "Interacts with / depends on", **Anchors** (anchors axis), "Discovery
  fixations" (feature type, scope, source of truth, slice). **§4** — the human flow (tasks axis). **§5** — "Knowledge
  limits": what Phase 1 left uncertain — a case that relies on it first gets the specifics from the primary source
  (code, `cfg.truth.permissions_matrix`, `cfg.truth.invariants`: exact status name, boundary, role composition),
  otherwise `REQUIRES CLARIFICATION`: a guess becomes a false expectation. The `docs drift:` line — check every case that
  relies on the changed doc pages against the new text before taking it from the previous TC version.
- **Module coverage matrix** `cfg.qa.coverage_matrix` (if present): `owned-deep` — take as is; `touched-shallow` /
  `not-covered` — a target. A neighbor's `✅` in `touched-shallow` means "touched", not "covered".
  `cfg.qa.coverage_matrix = none` → this input does not apply.
- Known bugs registry — `cfg.qa.known_bugs` (the file, not memory). `none` → search the tracker with
  `cfg.tracker.search`; that is `none` / `human` too → word a request for the list of known bugs in the feature's area,
  wait for the result, and until then reproducer cases come only from suspicions born in this phase.
- Permission matrix — `cfg.truth.permissions_matrix`. `none` → no assumptions about role permissions, but the
  permission cases are still written: a rule the human answered on the Phase 2 decision list gives its case an
  expectation (cite the answer); an unanswered one leaves `REQUIRES CLARIFICATION` instead of the expectation, and
  the case still goes to Phase 5, which records what actually happens.
- Form of the TC file, the case and the coverage map — `_TEST_CASE_TEMPLATE.md` in `cfg.qa.templates`
  ([template](../assets/templates/_TEST_CASE_TEMPLATE.md)); tags — the dictionary `cfg.qa.tags`
  ([template](../assets/templates/_TAGS.md)).

## Test design model

### Three coverage axes

Each axis is a sub-table of the coverage map in the TC file (form — the template). Every row of every axis is closed
with one of three: `TC-X` · `excluded: <reason>` · `deferred(YYYY-MM-DD, <reason>, by: <source>)`.

| Axis | Question | Where rows come from | Role |
|---|---|---|---|
| **Rules** | what should be | §3: every `R-*` and every edge intent of it | what to check and how — a technique per rule |
| **Human tasks** | what the human does | the §4 flow + the ticket: who · does what · why, main / alternative / error scenario; process — lifecycle arcs | cases from actor tasks, not from the render |
| **Anchors** | whether nothing is lost | §2 "Anchors": every element of every anchor | completeness control: an element without a row in the first two axes yields a new case or an exclusion |

Order: rules and tasks first (they say what matters), then anchors (they catch what was missed).
A set derived only from anchors covers the code, not the human: cases come out about the render, and the integration
consequences for the human get lost.

**Completeness is checked per element, not per category.** "Anchor covered" does not prove every element is covered:
the category has cases while a specific element inside is silently missing. So every row gets a mark, and the map
itself is the subject of the gate and of the mechanical check (`scripts/cases/check-coverage-map.py`).

**"What the feature requires" and "what we will have time for" are different lists, and the map tracks the first.**
A cut is the human's decision, and it is recorded as `deferred(YYYY-MM-DD, <reason>, by: <source>)`, not as a missing
row: a row that is not there reads next session as "the feature does not require this"; `deferred` stays visible debt
with a date.

`by:` says who approved the cut: a ticket, a name, or `P3 gate`. A cut you propose is `by: pending` until the human
answers; never fill in a source they did not give. `excluded` is for what the feature does not require, never a way to
record a cut without approval.

### Techniques — by feature type

The feature type is pinned by Phase 1 in the note (§2 "Explore fixations", line `Feature type:`): **CRUD** — an
entity / lookup; **process** — the feature changes a status field with >2 states, or is a multi-step flow (Phase 2 produced a lifecycle);
**hub** — a cross-cutting capability that touches other modules. The technique is chosen per rule and recorded in the
map (column "Technique"), so it is visible why there are this many cases.

| Technique | CRUD | Process | Hub |
|---|---|---|---|
| equivalence classes + boundary values per field | mandatory | mandatory (in transition conditions) | by risk |
| decision table | rule with ≥3 conditions | High/Critical transitions with ≥2 conditions | mandatory: touchpoint × mode × role |
| main / alternative / error scenarios | — | mandatory | mandatory, one per target module |
| lifecycle arcs (0-switch, guard, sneak, side-effects) | — | mandatory | if the touchpoint has state |
| CRUD completeness (C/R/U/D in the permission grid) | mandatory | — | — |
| i18n for free text visible to others | regardless of risk | same | same |

**Do not introduce:** pairwise (only a hub with ≥4 dimensions), property-based (no automation), accessibility (no
product requirement), exploratory on web (the look is a separate UI audit, outside this method).

Boundary values are always a pair: the value at the boundary and the nearest one beyond it (`25` and `26`
characters); one boundary value proves nothing. This is the only such rule for Phase 3: other value sets (−1 /
boundary / +1 in the taxonomy, six values in `{cfg.qa.mobile_registry}/coverage-balance.md`) are reference, not a
requirement for the map. The decision table lives in the TC file (form — the template), each of its columns → `TC-X` or
an exclusion. Edge-class taxonomy (boundary, authorization, concurrency, idempotency…) — the same class vocabulary
Phase 2 used to label edge intents ([2-define.md](2-define.md) Step 4); a project cheatsheet
`edge-case-taxonomy.md` in `cfg.qa.cheatsheets`, if kept, may add definitions.

### Expected result — one definition for Phases 3–5

A case's expected result = **what the human sees** + **the data trace**:
- **what the human sees** — in the screen's language: visible / hidden / disabled, toast or banner text, status, the
  value in a field, where else the entity appeared (other pages, roles, counters). Names — from the code / UI;
- **the data trace** — the state that remains after the action and that Phase 5 proves with a second oracle independent
  of the screen (state-proof, Phase 5 §"Channels ("hands") and their limits"): "the report is saved with the period
  01–15.09, after a reload it is in the list". Phrased in business language; the channel Phase 5 reads it through
  (state read, REST, reload) is Phase 5's decision. A toast is not a trace: it disappears.

The expectation targets the rule's `consequence` — what breaks for the human when the rule is violated — not the
internal mechanism (client cache libraries, endpoint names). Exception — the server response where it is itself the
subject: a permission case "the server refuses with 403" on an action with a bypassable client gate.

Every expectation has a basis: a rule (`R-*` — in the map row) or code (`file:line` — in the case's `Notes:`). An
expectation without a basis is an invented oracle: an element without a rule yields `REQUIRES CLARIFICATION` or a return
to Phase 2 (a decision-list gap), not "should be X". A `code-only` rule yields a characterization case: we pin the
actual behavior; a "bug" verdict is not issued on it.

## Method

> The Phase 1 map is the backbone; reopen the code for pinpoint specifics (Step 5), do not re-map.
> A `file:line` citation is mandatory on non-trivial claims.

### Step 1 — Gather input and feature type
- Read the note sections (Input). The feature type — from "Explore fixations". No such line (an old note): `hub` — if
  so decided before Phase 1 (`SKILL.md` §Start, "Intent"); `process` — if §3 has a Lifecycle with transitions;
  otherwise `CRUD`. Write the type (`CRUD | process | hub`) into the coverage map header.
- Scope, source of truth, time position — inherited from Phase 1; we write cases for the product in scope.

### Step 2 — Rules axis: a technique per rule
For each `R-*` of §3:
1. choose the technique from the type table and write a map row (`R-*` · technique · cases);
2. each edge intent of the rule (`edges:`) — a separate map row (`R-XXX-NN/eK`, K — the intent's number in order);
   an intent that "covers another rule" — `excluded: covers R-…`;
3. a rule with ≥3 conditions (CRUD) or a High/Critical transition with ≥2 conditions (process) — a decision table in
   the TC file; a field with a boundary — a row in the boundary values sub-table (both values);
4. a `↯oracle≠is` flag — a bug candidate already from Phase 2: a confirmation case (Behavior `negative`), checked in
   Step 5.

### Step 3 — Human tasks axis: scenarios and transitions
- **Actor tasks.** From §4 and the ticket, list the tasks: who (role) · does what · why (what they want to get). Per
  task — the main scenario; alternative (another path to the same goal) and error (the human makes a mistake or the
  system refuses) — mandatory for process and hub, for CRUD — where a rule names them.
- **Integration.** For each action that changes data, ask: what does this change in an adjacent feature (block
  "Interacts with / depends on", §2)? There is a consequence → an integration case; hub — a case per target module.
  The edge leads to an external service with no channel (`cfg.channels.payments` / `cfg.channels.email` /
  `cfg.channels.webhooks` = `none`) → the case is planned `manual` and does not go to Phase 5.
- **Transitions (process, if Phase 2 produced a lifecycle).** Each arc and each sneak — a row of the transitions
  sub-table; without it cases come out CRUD-shaped (vertices, not arcs). Sets (depth — by the arc's risk; this step
  holds the recipe; a project lifecycle cheatsheet in `cfg.qa.cheatsheets`, if kept, may add switch coverage and a
  worked example):
  - **0-switch** — a case per valid transition: state + side-effects + the invariant after, not just the status;
  - **guard violations** — a violated precondition → refusal without side-effects (classes and boundaries — inside the
    guard);
  - **sneak** — risky forbidden transitions (bypass / double / zombie / race / auth) via UI, API, bulk and job:
    refusal, state unchanged, no side-effects. No API channel (`cfg.channels.api.tool = none`) → the API branch of a
    sneak is planned `manual`;
  - **side-effects** — separate asserts on related entities (inventory, postings, balance);
  - **sequences and round-trip** — for High/Critical arcs; **concurrency** — for arcs open to several actors: exactly
    one wins, no double side-effect; **global invariants** — an assert in every case (registry — `cfg.truth.invariants`;
    `none` → the invariants are written out from the Phase 2 lifecycle model and stay local to the run).
  Traceability: case → `transition_id → guard → side_effect → oracle → risk` — in the map, not in the case.
  An arc with the `↯oracle≠is` flag (Phase 2) — a bug candidate, same as a flagged rule (Step 2 item 4, checked in
  Step 5).

### Step 4 — Anchors axis: nothing lost
Walk §2 "Anchors" as a list: every element of every anchor (entry points / states + transitions / fields + constraints
/ permission surface / integration edges / UI affordances) → a map row with a `TC-X` already written in the rules and
tasks axes, or with a new case, or `excluded: <reason>` (e.g. `/api/search` → `excluded: separate Global Search
module`). An element no axis touched is most often a missed rule or task: first ask why, then write the case.

**Permission sweep — a grid, and its axis is flags, not roles.** Source — Phase 1 anchor A4 (`Permission surface
(role × action)`: every role × every protected action + where it is enforced). A row per protected action — a separate
one for each of its instances (the gate of a neighboring action says nothing about this one); a column per permission
flag of the role model; in the cell — the actual gate condition from the code; each cell → `TC-X` or an exclusion (the
map's `Permission sweep` sub-table). The boundary with Phase 5: the flag that turns the gate on or off is the case
subject (in its title and `Preconditions`); the rest of the flag set the case runs with is the Phase 5 card plan. A role
is only a default flag set; a server-side check often exists for a minority of permissions
(`cfg.truth.permissions_matrix` says which), the rest are gated by the client, and a case on them checks the UI, not
enforcement (`permissions_matrix = none` → that share is unknown; a case's expectation comes from the human's answer
on the Phase 2 decision list, or is `REQUIRES CLARIFICATION` while unanswered). The data layer (`cfg.truth.data_layer`) may declare a single role — then the roles axis is degenerate there; `data_layer = none` → that authorization surface does not exist.

### Step 5 — Check each expectation against the screen code → bug candidates
Each expectation, before it becomes a case, is checked against the code of the surface through which the human will
see it (the screen / form component, not only the validation schema or the backend):
- **mode and surface** — the field, button, status actually exist on this screen in this mode (create ≠ edit ≠ view;
  role, entity state); the validation boundary — the one in effect on the screen: from the component that renders
  exactly this field (a table cell ≠ a bulk-edit field for the same value);
- **match** → the case confirms behavior;
- **should ≠ is discrepancy** → a bug candidate (kind-1 — a discrepancy with an existing independent source) + a
  confirmation case (Behavior `negative`); citation on both sides;
- **no surface** (the rule requires a field the screen does not have) → no case is written on the non-existent: a
  discrepancy with the rule — a bug candidate; the rule is not about this surface — a case on the one where the rule
  applies;
- **zone without an independent source** → a targeted kind-2 trace (a bug no source will name: silent incorrectness,
  access leak): trace the data along the real route through the risk points — input (especially not from a user:
  webhook, scheduler), read (filter by owner / org / role — cross-tenant leaks), computation, junction with an external
  system, display, protection (enforced on the server or only hidden on the client).

Check techniques that catch silent bugs:
- **Operation interaction** (accumulation, repetition, concurrency, idempotency) — first trace with a grid
  "variable × step" (two calls through the read state → key / condition → side effect → write), with a row
  "boundary / declared type" ([principles.md](../references/principles.md) "Declared ≠ runtime"; the project's
  optional cheatsheet `{cfg.qa.cheatsheets}/runtime-vs-declared.md`, if kept); phrase the bug after tracing. An external API quirk that Phase 1
  pinned on one field — run it across all inputs of that API.
- **The quantifier "all / every / none"** — check against the full anchor, not against the subset the code covers.
- **Suspicion on a field** — list all writers of the field (is there a row where it diverges from the rest) and all
  reader surfaces (is it visible anywhere). The verdict needs both halves together; a field that always moves in step
  with a filtered one is "regression risk", not a ticket.

Each candidate is a hypothesis, not a verdict. Before a reproducer case — a targeted check against the code: not
confirmed → the case is not written; imprecise → recast it to the fact with a citation, the residual risk — as a
separate case. A candidate is recorded once — note §6 (with the fields `severity`, via the consequence for the human,
and `technique:` — which technique found it); cases reference `BUG-N` in `Notes:`. Net-new (a consequence the Phase 1
map did not show) — into §6 with the marker `REQUIRES DISCOVERY UPDATE`. A known bug from the registry in the feature's
zone — a case with the tag `blocked-by-bug-{ID}`.

### Step 6 — Route findings by the persona's UI path
A case = an action by a real actor (a persona from `cfg.project.users`) through their interface (a user presses
buttons, does not curl the API or write GraphQL). Find broadly (Steps 2–5), route here, do not discard the real
([principles.md](../references/principles.md) "Find broadly — route late — do not throw away the real"):
1. **The persona has a UI path** (button / field / gesture on an ordinary device) → a finding of this run, a case.
   This also covers injection through a visible field and bypassing a client gate with a real action when the server
   does not check (a gate held only on one visible widget is bypassed by another visible widget) — a defense-in-depth
   case.
2. **The persona has no UI path** (needs a token, GraphQL, curl, a different threat model) → is it a real defect
   (the role's own credentials get what the role should not)? No (an attack without a defect) → not recorded. Yes → a
   **no-UI finding**, routed by `cfg.qa.no_ui_findings` ([config.md](../references/config.md) "No-UI findings";
   `python3 scripts/cases/route-no-ui.py --oracle yes|no`, oracle = the ticket, docs or permission matrix states the limit):
   - `new-bug` or `ask` → **a finding of this run**: a request-level case (Type: permission, tag `api-only`) with the
     oracle quote and source under `Expected` (no oracle → "from code, to confirm", `level: code-only`) and a control
     case (the same request under an allowed role, or a refused action of the same role);
   - `security-backlog` → `cfg.qa.security_backlog` with the channel and the threat model, outside the run's findings;
     Phase 6 lists it in its report.
The exception "a legitimate action through a third-party UI" (a payment provider's dashboard) is a real path. The same
for sneak-`auth` transitions (item 2). Security as a case Type is reactive: only when Step 5 brought a specific security
candidate with a UI path.

### Step 7 — Sample case and gate
In one go write into the TC file the coverage map (all axes), the case register and one full sample case per the
template. **Register** — every map case already under its own heading `### TC-X.Y {title}` with a full header
(Priority · Severity · Type · Behavior · Role · Tags), without preconditions and steps: Step 8 writes the body. So the
script below finds every `TC-X` of the map, priorities for the mobile slice already exist, and `check-tc-tags.py` in
`cfg.guards.doctor` does not go red on the gate commit. A case that needs infrastructure that does not exist (a
payment-provider test clock, time travel, a synthetic webhook) or has low impact by the human's decision at the gate —
a reference stub with a `Deferred reason:` line (2–3 sentences); in the map it is `TC-X`, because it is written.
`deferred(YYYY-MM-DD, <reason>, by: <source>)` — only for what is deliberately not written.

Before the gate: `python3 scripts/cases/check-coverage-map.py {tc-file} --note {note} --summary --gate` — exit 0, and the numbers
line for the report comes from its output, not from counting by hand; the script does not count bug candidates — add
their number from note §6 (for mobile also the second-platform number — from the `**Number:**` line). Report —
[_gate-report.md](../assets/output/_gate-report.md) + [3-design.md](../assets/output/3-design.md): to the
human — tasks and surfaces in human language, what is covered, what is excluded or deferred and why, and the sample
case; the full map — in the TC file.

**Test plan** — write it (Output) before the gate and commit it with the TC file; it needs no approval. `python3 scripts/checks/check-gate-report.py --file {report file}` must pass before you show it ([_gate-report.md](../assets/output/_gate-report.md) §"Check before showing").
Mobile — after the coverage axes, the second-platform set and the exploration track per
[3-mobile-sets.md](../references/3-mobile-sets.md); to the gate — the number with its derivation by the formula and the
reverse check (the map's `### Second platform` section). The human decides the scope (every cut —
`deferred(YYYY-MM-DD, <reason>, by: <source>)` when we do not write the case, or a reference stub when we write it
briefly), the categorization and the sample's form. Every `by: pending` row is named in the report as a decision. After
the answer, an accepted cut gets `by: P3 gate` (or the ticket or name they gave); a refused one becomes a case.

### Step 8 — Expand the remaining cases and check the output
After OK — update the test plan, then write the body of each register case following the sample's form. The main agent expands, without
sub-agents (`SKILL.md` §"Sub-agents per phase"): an expander copying the register does not see the rules and the gate
decisions, and net-new candidates are born from the writing itself — each new candidate goes through Step 5. Cases — in
the order positive (happy path — the foundation) → negative → permission → edge → integration; security — outside the
sequence.

Post-check — on any expanded set, own or assembled from parts (here and in Phase 4):
1. `python3 scripts/cases/check-tc-tags.py {tc-file}` — tags against the dictionary, categories, header ↔ `Tags`;
2. `python3 scripts/cases/check-coverage-map.py {tc-file} --note {note}` — every `TC-X` of the map exists, every rule, edge
   intent and lifecycle arc has a row, boundary values — as a pair.
Exit 1 — fix before handing over to Phase 4. Both scripts sit in `cfg.guards.doctor` as a ratchet for new TC files
(`cfg.guards.doctor = none` → run them yourself before the gate commit).

**TMS hand-off** (`cfg.tms.handoff ≠ none`) — after the human's OK on the expanded set, never before: the gate may
still change cases. `python3 scripts/cases/tc-export.py {tc-file} --only-new` writes the CSV to `cfg.tms.export_dir`; then
`csv` — name the file and its case count to the human; `mcp:<tool>` / `<command>` — pass the file, report what the
tool returned; `human` — hand the cases over in chat. Ids the TMS assigned go back into the cases as
`**{cfg.tms.id_field}:** {id}` (a later `--only-new` export then skips them). The markdown file stays the source of
truth: a case edited in the TMS is edited back here, not the other way round.

## Output

- **TC file** at `cfg.qa.test_cases`; form — `_TEST_CASE_TEMPLATE.md`: header, "Links", the coverage map (feature
  type, three axes, boundary values, decision tables, transitions), cases, the tail (checklist before the run, questions
  to PM / dev). Headings, field labels and markers — verbatim from [markers.md](../references/markers.md); the prose in
  `cfg.project.language`.
- **Test plan** at `cfg.qa.test_plans`; form —
  [_TEST_PLAN_TEMPLATE.md](../assets/templates/_TEST_PLAN_TEMPLATE.md), prose in `cfg.project.language`.
- **TMS copy** (`cfg.tms.handoff ≠ none`) — the CSV in `cfg.tms.export_dir` and what the hand-off returned.
- **Note §6** — this phase's bug candidates (with the `technique:` field); Phase 3 does not write §3.
- **Contract for Phase 4:** cases ready for the static check; do not occupy the verdict slot; Phase 4 leaves stubs with
  `Deferred reason:` as is.
