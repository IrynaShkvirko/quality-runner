# Phase 4 — Verify (static)

## Contents
- Input
- Method
  - Step 1 — Split the set by origin
  - Step 2 — Dry run each non-bug case against the code
  - Step 3 — Issue the verdict by the threshold
  - Step 4 — Write the verdict next to each case (format for the human QA)
  - Step 5 — Net-new `static-fail` → bug
  - Step 6 — The "Remainder" block (recommended manual run order) at the end of the file
  - Step 7 — Honesty / limits
- Output

## Input
- TC file (from Phase 3) — cases in the "ready for the static check" state (no verdicts).
- Note — by section: `python3 scripts/cases/note-section.py {note} --phase P4` (§1, §2, §6, `Lifecycle` from §3).
- Note section 2 (code map + actual behavior) — for the `file:line` of the deciding path.
- Section 6 (Phase 3 bug candidates) — their reproducers were already validated against the code in Phase 3 (Step 5).
- The "System boundaries" block (section 2, Phase 1) — each boundary gets a TRACE line (Output).

## Method

> **What Phase 4 does (and where its limit is).** Phase 4 = STATIC verification — the industry's "static testing":
> verification without execution (ISTQB). Read the code and predict each case's outcome without the app, using the
> **dry run / desk check** technique (simulating execution step by step). Goal — honestly reduce the manual run: close
> code-determined cases, leave only runtime-dependent ones for Phase 5. **A second goal, equal in weight:** verify the
> **mechanism** of every defect that goes into a ticket — both own (Step 5) and inherited from Phase 3 (Step 1). A phase
> that only cuts the manual run lets a misnamed cause into the ticket.
>
> **Limit (industry-wide, not our caution):** static verifies code, while runtime — render, timing, real delivery
> through an external service (payments, messaging — `cfg.channels.payments` / `cfg.channels.email`), races, actual
> data, environment — is visible only on execution. So the default under any doubt is `needs-runtime`, not an
> optimistic pass. An overconfident static-pass is this phase's main failure mode (the whole reason Phase 4 exists
> separately).

### Step 1 — Split the set by origin
- **Bug reproducers** (from section 6) — Phase 3 already validated them against the code (Step 5) → they inherit the
  verdict **`static-fail`** (bug confirmed) — but **the defect mechanism is checked here**, see below.
  > **The bug's fact is inherited; its mechanism is a separate claim, and it is checked here.**
  > Phase 3 proves the defect exists; but the ticket carries a description of the cause, and no phase checks it if
  > Phase 4 inherits the verdict silently. A ticket with a wrong mechanism costs more than a missing one: the developer
  > looks in the wrong place, and the finding looks confirmed.
  > So for each reproducer — one line: `mechanism: {what exactly the code does} ({file:line})`.
  > A divergence from Phase 3's wording → fix note section 6 before Phase 5, not after the ticket.
  > The same rule lives nearby in two carriers — Phase 3 Step 5 ("not confirmed / imprecise → recast to the FACT") and
  > the Phase 6 ticket slot (`**Divergence:** step N — …` = step + mechanism). The duplication is deliberate: Phase 3's
  > check did not catch this class, because there the mechanism is formulated, and here it is re-read.
  > **If the mechanism check takes the reproducer itself apart** (the code read through shows the defect does not exist
  > in the described form) — this is not "fix the wording" but a withdrawal of the verdict: the case moves into the
  > ordinary dry run of Step 2, in section 6 the bug is marked withdrawn with a reason and a quote, and a line about it
  > goes to the gate. That way withdrawing a bug between phases stays visible.
- **Non-bug cases** (happy path / edge / permission / integration) — the subject of the Phase 4 dry run (Step 2).
- **Deferred / reference** cases (Phase 3) — stay as they are (already deferred with a reason).

### Step 2 — Dry run each NON-bug case against the code
- Find the deciding code path for the case's expectation (from the Phase 1 map, section 2) and **read it** — a name and
  a memory of the code do not hold up a verdict.
- Simulate execution step by step against the case's expectation.
- **A trace table is mandatory** for cases with computation / state transition / units: a grid "variables × steps",
  filled in by hand — where people err "by eye" (kind-2). The consequence is predicted from the trace.
- A `file:line` citation on the deciding path.

### Step 3 — Issue the verdict by the THRESHOLD

| Verdict | Criterion |
|---|---|
| `static-pass` | the code **unambiguously** yields the expected result, the deciding path is read through (the dry run / trace confirms) |
| `static-fail` | the code **unambiguously** contradicts the expectation → a net-new bug (Step 5) |
| `needs-runtime` | the outcome depends on runtime (render/UI, timing/debounce, an external service, races, actual data, environment), or the path is not read through, or it is ambiguous |
| `partial` | some steps are code-determined, some — runtime |

> **Threshold (the core discipline against overconfidence).** `pass`/`fail` is set when (a) the deciding path was
> actually read, and (b) the code **fully** determines the outcome. Any runtime dependency / ambiguity / unread path →
> **default `needs-runtime`**. Doubt leads to `needs-runtime`.

> **Calibration: a conventionally standard but unread path.** If the outcome partly depends on a path you did not open
> but only assumed by project convention (e.g. the form library renders the validation-schema error,
> `cfg.truth.validation.frontend`; a standard toast) — that is not yet "path read". Default → **`partial`** (the read
> part is the verdict's basis; the unchecked conventional path goes to the manual run). `static-pass` only if you
> actually opened the component and confirmed the pattern. "The convention guarantees" ≠ reading — this is exactly how
> overconfidence creeps back in.

> **The declared≠runtime boundary** ([principles.md](../references/principles.md) "Declared ≠ runtime"). If a
> value-dependent verdict relies on a value that crossed a boundary (DB driver / API / validation / convention): check
> it against the project's optional cheatsheet `{cfg.qa.cheatsheets}/runtime-vs-declared.md` — it says "lies" → **`static-fail`** (a caught bug); the
> boundary is not in the cheatsheet (or `cfg.qa.cheatsheets = none`) → default **`needs-runtime`**. For a
> value-dependent `static-pass` the declared type is not enough. (node-pg `SUM→string` → `+` concatenates = a class
> invisible "by eye" and to "tracing with NUMBERS" — trace the **type**, not only the value.)

### Step 4 — Write the verdict next to EACH case (format for the HUMAN QA)
Next to each TC — a block of three simple lines: the verdict as a **human phrase** + **WHY** (no jargon) + **ACTION**
(what the Phase 5 live run does). `file:line` — in parentheses, as a reference for the developer; the phrase does the
explaining. The tester must understand "what this means for me and what I do" without reading the code.

| Verdict | Label + phrase | Action for the tester |
|---|---|---|
| static-pass | ✅ Can be skipped in the manual run | do not run live; only on regression |
| needs-runtime | 🔵 Must be run live | run it on the environment (Phase 5) |
| partial | 🟡 Partial — the runtime part live | live only what the code does not decide |
| static-fail | 🔴 Code shows a bug — BUG-N | confirm it on the environment (Phase 5); the ticket — only in Phase 6 after OK |

> **`needs-runtime` also goes through the question "is what the case expects reachable at all".**
> 🔵 says "the outcome depends on runtime", and that easily reads as "so there is nothing to look at statically". But a
> case may expect a state the flow does not produce from the declared entry state — and that is visible without
> execution, from the Phase 2 sneak matrix and the status transitions.
>
> **Discriminator — whether the state actually arises in the system:**
> - the state **arises** (the server writes it, the status exists), but the surface does not show it → that is
>   `static-fail` and a net-new bug per Step 5. The defect is in the product, the case is correct;
> - the state **does not arise** from the declared entry state (the transition does not exist, the role does not reach
>   it) → the defect is in the **case**. The marker **`REQUIRES CASE REWORD`** is set with a reason, and the case is
>   brought to the P4→P5 gate as a separate line.
>
> **A marker, not a return to Phase 3.** The method is one-directional: the list of gates is closed (`SKILL.md`
> §"Gate"), Phase 3 has no input "cases returned from Phase 4", and the set has already passed the human P3→P4 gate. The
> canon here is the same as for `REQUIRES DISCOVERY UPDATE`: a later phase **marks the divergence, does not edit someone
> else's artifact**. The human decides at the gate what to do with the marked case.
>
> **The class is narrowed on purpose.** "The element is not on the surface" does not belong here:
> [principles.md](../references/principles.md) says outright that an element's absence "proves only the screen", and
> Phase 4 is verification without execution. Phase 4 judges **state reachability by logic**, not an element's presence
> in the interface. The primary check of this class is Phase 2 (consequence against affordance); here — only what leaked
> through.

Block format next to a case:
```
**Static verdict:** {label + phrase} {(BUG-N if any)}
  • Why: {in plain words — what was checked / what it depends on, NO jargon} ({file:line}).
  • Action: {a concrete instruction to the tester}.
```
Bug reproducers: `🔴 Code shows a bug — BUG-N (inherited from P3)`.
`**Static verdict:**`, the emoji label right after it, `• Why:` and `• Action:` are fixed strings
([markers.md](../references/markers.md)); the phrase and the line contents are written in `cfg.project.language`.
`scripts/cases/check-tc-verdicts.py` reads `**Static verdict:** ✅` as a closed case, so the emoji comes first.

**Who writes.** For a large set the main agent may hand it to the verdictor role (read-only, strong model) in batches of
whole groups (`SKILL.md` §"Sub-agents per phase"; the Phase 4 verdictor brief —
[briefs.md](../references/roles/briefs.md)); they write the blocks into their own files, and into the TC file they are
inserted by `python3 scripts/cases/insert-static-verdicts.py {tc-file} {files}` — together with a completeness check by name.
A verdictor without a shell (the runtime refused Bash) reads the note and the TC file directly instead of running
`note-section.py` / `tc.py`, and also returns the TRACE lines of the boundaries its groups cross; the main agent
merges them into the Output.

> **What lives in the TC file and what does not — the boundary where the carriers diverged.**
> The TC template says "the run's verdict goes into the run file; only the oracle stays here", and keeps, among other
> things, verdicts out of `Notes`; this step says to write the verdict next to the case; Phase 5 does the same for
> `Live verdict`. The carriers diverge.
>
> **Decision: the boundary runs between the record and the accounting.**
> - **the verdict next to the case** (`Static verdict` / `Live verdict`) stays in the TC file: it is addressed to the
>   human who will read exactly this case, and without it the phase has nowhere to say "what I did with it";
> - **numbers, summaries, coverage statuses** live in the accounting, not in the TC file — otherwise the accounting is
>   duplicated.
>
> ⚠️ Two limits of the decision itself, so it does not turn into a myth:
> 1. **`Static verdict` completeness is checked by `scripts/cases/insert-static-verdicts.py`** — cases without a verdict by
>    name, exit 2; also when the main agent wrote the verdicts: a run with an empty verdicts file inserts nothing, it
>    only checks. `scripts/cases/check-tc-verdicts.py` (Phase 5 Step 6.6) counts `**Static verdict:** ✅` as a closed case, but
>    does not check Phase 4 completeness.
> 2. **"The accounting is generated" holds only for the cross-module matrix** (`cfg.guards.coverage_matrix_gen` reads
>    `cfg.qa.runs`; `none` → that matrix is kept by hand too). Module matrices with coverage numbers are still written
>    by hand in Phase 6 and held by a separate machine gate (`scripts/cases/check-module-matrix.py`) — so the reason the
>    template gives for the ban is only half removed.

### Step 5 — Net-new `static-fail` → bug
- `static-fail` on a happy / edge / permission case = a bug Phase 3 could have missed (it checks expectations against
  the screen code, while the Phase 4 dry run walks the whole execution path). → a bug candidate into **section 6** (with
  a citation).
- If this means the Phase 1 map was incomplete / wrong → the marker **`REQUIRES DISCOVERY UPDATE`**.
- The case stays in the set (now it documents a statically confirmed bug; into the manual run — for confirmation).

### Step 6 — The "Remainder" block (recommended manual run order) at the end of the file
- **Remainder** = all `needs-runtime` + `partial` (the runtime part) + `static-fail`-for-confirmation (the manual run
  confirms the static-fail is real — protection against a static error).
- `static-pass` cases stay in the file with their verdict (audit / future regression), and the manual run skips them —
  they are closed statically.
- Order: critical flows → the rest; next to each — why exactly this one needs execution (which runtime factor).
- The block's heading is the fixed string `## Remainder — recommended manual order`.

### Step 7 — Honesty / limits
- Doubt about pass/fail → lower to `needs-runtime`. Could not read the code path through → `needs-runtime` + a note.
- Describe code behavior only from what was read: without the deciding path read through, pass is not set.
- The set came out "almost all static-pass" on a non-trivial feature → an overconfidence signal, recheck the threshold.

## Output

> Output rule: a verdict next to every case; pass/fail — only code-determined, with a citation; everything
> runtime-dependent / uncertain — `needs-runtime`; code behavior — only from what was read.

- **TC file:** `**Static verdict:**` next to every case in the **human format** (label + phrase / `• Why:` /
  `• Action:` — Step 4) + the block **`## Remainder — recommended manual order`** at the end (needs-runtime + partial +
  static-fail-confirm; with the "why execution" reason).
- **Note section 6:** net-new `static-fail` bugs (+ `REQUIRES DISCOVERY UPDATE` where appropriate).
- **A TRACE line for each declared≠runtime boundary listed in the Phase 1 "System boundaries" block** — separately
  from the case verdicts:
  `boundary {description} ({where it came from, declared type}) → cleared: {quote of the guard} | static-fail: {quote} | needs-runtime: {why unknown}`.
  E.g.: `bigint time_spent in + → cleared: Number(task.time_spent ?? 0)` (the note of a task-timer feature, §2).

  > **Why a separate line, not the thesis "no net-new".** A bare thesis reads the same both when the boundary was
  > traced and when it simply was not looked at.
  >
  > **"Listed in the block" is a guarantee, not a hope.** Phase 1 keeps `### System boundaries` as a **mandatory
  > exhaustive block** ([1-explore.md](1-explore.md), Step 2): each boundary — a separate line, an empty block —
  > with an explicit "not applicable". The boundary was deliberately not made an anchor: number 7 is taken by the native
  > surface in the mobile layer, and two "seventh anchors" in one run are worse than prose.

Contract for Phase 5 (live verification):
- Phase 5 runs the **remainder** live (needs-runtime + partial + static-fail-confirm); `static-pass` stays closed
  statically. Phase 5 writes findings into section 6.

GATE P4→P5: the report per [_gate-report.md](../assets/output/_gate-report.md) +
[4-verify.md](../assets/output/4-verify.md); the remainder with reasons — in the TC file; `python3 scripts/checks/check-gate-report.py --file {report file}` must pass before you show it ([_gate-report.md](../assets/output/_gate-report.md) §"Check before showing") — wait
for OK (gate on the remainder, `SKILL.md` §"Gate").
