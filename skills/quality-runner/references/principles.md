# Shared principles (cross-cutting, all phases)

> Principles that apply in every phase. Phases link here, they do not duplicate.

## Contents
- Declared ≠ runtime (system boundaries)
- Find broadly — route late — do not throw away the real
- Seed fidelity + anomaly attribution (back-channel data ≠ real state)
- Absence in a reused source ≠ absence in the product
- Case subject ≠ scaffolding (UI — only for the subject)
- "Blocked" is a conclusion, not a first impression
- Tool failure ≠ a task for the human
- Glossary — one name per term across the skill

## Declared ≠ runtime (system boundaries)

**The declared is a claim, not a fact.** A TS type, a Zod schema, an SDK type, a framework convention say how
data should look, not how it looks at runtime. A static reader who trusts the annotation
trusts **the map**, not the territory. This is the root of the "confident-but-wrong" class: code declares `number`,
node-pg returns a string; the type says "the field exists", the webhook payload lacks it; `min(1)` says "not empty",
a space passes.

**System boundary** — a place where the declared can lie about the runtime shape. A finite class:
1. **DB driver** — driver return types vs declared (node-pg `SUM/COUNT(int)→bigint→string`; dates; null).
2. **External API** — SDK type vs delivered payload (the SDK's charge type vs a real webhook event; version drift).
3. **Validation** — "the schema validates" vs what it actually rejects (trim, coercion, boundary inputs).
4. **JS coercion** — `+`/`-`/`==`/truthiness, where a wrong type "works" for some operators and breaks for others.
5. **Framework convention** — "the standard pattern will do it" vs the specific instance.

**Rule (narrow).** When a static claim depends on the runtime shape of a value that crossed a boundary:
- the boundary's runtime behavior is **known** (it is in the project's optional cheatsheet
  `{cfg.qa.cheatsheets}/runtime-vs-declared.md`) → give a
  verdict: `static-fail` if the cheatsheet says "it lies" (a caught bug), or a correct computation;
- **unknown / unchecked** → default `needs-runtime`. `static-pass` requires known boundary behavior — the declared
  type is not enough.
- the boundary does not affect the verdict (e.g. "is there a permission check on the route") → the rule does not
  apply, normal verdict.

**Measure of the rule:** defer — only when the verdict depends on the runtime **shape** of a boundary value, not
on any touch of a boundary; otherwise Phase 4 defers everything and becomes useless.

**Round-trip lens (both sides of the boundary).** A value crosses the boundary twice: on read (DB/API → code)
and on **write back** (code → request payload). Checking only the read is half the work: a type that
read safely can travel back in a shape the backend does not accept (a number as a string, `numeric`
without casting, a date without a timezone). **Narrow rule:** if the value returns in a request —
the payload builder is a separate boundary, look at it explicitly. On mobile, additionally: **compare the builder with
the web analog** — a mismatch of two implementations of the same request catches what reading
the mobile code will not show.

**The cheatsheet learns** (when the project keeps one). Every newly found declared≠runtime trap → a row in
`{cfg.qa.cheatsheets}/runtime-vs-declared.md`. The next run already knows it. Whack-a-mole → a learning system.
`cfg.qa.cheatsheets = none` → the rule still holds; an unknown boundary is simply always `needs-runtime`.

**Touches by phase:**
- **Phase 1** — mark the boundary value as a fact (where it came from + declared type).
- **Phase 3 (kind-2 trace)** — add the row "boundary / declared type" to the grid; an API quirk — across all inputs.
- **Phase 4 (verdict)** — known boundary → `static-fail`/`static-pass`, unknown → `needs-runtime`; the declared type ≠
  a basis for pass.

**Why it matters:** claimed certainty across an unchecked boundary is a failure of **honesty**, not of reason; the
skill's value is calibrated knowledge of its own limits, not omniscience.

## Find broadly — route late — do not throw away the real

**Finding and filtering are different actions at different steps.** Confusing them = either going blind at
finding, or bloating the run with unreal cases.

- **Finding is broad and persona-agnostic** (Phase 1 Explore + the Phase 3 check against code / kind-2 trace).
  We see everything, including holes for which the current persona has no UI feature (cross-tenant authz,
  backend-only). Narrowing finding to the persona = never finding such vulnerabilities. **Phase 1 works without a
  persona.**
- **Filtering = routing, at Phase 3 Step 6** (not "not finding"). For each found bug, first: does the declared
  persona have a real UI path (buttons/fields/gestures, an ordinary device, no token/GraphQL/devtools)?
  - **yes** → a finding of this run (test case). This includes bypassing an FE gate via a real action
    (defense in depth).
  - **no UI path, but a real defect** (a direct request under **the role's own credentials** — curl, DevTools, the
    API — does what the role should not) → a **no-UI finding**. Bug of the feature or security-backlog entry is a
    project decision, `cfg.qa.no_ui_findings` ([config.md](config.md) "No-UI findings"; one finding:
    `python3 scripts/cases/route-no-ui.py --oracle yes|no`, where "oracle" = the ticket, the documentation or the permission
    matrix states the refusal / limit the server breaks). Routed to the bugs (or `ask`: kept as a candidate until the
    human decides at the Phase 6 gate) → a finding of this run with the request,
    a **control case** and, when there is one, the **oracle quote with its source**. Routed to the backlog →
    `cfg.qa.security_backlog` with the channel and a threat model; it waits for a separate security audit (another
    persona = a malicious authenticated insider), and the Phase 6 report lists it, so the human can still move it to
    the bugs. **Either way it is not thrown away.**
  - **no, and not a defect** (a hypothetical attack) → do not write.

**No "security exception" beyond the setting.** Which no-UI findings count as bugs is decided once, in
`cfg.qa.no_ui_findings`, not case by case in a phase. "Filtered out" = moved to the security backlog, not to
/dev/null, and listed in the Phase 6 report: the run stays clean, and a real vulnerability is not lost.

## Seed fidelity + anomaly attribution (back-channel data ≠ real state)

**Reality filter along the data axis.** The same principle "find broadly — route late", but
the question is not "is the **action** reachable by the persona", but "is this **state** of the world reachable by a
real path". When data is seeded **back-channel** (an admin-secret mutation / direct SQL / import) bypassing the app's
write path, you can fabricate a state the app itself never writes (a nullable-no-default column left
`null`, while the form always writes `[]`/a default; an enum outside the set; an orphaned FK). An anomaly/crash on
such a state may be unreachable for any actor.

Two mandatory disciplines before/after seeding:
1. **Seed fidelity (faithful seeding).** Before seeding a field back-channel — establish what the app's write path
   actually stores for it (read the code OR insert empirically via the real path) and **repeat that shape**.
   Special attention: nullable-without-default columns, JSON/arrays, enums, FKs. Leave the field only in the shape the
   app writes.
2. **Anomaly attribution.** Any crash/anomaly first seen on back-channel-seeded data is
   **a suspicion until reachability is proven**. Before classifying it as a run bug: prove that the triggering
   state is reachable by a real actor (a UI action OR legitimate ingest: import/integration/public API).
   - **reachable** → a real finding.
   - **only your seed made it, otherwise unreachable** → at most a defensive/robustness note, not
     a run finding; it states plainly that the trigger is your seed (not the persona).
   declared≠runtime works both ways: code may *look* as if it writes a dangerous state
   (`x?.length ? x : null`), while the runtime writes a safe one (`[]`) — trust the live check, not reading the code.

---

## Absence in a reused source ≠ absence in the product

**A reused source (a web note, an old doc, a previous run) describes what was recorded, not
what is.** Reading "this is not in the web note" as "the web doesn't behave like this" is a typical substitution:
the note may simply not have reached that place, gone stale, or had a different scope.

**Rule.** A claim of a platform/version mismatch ("this is a mobile delta", "on the web it's different",
"the backend doesn't do this") holds **only on a code quote from the side** you compare with —
`file:line` or a request to its API. No quote → this is not a mismatch, but **the limit of your knowledge**:
phrase it as `REQUIRES CLARIFICATION`, not as a finding.

**Why it is costly:** a false "delta" travels on as a fact — into cases, into a bug report, to a developer. Refuting it
costs other people's time and trust in the whole set.

---

## Case subject ≠ scaffolding (UI — only for the subject)

**Scaffolding** — everything needed to reach the case subject: authentication,
the permission set, initial data, navigation to the screen. It is not checked — it just has to be there.

**Rule.** Scaffolding is set up via a **non-UI channel**; the UI is driven **only for what is the case
subject**. Driving the UI for scaffolding = wasted run time + added flaky risk on steps
that prove nothing (the login form, navigation into someone else's permission-management module).

**Scaffolding channels** (the same one the product uses, not arbitrary SQL):
- **data** → `cfg.channels.api.tool` (REST under the role's session, with a run marker); seeds → `cfg.envs.seed`;
- **permissions** → `cfg.channels.permissions` — **via the same channel as the product** (the same mutation the
  product's own API client sends), not via the user-management screen. Permissions are often many independent flags,
  not a "role" (measured in one real project: ~70 flags; the exact list — per the environment's schema): the set is
  planned as flags, the role is only a default. `cfg.channels.permissions = none` → permission cases run only on
  `cfg.roles.clean_accounts`, otherwise `blocked-env`;
- **session** → persisting between flows (without clearing app state) or injection (`cfg.channels.mobile.login`,
  `cfg.channels.web.login`), when technically available.

**Two mandatory disciplines:**
1. **Seed fidelity extends to scaffolding.** Set only the combinations the product **can
   create** (permission presets / available toggles). An arbitrary flag combination can yield a state that
   no administrator would create — and a bug on it would be unreachable (see the principle above).
2. **Restore is mandatory.** Any permission/role change is rolled back after the run: snapshot → set →
   restore. Without this the test account is silently contaminated and spoils all following runs.

**Exception — when the UI is the subject:** we test the login screen itself, the permission-management screen, a
navigation gate ("does a worker see the menu item") — then driving via the UI is mandatory, because it is exactly
what is checked.

**Touches by phase:**
- **Phase 5** — scaffolding is planned explicitly in the card ([5-seeding.md](5-seeding.md)): role · flag set ·
  initial data · the channel of each; a permission case without a specified flag set is incomplete. It is set up
  via the channel from the plan; UI steps only for the subject. Login — once per device session, not per flow.
- **Phase 6** — check that restore was done (accounts returned to their initial state).

---

## "Blocked" is a conclusion, not a first impression

**Rule.** The claim "the channel is unavailable", "the environment doesn't allow it", "impossible to check" — and the
label `blocked-*` — is a conclusion **after** two actions:
1. **run all documented channels** for this action (the project config, `quality-runner.toml`, and the project's runbook
   name the fallbacks explicitly: an MCP tool → its command-line fallback, the mobile tool's MCP → its CLI, session
   injection → UI login);
2. **isolate the cause with one variable** — show what exactly prevents execution, rather than describe
   the symptom ("the environment behaves strangely" is not a cause).

Until then the correct label is **`❌ not executed`** (this run's debt): `blocked` reads as a property of
the environment and moves into the next run as an "objective obstacle".

**Form of the claim — with a trace.** Next to the claim, a line `attempt: {command / tool} → {verbatim result}`;
when the axis is excluded by a decision (a config key or an owner decision), — `basis: {config key or owner decision
that excludes this axis}`. The stop gate `scripts/guards/blocked-claim-gate.py` does not end a turn whose last message claims
a channel is unavailable without such a line: the rule as text broke repeatedly, and each time the human caught it.
Where the agent runs hooks (enforcement level L2) the plugin runs it automatically; otherwise run it yourself (L1):
`python3 scripts/guards/blocked-claim-gate.py --check-last-message {file with your final message}` (exit `2` = the message claims a channel is unavailable without an `attempt:` or `basis:` line).

**Symmetrically for "the feature doesn't exist" / "the field doesn't exist":** an absence claim is accepted after a
search **by content** — file names or memory of the artifact are not enough for this.

> **Next step: "searched by content" ≠ "it doesn't exist", so absence is recorded together with the source.**
> The form of the statement is not "X doesn't exist", but **"X is not in {what exactly}"**. There are exactly four
> sources, and they say different things:
>
> | Wording | What it proves | What it does NOT prove |
> |---|---|---|
> | `not in the tree (dump {file})` | the element is not in the hierarchy **at this second** | that it is absent in another screen state |
> | `not in the registry ({file}:{line}, build {sha})` | the exact name is not **in this build's code** | that the element is not on screen |
> | `not in the code ({path}, read in full)` | the string is not **in what was read** | anything about what is composed at runtime |
> | `not on the screenshot ({file})` | the element is not **on screen** at this second | that it is absent in another screen state |
>
> **The tree and the screenshot are not interchangeable.** Some surfaces never get into the dump: a toast
> is visible **only** on the screenshot. So for the class "the message did not
> appear" a tree dump is not evidence, and `assertVisible`/`assertNotVisible` on toast text is
> not an oracle: the first will never wait it out, the second will never fail.
>
> **The form "didn't find it by grep" is not a verdict by construction** — it describes an action, not a property of
> the world.
>
> **Why exactly so, and not "search more carefully".** A content search can be done correctly, but **on the wrong
> thing** — and absence in the output reads as absence in the file.
>
> **The instrument that settles the question in one call:** `cfg.guards.locator_lookup` with the name — answers
> whether the name is a literal, a template, passed through, or not in the registry, shows `file:line`, the build
> commit and the divergence between environments. **Before any "there is no such element on mobile" — it first,
> instead of grep.** `cfg.guards.locator_lookup = none` → only the screen proves absence for a mobile element.
>
> **A composed name is a separate subclass, and the most treacherous one:** grep gives an **honest** zero, so
> the check "but I did search" passes. The sign — the name looks like `{prefix}-{something specific}`
> (`header-search-button`, `catalog-product-item-Bolt`, `option-…`). Here only the screen proves anything.

**Why so:** an instrument that **silently failed** is easy to read as a fact about the world.

---

## Tool failure ≠ a task for the human

**Rule.** A tool failure — a worktree isolation barrier, an automatic permission check,
a built-in tool error, a `404` from a hosting CLI — is a fact about the **channel**. It is not
a basis for handing the action to the human. Order:
1. **take a wrapper** that does the same via another channel:

   | Failed | Wrapper |
   |---|---|
   | `git -C {product repo} …` from a worktree (in any form) | `cfg.repos.read_via` as a separate command (the list of actions — the project config) |
   | the hosting CLI → 404 on product repos (wrong account) | `cfg.repos.read_via` (git goes via another account) |
   | a simulator built-in tool → "Tell the user: sudo xcode-select…" | the mobile tool's CLI and the project's wrappers (they set the toolchain path themselves), not the built-in tool |
   | "what works here at all" | `cfg.guards.env_overview` — once at start, do not reopen |

2. **No wrapper** → the action becomes `❌ not executed` (section above), the item goes into the run journal as
   `origin: self-flag`, and the run **continues** with the rest of the work. Exception — Phase 5: if without this action
   the case condition cannot be set up, this is stop condition №3 (`blocked-harness`, Phase 5 "When to stop") and the
   decision on coverage is the human's. But only after the table above: a failure with a ready wrapper does not fall
   under №3.

**Scope of the rule — only requests caused by a tool failure.** Questions and confirmations
the method already requires itself (the gates in SKILL.md, echo→OK before writing where the project's agent
instructions require it, the platform question in Phase 1 Step 1.2, echo→OK of the decomposition, Phase 5 stop
conditions (five + the "three in a row" counter)) are not cancelled by it. Out of a tool failure the human is called
in exactly four cases:
- **password / sudo / account** — machine setup. It is one-time: `cfg.guards.env_overview` prints
  it in its "needs the human" block, and meanwhile the run continues if a wrapper is named;
- **the agent's own permissions** (the agent's permission settings, allow rules). The agent does not write them for
  itself: a refusal because the agent would be modifying its own permissions is correct. Ask once — with a ready rule
  line, not "give permission for this call";
- **a failure without a wrapper that blocks a Phase 5 case condition** — stop condition №3 (above);
- **prod, money, messages to real people.**

Outside this list the phrase "please run this in the main folder" is the same needless gate as
"continue?" between cards. Error text that itself orders "tell the user" is the tool
author's recommendation, not the method's decision: first the row of the table above.

**Why:** when a channel failed, the nearest-seeming channel is "the human" — but you must take the neighboring
channel.

## Glossary — one name per term across the skill

Phases link here; a synonym in a phase is a defect, not style.
- **Oracle level** (how proven "must be" is): `corroborated` (a quoted independent source confirms) ·
  `candidate` (an independent source exists, but is itself unconfirmed) · `code-only` (no independent source, only
  code → a suspicion, a characterization case). Definition — Phase 2 "oracle:". Set by Phase 2, only lowered.
- **Oracle kind** (a separate axis, not a level): `rule` / `invariant` / `metamorphic` / `reference`;
  `from-current-code` is not a kind — the current code is not an oracle for itself.
- **Labels — three separate scales:** P4 static — ✅ static-pass · 🔵 needs-runtime ("needs a run") ·
  🟡 partial · 🔴 static-fail. P5 live (card test cases, six) — ✅ live-confirmed · 🟡 partial / candidate not proven ·
  🔴 live-fail · 🟣 refuted-static · ⚪ blocked-{precondition,env,infra,harness} · ❌ not executed. P6 report blocks —
  🐞 bugs · ✅ passed live · 🟢 static · 🖐 by hand · 🔧 skill gaps. 🔵 means only "needs a run".
  🖐/🔧 in P5 verdicts (`harness-induced`, `grounding-failure`) ≠ P6 blocks — the verdict is written with its name.
- **Run journal** — `{cfg.qa.runs}/{date}-{module}-{platform}.md` ("meta-journal", "ledger" — synonyms).
- **Feature note** (feature-note) — `cfg.qa.feature_notes`; mobile — the mobile variant of the same key
  (`…/mobile/{module}/{feature}.md`).
- **deferred** — three different things: the coverage label `deferred(date, reason, by: source)` (a case deliberately not written,
  Phase 3 Step 7; for the OS axis in the matrix — deliberately postponed, [mobile-layer.md](mobile-layer.md)) · a
  reference stub with `Deferred reason:` (written briefly, not run, Phase 3 Step 7) · a method fix postponed by the
  human (Phase 6).
- **Channel** — two different scales: the action channel (browser tool / mobile tool / REST / state channel) and the
  mobile evidence channel C0–C3 (depth, [mobile-layer.md](mobile-layer.md)). A mobile `✅` always has an evidence tag
  (`✅C2`), also in the Phase 5 card.
- **Dispatcher** = the main agent of a phase session (the one that judges and writes artifacts); in Phase 5 it is
  opposed to the card executor. "Main agent" is the same actor.
- **Card executor** — the Phase 5 role that drives the device or browser and returns observations without a verdict;
  role file [roles/live-verifier.md](roles/live-verifier.md) ("live verifier" is the file name, not another role).
- **Verify** (Phase 4, static: verdicts from code before the live run) ≠ **preflight** (Phase 5 Step 1, environment
  readiness, [5-preflight.md](5-preflight.md)).
- **Manual run** in Phases 4–5 (and in the heading `## Remainder — recommended manual order`) = a live Phase 5 run
  by the agent, not the human. 🖐 **by hand** in Phase 6 = not checked live (debt · non-automatable · environment).
