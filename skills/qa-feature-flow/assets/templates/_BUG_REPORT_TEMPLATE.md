# Bug report — canonical template

> The single source of the bug report format. Path in the project: `cfg.tracker.bug_template`.
> **Language:** the review draft — `cfg.project.language`; **in the tracker — `cfg.tracker.bug_language`** (title + body).
> Do not file a draft-language text into the tracker when the two differ.
> **Filing:** through `cfg.tracker.create` — by default the draft goes to chat and the ticket is created only after the
> human's OK; type, list and default assignee — `cfg.tracker.assignee_rule`.
> The web ↔ mobile difference in the ticket BODY is **ONLY in the meta block** (mobile adds Build + Platform); in the
> title mobile adds the **`[MOB]`** prefix (§1). The **review draft** format for mobile is separate, see **§3.1** (in
> `cfg.project.language`, with a "Why it is a problem" block that must not be in the ticket body).

---

## 1. Title
`[FE]` / `[BE]` / `[FE+BE]` + a short description of the defect (the business consequence in one line).
- `[FE]` — frontend · `[BE]` — backend · `[FE+BE]` — both.
- Example: `[FE] Order list — "Status" filter lists order sources instead of statuses`.

**📱 Mobile — the `[MOB]` prefix BEFORE the layer:** `[MOB][FE]`, `[MOB][BE]`, `[MOB][FE+BE]`.
The layer stays mandatory — `[MOB]` by itself does not say who the bug is addressed to.
Why: the prefix is **the only sign by which the bug is routed to the mobile developer** (assignee by platform,
`cfg.tracker.assignee_rule`) and by which verification understands that it must trace mobile code, not web. A bug
found in the mobile app but rooted in the backend is `[MOB][BE]`, not `[BE]`.

## 2. Meta block — ONE line, separator `·` (NOT a table)

### 🖥️ WEB (default — no Build, no Platform):
```
Severity: {Major|Normal|Low} · Priority: {Urgent|High|Normal|Low} · Module: {module} · Environment: {Dev|Stage|Prod} · Role: {a role from cfg.roles}
```

### 📱 MOBILE (adds Build + Platform):
```
Severity: {Major|Normal|Low} · Priority: {…} · Module: {module} · Environment: {Dev} · Build: {OS ver (build#)} channel {…} git {sha} · Platform: {Android|iOS} {device} · Role: {…}
```
- **Build** (mobile only) — version + number / channel / git ref from the build source (`cfg.channels.mobile.build_source`).
  E.g. `Android 1.0.0 (13) channel preview git a374b3e`.
- **Platform** (mobile only) — Android/iOS + device. On web **do not add** it (the platform = web is implied by `[FE]`).
- `Severity` = text in the body (Major/Normal/Low). `Priority` = the tracker's native field, if it has one.
- `Module` — from the tag dictionary (`cfg.qa.tags`).
- `Role` — under which role it was reproduced / whom it concerns.

## 3. Body — sections in THIS order (`##` headings)

```
## Description
{Prose: who (role) / action / what breaks — as a real scenario. The consequence is woven INTO THE SENTENCE,
 not a separate section. The unknown (source / intent) — one sentence here, not a separate block.}

## Steps to reproduce
{Numbered steps — concrete, with real names of screens and buttons.
 ⚠️ EVERY STEP ON A NEW LINE. Do not run them into one paragraph "1. … 2. … 3. …":
 such a line cannot be ticked off while reproducing, and trackers render a numbered
 list only from line breaks — otherwise it is one block of text.
 Arrows `→` inside ONE step are fine (it is a path within one screen).}

## Expected
{What the system MUST do.}
Basis: {legacy behavior `file:line` | docs `page` | permissions matrix | ticket | team decision} · level: {corroborated | candidate | code-only}

## Actual
{What it does now.}

## Root cause
{Technical localization: file:line, endpoint, DB field, regression commit. Here too — "Scoping: …"
 (where else the same pattern occurs) as one paragraph. Unknown root → one hypothesis sentence.
 Do NOT propose a fix — "how to fix" is the developer's decision, not QA's.}
```

## 3.1 📱 Review draft — mobile format

**This is a DIFFERENT artifact from the tracker body.** The draft in `cfg.project.language` goes to the human for review;
after OK it is mapped into the body per §3 in `cfg.tracker.bug_language`. Do not confuse them — they have different
sections (see the mapping below).

```
BUG-N · `[MOB][FE]` Title — the business consequence in one line
`Severity: … · Priority: … · Module: … · Environment: … · Build: … · Platform: … · Role: …`

What happens
{2–3 sentences: who, what they do, what breaks. No technical detail.}

Why it is a problem
{The consequence for the person or the company: money, compliance, trust, lost data.}

Reproduction
1. {step}
2. {step}
3. {step}

Expected result
{What the system must do.}

Actual result
{What it does. Verbatim what was observed, with fields and values.}

Technical localization
{file:line of the call + file:line of the write · if available — a quote of the specification as the oracle:
 `{docs path}:178`}
```

⚠️ **Steps — one line per step, in the draft too.** A list run into a paragraph ("1. … 2. … 3. …") cannot be read while
reproducing and breaks the numbered list in the tracker. Arrows `→` belong **inside** a step ("More → Request → reason"),
not instead of line breaks.

**Mapping draft → tracker body (§3):**

| Draft (for review) | Tracker body |
|---|---|
| What happens | `## Description` |
| **Why it is a problem** | **woven INTO THE SENTENCES** of Description — there is NO separate section in the ticket (§4) |
| Reproduction | `## Steps to reproduce` |
| Expected result | `## Expected` |
| Actual result | `## Actual` |
| Technical localization | `## Root cause` |

⚠️ **The only real trap of the mapping is "Why it is a problem".** In the draft it is a separate block, because the human
reads it and decides the priority by it. In the ticket there must NOT be a separate section — otherwise §4 is broken. The
consequence moves into a Description sentence; it does not disappear.

**The oracle in "Technical localization".** If the expected behavior is set by documentation — quote its `file:line` next
to the code (e.g. a docs line saying "persistent red banner … cannot be dismissed"). This turns the bug from "in my
opinion it should be different" into "the specification says so" and removes half of the arguments at review.

## 4. ❌ Do NOT add (frequent AI mistakes)
- **Fix proposals / "Fix: …" / "how to fix"** — that is the developer's decision, not QA's. Root cause only LOCALIZES the
  defect (file:line, field, regression), it does NOT prescribe a solution. Exception — a plain regression fact "it used to
  work through X" (diagnosis of origin), without the imperative "replace X with Y".
- **Separate sections** "Why / Business impact" — the consequence goes INTO the Description sentences.
- **A separate "Evidence" section** — evidence (screenshot / state row / API body) is **attached** to the ticket or
  mentioned inline in Root cause; NOT as a section.
- **"Open question"** as a section — the unknown is one sentence in Description / Root cause.
- **Acceptance-criteria matrices** — a report is the story of a user flow, not a list of ACs.
- **A business-first explanation for the PM** — it is in the Phase 6 report, NOT in the ticket (the ticket is for the
  developer, concise and technical).

## 4.1 Comment on verification — exactly one line

When a bug is checked after the fix, the comment in the ticket is **`Verified in dev env`** (or `stage`), and **nothing
more**. No evidence, no commit hashes, no list of steps, no files.

**Why:** the ticket is read by the developer and the PM; they need the fact "verified", not our working trail. Evidence
and run details live in the run journal (`cfg.qa.runs`) and the feature note — they will be found there when really
needed. A comment-sheet in the ticket only hides the status behind text.

⚠️ The rule lives in this template, not only in a run journal: nobody looks into a run journal when filing a ticket.

## 5. Evidence (two-layer, for verified bugs)
UI repro (screenshot / video / flow) **+** state proof (a state row via `cfg.channels.state.tool` / an API body / a
payment-provider event) + env (build/commit, environment). "200 OK + empty body" without a state proof = a false
positive. It goes **as an attachment / inline**, not as a separate section.

---

## 6. Example — WEB ticket body

**Title:** `[FE] Order list — "Status" filter lists order sources instead of statuses`

```
Severity: Major · Priority: Normal · Module: orders · Environment: Dev · Role: Manager

## Description
In the new order list, the filter labeled "Status" is populated with order sources (app / crm) instead of
order statuses (open / completed / cancelled). No status can be selected, so a manager cannot hide
cancelled orders, and picking a value silently filters by source.

## Steps to reproduce
1. Sign in as a manager and open the order list.
2. Open the "Status" filter dropdown.

## Expected
"Status" lists the order statuses (open / completed / cancelled). Picking one shows only orders in that status.
Basis: docs `orders-api/docs/api.md:32` · level: corroborated

## Actual
"Status" contains order sources (app / crm); no status can be chosen, and the list is filtered by source.

## Root cause
OrderFilters/index.tsx:10,21-26 — the "Status" select (label="Status", :59) is built from ORDER_SOURCES
instead of ORDER_STATUSES (constants.ts:12+). The submit hook useOrderFilter.ts:35-39 writes the value into
query.source, not query.status.
```

## 6.1 Example — REVIEW DRAFT per §3.1 (backend finding)

> A sample of the **draft**, not the ticket body. The finding is a backend one, so the meta block has no
> `Build`/`Platform` and the title has no `[MOB]` — for a mobile one both are added (§1, §2).

```
BUG-1 · `[BE]` An order whose every line was cancelled stays "open"
`Severity: Major · Priority: Normal · Module: orders · Environment: Dev · Role: Manager`

What happens
All lines of an order (120 items in total) were cancelled in three steps by the CRM sync, which the application
recorded in the order history. Yet the order status stayed `open`. Neither the list nor the order card shows
that nothing is left to fulfil.

Why it is a problem
A manager sees an open order where every line is already cancelled: an inflated "open orders" count in
reports and a risk of chasing fulfilment for nothing. It will not fix itself — the earlier fix only handles
new events and does not recalculate records that are already broken.

Reproduction
1. Open order {id} (org {id}, dev)
2. Look at the order status
3. Open the line history of the same order

Expected result
Every line is cancelled → status `cancelled`.

Actual result
`status = open` with `items_total = 120` and three line cancellations `source = crm`
of 60 + 40 + 20 = 120 (all from the same day). The order's `updated_at` is that same day.

Technical localization
`crm-sync.controller.ts:193-214` — the status is updated only inside the transaction that inserts
a new cancellation (`if (result.length > 0)`). Records inserted before the earlier fix (which added
`.returning('id')`) skipped this branch; there is no backward pass over existing cancellations in the code.
Related: the earlier ticket — its forward fix is deployed, a backfill was not in its scope.
```

**Why this sample is useful as a reference:**
- "Actual result" contains **numbers and fields**, not "the status is wrong";
- "Technical localization" names both the place of the defect and **the scope boundary of the neighboring ticket** —
  that is, it says outright why this is a separate bug and not a complaint about an already closed one;
- "Why it is a problem" talks about money and reporting, not about a DB field.

⚠️ The state of this draft is **🟠 `UI exists / REST proof`** (checked by requests, not clicks). By the Phase 6 rule such
a bug is **finished through the UI before the ticket is filed** — so it does not go to the tracker in this form.

## 6.2 Example — MOBILE draft `[MOB][FE]`

> A reference for mobile. It shows the main thing weak reports lack: **proof of a channel desync** instead of "in my
> opinion it should be different".

```
BUG-3 · `[MOB][FE]` A mechanic withdraws their own request — the task stays blocked forever
`Severity: Major · Priority: High · Module: requests · Environment: Stage · Build: {app id channel preview git {sha}} · Platform: {Android {ver} emulator} · Role: User`

What happens
A mechanic filed a request, changed their mind, withdrew it. The request disappeared — the task stayed
"Hold Off", although on withdrawal the system knows its previous state.

Why it is a problem
The mechanic blocks themselves with one action: the state gate does not let them file again, and they
have no right to change the state. The only thing left in the menu is "Mark as completed", that is,
marking unfinished work as done. The supervisor sees nothing — the request is withdrawn.

Reproduction
1. Task "In Progress" → More → Request → reason → send
2. Requests → own list → menu → Delete → confirm
3. Go back to the order

Expected result
The task returns to "In Progress".

Actual result
It stayed "Hold Off". Request id 10 → `is_deleted: true`, and it kept
`original_status: "in_progress"`; task id 52 → `hold_off`. The "Request" action is no longer there.

Technical localization
The mobile channel only sets a flag: `graphql/mutations/request.ts:3-9` →
`RequestApi.ts:98-103`. The restore lives in `tasks.js:2188-2198`, and the app does not
call it. Web calls exactly it (`TasksApi.ts:447-449`) — checked: there the task returns.
Scoping: in the old screen only resolved records could be withdrawn
(`ReviewedRequestsTable/index.js:292-299`) — there was nothing to restore; mobile added withdrawing
unreviewed ones while keeping the old channel.
```

**Why this sample is strong:**
- **"Technical localization" proves a desync, not an opinion:** mobile sets a flag through GraphQL, the restore lives in
  REST — and **web calls it while mobile does not**. That removes the argument "maybe it is by design": the same action on
  another platform behaves differently.
- **Scoping explains the origin:** the old screen allowed withdrawing only resolved records, so there was nothing to
  restore; mobile added withdrawing unreviewed ones and inherited the old channel. The reader sees it is not an accidental
  oversight but a consequence of a scope expansion.
- **"Why it is a problem" describes a trap for the person,** not a DB field: the only way out left to the mechanic is to
  mark unfinished work as done. That is what determines severity.
- **"Actual result" contains ids and fields** (`request id 10`, `is_deleted`, `original_status`, `task id 52`), so the
  developer reproduces it without asking back.

⚠️ **What the original lacked — and this is the very check §2 exists for:** the meta block went **without `Build` and
`Platform`**. For a `[MOB]` bug they are mandatory: without them, during verification it is impossible to say on which
build the symptom was caught. Above they are filled in as `{…}` placeholders — in a real ticket they must hold real values.

## 7. Example — MOBILE meta block (only the difference)
```
Severity: Normal · Priority: Normal · Module: orders · Environment: Dev · Build: Android 1.0.0 (13) channel preview git a374b3e · Platform: Android Pixel 7 · Role: User
```
(then the same body Description → Steps → Expected → Actual → Root cause)
