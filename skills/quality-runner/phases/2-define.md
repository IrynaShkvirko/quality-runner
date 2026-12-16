# Phase 2 — Define (rules + consequences + oracle independence)

> **What Phase 2 does (and how it differs).** Phase 1 described the "is" (what the code actually does). Phase 2
> formulates the "should" — business rules as a **validated oracle**, before cases are generated.
> Phase output — rules + consequence + oracle level + risk + edge intents + open questions;
> bug formalization and test cases are Phase 3's job. **An oracle↔is divergence is only flagged here** with
> `↯ oracle≠is` + a question ("bug or design?"); the `BUG-N` entry is born from the Phase 3 diff, not in Phase 2.
> Output — **a rules block in note §3** (the evolution of the former acceptance criteria).
>
> **The describe/validate firewall is structural, not on trust.** Phase 1 = the model describes. Phase 2: the drafter
> (main agent) formulates rules; **the skeptic is a separate role** that sees only the redacted rules +
> independent oracle sources, without the Phase 1 code description and the drafter's reasoning → it cannot anchor on
> "the code is correct". The human gate is **load-bearing**. Without isolation, a skeptic in the same context
> anchors on Phase 1 and stamps current behavior as the reference (exactly that rubber stamp).
>
> **Platform boundary.** Phase 2 is about functional business rules (shared backend, platform-agnostic).
> Platform seams (iOS↔Android, navigation, lifecycle) live in [mobile-layer.md](../references/mobile-layer.md) — a
> different taxonomy. Environment, paths and tools come from the project config, `quality-runner.toml`; here they are
> named only by `cfg.*` keys ([config.md](../references/config.md)).

## Contents
- Input
- Three roles (drafter hat + skeptic role + human gate)
- Method (9 steps: 0–8)
  - Step 0 — Feature purpose (context before rules)
  - Step 1 — Candidate rules (drafter, from the Phase 1 "is")
  - Step 2 — Violation consequence (mandatory field → future ASSERTION)
  - Step 3 — Oracle independence (the citation sets the level; the skeptic audits anchoring)
  - Step 4 — Per-rule edge taxonomy (taxonomy-shaped, not bug-shaped)
  - Step 5 — Risk (likelihood × impact)
  - Step 6 — Schema check (deterministic, not a model judge)
  - Step 7 — Open business questions — full sentences, plain business language
  - Step 8 — 🔍 Decision list (so the gate is real, not theatre)
- Lifecycle (process oracle) — process features (risk-gated)
- Output — block in note §3 (order: decision list → purpose → rules)
- Gate P2→P3 (echo → OK, human gate)
- Contract with Phase 3
- Example — filled block (customer)

## Input
- **Phase 1:** §2 (map + "is" + anchors), §4 (flow), §5 `Knowledge limits`. This is the source for candidate rules.
  Read these sections (and §1 — the Phase 1 gate decision), not the whole file:
  `python3 scripts/cases/note-section.py {note} --phase P2`.
- **Oracle sources — independent of the code under test** (this is the antidote to circularity):
  the project's registry of domain invariants `cfg.truth.invariants` (business invariants / domain / conventions), the
  permissions matrix `cfg.truth.permissions_matrix`, the module list `cfg.qa.modules`, the glossary of domain terms
  `cfg.project.terms`, neighboring features (metamorphic; their notes under `cfg.qa.feature_notes`), external docs
  (source of truth #1 in `cfg.truth`) — if any; the **context file** (`cfg.context.file`, Phase 1 Step 0) — the
  ticket, its parent, epic and linked issues, cited as `CTX-n` with the item's Source (a `> [QUARANTINED Q-n …]` block is
  not a source: what the human kept out was not read, so nothing is cited from it, and a rule that needs it stays
  open on the decision list); **project knowledge**
  (`cfg.qa.knowledge`: `invariants.md`, `permissions.md`) — decisions the human made at earlier Phase 2 gates, cited
  by id (`INV-…`, `PERM-…`). A `confirmed` entry is a recorded human decision: a rule resting on it is `corroborated`
  without asking again; `superseded` and `retired` entries are history, not sources.
  > Docs may not exist — the phase does not depend on them; it depends on having an independent source
  > (docs are only one of them). None at all → the rule stays `code-only` (a suspicion, not truth).
  > **Degradation:** `cfg.truth.invariants` = `none` → the project keeps no invariant registry, and a rule that would
  > rest on it alone stays `code-only`; `cfg.truth.permissions_matrix` = `none` → permission rules do not rise above
  > `code-only` by themselves and go to the decision list as `REQUIRES CLARIFICATION`; the human's answer there is
  > their independent source (the `human` rung of Step 3) and gives the Phase 3 case its expectation, an unanswered
  > rule keeps `REQUIRES CLARIFICATION`; `cfg.project.terms` = `none` → there is no
  > domain glossary, the key distinction in Step 0 is formulated from the code and marked `candidate`.
- **⚠️ "Legacy" is two different sources, not one.** Whoever reads "legacy" only as the previous
  platform and stops there will send the owner escalations that the previous system answers.
  - **Previous platform** — the implementation of the same current feature on the other platform (for a mobile port —
    the web implementation). Gives the benchmark for the port.
  - **Previous system** — the implementation before the rewrite (its boundary is set by `cfg.truth.legacy_marker`:
    old paths, file extensions, routes, functions in the initial migration). Gives the **de facto product spec** — what
    the business already had and could have lost unnoticed. For reference-data and inventory modules exhaust both, and
    the second one is mandatory.
  > **Degradation:** `cfg.truth.legacy_marker` = `none` → the project has no previous implementation, all code is
  > equal; the 🔴 items of Step 8 carry the line `*Legacy silent:* no previous implementation exists (no-legacy)`.
- **⭐ Legacy code = de facto spec — for port/migration features (mandatory, first).** We are effectively
  moving the product and there is no PM spec → **the legacy code is the documentation**. Legacy is an **independent**
  source for the current implementation under test (a different codebase that the current one reproduces), hence a
  legitimate oracle. **Exhaust legacy first** (proactively, before the decision list) — this closes most 🔴
  escalations internally. **But legacy closes most, not everything.** Only the following is escalated to the owner:
  the **residual** legacy fundamentally does not know: **new in the current implementation** (legacy silent →
  "intended or accidental?"); **faithful-bug-port** (legacy could also have been wrong — "matches legacy" ≠
  "correct"); **forward policy** ("two types forever? enforce it in the database?"); **the business "why"**;
  **legacy silent/dead**.
- ⭐ **Predecessor ≠ migrant.** When a module has a pair "old folder + new folder" by `cfg.truth.legacy_marker`,
  the platform name stops being an unambiguous word: the new folder is **the very result of the rewrite**, i.e. the
  migrant, and as an oracle it is invalid by the same rule that makes the code under test invalid. The legacy line next
  to a 🔴 item cites **the previous system**; a `current ↔ legacy` divergence is by itself run material, not noise.
- **"Not in the permissions matrix" ≠ "does not exist".** Permissions outside `cfg.truth.permissions_matrix` are often
  **real database columns** (e.g. a per-user permissions table edited in the user-management form).
  Check against the schema (the migrations row of `cfg.truth`) and the admin form before `REQUIRES CLARIFICATION`.

## Three roles (drafter hat + skeptic role + human gate)
- **Drafter** (a hat of the main agent) — formulates candidate rules + consequence **in business language** (for the
  PM). Business first.
- **Skeptic** (**an isolated role**, [rules-skeptic.md](../references/roles/rules-skeptic.md), refute style). Input —
  only: the rules package (statement / oracle / consequence) + independent sources: `cfg.truth.invariants`,
  `cfg.truth.permissions_matrix`, **conventions and feature notes of neighboring features** (`cfg.qa.feature_notes`;
  metamorphic oracle — "X must be per-org because all other entities are per-org"), legacy, the tracker ticket
  (the context file, `cfg.context.file`; it holds no code), project knowledge (`cfg.qa.knowledge`). **Isolation is from the feature under test and from the drafter's reasoning, not from
  neighboring features:** the Phase 1 description (its own note), the run journal and the feature's own code (files and
  migrations its note cites) stay outside its input (otherwise it stamps); code and notes of neighboring features, the
  shared UI layer, legacy and the initial migration are open (otherwise the metamorphic oracle is cut off); on mobile
  the feature's web note and web code are the previous platform, also open.
  **The boundary is held by a mechanism, not the prompt:**
  - `scripts/guards/skeptic-guard.py arm` cuts the package out of the note, so the drafter's reasoning never reaches the
    skeptic. It must also **close code**: when it closes no feature file (empty `guards.skeptic_zones_*`, or the note's
    citations lie outside the zones) it reports `armed-open` with exit `2` — the skeptic would read the code under test.
    Fix the zones in the config or name the code with `--deny {path}` and arm again; do not launch the skeptic on an
    `armed-open` packet;
  - a pre-action guard (the same script) refuses the skeptic every read of its own note, the run journal and the code
    under test. Where the agent runs hooks (enforcement level L2) the plugin runs the guard automatically on every
    action of the skeptic role;
  - the role itself has no shell and no writing — only reading and searching.

  Where the agent has no sub-agents, or runs no hooks (L1), the skeptic runs as **a separate session that is given only
  the files the brief lists** (the package and the independent sources). This is weaker — the boundary is the file list,
  not a guard — and the gate report says so. Launch order and what to do with the answer —
  [briefs.md](../references/roles/briefs.md) §Phase 2.
  Per rule: "confirmed by an independent source? **cite it**. what is the real consequence? is this
  *should* or current behavior?" → **audits** the level already set by the citation: confirms or
  **lowers** (`corroborated`→`candidate`→`code-only`). It cannot raise — only a new citation raises.
  **Forcing function:** no cited independent source → the rule stays below `corroborated` (downgrade).
- **Human** — the final gate (domain + decision), **load-bearing** (not optional). A BA persona gives no
  independence — the sources + skeptic isolation + the human give it.

> **⭐ The citation sets the oracle level, not the role.** `corroborated` arises from a cited independent
> source that is itself `confirmed`. This is checked deterministically (citation present — citation absent) and **does
> not depend on who exactly read the rule**. The skeptic does not create a level: it is an **anchoring audit** —
> it can **lower** (the citation does not support the rule · the source is itself `candidate` · this is "is", not
> "should"), but **cannot raise**.
>
> **Why this way and not "independent verification".** Two instances of one model are **not two independent
> oracles**: their errors are correlated; on the same code they will agree. Isolation removes only
> anchoring on one's own reasoning — that is hygiene, not independence. So we call isolation exactly that,
> anchoring hygiene: the wording "the rules were checked by someone who did not see how I derived them" sells
> anchoring hygiene as oracle independence and brings back the very circularity the phase protects against.
> Independence comes from **a source outside the code under test**, and only from it.
>
> **Skeptic unavailable** (the session policy forbids sub-agents · non-interactive run · the role is not registered ·
> `scripts/guards/skeptic-guard.py check` — exit code 2 · or the skeptic returned `GUARD NOT ACTIVE`): **the phase runs,
> it does not stop**. Rules carry the level **from the citation** + the label `unaudited` (no anchoring audit took
> place), which goes to the gate with them. Each rule keeps the level the citation gave instead of all dropping to
> `code-only`: the absence of an auditor does not change the strength of evidence, it changes the scope of control.
> **The question "run Phase 2 with the skeptic or without" is already settled here by the method**, so do not ask the
> human: the human gate is about domain and decisions, not phase configuration.
> The skeptic is only the skeptic role ([rules-skeptic.md](../references/roles/rules-skeptic.md)) behind the guard, or —
> at L1 — the separate session with the file list: a general sub-agent with isolation written into its prompt does not
> count as the skeptic, because there the boundary is held only by the discipline of the drafter who writes that
> prompt — rules then go as `unaudited`. If the role is missing, the session started before the role was installed
> (some runtimes register a new role only on session start) — a new session registers it. The drafter and the gate
> stay with the main agent.

## Method (9 steps: 0–8)

### Step 0 — Feature purpose (CONTEXT before rules)
Without this the block is not reviewable — neither for the PM nor for a future agent. 2–4 sentences in business
language + a map:
- **What it is / who uses it** (roles from `cfg.project.users`) **/ why** in the system + **the key distinction**
  (where confusion is easy — e.g. Customer ≠ Supplier).
- **Where it is used / what it interacts with:** who **consumes** the entity (reader screens/features) + **integration
  edges (FK)** with the business consequence — what happens to linked data on delete/merge (CASCADE vs SET NULL —
  that is a different fate of the data, not just implementation).

Source — Phase 1 §2 (map + `Interacts with / depends on` edges) + `cfg.truth.invariants`. This is the **block
header**; it is copied into the header of the test-case file (`cfg.qa.test_cases`, form — `_TEST_CASE_TEMPLATE.md` in
`cfg.qa.templates`).

### Step 1 — Candidate rules (drafter, from the Phase 1 "is")
For each Phase 1 anchor → **atomic declarative statements** (Ross style): one sentence, true/false
for a concrete fact — a statement, not a procedure or a retelling of code. These are still suspicions, not truth.
`evidence:` `file:line` from Phase 1.

### Step 2 — Violation consequence (mandatory field → future ASSERTION)
For each rule, business first: who (role) / action / what breaks → **consequence** + category
`[data|money|compliance|cross-entity]`. This field later becomes `expected` in the test — we check
**the harm prevented**, not the UI reaction. Without a named consequence the rule is not valid. (The same principle as
Phase 6 severity = human consequence — pulled forward into design.)

**⭐ The consequence is validated against an affordance (mandatory, before Step 3).** A named consequence is a
claim about **harm to a person**, so it must be reachable through the interface. For each consequence
check against anchor A6 (UI affordances, with display conditions) of the run platform (Phase 1 Step 1.2): is there a
button/field/gesture by which the actor drives the system into this state?
- **affordance exists** → the consequence is valid and goes into the rule as is;
- **none** (no screen offers the action, but a direct request under the role's own credentials gets through) → a
  **no-UI finding**; where it goes is the project's setting `cfg.qa.no_ui_findings` ([config.md](../references/config.md)
  "No-UI findings"; `python3 scripts/cases/route-no-ui.py --oracle yes|no`, oracle = the ticket, docs or permission matrix
  states the limit). Routed to the bugs or `ask` → the rule goes **ON the decision list**: the consequence is the harm
  a person holding that role can cause with their own token (name it), the oracle quote with source (if any) is its
  anchor, and it is marked `no UI path` so Phase 3 writes a request-level case. Routed to the backlog → reformulate as
  `robustness` / `defense-in-depth` (a server characterization, not a business risk) and, if the defect is real, record
  it in `cfg.qa.security_backlog`, not on the decision list.

**Why here and not in Phase 6:** a consequence formulated in Phase 2 travels on as fact — into the gate, into
the cases, into escalation. Catching unreachability in Phase 6 means the customer has already read a non-existent
scenario. The most expensive class of error is a claim with verbatim technical evidence that rests
on a state a real person cannot reach.

### Step 3 — ⭐ Oracle independence (the citation sets the level; the skeptic audits anchoring)
Oracle level (field `oracle:`) per rule — three states. **Oracle strength = the strength of the weakest source the
rule relies on:**
- `oracle: corroborated` — confirmed by a source **independent of the code** that is itself **`confirmed`**;
  name + **cite** the source.
- `oracle: candidate` — the source is independent but itself unconfirmed (a `candidate` invariant / a hypothesis
  convention) → the rule is not truth yet, ≈ an open question; needs `confirmed`.
- `oracle: code-only` — no independent source, only code. A suspicion. The test is a **characterization**
  (records behavior, does not assert correctness).

Hierarchy of independent sources (by strength): **data-integrity invariants** > **neighboring features/conventions**
(metamorphic) > **domain/regulatory** > **human**. **Corroboration against a `candidate` source yields
at most `candidate`, not `corroborated`** (otherwise the unconfirmed confirms the unconfirmed — circularity
returns). A rule is not "valid" until `corroborated`. `candidate`/`code-only` stay — a **visible
validation gap**, not an error.

**A rule that contradicts a confirmed knowledge entry** (the ticket, a design or the code now says otherwise) is not
resolved by the drafter: it goes to the decision list as a 🔴 item `knowledge conflict: {id}` with both statements
and their sources. The human chooses: keep the entry, update it (a new entry, the old one `superseded by` it), or
retire it (`retired: {reason}`) — after the gate ("After the gate — project knowledge").

**A context-file item counts by what it is.** The ticket, its parent, epic and linked issues are the owner's written
statement (the `human` rung): `confirmed` when the owner or PM wrote it in the ticket or a comment, `candidate` when it
is a reporter's guess or an open comment thread; cite `CTX-n` and the item's Source. The PR description and review
comments are the developer's own statements about the code under test — not independent: they help phrase a rule and
find its edges, they never raise its level alone. A `design` item (a Figma frame) is the designer's statement about the **screen**: it can
confirm UI rules — which labels, buttons, states and messages the user sees — and it never confirms business logic
(who may do what, calculations, limits). It is `confirmed` when the ticket names it as the design to build, otherwise
`candidate`. A design that contradicts the ticket or a comment goes to the decision list: the human decides which one
holds. An item marked `truncated` or `not-accessible` cannot confirm what
may sit in its missing part. A run whose context file says `ticket: none` (a pull request without a ticket) has no
owner statement at all: every rule without another outside source stays `code-only` and goes to the decision list as
`REQUIRES CLARIFICATION` — the human's answer becomes its source. ⭐ Shared core with declared≠runtime / "find broadly — route late"
([principles.md](../references/principles.md)) — reference it, do not duplicate.

### Step 4 — ⭐ Per-rule edge taxonomy (taxonomy-shaped, not bug-shaped)
For each rule run a **fixed** checklist — regardless of whether the code "smells":
`boundary` · `uniqueness/dupes` · `cascade/ref-integrity on delete` · `concurrency` · `volume` ·
`encoding/i18n` · `authorization`. Each rule×class cell → **a case intent as a Gherkin scenario**
OR an explicit **"n/a + why"**. No silent caps: every cell filled → no silent gaps.
**Edge format — Gherkin, plain business language** (the Step 7 language rule — full words, no codes/arrows/jargon).
Structure — a title + three separate lines, each a full sentence:
```
Edge Case #N — {short human title}        [class: boundary|uniqueness|… · new|has TC]
Given: {a concrete situation in a full sentence — who has or enters what}
When:  {which exact action they perform — presses "Save", deletes…}
Then:  {what the system MUST do, clearly; aimed at the rule's consequence, not at the interface}
```
**Completeness check:** each line is a self-contained sentence; the "Then" makes clear what must happen. A noun
fragment ("a very long name") is expanded into a sentence ("the user enters a name of the maximum allowed length") —
a fragment is not accepted.
The run goes by the list of 7 classes in this paragraph. If the project keeps an edge-case cheatsheet (optional,
`{cfg.qa.cheatsheets}/edge-case-taxonomy.md`), the agent may read it for full class definitions and techniques
(decision tables / BVA / classification trees from the rule); without it no techniques are pulled in from outside.
(Full test cases are born in Phase 3; here — only intents.) **Degradation:** `cfg.envs.org_scope` = `single` →
cross-tenant cells of the `authorization` class are written as `blocked: no second org`, not as "n/a".
**Depth risk-gate (anti-bloat — otherwise 7×N rules explodes):** Critical/High rule → full run of all
7 classes; Medium → only the classes the rule directly touches; Low → only `boundary`+`authorization`, the rest
"n/a: Low". I.e. taxonomy depth = a function of risk (Step 5), not equal for all.

### Step 5 — Risk (likelihood × impact)
Each rule gets a score `L{1-5}×I{1-5}` (likelihood that it breaks × impact on a person when it does) and a band by the
score:

| Score `L×I` | Band |
|---|---|
| 20–25, or `I = 5` with `L ≥ 3` (an irreversible or unrecoverable consequence that is not unlikely) | **Critical** |
| 12–19 | **High** |
| 6–11 | **Medium** |
| 1–5 | **Low** |

The worked example below follows it: `L4×I4=16 → High`, `L3×I5=15 → Critical`.

Classes that are Critical automatically, whatever the score, are set by the project — `cfg.project.risk_defaults` (e.g.
money — the payment integration and invoices — and cross-entity integrity; `none` → risk only by
the L×I formula). Write the rule's line as `risk: L{n}×I{n}={score} → {band}` (+ `· default: {class}` when a default
raised it). Sort: Critical/High go to Phase 3 first; Low — possibly not tested (record this explicitly).

### Step 6 — Schema check (deterministic, NOT a model judge)
Rules that mention fields/tables/endpoints are auto-checked against the **real introspection of the data layer**
(`cfg.truth.data_layer` through `cfg.channels.state.tool`) **+ the machine API specification** (`cfg.truth.api_spec`).
A field that does not exist → the rule is **highlighted** (model hallucination or a stale rule). This catches invented
fields without a second model.
**Degradation:** `cfg.truth.data_layer` = `none` or `cfg.channels.state.tool` = `none` → the check runs against the
migrations/schema (the migrations row of `cfg.truth`) as a static source; `cfg.truth.api_spec` = `none` → endpoints
are checked against the backend handlers (the handlers row of `cfg.truth`). None of the three → the step is "n/a", and
rules with fields carry `REQUIRES CLARIFICATION` and go to the gate as unconfirmed. `cfg.channels.state.tool` =
`human` → the agent words the exact query, waits for the human's result and records who ran it.

### Step 7 — Open business questions — FULL sentences, PLAIN business language
The code shows one behavior, but whether it is right is a business/customer decision; it cannot be derived from code.
**Format forcing rule:** each question is a full self-contained sentence: the situation in simple words; what
the system does now; what must be decided; what the answer changes.

**Language rule (everything that goes out for clarification — 🔴 escalations and any outward question):**
write it as for **a business owner of the kind `cfg.project.description` names, who has never seen the code**,
because the owner forwards these questions to the customer/PM as is. The questions are written in
`cfg.project.language`.
- **Write:** full words, real actions and consequences in business terms (money, data, time, customer trust).
- **Keep out of the text:** arrows (`↯`, `→`); codes (`BUG-1`, security-backlog ids, `R-CUS-01`, `TC-4.3`, invariant
  ids, ticket keys `{cfg.tracker.prefix}-NNN`); tech jargon (`oracle`, `candidate`, `code-only`, `CASCADE`,
  `SET NULL`, `FK`, names of the data layer and of validation libraries (`cfg.truth.data_layer`,
  `cfg.truth.validation.*`), `API`, `enforce`, `soft-delete`, `org-scoped`); abbreviations.
- Codes and tech tags live only in the rules section (machinery for QA/the agent); the question does without them.
  A code citation in parentheses in the legacy line under the question (Step 8) is a trace for QA: the question reads
  completely without it.
- **Check:** will a person without the code and without our abbreviations understand it? No → rewrite.
- ❌ with jargon: "Is hard-delete CASCADE acceptable? (R-02/BUG-3)"
- ✅ clean: "When a customer is deleted, all of its orders disappear with it for good — even the ones that were
  moved to the trash and could still have been restored — together with the whole history of those orders. They
  can no longer be brought back. Is this acceptable for the business, or must such orders and their history be
  kept?"

### Step 8 — 🔍 Decision list (so the gate is REAL, not theatre)

> **⛔ Disposition ≠ ticket.** 🟢 in the list means
> only that QA determined the interpretation (defect or design) without escalation. The candidate lives in note §6,
> **is confirmed live in Phase 5**, and the ticket is born **only in Phase 6** after the human's approval. Put this
> line into the header of the list shown to the owner (in `cfg.project.language`): "⛔ Disposition ≠ ticket: 🟢 is
> only an interpretation; the candidate is confirmed live in Phase 5, the ticket — only in Phase 6 after the human's
> approval." Without it, the wording "you can decide" reads as permission to file tickets.

> **Precondition for forming the list — dedup against the tracker (before forming, not a polishing step after).**
> Before any 🔴 item or `↯` flag enters the list, run it through the tracker:
> search `cfg.tracker.search` by module **and neighboring modules** (try the channel by calling it — a startup
> authentication warning can be stale). Found → the item is marked "already filed, status X" with a link instead of
> an escalation.
> **Degradation:** `cfg.tracker.search` = `human` → the agent words the query (module + neighboring modules +
> keywords), waits for the human's result and writes into the list who checked; `cfg.tracker.search` = `none` → there
> is no dedup, and every 🔴 item carries an explicit note "not deduplicated against the tracker" — otherwise the list
> silently presents what is already decided as new.
> **Why blocking:** the decision list reaches the human before any other dedup (those live in Phases 3 and 6),
> so without this check the owner is made to decide what is already decided.
> Especially acute for modules adjacent to the previous run.

> **Second precondition — next to every 🔴 item, a legacy line with a trace and a disposition.**
> The requirement "exhaust legacy first" (the "Input" block) did not hold as a request, so a machine checks the
> line's form:
>
> ``*Legacy says:* {what the previous implementation does, in business words} (`{legacy path}:{N}`) · Disposition: {…}``
> ``*Legacy silent:* {why} — query: `{pattern|synonym}` in `{folder}` · Disposition: {…}``
>
> - **The trace is in the item itself.** "Says" cites the predecessor (the previous system by
>   `cfg.truth.legacy_marker`, the legacy backend), not the migrant (the new implementation); "silent" names the query
>   or cites what the predecessor has instead of the thing sought. Absence is a fact about the query, so the human sees
>   which vocabulary was searched (searching with the migrant's vocabulary is a frequent miss).
>   A reference "see item 1" is not a trace. The citation goes in backticks in parentheses; the business text stays
>   readable.
> - **New feature** (`basis: no-legacy`): `*Legacy silent:* the function did not exist (no-legacy) · Disposition: {…}`
>   without a search. The previous implementation of the same entity **in the current codebase** is not legacy but the
>   subject of change: it is no good as an oracle.
> - **`{platform}` = mobile:** the line is always mandatory — the module's web implementation is the previous platform,
>   so citing the current web implementation is legitimate here; cite the previous system too when the feature exists
>   there ("Input": for reference-data and inventory modules — mandatory). The migrant ban is for the web run, where the
>   current web implementation is the code under test.
> - **Disposition — exactly one of four** (without it the line stays a reference note, and the item still goes to the
>   owner):
>   - **🟢 transfer regression** (an invariant of the `cfg.truth.invariants` registry: a divergence of the current
>     implementation from legacy is a regression until the customer explicitly sanctions the change) — QA makes the
>     decision: the item goes into the list's 🟢, not 🔴;
>   - **🟢 not a divergence** — legacy behaves the same (the question falls away);
>   - **🟢 new in the current implementation, deliberate** — the feature did not exist in legacy, and this is an
>     addition, not a loss;
>   - **🔴 residual** — and then **name the category**: `new (intended?)` · `faithful-bug-port` · `forward policy` ·
>     `business "why"` · `legacy silent/dead`; in the list — in human words (new in the current version · legacy was
>     wrong too · a rule for the future · why the business needs this · legacy has no answer).
>
> **Check:** `python3 scripts/checks/check-decision-list.py` (`cfg.guards.decision_list_check`; may also be part of
> `cfg.guards.doctor`) — before handing the list to the human. Fails the gate: an item without a legacy line or
> without a disposition; for notes created after the content check was adopted — "says" without a citation of the
> predecessor (on web — or only with the new implementation), "silent" without a query or a citation. The machine does
> not judge query quality — the human sees it. The check does not touch notes without a 🔴 section, nor notes created
> before the presence check and the content check were adopted (two separate dates in the script): a noisy gate gets
> switched off.
> **Degradation:** `cfg.guards.decision_list_check` = `none` (and `cfg.guards.doctor` = `none`) → the agent checks the
> form by eye against this same list, and the run journal (`cfg.qa.runs`, form `_RUN_JOURNAL_TEMPLATE.md` in
> `cfg.qa.templates`) gets the risk line "decision list checked by prose only".

> **Legacy sets not only "bug or not" but also the direction of the fix.** If the divergence is confirmed, the item
> must show **which side is the reference**: otherwise a ticket with the right symptom leads to
> the opposite change.

The human validates **judgments, not text**. Collect three types of decisions from the rules into a short list **at
the top of the block**; the rest (evidence `file:line`, risk scores, taxonomy completeness, schema check) is mechanics
the human does not touch:
- **🟢 You can decide (QA)** — a `↯` divergence with little domain ambiguity (empty name, frontend-only
  enforcement) → binary ✓bug / ✓design.
- **🔴 Escalate to client/PM** — divergences + unconfirmed (`candidate`/`code-only`) rules where
  the real business intent is needed → a full question (Step 7).
- **🧪 Decided on an empirical assumption** — the decision rests not on code/spec but on a guess about
  runtime ("the window lasts seconds", "such a state does not live long", "it does not happen in practice").
  Such an item carries the tag `assumption` and **is inherited by Phase 5 as a mandatory check**, not as
  fact. Phase 5 must either confirm the assumption with live data or reopen the decision.
  **Degradation:** the project has no channel that can check it (the relevant `cfg.channels.*` = `none`) → the item
  is inherited by Phase 3 as `manual` and does not go to Phase 5, staying an open decision.

The list = a synthesis: `↯` flags (bug/design) + correctness of unconfirmed rules + questions + `assumption`
items. **This is what the human validates at the gate** — not the full block. A feature with critical unresolved
decisions is not ready.
**List language — plain business (Step 7):** full words without codes, arrows or jargon, because the owner validates
the list at the gate and forwards the 🔴 items to the customer/PM as is.
Technical binding (`R-xx`/`BUG-N`/`↯`) — only in the rules section below, not in the list.

## ⭐ Lifecycle (process oracle) — process features (risk-gated)

> **A separate oracle class** alongside rules. Atomic R-rules operate on **vertices** (state/field) —
> CRUD cases flow from them naturally. The lifecycle model operates on **arcs** (`transition = event + guard →
> state + side-effects`) — and it is what feeds non-CRUD cases (transitions / sneak / sequences / side-effects).
> Without it, Phase 3 test cases come out CRUD-shaped. Build by the four points below. A project lifecycle cheatsheet
> (optional, `{cfg.qa.cheatsheets}/state-transition-lifecycle.md`), if kept, may add a technique canvas, switch coverage
> and a worked reference; without it no canvas is pulled in. Here — the method and the output format.

**Risk-gate (when to build):** the feature **changes** a status field with **>2 states** (sets it, or its action is
allowed or refused by the status in a way that moves the entity along) OR the feature is a **multi-step flow**. A status
field that merely exists on the entity, or that the feature only reads as a guard ("a cancelled order cannot be
renamed"), does not open the block: that guard is a rule (Step 1) with its own boundary cases, and the block = "n/a:
the feature does not change `{field}`". A CRUD lookup (a customer, a category, a location) has no lifecycle → "n/a".
Otherwise — empty transition tables.

**Input:** Phase 1 §4 **process narrative** (the "is" flow) + this block's R-rules (they become guard oracles and state
invariants).

**Method (formalize the Phase 1 narrative into a model, and leave the narrative itself as is):**
1. **States** — states (status values) + business meaning + state invariants + **observability** (how to check:
   DB/API/UI/audit/ledger — through `cfg.channels.state.tool`; `none` → UI observability only, and this is recorded) +
   risk.
2. **Transitions (core)** — `From→To · Event(channel) · Actor(+permission) · Guard · Side-effects · Invariants-after ·
   Oracle-tag · Risk·Coverage`. Risk-gated columns for High/Critical arcs:
   `idempotency · concurrency · must-not-change · compensating`.
3. **Illegal / sneak** — forbidden transitions (the same event in a state where it must not occur):
   `From · event · expected refusal · class (bypass/double/zombie/race/auth) · risk`. Default policy + explicit risky
   exceptions.
4. **Global invariants** — true in all states (reconciliation, frozen-after-terminal, etc.).

**Same firewall:** guards/side-effects/invariants/transitions are also "should" claims →
they go through the **skeptic role** + oracle kind (`rule/invariant/metamorphic/reference`; the kind
`from-current-code` is not allowed — that is the same circularity). An arc diverging from code → `↯ oracle≠is`
(Phase 3 formalizes the BUG, as for rules).
**Actor dimension on a transition** + a sneak X row "action through the API directly without the permission" → class
`auth` → a no-UI finding, routed by `cfg.qa.no_ui_findings` like the affordance check above (decision list and a
request-level case, or `cfg.qa.security_backlog`). In one real
project a returns bug was exactly sneak X1/X2 (the dialog offered a selectable forbidden transition) — the
model catches it by design.

**Lifecycle block output → note §3 `Lifecycle` (after the rules):** 4 tables (States / Transitions / Sneak /
Invariants) + open questions. Provenance 🟦🟨🟥 if needed. Passed to Phase 3 (state-transition track).

## Output — block in note §3 (order: DECISION LIST → purpose → rules)
The note — `cfg.qa.feature_notes` (form — `_FEATURE_NOTE_TEMPLATE.md` in `cfg.qa.templates`). Headings and field labels
below are fixed strings ([markers.md](../references/markers.md)) and stay English; the prose is written in
`cfg.project.language`.

**1. 🔍 Decision list — top of the block (the human validates this; the rest is mechanics):**
```
### 🔍 Decision list (the human validates judgments, not text)
⛔ Disposition ≠ ticket: 🟢 is only an interpretation; the candidate is confirmed live in Phase 5, the ticket — only in Phase 6 after the human's approval.
**🟢 You can decide (QA) — ✓bug / ✓design:**
- {situation; what happens now; your decision; what it changes}
**🔴 Escalate to client/PM:**
1. **{short name}.** {full question: situation; what happens now; what you decide; what it changes}
   *Legacy says:* {…} (`{legacy path}:{N}`) or *Legacy silent:* {…} — query: `{pattern}` in `{folder}` · Disposition: 🔴 residual — {category, Step 8}
**🧪 Decided on an empirical assumption:**
- {decision · the assumption · how Phase 5 checks it} `assumption`
```
**2. Purpose (context, Step 0):**
```
### Purpose (feature purpose)
- What/who/why: {2–4 sentences in business language} · Distinction: {e.g. Customer ≠ Supplier}
- Consumers: {who reads the entity — screens/features}
- Edges (FK): {entity → CASCADE|SET NULL|RESTRICT → the business fate of the data on delete/merge}
```
**3. Rules:**
```
### Rules
#### R-{FEATURE}-{NN}  {short title}
- statement:   {one atomic declarative statement}
- evidence:    {file:line — what it shows (from the Phase 1 "is")}
- oracle:      {corroborated | candidate | code-only} — {source name + quote, or "not confirmed"}
- consequence: {named harm} [data|money|compliance|cross-entity]
- risk:        L{1-5}×I{1-5}={score} → {Critical|High|Medium|Low}
- ↯ oracle≠is: {if divergent: oracle=X, is=Y — a flag; Phase 3 formalizes BUG-N}   (otherwise remove the line)
- edges:       Edge Case #N — Given / When / Then in full sentences (Step 4); classes — by risk
               (Critical/High — all 7), each — a scenario or "n/a: why"
- questions:   {numbers of the 🔴 items of the list, or "—"}
```
> **`code-only` via a placeholder in the registry is registry debt, not a lack of knowledge.** When the rule's
> level does not rise only because the invariant in `cfg.truth.invariants` is not yet
> filled (`{fill in after N features}`), the rule line gets `oracle: code-only · registry-debt: {invariant id}`, and
> the invariant itself goes **into the 🔍 Decision list (Step 8)** — the existing channel of questions to the owner,
> already machine-gated (`scripts/checks/check-decision-list.py`). The route stays single — the decision list; the label only
> names the reason for the low level. Otherwise registry debt would look like domain uncertainty and would never be
> paid off. **Degradation:** `cfg.truth.invariants` = `none` → there is no registry and so no registry debt: the rule
> is simply `code-only`, and the question goes to the list as `REQUIRES CLARIFICATION`.

**Coverage summary line:** "N rules | M critical | oracle: C corroborated / D candidate / L code-only | K open |
F divergence flags".

## Gate P2→P3 (echo → OK, human gate)
Passed when: all rules are atomic; each has a named consequence + category; each has an oracle level;
the taxonomy has been run (no empty cells); the schema check is green or the highlighted ones are resolved; critical
red questions are closed or deliberately deferred. **The human validates through the 🔍 decision list (Step 8)** —
judgments (bug/design + correctness of unconfirmed rules + questions), without reading the whole block. The gate
report — per [_gate-report.md](../assets/output/_gate-report.md) + [2-define.md](../assets/output/2-define.md);
the decision list stays in note §3, the report refers to it. How the skeptic ran (guard / separate session without a
guard / `unaudited`) goes into the report's numbers line. `python3 scripts/checks/check-gate-report.py --file {report file}` must pass before you show it ([_gate-report.md](../assets/output/_gate-report.md) §"Check before showing").

## After the gate — project knowledge

After the human answered the gate (and `GATE-CLOSED` and §1 are written, `_gate-report.md` §"After the human answers"),
before the commit: turn the answers that hold beyond this ticket into project knowledge, so the next run on the module
does not ask again.
1. **Classify each 🔴 item's answer** — exactly one of:
   - **domain rule** (holds for the module or the product: uniqueness, limits, lifecycle, what data belongs to whom) →
     a new entry in `{cfg.qa.knowledge}/invariants.md`;
   - **permission** (a role may or may not do an action) → a new row in `{cfg.qa.knowledge}/permissions.md`;
   - **knowledge conflict** → kept · superseded by a new entry · retired, as the human chose;
   - **feature-specific** (this ticket only: a migration, a one-off exception) or **a bug** → not saved; it stays in
     the note.
2. **Show the human the exact entries** in one message — id, statement or role × action × decision, scope, source
   (`human answer · P2 gate · {feature} · {date}`) — and the items not saved with the reason. **One OK** for the list;
   the human may edit or drop any entry. No OK → nothing is saved, and every line of the block says `not saved: the
   human declined`.
3. **Write**: missing files are created from `_INVARIANTS_TEMPLATE.md` / `_PERMISSIONS_TEMPLATE.md` in
   `cfg.qa.templates`; ids continue per scope (`INV-orders-3`, `PERM-orders-2`). Never delete or rewrite an entry: a
   change is a new entry plus `superseded by {new id}` on the old one; a rule that no longer holds is `retired:
   {reason}`.
4. **Record the dispositions** in note §3, right after the 🔴 block: `**📚 Knowledge from the P2 gate:**`, one
   numbered line per 🔴 item, in the same order — `saved: {id}` · `kept: {id}` · `superseded: {old} → {new}` ·
   `retired: {id}` · `not saved: {reason}`.
5. **Check**: `python3 scripts/checks/check-knowledge.py --note {note} --feature {feature}` (unique ids, complete entries,
   valid statuses, no two confirmed permissions for the same role and action, a disposition for every 🔴 item). The
   knowledge files go into the `P2:` commit, listed explicitly.

## Contract with Phase 3
Phase 3 takes the validated rules (and the lifecycle model, if any) ready-made and does not re-derive the oracle; what
it does with them — [3-design.md](3-design.md) "Input" and "Method".

## Example — filled block (customer)
> Reference "context → rules → unknowns". Grounded on a real feature note (an orders module, the customer
> reference list). The prose is shown in English; in a run it is written in `cfg.project.language`.

```
### 🔍 Decision list (the human validates judgments, not text)
⛔ Disposition ≠ ticket: 🟢 is only an interpretation; the candidate is confirmed live in Phase 5, the ticket — only in Phase 6 after the human's approval.
**🟢 You can decide (QA) — ✓bug / ✓design:**
- Empty name: right now a customer can be created with a name made only of spaces (" "); orders will not find such a customer. Is this a bug? (almost certainly yes)
- Name across companies: company B cannot create "Acme" if it already exists in company A — yet each company's data must be separate. A bug? (yes)
**🔴 Escalate to client/PM:**
1. **Deleting also wipes the "trash".** Deleting a customer irreversibly erases even previously deleted orders together with their history. Is this acceptable, or must the data be kept?
   *Legacy silent:* {why there is no answer} — query: `{pattern}` in `{folder}` · Disposition: 🔴 residual — {category}
2. **Deletion is asymmetric.** The customer's orders are destroyed together with it, while shipments only lose their customer. Is this intended?
   *Legacy says:* {…} (`{legacy path}:{N}`) · Disposition: 🔴 residual — {category}
_(the remaining items — merging duplicates, customer ≠ supplier, permission names — in the same form)_

### Purpose (feature purpose)
- What/who/why: Customer — the reference list of companies an order is placed for, within an org (Acme, Globex…).
  Every order is labelled with a customer. Managed by admin/super_admin (/manage/customers);
  a viewer (user role) does not see the page but sees the name in the order list. Distinction: Customer
  (who BUYS) ≠ Supplier (who FULFILS) — the UI does not explain the difference (risk of confusion).
- Consumers: order filters · order forms · the customer search field.
- Edges (FK): order → CASCADE (deleting a customer DESTROYS its orders) · shipment → SET NULL (the shipment survives,
  loses its customer) · order_logs → CASCADE (the history is erased). The order↔shipment asymmetry → decision
  list, 🔴 2.

### Rules
#### R-CUS-01  Name uniqueness — WITHIN an org
- statement:   A customer's name is unique within one org (not globally).
- evidence:    → note §2 (up.sql:1974 UNIQUE(name) without org_id)
- oracle:      corroborated — invariant registry (confirmed): "their uniqueness and visibility are PER-ORG, not global across organizations"
- consequence: org B cannot create a name taken by another org + a cross-org leak of which names exist [compliance]
- risk:        L4×I4=16 → High
- ↯ oracle≠is: oracle=per-org unique; is=global UNIQUE(name) → flag (Phase 3 formalizes BUG-N)
- edges:       Edge Case #1 — The same name in another company   [class: uniqueness · has TC]
               Given: company A already has the customer "Acme".
               When:  an administrator of company B creates the customer "Acme".
               Then:  the customer is created; company B does not learn that the name exists in another company.
               _(the remaining 6 classes — in the same form or "n/a: why")_
- questions:   —

#### R-CUS-02  Deletion does not destroy the data under the customer
- statement:   Deleting a customer does NOT physically delete the orders/history that referenced it.
- evidence:    → note §2 (FK CASCADE up.sql:2305/2293)
- oracle:      candidate — rests on an invariant that is ITSELF candidate + record-keeping → needs confirmed from the customer
- consequence: hard-delete+CASCADE erases soft-deleted orders AND their audit logs → irreversible loss of history [data/compliance]
- risk:        L3×I5=15 → Critical
- ↯ oracle≠is: oracle=data is kept; is=FK CASCADE destroys it → flag (Phase 3 formalizes BUG-N)
- edges:       Edge Case #1 — Deleting a customer that has deleted orders   [class: cascade · has TC]
               Given: the customer has an order that was earlier moved to the trash.
               When:  an administrator deletes the customer.
               Then:  the order and its history remain in the system.
               _(the remaining 6 classes — in the same form or "n/a: why")_
- questions:   🔴 1

Summary: 5 rules | 2 critical/high | oracle: 1 corroborated / 1 candidate / … | 9 decisions in the list (top) | 2 divergence flags.
> Questions are NOT duplicated here — they are in FULL sentences in the 🔍 decision list (top of the block). That is what the human validates.
```
