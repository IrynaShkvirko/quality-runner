# Test Case Tags Dictionary

The dictionary of allowed tags for the project's test cases. Path in the project: `cfg.qa.tags`.
Setup copies this template and replaces section "1. Module" with the project's module list (`cfg.qa.modules`); sections
"4. Role", "5. View / Page" and "7. Integration" are filled by the project as its cases need them. The rest is universal.

`scripts/cases/check-tc-tags.py` reads this file: a tag is a backticked kebab-case word at the start of a list item, under one
of the eight numbered `## N. {Category}` headings below. Keep the headings and the list form.

## Purpose

- **Filtering cases** — `grep -l "{integration}" {cfg.qa.test_cases}`
- **Regression sets** — picking cases by tag for a run
- **Coverage analytics** — counting how many negative / edge / permission cases a module has
- **Future automation** — tags become metadata of automated tests

## How to use

- Tags go in the `**Tags:**` field of a case header (format — `_TEST_CASE_TEMPLATE.md`)
- **Mandatory categories** in every case: `Module`, `Test type`, `Behavior`, `Role`
- **Optional**: `View`, `Sub-feature`, `Integration`, `Special markers`
- Tags are taken **only from this file**. If a new one is needed — first add it to the dictionary with a justification,
  then use it
- Case — kebab-case, English
- No synonyms: `permission` (not `permissions`), `positive` (not `happy-path`), `edge-case` (not `edge`)

> The `Type`, `Behavior` and `Role` fields in a case header duplicate the corresponding tags — on purpose (fields for the
> human, tags for grep / automation). A mismatch between a field and a tag is not allowed.

---

## 1. Module — product modules

Filled at setup from `cfg.qa.modules`: every product domain = one tag. Complex domains are decomposed so the filter works
precisely. Group them if it helps reading (e.g. "Operational core", "Money flow", "Master data", "Org & profile",
"Cross-cutting").

- `{module-a}` — {one line: what the module owns}
- `{module-b}` — {…}

> Add a new module only when it appears in `cfg.qa.modules`. A new tag carries a justification: what the module owns, and
> what it must **not be confused with** (a neighbor with the same surface but the opposite intent, or another entity with a
> similar name). A module that exists in the coverage accounting but has no tag leaves the first run's cases nothing to
> be marked with — add the tag together with the module.

> **A capability that cuts across many modules** (translation, a personal dashboard, a pricing rule used by several
> documents) gets its own Module tag when it has its own table, service or permissions and no owning module among the
> existing ones; a View tag (§5) is a sub-domain of ONE module.

> **A second module tag on integration cases — allowed.**
> A case that belongs to module A but breaks through a change in module B carries **both** tags: `A` (whose screen) and
> `B` (where the change comes from). Otherwise, in a regression of module B, this case does not get into the selection —
> exactly where it is needed most. The "Integration" category (§7) does not cover this: it is about external services, not
> about cross-module links inside the product.
> Limit: two module tags — only for cases with `Test type: integration`; for the rest — one.
> Consequence for analytics: such cases are counted in two modules; take this into account when counting "how many cases
> module X has".

---

## 2. Test type — type of testing

- `functional` — **the base set reconstructed from code** (no ticket): full coverage of the feature by anchors (positive +
  negative + permission + edge + integration). **The default** when a set is built from code rather than for a specific
  task or run. The file name is `functional` too (not "smoke").
- `smoke` — a quick critical run, the main happy paths (a subset of functional)
- `regression` — after a bug fix or a change in the module
- `integration` — interaction of two or three modules with each other (without external services)
- `e2e` — a full user flow from the UI to the DB (often with external integrations)
- `exploratory` — a structured-free exploration of a module
- `security` — authorization / permission bypass / OWASP scenarios
- `performance` — response time, lazy loading, heavy lists

> One case = one Test type tag.

---

## 3. Behavior — nature of the case

- `positive` — happy path, an expected successful result
- `negative` — an expected error or refusal of the system (403, 404, race condition, business restriction)
- `edge-case` — boundary conditions (empty data, maximums, non-obvious combinations of states)
- `permission` — checking that an action is allowed / forbidden under a specific role
- `validation` — checking validation of form fields / a request body

> One case = one Behavior tag.
> For validation cases use only `validation` (not `negative`). `negative` — for non-validation refusals of the system
> (permission denied on the API, race conditions, business restrictions like "a task with an active timer cannot be
> deleted").

---

## 4. Role — user role

From `cfg.roles` (and `cfg.truth.permissions_matrix`), one tag per application role, e.g.:
- `super-admin`
- `admin`
- `user`

Special role:
- `public` — unauthenticated access (e.g. a public approval page opened by a token)

> One case = one Role tag. If a case must be run under several roles — these are separate cases (TC-X.Y, TC-X.Y-admin,
> TC-X.Y-user) or a series.

---

## 5. View / Page — pages inside a module

An optional tag. Used **only** when one Module has several different pages with a different functional scope, and it
matters which view is tested.

- `{view}` — {page path or screen} — {what scope it has}; sub-domain of module `{module}`; **why a separate View: what
  none of the existing Views covers, and what it does not duplicate**

Examples of when a View is justified: the full order list (a manager's scope with bulk actions)
vs a person's "my orders for today" (personal scope, no actions on others' tasks); a **process** sub-domain with its own
state-transition track that spans a card tab and several dialogs (a return to vendor, an assign-and-return cycle); a
**hub** whose engine touches many sub-domains (a barcode scanner, label printing) — the View tests the engine and its
integration points, not the features it feeds; a separate document with its own lifecycle (a report: snapshot → edit →
print → delete).

> **Rule Module vs View:** if the entity is a separate domain in `cfg.qa.modules`, it is a **Module**. If it is a page or
> view INSIDE a module with distinct functionality, it is a **View**.
> Module and View are **not used together for the same entity** — either one or the other.

> Extend the View category only when a third page with a third distinguishable scope appears within a module. Do not
> create a View for every page automatically.

---

## 6. Sub-feature — functional zone

Universal actions repeated across modules. Optional, but recommended.

### CRUD + view
- `create`
- `edit`
- `delete`
- `view`
- `list`

### Working with a list
- `search`
- `filter`
- `sort`
- `export`
- `import`

### Assignment / state
- `assign`
- `unassign`
- `status-change`
- `approve`
- `reject`
- `cancel`
- `refund` — a refund on an invoice (full / partial), in-app or synced from the payment provider; a recurring money-flow
  action

### Special interaction
- `drag-and-drop`
- `bulk-action`

### Auth flow
- `login`
- `logout`
- `signup`

### Notifications
- `subscribe`
- `unsubscribe`

> Several sub-feature tags can be combined if a case covers several actions (rarely, because a case should be atomic).

---

## 7. Integration — external integrations

Only those really present in the project. Add one only if a case really checks the integration point. One tag per
external service, kebab-case, named after the service, with one line on what it does in the product, e.g.:

- `{payments-provider}` — subscriptions, payouts, webhooks
- `{sms-provider}` — SMS notifications (an approval link, …)
- `{identity-provider}` — signup verification, login flows
- `{file-storage}` — file upload / attachments
- `{push-provider}` — mobile push notifications
- `{data-layer}` — the data-access layer (`cfg.truth.data_layer`), for cases that check its permissions or subscriptions
  separately from REST

---

## 8. Special markers — practical markers

- `critical-path` — part of the main business flow; a failure blocks the release
- `flaky` — the case is unstable, needs a retry or attention
- `blocked-by-bug-N` — the case fails because of a known bug (`N` = the bug id in the tracker / feature note)
- `automation-candidate` — fits automation well, worth prioritizing
- `api-only` — the case is checked only through the API (no UI)
- `manual-only` — impossible or not worth automating (e.g. a visual check)
- `data-dependent` — needs specific pre-configured test data
- `mobile` — the case belongs to the **mobile app**, not to web.
  **Why:** the mandatory categories (Module / Test type / Behavior / Role) and View do NOT tell platforms apart — a mobile
  scanner case has exactly the same tags as a web one. Without the tag the platform is read only from the file path, so in
  any tag selection the two sets mix. Especially acute for modules covered on both platforms.
  **How to apply:** set it on EVERY case of a mobile set. Web has no tag — the absence of `mobile` means web.
- `tablet` — the case checks **the tablet rendering branch**, not behavior on a big screen in general.
  **Why a separate tag:** an app may have a real tablet branch (a device-type check with width thresholds) that changes the
  product, not only its look: forms laid out in columns, more chips shown, a different header, orientation unlocked — but
  **only** when the device reports itself as a tablet. `layout` does not cover this: there the subject is the geometry of
  one screen, here — another code branch that a selection must be able to address.
  **How to apply:** set it on a case whose subject is exactly this branch (thresholds, rotation, number of columns, tablet
  variants of headers). A case simply run on a tablet does not get the tag — otherwise the selection stops telling the
  subject from the device.
- `layout` — the case checks **the screen layout**, not logic: overlap by the keyboard, safe area / cutouts, going off
  screen, tap target size, behavior when the device geometry changes.
  **Why a separate tag:** this class is not derived from code (one file, different rendering) and **is not proven by an
  ordinary visibility assert**: both the visibility check and the tap can **pass** on an element covered by the
  keyboard. The oracle here is geometric (`cfg.guards.geometry_check`), so these
  cases must be separated from functional ones — they have a different way of proof.
  **Must be accompanied by a screenshot**: numbers from the accessibility tree alone do not prove that the user sees the
  problem.

---

## Rules

1. **Mandatory categories** in every case: `Module`, `Test type`, `Behavior`, `Role`
2. **Optional**: `View`, `Sub-feature`, `Integration`, `Special markers`
3. Format — kebab-case, English, no category prefixes
4. No synonyms — one concept = one tag
5. Module and View are not combined for the same entity (see the rule in §5)
6. Validation cases are tagged `validation` without `negative`
7. **Adding a new tag:**
   - First add it to this file with a short justification
   - Then use it in cases
   - The commit touches both this dictionary and the cases

---

## Tag examples for typical cases

### Example 1 — Smoke positive on order management
```
Tags: orders, smoke, positive, super-admin, all-orders, create, critical-path
```
Creating an order as super admin. Module + Test type + Behavior + Role are mandatory; `all-orders` tells which page of the
module is tested; `create` — sub-feature; `critical-path` — a release blocker.

### Example 2 — Permission check on a public approval page
```
Tags: estimates, smoke, permission, public, view, {sms-provider}
```
Access by a token from an SMS to the approval page. `public` because unauthenticated; the SMS provider because the chain
includes delivering the token by SMS.

### Example 3 — Integration test of a payment webhook
```
Tags: billing, integration, positive, super-admin, {payments-provider}, api-only
```
Checking the handling of an account-updated webhook. `api-only` because the UI is not involved; the integration is named
explicitly.

### Example 4 — Regression edge case on customer delete
```
Tags: customers, regression, edge-case, super-admin, delete, blocked-by-bug-PROJ-123
```
Deleting a customer with linked assets / orders. `blocked-by-bug-PROJ-123` means the current implementation fails; retest
after the fix.

### Example 5 — Smoke positive on a timer on "My orders"
```
Tags: task-timer, smoke, positive, user, my-orders, status-change
```
A user starts a timer on a task from the "My orders" page. Module — `task-timer` (the essence of the case is the timer
flow); View — `my-orders` (this exact page of the orders module is tested).

---

## Maintenance

- **Who adds tags:** QA. Before adding — make sure there is no synonym
- **When to review:**
  - When a new module is added to `cfg.qa.modules`
  - When a new external integration appears in the project
  - When a recurring special marker appears among cases
  - When a new page with a distinct scope appears inside a module (a View candidate)
- **Checking cases against the dictionary:** `python3 scripts/cases/check-tc-tags.py` (skill folder), or by hand:
  ```bash
  # all unique tags from all case files
  grep -rh "^\*\*Tags:\*\*" {cfg.qa.test_cases root} \
    | sed 's/\*\*Tags:\*\*//' | tr ',' '\n' | tr -d ' ' | sort -u
  ```
  Compare with the tags in this file — any tag not from the dictionary is a deviation: either align the case or add the tag
  to the dictionary with a justification
- **Dictionary changes** are committed separately from case changes, with a commit subject like
  `chore(qa): tags dictionary - <what changed>`
