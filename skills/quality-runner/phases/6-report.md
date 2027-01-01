# Phase 6 — Report

> The **decision** phase: the bridge "findings → dispositions". Phase 6 *decides, drafts and closes* (see §Closure).
> No web research needed — the method is assembled from assets the package already has: the reality filter
> ([principles.md](../references/principles.md)), human-consequence severity, and the tracker channels
> `cfg.tracker.search` / `cfg.tracker.create`. The phase is self-contained.

## Contents
- Input
- Phase 6 cross-cutting principle: business-first explanations, with technical inserts
- Method (7 steps)
  - 1. Consolidation
  - 2. Severity = human consequence
  - 3. Reality filter — final check
  - 4. Dedup against the tracker (a pre-screener, not an auto-closer)
  - 5. Disposition (taxonomy — one outcome per finding)
  - 6. Ticket-ready report draft (for each `new-bug`)
  - 7. Human gate
- Output — Phase 6 is terminal
  - 1. 🐞 Bugs — the first block
  - 2. ✅ Passed live
  - 3. 🟢 Confirmed statically (pre-flight) — a separate table, on purpose
  - 4. 🖐 Left by hand
  - 5. 🔧 Skill run gaps
  - 🔭 Vision verdict
- Closure
- Run journal entry (the skill's meta-journal — about the run, not the feature)
  - Method-debt gate — a recurrence is paid off by the run that paid for it
  - Edit accounting at closure — the "not filing" decision must be visible

## Input
- Note — by section: `python3 scripts/cases/note-section.py {note} --phase P6` (§1, §3, §6, §7); test cases —
  `python3 scripts/cases/tc.py toc {tc-file}` (verdicts, one line per case) and `python3 scripts/cases/tc.py show {tc-file} TC-N.M`.
- Candidate findings from note §6, accumulated by Phase 3 (oracle-diff suspicions), Phase 4 (net-new `static-fail`)
  and Phase 5 (live findings).
- Each finding carries its evidence state: the Phase 4 static verdict (`static-fail` / `static-pass` / `needs-runtime` /
  `partial`) + the Phase 5 live verdict (`live-confirmed` / `live-fail` / `refuted-static` /
  `blocked-{precondition,env,infra,harness}`).
- Residual: `needs-runtime` / `partial` not run live (from the Phase 4 block `## Remainder — recommended manual order`
  + Phase 5 blind spots).

**Entry screen (check first, before consolidation).** The Phase 5 report contains the line
`❌ not executed: N` — even when `N=0`. Phase 6 starts when the line is present; no line → return to Phase 5 and
rebalance the labels (every test case has a terminal state).

**Plus — triage of `❌` by cause (Phase 5 Step 6.5).** If among the `❌` there is at least one of class **(a) "can do
now"** — return to Phase 5, do (a), then run the gate again; Phase 6 starts after that regardless of the human's OK,
because the OK at the gate is about cost (classes (b)/(c)), not about cheap work left undone.

`N > 0` does not block Phase 6 automatically, but **requires an explicit human decision at the gate** and goes into
the summary as a separate line next to the coverage metrics. `❌` stay `❌`: show them as they are — not
under a `blocked` label, not in "the next run's remainder", and not behind a phase verdict that reads as
"scope passed". Reason for the rule: this class was caught four times in a row by the human, not by the method — so
the number must reach the human on its own, not on request.

---

## Phase 6 cross-cutting principle: business-first explanations, with technical inserts
Every explanation the human will read (severity rationale in Step 2, the ticket report in Step 6 —
wherever explaining makes sense) is written so that **a business person (a PM, a business manager) understands it
without a developer**:
1. **First — the real world:** who (role) / what action / what breaks / consequence for the business
   (money, compliance/legal, data, customer trust).
2. **Then — a technical insert** as confirmation and localization: `file:line`, endpoint, DB field,
   commit. The insert supports the conclusion; it does not replace it.

❌ tech-first: "the delete filter in `break_records.yaml` is only `org_id`".
✅ business-first: "Any worker can delete a colleague's break record → falsified records of breaks
(legal risk, labor law) → *technically: the data layer allows delete with a filter only by organization, without
binding to the record's owner* (`break_records.yaml:58-63`)".

This is the same principle as "a conclusion through the consequence for a person" — here made an explicit
format rule.

---

## Method (7 steps)

### 1. Consolidation
Merge §6 into a single list of findings. **No duplication:** one bug — one entry (interactions/manifestations are
sub-items, not separate bugs). Each gets its current evidence state (from Phase 4 / Phase 5).

### 2. Severity = human consequence
For each: **"who / does what / what breaks"** → severity from **the impact on the person/business**, not from
the number of unmet spec items. The agent **proposes** severity with a rationale (business-first, see the principle
above); the human **finalizes**.
- Tenant check (multi-tenancy, e.g. `org_id`): whether the consequence crosses organizations — affects severity.
- Classes listed in `cfg.project.risk_defaults` are proposed as Critical; `none` → severity from the consequence only.

### 3. Reality filter — final check
For each finding, a binary question: does the declared persona have a real UI path (buttons/gestures,
an ordinary device, no token/GraphQL/devtools)? Phase 3 already routed it at birth — **confirm here, don't
duplicate**:
- yes → stays a finding of the run;
- no, but a real defect reached by a direct request under the role's own credentials (a **no-UI finding**) → route it
  by `cfg.qa.no_ui_findings` ([config.md](../references/config.md) "No-UI findings";
  `python3 scripts/cases/route-no-ui.py --oracle yes|no`): `new-bug` → stays a finding of the run (UI label `🔑`; check
  that the evidence carries the request, a control case and the oracle quote with source, or the "from code, to
  confirm" mark); `security-backlog` → check that the entry exists in `cfg.qa.security_backlog`; `ask` → a separate
  decision at the gate (Step 7);
- no and not a defect → discard (`not-a-bug`).
Only the persona's real path and the role's own credentials count — we don't construct an exploit with someone
else's access ([principles.md](../references/principles.md), reality filter).

> **The conclusion "the tool can't do X" — only after going through the channels.**
> Before telling the human an action is impossible, run **all** available channels for it:
> the tracker's MCP tool → the fallback command from the config → the direct API. Write "my channel can't do this",
> not "this is a limit of the tracker": the latter turns your own incomplete attempt into a fact about the world, and
> the human decides on a false basis.
>
> **Tracker channel check (before Steps 4/6 — dedup search and ticket creation).** The channels are
> `cfg.tracker.search` (dedup) and `cfg.tracker.create` (the ticket); each is an MCP tool, a command, or `human`.
> When the primary channel is an MCP tool, make one light call on it: it passes → authorized (⚠️ an authorization
> warning shown at startup can be **stale**). Really `unauthorized` → tell the human to authorize the connector;
> meanwhile use the fallback command, if the config names one. Routing, defaults, body format —
> `cfg.tracker.bug_template` (+ `cfg.tracker.assignee_rule`).

### 4. Dedup against the tracker (a pre-screener, NOT an auto-closer)
For each finding — a search via `cfg.tracker.search` with a query built from the finding. Possible duplicate →
**show the human the link** to the existing ticket; the "duplicate or not" decision belongs to the human. Never
close/merge automatically. (Important with a saturated backlog.)
`cfg.tracker.search = none` → dedup is skipped, and the report carries the line "duplicates not checked".

**How the search runs** (with `cfg.tracker.search = mcp:atlassian` the tool is `searchJiraIssuesUsingJql`; a command
gets the same JQL). Per finding:
1. **Text query** — the finding's key words (the screen, the action, the wrong outcome; not the reproduction steps):
   `project = {cfg.tracker.project, else cfg.tracker.prefix} AND issuetype = {cfg.tracker.issue_type} AND text ~ "{key
   words}" AND created >= {cfg.tracker.dedup_window} ORDER BY updated DESC` — no `created` clause when the window is
   `none`; `AND statusCategory != Done` only when `cfg.tracker.dedup_statuses = open`. At most
   `cfg.tracker.dedup_max_results` results, with summary, status and dates only.
2. **Module query** — the same with `component` or `labels` instead of `text ~`, only when a `cfg.tracker.bug_fields`
   row sets one.
3. **Open at most `cfg.tracker.dedup_open` candidates in full** — the closest by summary — and compare them with the
   finding. The ticket's own linked issues are already in the context file; check them there, without a call.
4. **Record it in the writes file** (`cfg.tracker.write_log`, template `_WRITES_TEMPLATE.md`): the exact query, the
   result count, the keys opened, and — after the gate — the human's decision. A search that could not run is a row
   `not searched: {reason}`, never a missing row: "no duplicate" is a fact about the query, not about the tracker.

### 5. Disposition (taxonomy — one outcome per finding)
| Outcome | Condition | Next (closure) |
|---|---|---|
| `new-bug` | real + (persona UI path **or** a no-UI finding that `cfg.qa.no_ui_findings` routes to the bugs, or the human moved there at the gate) + not a duplicate | draft (Step 6) → human's OK (Step 7) → ticket |
| `duplicate` | matches a tracker ticket | link, not a new ticket |
| `security-backlog` | a no-UI finding that `cfg.qa.no_ui_findings` (or the human, for `ask`) routes away from the bugs | already in `cfg.qa.security_backlog` — confirm; listed in the report's `Security backlog:` line |
| `needs-info` | oracle unknown / PM question | `REQUIRES CLARIFICATION` — a question, not a ticket |
| `not-a-bug` | deliberate design / `refuted-static` (a refuted `static-fail`) | discard with a rationale (business-first) |
| `blocked` | environment/precondition did not allow proof | keep with the cause (`blocked-{precondition,env,infra,harness}`), NOT a verdict |

### 6. Ticket-ready report draft (for each `new-bug`)

**The step starts with reading, not writing.** The first sub-step is to open the bug template
(`cfg.tracker.bug_template`) §3.1 (draft form) and §4 (what not to add), and only then compose. A link to the
template is easy to read as a reference "where to look if you forget" — and then drafts come out in an invented
format.

**Every expectation carries a basis.** The `Expected` line holds not only "what the system should do" but also
how that is known: `Basis: {legacy behavior | docs | permissions matrix | ticket | team decision}` (≠ the `basis` field of
the journal frontmatter) + `level: corroborated | candidate | code-only` — **the same vocabulary as in Phase 2**, not
a new one. Without it the reader can't tell proven from inferred until finishing the whole ticket — and the oracle
level also sets the tone: `code-only` in a ticket sounds like a requirement though it is a guess.
> 📐 **Draft structure — bug template §3.1**: What happens / Why it is a problem / Reproduction / Expected /
> Actual / Technical localization. Reference example — §6.1.
> Template §3.1 is labeled mobile, but the form applies to every `new-bug`; mobile adds `[MOB]` before
> the layer in the title + `Build`/`Platform` in the meta.
> ⚠️ Distinguish two outputs: (a) **the draft for human review** here — in `cfg.project.language`, in chat,
> business-first, with the "why" (for the gate); (b) **the final ticket body in the tracker** — in
> `cfg.tracker.bug_language`, strictly per `cfg.tracker.bug_template` (house style: `[FE/BE]` title; meta
> `Severity · Priority · Module · Environment · Role`, **web without Build/Platform**, **mobile with them**; sections
> Description→Steps→Expected→Actual→Root cause; the "why" folded into Description, evidence as an attachment, not
> a separate section). Filed only after the OK on the draft — via `cfg.tracker.create`;
> `cfg.tracker.create = human` → the draft goes to chat and the human creates the ticket.
> **Creating through MCP** (`cfg.tracker.create = mcp:atlassian`), one bug at a time after its own OK at Step 7:
> 1. look in the writes file first — a finding that already has a `bug` write is never created again (a re-run of
>    Phase 6 shows the recorded key instead);
> 2. show the human the **exact final ticket**: project, issue type, summary, body in `cfg.tracker.bug_language` per
>    `cfg.tracker.bug_template`, priority (`cfg.tracker.priority_map[severity]`; empty map → not set), every
>    `cfg.tracker.bug_fields` row, the link to the feature ticket (`cfg.tracker.link_type`), and an
>    `Evidence (attach by hand):` block listing the evidence paths — files are not uploaded by the run;
> 3. on the human's yes for **this** bug: `createJiraIssue`, then `createJiraIssueLink` to the feature ticket, each
>    recorded in the writes file right after it returns (`bug` → the key, `link` → `ok`, or `failed: {error}`); the
>    new key goes into note §6 and the bug table;
> 4. a failed create is not retried silently: say so, and the human chooses — retry, `human: {KEY}` (they create it),
>    or `not-filed: {reason}`.
> **A chat draft is lost with the session** (a headless `-p` run, a closed terminal). So with `tracker.create = human`
> offer, in one line under the Phase 6 gate report, to also save the approved drafts to a file next to the note —
> `{cfg.qa.feature_notes}/{module}/{feature}.bug-drafts.md`, one `## BUG-N · {title}` section per approved draft,
> verbatim as shown; the human's yes → write it after the gate (with the other closure files, in the `P6:` commit),
> no → chat only.

The review draft format = **a user-flow story, not an acceptance-criteria matrix**.
Business-first (principle above). Order — §3.1; Severity goes into the ticket meta, evidence as an attachment,
the UI label — only for review:
- **Title** — one line, the business consequence.
- **What happens** — who (role) / action / what breaks, as a real scenario.
- **Why it is a problem** — consequence (money / compliance / data / trust).
- **Reproduction** — steps or an artifact flow (web: a browser-tool flow; mobile: a saved flow from
  `cfg.channels.mobile.flows_dir`)
  — **carried over from the bug table microblock (block 1), not rewritten**: the same ≤5
  UI steps + the slots `Expected` / `Actual` / `Divergence: step N — mechanism` (+ `Narrows`, if present).
  A mismatch between the draft and the table means one of the two was written from memory.
- **Technical localization** — the insert: `file:line`, endpoint, DB field, fix/regression commit.
- **Severity** + rationale (Step 2).
- **UI label** (✅ / 🟠 / 🔑 from the table). A 🔑 draft says so in its first line ("reachable by a direct request
  under the role's own credentials") and carries under `Expected` the oracle quote with source (`🔑 no UI · oracle`)
  or the mark "from code, to confirm" (`🔑 no UI · code`, `always-bug` without an oracle). A finding labeled ⛔
  `no UI` goes to `cfg.qa.security_backlog`, not into a ticket draft (reality filter, Step 3).
- **Evidence (evidence pack, two layers):** UI repro (screenshot/video/flow) **+** state proof
  (a data-layer row / an API body / a payment-provider event) + environment context (build/commit, environment).
  "200 OK + empty body" without state proof = a false positive.

### 7. Human gate
**`gates: single-approval`** → one closing OK for everything: [references/single-approval.md](../references/single-approval.md), "One closing
OK", replaces the one-by-one approval below. The rest of this step stays.

The human reviews findings **one at a time**, with evidence in front of them; approves disposition + severity before
closure. The gate report follows [_gate-report.md](../assets/output/_gate-report.md) +
[6-report.md](../assets/output/6-report.md): a separate decision for each bug; evidence and the 5 blocks below — in
note §6; `python3 scripts/checks/check-gate-report.py --file {report file}` must pass before you show it ([_gate-report.md](../assets/output/_gate-report.md) §"Check before showing"). Each bug is approved separately, no batch approval (against automation bias).
**The security backlog is not silent.** The report always carries the line `Security backlog: N` — the no-UI findings
this run routed to `cfg.qa.security_backlog`, each in a few words (`Security backlog: 0` when none) — and the human may
move any of them to the bugs at this gate, whatever `cfg.qa.no_ui_findings` says; a moved finding becomes `new-bug`
with the label 🔑 and a draft. With `ask`, each no-UI finding is its own decision item: bug or security backlog. This is the Phase 6 human
gate: ask the human the gate question and stop the turn.

---

## Output — Phase 6 is TERMINAL
Phase 6 = the final block: summarized feature vision → expected edits → closure. There is no separate "record" phase.
A ticket is filed only after the human's OK on the draft (Step 7) — the phase itself creates nothing in the tracker.

**Canonical output — 5 blocks in this order + the "Vision verdict" line**, into note §6;
to the human — the report per [6-report.md](../assets/output/6-report.md). The order is not cosmetic:
first comes what the run was done for, not what is pleasant to read.

### 1. 🐞 Bugs — THE FIRST BLOCK

`TC | essence (short) | severity | found by (P4 static / P5 live / human) | **UI** | **expected** | **actual** | disposition`

**The "expected" and "actual" columns are filled in every row.** A bug row must read **without opening
the note**: otherwise the report only points to where to look instead of saying what is wrong. Both — verbatim from
the run, not paraphrased. No actual result → it's not a bug but a suspicion, and its place is among suspicions, not
in this block.

**The `UI` column — whether a real user's path exists.** Exactly one label; for a no-UI finding the label follows
the routing of `cfg.qa.no_ui_findings` (Step 3):

| Label | Meaning | Consequence |
|---|---|---|
| ✅ `UI` | reproduced through the interface under the role | full bug |
| 🟠 `UI exists / REST proof` | a screen path exists, but confirmed by a request, not a click | a bug, but **finish through the UI** before filing the ticket |
| 🔑 `no UI · oracle` | reachable only by a direct request under the role's own credentials (DevTools / curl / the API); an oracle — the ticket, the documentation or the permission matrix — states the refusal / limit the server breaks; the setting routes it to the bugs | **a bug of the feature** (`new-bug`): microblock with the request as Steps, a control case, the oracle quote with source |
| 🔑 `no UI · code` | the same, no oracle, the setting is `always-bug` | a bug; `Expected` marked "from code, to confirm" (`level: code-only`) |
| ⛔ `no UI` | reachable only by a direct request, and the setting (or the human, for `ask`) routes it to the security backlog | **not a bug of this run** → `cfg.qa.security_backlog`, listed in the report's `Security backlog:` line |

This is not decoration but the reality filter (Step 3 above) applied **in the table itself**: without this
column a finding reproducible only by a request looks no different from a defect a user meets on screen.
The label makes the difference visible at row level, before anyone starts filing a ticket: 🔑 is a bug by the
project's setting; ⛔ goes to the security backlog. An `ask` finding stands in the table with ⛔ until the human
decides at the gate.

**Under each ✅, 🟠 and 🔑 row — a reproduction microblock. Five slots.** For 🔑 the steps slot is
`**Steps (request):**` — method, path, whose credentials, body — instead of UI steps; `Expected` quotes the oracle
with its source (`Basis: docs | permissions matrix | ticket`), or for `🔑 no UI · code` says "from code, to confirm";
and a `**Control:**` line names the control case (the same request under an allowed role, or a refused action of the
same role) with its result.

**Written in Markdown, without a code fence** (why — rule 2 below). The form is verbatim this:

> **BUG-N · {one-line consequence for a person — who cannot do what}**
> **Steps (UI):** 1. {action} · 2. {action} · 3. {action} · 4. {action}
> **Expected:** {what should have happened}
> **Actual:** {what happened — the error VERBATIM, in `backticks`, not retold}
> **Divergence:** step {N} — {mechanism: why exactly here and not elsewhere}
> **Narrows:** {an observation that changes EXACTLY ONE condition and localizes the cause} ← when there is one

**Two presentation rules, both from practice:**

1. **Steps — on one line separated by `·`, no line break and no indented continuation.**
   The route is read at a glance to see where to go; broken into three lines with
   alignment, it stops being a route and becomes a paragraph. If it doesn't fit on a line —
   that signals too many steps (they're ≤5) or too fine-grained descriptions, not a reason
   to wrap. "Log in as admin" is a step; "click the field, type the name, blur" is not.

2. **The microblock — without ``` around it.** A fence turns the block into monotext: the slot
   highlighting dies, the backticks on the verbatim error die (everything is already monospaced, so the error
   no longer stands out), and it also forces aligning columns with spaces — which is where
   the wrapped steps come from. A code fence stays only where the content really is code: a response
   body, SQL, a YAML flow.

**Why exactly these slots.** The block is read for one question — "how should it have been?"; without `Expected`
the reader has to infer it and ask again in a separate request.

Slot by slot — what each covers:
- **Consequence in the title** — not "`owner_id` not-null" but "an administrator cannot create a product".
  The ticket is read not only by whoever fixes it.
- **Expected + Actual side by side** — the discrepancy becomes visible, not inferred. Without its pair `Actual`
  hangs: "the department is not in the filter" on its own is not a defect until it's stated that it should have been
  there.
- **Verbatim error.** `unexpected subselection set for non-object field` is greppable and
  recognized by a developer at first glance; "fails with a technical error" is not.
- **Divergence = step + mechanism.** The step number says **where** to look; the mechanism — **why** there
  ("the migration `add_point_of_sale` is on `main`, not on `stage`"). Without the second half the ticket
  turns into a "figure it out yourself" task.
- **Narrows** — the same as a positive control in Phase 5: an observation that changes exactly one condition
  ("under the `user` role the same action passes"). It cuts off half the hypotheses before
  the developer opens the code. No such observation → the slot is not written: an invented `Narrows` cuts off the
  wrong half of the hypotheses.

**One bug — one microblock.** Instead of grouping like `BUG-1/2/8 · Steps…` — a separate block for each: shared steps
don't mean a shared expectation, and merging kills exactly what the block exists for. A shared
route goes into one `Steps` line, but `Expected / Actual / Divergence` — per bug.

If the defect is visible on **two paths** — split inside the block, because the symptoms differ:
`Write:` (steps → error) and `Read:` (steps → what is shown). Example: the write fails with a technical
error, while the read **silently lies** about an empty stock — one cause, but two different consequences
for the user, and the second is scarier.

Steps — **short, up to 5**, from the role's entry point, not from login; screen and button names are real.
For ⛔ `no UI`, instead of a microblock, `cfg.qa.security_backlog` records the channel
through which the finding was obtained.

> **"Failed at" → "Divergence" — not a renaming for style.** Half the defects here don't
> "crash" anything: an extra entry in a list, an empty stock with four parts, `HTTP 200` with
> `success:false` in the body. The word "failed" prompted looking for a crash — and silent discrepancies
> stayed described more weakly than loud ones, although they are the more dangerous ones.

### 2. ✅ Passed live

`TC | essence | role (account) | channel (mobile tool / browser tool / REST / state channel)`

What was **actually executed on the environment**. The strongest evidence in the report.

### 3. 🟢 Confirmed statically (pre-flight) — a separate table, on purpose

`TC | essence | rests on (file:line / oracle)`

**⚠️ Keep separate from block 2 — this is evidence of a different weight.** Static-pass means "the code says it should
work"; live means "it works". In one table the difference vanishes, and the report starts reading
as "everything verified" — exactly the false green the rest of the method stands against. A separate heading
makes the weaker evidence visible rather than hidden behind a shared checkmark.

### 4. 🖐 Left by hand

`TC | class | reason`

**Class — exactly one of three in each row, no mixing:**
- **`❌ debt`** — could have executed, didn't (from the Phase 5 label balance). This is a shame, and it must be visible.
- **`non-automatable`** — push, camera on a simulator, multi-device — a condition the scaffolding doesn't set up
  (Phase 5 `blocked-harness`; a case needing a physical device goes by the `blocked` test to the `⚪ environment` row
  below or to `❌ debt`). This is normal. iOS parity doesn't go here — the simulator covers it.
- **`⚪ environment`** — `blocked-precondition` / `-env` / `-infra` from Phase 5 (including no physical device —
  `blocked-env`), with the cause and the environment passport.

The rest of the Phase 5 labels: 🟡 — here as `❌ debt` (candidate not proven or test case executed partially; not
into block 1); 🟣 — into block 2 with the 🟣 label (a live observation that refuted static).

Without this column the debt hides behind the valid reason of the neighboring row — and the report quietly
turns "didn't do" into "can't be done". **No silent caps:** full accounting (34/34) — every test case
stays in the accounting.

### 5. 🔧 Skill run gaps

2–4 lines: where the method held, where improvising was needed, what stayed unclear.
**This is a summary, not a second source** — the full record is in the run journal (see "Run journal entry"),
only a link from here. Two copies will diverge, and then neither can be trusted.
A mature method edit → into the `cfg.qa.improvements` queue (method-debt gate below).
`cfg.guards.stop_gate = none` → stops at a card boundary in Phase 5 are counted here as skill gaps.

### 🔭 Vision verdict

One line: whether the feature is good and what to finalize before closure. **The line always stays** — it's the only
thing a manager will read if they read nothing else.

---

Each line — its block's label (🐞 bug · ✅ live · 🟢 static · 🖐 by hand · 🔧 skill gap) + a business explanation
(business-first principle, see above).

## Closure
In a `single-approval` run the closing OK already covered the comment and the publish targets: do not ask for them
again, and run `check-writes.py` with `--drafted`.

After the human gate (approval of dispositions + edits): update note §1 (progress/status), §7 (artifacts),
commit via `cfg.git.sync` (subject starts with `P6:`, new files listed explicitly). Residual `blocked`/`needs-info` —
stay with the cause. Tickets — only those whose drafts the human gave an OK to (Step 7).
- **Run report** — one page per run for people who were not at the gates, plus a JSON copy of the same facts for a
  central store. `python3 scripts/run/run-report.py build --feature {feature} --module {module} --tc {tc-file} --platform
  {platform} --env {environment} --build {build} --run {run journal name}` writes `{cfg.reports.dir}/{key}.md` and
  `.json`: header, numbers (every case in one bucket), bugs with their keys and duplicates, what was not covered, the
  `Context gaps:` and `Context freshness:` lines, links — all from the artifacts. Write only `## Summary` (2–3
  sentences: what was tested and the verdict) and `## Risks and open questions` (unanswered decisions, rules that
  stayed `code-only`, blind spots), business-first, in `cfg.project.language`, no code addresses or method labels.
  Never edit a generated block — fix the artifact and run `build` again (it keeps the written sections). Then
  `run-report.py check …` (same arguments) must pass; it also copies the two sections into the JSON.
  **Publish** (`[[cfg.reports.publish]]`, none by default): for each target, the first time in the project ask the
  human ("publish the report to {target}?"), then `run-report.py publish --feature … --module … --run … --target
  {name}`; record it in the writes file (`publish` · the target · `report` · the URL it returned, or `failed: …`). No
  target → the report stays in the repository.
- **Security** — `python3 scripts/checks/check-injection.py check --feature {feature} --journal {journal} --also {note}
  {tc-file}` must pass before the closure commit: no pending quarantine, no quarantined text back in a run file, every
  decision backed by the human's message in the run events.
- **Telemetry** (`cfg.observability.enabled = yes`): after the closure commit, `python3 scripts/run/run-events.py otel
  {journal} --phase P6 --final` sends the remaining spans and the run span; a failure is reported in one line and
  does not reopen the closure.
- **Summary on the feature ticket** (`cfg.tracker.summary_comment = yes` and a tracker that can comment — with the
  Atlassian MCP server `addOrEditJiraIssueComment`). Draft one comment in `cfg.tracker.bug_language`: what was tested
  (scope, platform, environment and build), verdict counts (passed live · confirmed from the code only · left by hand
  · blocked), the bugs with their new keys, duplicates found, the `Context gaps:` and `Context freshness:` lines,
  and the run report's link when a publish target returned one (otherwise its path in the repository).
  Show the **exact text** and wait for the human's yes; post it once; record it in the writes file (`comment` ·
  `summary` · the comment's URL). Never edit or delete someone else's comment; a posted summary is not reposted on a
  re-run — the writes file says it exists.
- **Writes check** — before the `P6:` commit: `python3 scripts/checks/check-writes.py --feature {feature}` (every duplicate
  search recorded, every approved bug filed once or marked `human:` / `not-filed:`, no double write),
  `run-report.py check …` and `python3 scripts/checks/check-context.py secrets`. The writes file and the run report (`.md` +
  `.json`) go into the commit.
- **TMS results** (`cfg.tms.results ≠ none`) — after the gate: `python3 scripts/cases/tc-export.py {tc-file} --results`
  adds `Result` / `Result comment` from each `**Live verdict:**` (mapping `cfg.tms.result_map`); hand the file over the
  same way as `cfg.tms.handoff`. Cases without a live verdict go with an empty result, not as passed.
- **Update the module coverage matrix** `cfg.qa.coverage_matrix` — **checked by `scripts/cases/check-module-matrix.py`**
  (run as part of `cfg.guards.doctor`): a closed run without the module matrix fails the check (exit `2`; without a
  machine check this step was systematically skipped). `cfg.qa.coverage_matrix` = `none` → skip both the step and the
  check; exit `4` (no run journals or matrices folder) is "no verdict", not a pass. Format —
  [_COVERAGE_MATRIX_TEMPLATE.md](../assets/templates/_COVERAGE_MATRIX_TEMPLATE.md); create from the template if
  missing. Your sub-domain's row — `owned-deep` (mobile — no higher than the channel depth,
  [mobile-layer.md](../references/mobile-layer.md) "Three recording rules"),
  type (CRUD/process), lifecycle covered (✅/✗/n/a), test case counts, bugs, owning run. **Related domains only
  touched in passing** (tabs/sub-flows outside the deep scope) → separate `touched-shallow` rows with owning run
  "→ /quality-runner {…}", so the next run doesn't take a touch for "done". The matrix = a cross-run rollup, not
  per-run.
  `cfg.qa.coverage_matrix = none` → skip this update and say so in the report ("no module matrix"). Either way the
  Phase 6 gate report carries the line `Module matrix: …` (the row the closure updates, or `skipped — {reason}`),
  [6-report.md](../assets/output/6-report.md); `check-gate-report.py` fails a Phase 6 report without it.
- **If the run is mobile** — the cross-module matrix `{cfg.qa.mobile_registry}/coverage-matrix.md` is **generated**
  from runs by `cfg.guards.coverage_matrix_gen`, so the generator updates it: the next generation erases
  a manual edit, and the check catches it. So — **fill in your run's frontmatter**
  (`channel`, `depth`, **`basis`**, `test_cases`, `bugs`, `gaps`, `oracles`) and run `cfg.guards.coverage_matrix_gen`
  (in write mode). `cfg.guards.coverage_matrix_gen = none` → update the matrix by hand from the template.
  **No fact — leave the field empty.** The matrix shows a dash, and that's honest: it's manual
  claims without a run that make it untrue. A new surface without a module → a row in
  `{cfg.qa.mobile_registry}/modules-dimension.md` (a dimension, knowledge — edited by hand deliberately).

- **Test plan**, if any: update "Not covered" (left unchecked, why) and "Open questions".

## Run journal entry (the skill's meta-journal — about the run, not the feature)
The main agent (the dispatcher, not the card-executor role) **consolidates** into this run's file
`{cfg.qa.runs}/{YYYY-MM-DD}-{module}-{platform}.md`
the items recorded on the spot during the run (Phases 1→…→5 — ledger capture in [SKILL.md](../SKILL.md)).
Phase 6 doesn't start from scratch — it picks up what accumulated and completes the record. This is a journal about
**the skill itself**: where the pipeline held, where it chafed, what in the method was unclear — not about the
feature's findings (those are in the feature note / test cases).
- **Merge provisional items** (✅ held / ⚠️ friction), each already tagged to a phase/principle
  (`[P4]`, `[declared≠runtime]`, `[parity-lens]`…) and to its origin (`origin: human-gate` | `origin: self-flag`).
- **Add the "phases without remarks" line** — which phases passed clean (completeness, no silent caps); they gave
  no per-gate item (a tick for everything = noise).
- **Add run metrics** (`bug-precision`, `false-static-rate`), `golden-feature?`, `outcome`.
  Facts — roles launched per phase, who executed the Phase 5 cards (the main agent / the card-executor role), gates,
  compaction — from `python3 scripts/run/run-events.py show {journal}`, not from memory and not from journal items;
  sessions without events that `show` warns about — `attach`; no events file —
  on the Claude Code plugin (L2) the adapter command `adapters/claude-code/transcript.py extract {session} --into {journal}`
  while the session transcript is still available; other agents have no transcript replay — write the facts from
  `run-events.py show` where they exist, otherwise a dash.
  A role launched outside the SKILL.md table of roles per phase (different phase, role or model tier) — a
  `⚠️ friction` item with the cause.
- Mobile run → the `📱 Mobile delta` block (parity-lens / native anchor / mobile tool / web-note-reuse).
- **Fill in the frontmatter** (`channel`, `depth`, **`basis`**, `test_cases`, `bugs`, `gaps`,
  `oracles`) — the coverage matrix is generated from it.
  **No fact — leave the field empty**, don't add a guess.
  ⚠️ **`basis`** (values — the run journal template; the main ones here `legacy` | `impl-code`) — what the cases'
  expectations were derived from. For a port the correct basis is the previous system's behavior (characterization /
  parity testing): a case derived from the new implementation's code passes even when the new implementation lost the
  legacy behavior, because it was written from that code. Not sure — leave empty.
  Schema and boundaries — the run journal template.
- **📊 Mobile run → a row in `{cfg.qa.mobile_registry}/parity-experiment.tsv`** — one per arm
  (`A` — functional cases, `B` — surface walk). This is **not a journal duplicate**: the journal describes the run
  in words, the register collects **comparable numbers across sessions**, and the saturation criterion is computed
  from them (three modules in a row with no new axis). Columns and the axis vocabulary — in the file header.
  **The measurement exists only through this row:** no number for a column — put `?`, but **put the row**.
- Template, append triggers, tag vocabulary and frontmatter schema — in
  [_RUN_JOURNAL_TEMPLATE.md](../assets/templates/_RUN_JOURNAL_TEMPLATE.md).
> Why: accumulated gaps flow into method edits (`cfg.qa.improvements`), traps — into
> the project's cheatsheets, if it keeps them (`cfg.qa.cheatsheets`), metrics (bug-precision / false-static-rate) — into the skill's evaluation.
> Without the journal, run lessons get lost.

### ⛔ Method-debt gate — a recurrence is paid off by the run that paid for it

**The problem this closes.** A journal entry **records** debt but doesn't pay it off: candidate edits,
even marked "mature", quietly never reach the phase files. A counter of open
edits doesn't cure this — it only makes the debt visible, leaving it to future sessions.

**Recording rule.** Each candidate edit carries a **target** (`file` + step/section) and a **class** in one
sentence ("what exactly breaks"). Without a target the entry is not accepted: an edit without an address is
unappliable by definition.

**Recurrence detection — mechanical, not by eye.** Before recording, run the journals through the same target and
class:

```bash
grep -rn --include='*.md' "{target-file}" {cfg.qa.runs}
```

A previous entry of the same class found → this is a **recurrence**, and the edit is automatically **mature**
("seems minor" is no longer an argument: the class has already cost two runs).

**Closure gate (blocking).** The run **closes** when every mature edit from this run
has one of two:
- **a number in the `cfg.qa.improvements` queue** with target and class (applied by the owner or a session on their
  instruction — a diff in the target phase file), or
- **explicitly deferred by the human** at the gate — with a reason and date, as `deferred`.

Only the human defers. The wording "recorded in the journal as a candidate" does not count —
that is exactly the record that doesn't hold.

**Why the record is made by the very run that caught the recurrence.** It already has everything needed: live
evidence of harm, the phase context and the understanding of why the previous wording failed — so it writes the
target, class and evidence into the queue. Shifting this to "sometime later" = externalizing the debt onto a session
that won't have this context. Symmetric to `❌ not executed` in Phase 5: undone work doesn't move on silently.

### ⛔ Edit accounting at closure — the "not filing" decision must be VISIBLE

The gate above closes **recurrences**. But most proposals die earlier: nobody rejects them —
they just stay a sentence in the journal.

A rejection ("doesn't belong in the method — it's discipline, not a step") is often made consciously but silently,
and a silent rejection has nowhere to be appealed — which is exactly why it is costly.

**Form — a block at the closure of every run, each item with a disposition:**

```markdown
**Method edits from this run:**
- improvements #NNN — environment passport in `blocked-*` verdicts
- not filing: "read the file whole, not a fragment" — discipline, not a method step
```
No proposals in this run at all — a block of one line `- —` (no comment).

There is no third option: either a number in the queue or a rejection **with a reason**. The wording
"recorded in the journal as a candidate" does not count — that is exactly the record that doesn't hold.

**Machine gate:** the improvements-flow check in `cfg.guards.doctor` — a closed run without the block or
with an item without a disposition fails the check. **Ratchet:** when the check is introduced into a project that
already has closed journals, runs before the introduction date are not touched — otherwise the gate opens all
closed journals at once and gets switched off on day one. Runs from the
introduction date inclusive — under the gate.

> **Why the gate doesn't count proposals itself.** The journal writes an item as one long line, and
> `→ candidate edit:` ends up inside prose, so counting mentions is unreliable.
> An automatic counter here either overcounts or **quietly undercounts** — and undercounting is worse. So the gate
> requires the form, and the correctness of the list is read by the human at the gate.
