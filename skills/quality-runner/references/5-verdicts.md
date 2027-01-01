# Phase 5 — reference: verdicts, labels, `blocked-*` passport

> Reference for the core [5-execute.md](../phases/5-execute.md). Read by the dispatcher: at Step 5 — verdict choice and the gate before
> a defect; at Steps 4 and 7 — card labels and the balance. Labels and terms — glossary in [principles.md](principles.md).

## Contents
- Step 5 verdicts — one table
- Labels: mapping verdicts to six buckets
- `blocked-harness` ≠ `harness-induced`
- Environment passport for `⚪ blocked-*`
- Absence claim — the gate before a defect
- Permission conclusion — liveness-gate

## Step 5 verdicts — one table

Match observations against case expectations (from the TC file) and Phase 4 static verdicts:

| Live verdict | Criterion | Action |
|---|---|---|
| ✅ `live-confirmed` | observation = case expectation | case closed live |
| 🔴 `live-fail` | observation contradicts the expectation | BUG-N confirmed OR net-new bug → section 6 |
| 🛑 `blocked-by-guard` | element disabled BEFORE the action | **NOT a bug** (if expected); the precondition says "should have been enabled" → BUG about the guard, NOT "no-op" |
| 🟠 `executed-no-effect` | action delivered, but no UI-diff/request/DB change | **BUG-candidate → fresh-context replay + check against code BEFORE the ticket** |
| 🔧 `grounding-failure` | intercept/timeout/detach/locator-miss | **automation-issue, NOT an app bug** → re-locate/retry; after N → inconclusive |
| 🖐 `harness-induced` | the state in which the assert was taken was created by the scaffolding (keyboard · scroll position · overlay · focus); a special case — the gesture went to the wrong layer or is disabled by the screen's presentation itself | **NOT a bug** — redo the check; the absence claim passes the gate below |
| ❔ `inconclusive` | actionability/effect not established reliably | to the human at the gate (not a stop); **NOT a bug** (the third status removes false ones) |
| ⚠️ `layer-inconsistency` | 200/204, but UI/DB state is wrong | BUG, but phrase it as a layer desync, not "click no-op" |
| 🟣 `refuted-static` | live refuted a Phase 4 `static-fail` (a refuted `static-pass` = defect → 🔴 `live-fail` + lesson) | lesson → the project's optional cheatsheet `{cfg.qa.cheatsheets}/runtime-vs-declared.md` (`none` → note §5); if the Phase 1 map is wrong → `REQUIRES DISCOVERY UPDATE` |
| ⚪ `blocked-precondition` | the card's entry state is not provided/not confirmed | fix the card (correct `Entry fact:` / data) → rerun NOW; the label stays only when no available action can provide the state (the `blocked` test, Phase 5 core, Step 7) |
| ⚪ `blocked-env` | the environment **structurally** does not allow the check (webhook off, no 2nd org, feature disabled) | **coverage blind spot, NOT a defect**; another environment is needed; make it visible in Step 7 |
| ⚪ `blocked-infra` | transient failure (5xx, timeout, environment temporarily down) | retry NOW; the label stays only when the retry did not help and there is no other action |
| ⚪ `blocked-harness` | the scaffolding **cannot set up the case's condition** (keyboard does not come up on the simulator, no camera in the simulator, the channel only yields valid inputs; a case that needs a physical device — per the `blocked` test: device exists → `❌`, none at all → `blocked-env`, [mobile-layer.md](mobile-layer.md) §9.1 "Limits") | **blind spot, NOT "does not reproduce"** — and this is one of the five STOP conditions (Phase 5 core, "When to stop"): the decision "look for an instrument or declare a blind spot" is made by the human |

> The table is the verdict matrix "pre-gate × delivered × effect → verdict": disabled before the action → `blocked-by-guard`;
> not delivered → `grounding-failure`; delivered without effect → `executed-no-effect`; delivered with an effect →
> compared with the expectation. A project channel cheatsheet in `cfg.qa.cheatsheets`, if kept, may spell it out further.

**`blocked-*` stays `blocked-*` and is not converted to pass/fail** — these are different reasons for "could not", with different actions.
`blocked-env` is a **coverage hole**, not a conclusion about the product; we show it explicitly so that silence is not read as
"all green" (no-silent-caps). `refuted-static` ≠ shame — it is a learning signal.

## Labels: mapping verdicts to six buckets

> ⚠️ **There are six labels** — `✅ 🟡 🔴 🟣 ⚪ ❌` (the same list — in Step 7 and in the glossary
> [principles.md](principles.md) "Glossary", item "Labels"). Different lists in different places gave different mappings of the
> same cases by two hands.
>
> **`⚠️ unverified` is counted separately — it is a different axis.** The six labels count the **card's TCs**
> (sum = number of TCs), while `⚠️ unverified` counts **run journal observations** with that marker.
> A case without a label gets one of the six, it does not land here — otherwise the unexecuted becomes invisible.

> **Every Step 5 verdict has its bucket — there are six buckets.**
> Scaffolding `blocked-*` stay in `⚪`, not in `❌`: in `❌` they would blind `scripts/checks/check-blocked-freshness.py`, which counts exactly the `⚪` rows.
>
> | Step 5 verdict | Label | Why exactly so |
> |---|---|---|
> | ✅ `live-confirmed` | ✅ | — |
> | 🔴 `live-fail` · ⚠️ `layer-inconsistency` | 🔴 | a layer desync is also a defect, just phrased differently |
> | 🛑 `blocked-by-guard`, guard EXPECTED | ✅ | the case checked exactly what it should ("NOT a bug" per the table criterion) |
> | 🛑 `blocked-by-guard`, precondition said "enabled" | 🔴 | this is a BUG about the guard, not "no-op" |
> | 🟠 `executed-no-effect` | 🟡 | BUG-candidate: first replay + check against code |
> | 🟣 `refuted-static` | 🟣 | a separate label, already used in journals |
> | ❔ `inconclusive` · 🔧 `grounding-failure` · 🖐 `harness-induced` | ❌ | the check did not happen **because of us**, not because of the environment |
> | ⚪ `blocked-precondition` · `-env` · `-infra` · `-harness` | ⚪ + environment passport | **stay `⚪`**: the freshness machine gate (`scripts/checks/check-blocked-freshness.py`) rests on these rows |
>
> ⚠️ The boundary between `❌` and `⚪` is the `blocked` test (Phase 5 core, Step 7): is there an action by which I could execute the TC
> now. There is → `❌`. `⚪` is legitimate only for unreachability in principle — that is why four `blocked-*`
> stayed in it (`-precondition`/`-infra` — only after an attempt to fix/retry), while `inconclusive` and `grounding-failure` do not go there.
>
> **Sum of the card's labels = number of its TCs** — the same blocking count as in Step 7.

## `blocked-harness` ≠ `harness-induced`

> ⚠️ **`blocked-harness` ≠ `harness-induced` — the difference is whether the action was performed at all.**
> `harness-induced` — the condition was set, the action was done, but **the scaffolding spoiled the assert**
> (keyboard covered the row, scroll not at rest) → redo the check, the verdict is invalid.
> `blocked-harness` — the condition **could not be set at all**, the action never reached the subject →
> there is no coverage, and this is a blind spot, not an observation about the product.
> Confusing them is costly: the first means "re-measure", the second — "you did not check this".

## Environment passport for `⚪ blocked-*`

> **Every `⚪ blocked-*` carries an environment passport — otherwise it silently goes stale.**
> Form — in the same result cell:
> `⚪ blocked-{kind} · env: {os}/{env} · gitSha {…} · builtAt {…}`
> Take the values from the build manifest `cfg.channels.mobile.build_manifest` (`{env}-{os}.json`) — they are machine values, not reproducible from memory.
>
> **Why.** `blocked-*` writes off a whole area of coverage, and it is taken on a specific
> build. The environment gets rebuilt — and the verdict looks the same as yesterday.
> Then it moves into the flow as a platform branch and already breaks navigation while people look for
> a product defect.
>
> **Machine gate:** `scripts/checks/check-blocked-freshness.py` (also part of `cfg.guards.doctor` where configured) — (1) `build:` in the header
> of the live run against the environment manifest, (2) `⚪ blocked-*` without a passport. Mobile runs only: without the
> manifests folder (`cfg.channels.mobile.build_manifest` / `cfg.qa.mobile_artifacts`) it exits `4` ("no verdict"), which
> is not a pass — on a web-only project do not run it.
>
> **Environment rebuilt mid-run** — update `build:` in the header **and recheck
> every `blocked-*` taken before the rebuild**. A verdict taken on another build is
> `⚠️ unverified`, not a valid conclusion.

## Absence claim — the gate before a defect

> **Absence claim — a class in which "the screen did not change" by itself is not yet an observation.**
> Applies to any `Actual` of the kind "nothing happened" / "not visible" / "doesn't accept the tap" /
> "covered" / "the gesture doesn't work". The protection above answers the question "was the action delivered" — for this
> class that is not enough. Such an assert is false **by construction** if the blocking state was created by your own scaffolding
> one step earlier — and it creates it constantly: input raises the keyboard, scroll leaves the list
> in motion, navigation leaves an overlay.
>
> **The gate — all four, before calling it a defect:**
> 1. **Positive control on the same scaffolding.** Show the same check giving
>    the opposite result when exactly **one** condition changes (e.g. the tap works with the keyboard hidden;
>    one more scroll — the row is freed). Failed to get a positive — nothing is
>    localized, no ticket is filed.
> 2. **List what my scaffolding put on the screen** — keyboard, scroll offset, overlay, navigation
>    stack, focus. Either neutralize each, or declare it intentional in the evidence.
> 3. **Proof of rest.** Repeat the last action; if the tree snapshot changed — a transient state was read,
>    the measurement is invalid. Evidence — two byte-for-byte identical dumps.
> 4. **Screenshot, not just the tree.** "The element is not there" is recorded in the source form
>    ([principles.md](principles.md), table "X is not in {what exactly}"), and for the class "the message did not
>    show up" exactly one source is allowed there — `not on the screenshot ({file})`. Gates 1-3 answer
>    "did I create this state"; this one — "am I able to see it at all".
>
> **Breadth is not a control.** "N of N screens", "N items × N attempts" give no verdict about the cause.
> A cause requires one controlled contrast with one varying axis and **the same flow**
> on both sides — the same thing a parity run (`cfg.guards.parity_run`) does for platforms.
>
> **Two instances of the class that already have their own rule:**
> 1. **The gesture was intercepted by another layer.** On Android an open keyboard eats the first "back" — and it is
>    open on every form with autofocus. A check without hiding the keyboard measures the keyboard, not the screen.
>    **Machine gate:** `cfg.guards.gesture_check` (it may run inside the integrity check, `cfg.guards.doctor`) requires
>    a keyboard hide (Maestro: `hideKeyboard`) immediately before every back gesture (`- back`). ⚠️ The machine gate covers **only this surface** — the class is wider than it.
> 2. **The gesture is disabled by presentation design.** A full-screen modal presentation (React Navigation:
>    `presentation: 'fullScreenModal'`) intentionally has no swipe-to-dismiss, unlike `'modal'`. Before the verdict "the gesture doesn't work" **read
>    the screen declaration** (`presentation`, `gestureEnabled`) and name which gesture it supports.

## Permission conclusion — liveness-gate

- **Before any conclusion about a permission — prove that the permission layer is alive at all (liveness-gate).**
  "The button isn't there" looks the same both when the permission is absent and when the permission query does not run at all,
  so by itself it says nothing about the permission. Two steps, both cheap:
  1. **Two-way control on the same element:** toggle the flag (`cfg.channels.permissions` set →
     re-login → restore) and show that the element appears and disappears together with it. Both
     sides are needed: one-sided evidence ("disabled — not there") does not distinguish a permission from a dead query.
  2. **If the control did not work** (enabled — did not appear): look for the cause outside this permission —
     first compare **the app's permissions fragment with the environment schema** — an extra field in the fragment fails
     the whole query, and then the app's permission hook (e.g. `useHasPermission`) returns `false` for every flag.
     Via `cfg.channels.state.tool` (for the env under test), list the fields of the permissions type in the environment schema
     (on a GraphQL data layer — an introspection query `{ __type(name: "<permissions type>") { fields { name } } }`)
     and diff them against the permissions fragment in the frontend repo (`cfg.repos`).
     Mismatch → all permission cases on this environment are `blocked-env`, not a "permission bug".
  Second cheap discriminator: find another element gated by a permission the role definitely HAS.
  If it is missing too — permission loading is broken.
- **Permission conclusions — via REST under the role.** The state channel usually works with admin rights
  and sees everything (and the role in the data-layer token is often a generic one, with admin as a super-role;
  `cfg.roles.app_role_source`), so "visible via the state channel" does not prove that the role has access.
