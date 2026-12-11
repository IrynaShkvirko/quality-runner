# Orders — order rename (DEMO-12) — regression

> Version: v1.0
> Type: regression
> Created: 2026-11-07
> Updated: 2026-11-07

> **A test-case file is knowledge (a tool), not a run journal.** Here — the oracle (the expected correct behavior) and
> the coverage map; **the run's verdict goes into the run file** (`cfg.qa.runs`). Summary tables, counters and coverage
> statuses are not written here: they duplicate the accounting.
> The `**Static verdict:**` / `**Live verdict:**` line under a specific case stays here: it is addressed to the human who
> reads exactly this case, and the phase has nowhere else to say "what I did with it".
> Machine-checked: the coverage map (`scripts/check-coverage-map.py`, Phase 3); that a case is closed
> (`scripts/check-tc-verdicts.py`, Phase 5 Step 6.6: `Live verdict`, `Deferred reason` or `Static verdict: ✅`); the
> completeness of `Static verdict` after Phase 4 is checked by `scripts/insert-static-verdicts.py` (Phase 4 Step 4).
> The number of cases is not duplicated anywhere: it is counted from this file (`### TC-`), so it is always true.
> Headings, field labels and markers below are fixed English strings (skill `references/markers.md`); the content is
> written in `cfg.project.language`.

## Links

- Feature note: `qa/feature-notes/orders/DEMO-12.md`
- Permissions matrix: `orders-api/docs/api.md`
- Tags dictionary: `qa/test-cases/_TAGS.md`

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
  screen's language. The trace in the data — the state that remains after the action, in business language; which
  channel reads it is decided by Phase 5. A toast is not a trace: it disappears. The server response is written only
  where it is the subject itself (a permission case on an action with a bypassable client gate)
- "Expected final result" at the end of a case does not duplicate the step expectations
- Permission cases — check against `orders-api/docs/api.md`
- `REQUIRES CLARIFICATION` — for expectations we really do not know, instead of inventing them
- Scope — by PRODUCT OWNERSHIP: the whole `orders-api` repository; the CRM and the work sheet print are other products
  with no code here
- `Notes:` — links to related bugs (feature note §6), REQUIRES CLARIFICATION, context
- Tags are set from the `qa/test-cases/_TAGS.md` dictionary; fields and tags must match
- Seeded data used by every case (`python3 orders-api/src/app.py --reset-only`): North Garage — #1 `Brake service`
  (open), #2 `Oil change` (open), #3 `Fleet inspection` (completed), #4 `Tyre swap` (cancelled), #5 `CRM-1042 Clutch
  job` (open, from the CRM); South Garage — #6 `Brake service` (open). Users: Maria (manager, North), Victor (viewer,
  North), Sam (manager, South). Order numbers are the seed's; Phase 5 confirms them after the reset

---

## Coverage map

> The form is for `scripts/check-coverage-map.py`. Every "Cases" cell — `TC-X[, TC-Y]` (a `### TC-X` heading exists in this
> file) · `excluded: <reason>` · `deferred(YYYY-MM-DD, <reason>)`. Empty — an error.

**Feature type:** CRUD · **Note:** `qa/feature-notes/orders/DEMO-12.md`

### Rules
| Rule | Technique | Cases |
|---|---|---|
| R-REN-01 | permission grid (CRUD completeness) | TC-6.2, TC-6.4 |
| R-REN-01/e1 | permission grid | TC-6.2 |
| R-REN-01/e2 | permission grid | TC-6.4 |
| R-REN-01/e3 | — | excluded: no way to change a role exists in this system (Phase 2: n/a) |
| R-REN-02 | boundary values | TC-2.1, TC-2.2, TC-2.3 |
| R-REN-02/e1 | boundary values | TC-2.1 |
| R-REN-02/e2 | boundary values | TC-2.2 |
| R-REN-02/e3 | equivalence classes + i18n | TC-2.4 |
| R-REN-03 | equivalence classes + boundary values | TC-2.5, TC-2.6, TC-2.7, TC-2.8 |
| R-REN-03/e1 | boundary values | TC-2.5 |
| R-REN-03/e2 | equivalence classes | TC-2.6 |
| R-REN-03/e3 | equivalence classes + i18n | TC-2.7 |
| R-REN-03/e4 | boundary values | TC-2.8 |
| R-REN-04 | equivalence classes | TC-3.1, TC-3.2, TC-3.3, TC-3.4, TC-3.5, TC-1.4 |
| R-REN-04/e1 | equivalence classes | TC-3.1 |
| R-REN-04/e2 | equivalence classes | TC-3.2 |
| R-REN-04/e3 | equivalence classes | TC-1.4 |
| R-REN-04/e4 | equivalence classes | TC-3.3 |
| R-REN-04/e5 | equivalence classes | TC-3.4 |
| R-REN-04/e6 | concurrency | TC-3.5 |
| R-REN-04/e7 | — | excluded: orders cannot be deleted in this system (Phase 2: n/a) |
| R-REN-04/e8 | — | excluded: the clash is checked one name at a time; the number of orders does not change the rule (Phase 2: not tested) |
| R-REN-04/e9 | equivalence classes + i18n | TC-3.7 |
| R-REN-04/e10 | — | excluded: covers R-REN-01 (uniqueness does not depend on the role) |
| R-REN-05 | equivalence classes | TC-3.6, TC-3.7 |
| R-REN-05/e1 | equivalence classes | TC-3.6 |
| R-REN-05/e2 | equivalence classes + i18n | TC-3.7 |
| R-REN-06 | equivalence classes (shop × name) | TC-3.8, TC-3.9, TC-3.10, TC-3.11, TC-3.12 |
| R-REN-06/e1 | equivalence classes | TC-3.8 |
| R-REN-06/e2 | equivalence classes | TC-3.9 |
| R-REN-06/e3 | permission grid | TC-3.8 |
| R-REN-06/e4 | concurrency | TC-3.12 |
| R-REN-06/e5 | boundary values | TC-3.10 |
| R-REN-06/e6 | equivalence classes + i18n | TC-3.11 |
| R-REN-06/e7 | — | excluded: neither shops nor orders can be deleted in this system (Phase 2: n/a) |
| R-REN-06/e8 | — | excluded: the seed has two shops; the rule is per shop and does not depend on their number (Phase 2: not tested) |
| R-REN-07 | decision table | TC-6.1, TC-5.1, TC-5.2 |
| R-REN-07/e1 | decision table | TC-6.1 |
| R-REN-07/e2 | decision table | TC-5.1 |
| R-REN-07/e3 | decision table | TC-5.2 |
| R-REN-08 | decision table | TC-6.1, TC-5.3, TC-5.4 |
| R-REN-08/e1 | decision table | TC-6.1 |
| R-REN-08/e2 | decision table | TC-5.3 |
| R-REN-08/e3 | — | excluded: this system has no way to cancel an order; the status comes only from the seed (Phase 2: n/a) |
| R-REN-09 | equivalence classes | TC-1.2, TC-2.3 |
| R-REN-09/e1 | equivalence classes | TC-1.2 |
| R-REN-09/e2 | boundary values | TC-2.3 |
| R-REN-10 | decision table | TC-7.1, TC-7.2, TC-7.3, TC-7.4, TC-7.5, TC-7.6 |
| R-REN-10/e1 | decision table | TC-7.1 |
| R-REN-10/e2 | decision table | TC-7.2 |
| R-REN-10/e3 | decision table | TC-7.3 |
| R-REN-10/e4 | equivalence classes | TC-7.4 |
| R-REN-10/e5 | decision table | TC-7.5 |
| R-REN-10/e6 | — | excluded: another shop's request never reaches the order, so timing changes nothing (Phase 2: n/a) |
| R-REN-10/e7 | — | excluded: no delete exists in this system (Phase 2: n/a) |
| R-REN-10/e8 | volume | TC-7.6 |
| R-REN-11 | equivalence classes | TC-8.1, TC-8.2, TC-5.4 |
| R-REN-11/e1 | equivalence classes | TC-8.2 |
| R-REN-11/e2 | equivalence classes | TC-5.4 |
| R-REN-12 | equivalence classes + i18n | TC-4.1, TC-4.2, TC-4.3, TC-4.4, TC-4.5, TC-4.6 |
| R-REN-12/e1 | equivalence classes | TC-4.1 |
| R-REN-12/e2 | equivalence classes | TC-4.2 |
| R-REN-12/e3 | equivalence classes + i18n | TC-4.3 |
| R-REN-12/e4 | i18n | TC-4.4, TC-1.1 |
| R-REN-12/e5 | boundary values | TC-4.5 |
| R-REN-12/e6 | equivalence classes | TC-4.6 |
| R-REN-12/e7 | main scenario (other role) | TC-1.5 |
| R-REN-12/e8 | — | excluded: each row is shown on its own; the number of rows does not change the rule (Phase 2: not tested) |
| R-REN-12/e9 | — | excluded: no delete exists in this system (Phase 2: n/a) |
| R-REN-13 | decision table | TC-6.1, TC-6.2, TC-6.3 |
| R-REN-13/e1 | decision table | TC-6.1 |
| R-REN-13/e2 | decision table | TC-6.2 |
| R-REN-13/e3 | equivalence classes | TC-6.3 |
| R-REN-14 | equivalence classes + boundary values | TC-2.9, TC-2.10, TC-2.11 |
| R-REN-14/e1 | boundary values | TC-2.9 |
| R-REN-14/e2 | equivalence classes + i18n | TC-2.10 |
| R-REN-14/e3 | equivalence classes | TC-2.11 |
| R-REN-15 | permission grid | TC-7.7, TC-7.8 |
| R-REN-15/e1 | permission grid | TC-7.7 |
| R-REN-15/e2 | equivalence classes | TC-7.8 |
| R-REN-16 | main scenario (other role, other shop) | TC-1.5, TC-1.6 |
| R-REN-16/e1 | main scenario | TC-1.5 |
| R-REN-16/e2 | permission grid | TC-1.6 |
| R-REN-16/e3 | main scenario | TC-1.5 |
| R-REN-17 | main / alternative scenario | TC-1.1, TC-1.3 |
| R-REN-17/e1 | main scenario | TC-1.1 |
| R-REN-17/e2 | alternative scenario | TC-1.3 |

### Human tasks
| Task (who · what · why) | Scenario | Cases |
|---|---|---|
| Manager · renames an order to a clearer name · so the team finds the job in the list | main | TC-1.1 |
| Manager · fixes a typo in a completed order's name · before the invoice and the work sheet | alternative | TC-1.2 |
| Manager · changes their mind in the rename dialog · nothing should change | alternative | TC-1.3 |
| Manager · opens Rename and confirms without editing · nothing should change | alternative | TC-1.4 |
| Manager · types a name that is too long, empty or already taken · the system refuses and says why | error | TC-2.2, TC-2.5, TC-3.1 |
| Manager · looks for Rename on a CRM or cancelled order · the order must keep its name | error | TC-6.1 |
| Viewer (front desk) · looks up a renamed order · to answer a customer | main | TC-1.5 |
| Viewer (front desk) · uses the order list · without changing anything | main | TC-6.2 |
| Manager of another shop · names their own orders · without depending on or learning another shop's names | main | TC-3.8, TC-1.6 |
| Integration: the renamed name → the order list and the single-order answer of every user of the shop | main | TC-1.1, TC-1.5 |
| Integration: the renamed name → the CRM | — | excluded: no CRM sync code in this system (Phase 1 scope; another product) |
| Integration: the renamed name → the printed work sheet | — | excluded: no print code in this system (Phase 1 scope) |

### Anchors
| Anchor | Element | Cases |
|---|---|---|
| A1 | `PATCH /api/orders/{order_id}` | TC-1.1 |
| A1 | `GET /api/orders` (the list shows the result) | TC-1.5 |
| A1 | `GET /api/orders/{order_id}` (the single order shows the result) | TC-1.1 |
| A1 | `GET /api/me` (sign-in shows the role) | TC-6.2 |
| A1 | lookup of the order by number and the caller's shop | TC-7.1 |
| A1 | the update of the name and the rename record | TC-8.1 |
| A1 | re-read of the order after the update | TC-1.1 |
| A1 | webhooks / schedulers / queues | excluded: none exist in this system |
| A2 | status `open` — rename allowed | TC-1.1 |
| A2 | status `completed` — rename allowed | TC-1.2 |
| A2 | status `cancelled` — rename refused | TC-5.3 |
| A2 | source `app` — rename allowed | TC-1.1 |
| A2 | source `crm` — rename refused | TC-5.1 |
| A2 | rename record empty → set → overwritten | TC-8.1, TC-8.2 |
| A3 | body field `name` — trimmed, 1–25 characters | TC-2.1, TC-2.2, TC-2.5, TC-2.9 |
| A3 | body field `name` of a non-text type / a body that is not an object | excluded: no screen path (the dialog always sends text) — security backlog, Phase 2 |
| A3 | `orders.id` (number in the address) | TC-7.4 |
| A3 | `orders.org_id` | TC-7.1 |
| A3 | `orders.name` NOT NULL + unique per shop ignoring case | TC-3.1, TC-3.6 |
| A3 | `orders.status` | TC-5.3 |
| A3 | `orders.source` | TC-5.1 |
| A3 | `orders.created_at` (unchanged by a rename) | TC-8.1 |
| A3 | `orders.renamed_at` | TC-8.1 |
| A3 | `orders.renamed_by` | TC-8.1 |
| A3 | `users.role` | TC-6.4 |
| A3 | `users.org_id` | TC-7.1 |
| A3 | `users.token` | TC-7.7 |
| A4 | manager × rename own-shop order | TC-1.1 |
| A4 | viewer × rename own-shop order — server | TC-6.4 |
| A4 | viewer × rename own-shop order — page | TC-6.2 |
| A4 | any role × rename another shop's order | TC-7.1 |
| A4 | no token / unknown token × any request | TC-7.7, TC-7.8 |
| A4 | any role × list / view — own shop only | TC-1.6 |
| A5 | writes the name and the rename record | TC-8.1 |
| A5 | reads the order's shop, source and status as gates | TC-5.1, TC-5.3 |
| A5 | reads the caller (id, shop) | TC-7.7 |
| A5 | `renamed_by` → the user | TC-8.1 |
| A5 | the renamed name → the order list | TC-1.5 |
| A5 | the renamed name → the CRM | excluded: no CRM sync code in this system |
| A5 | the renamed name → the work sheet print | excluded: no print code in this system |
| A6 | token field + **Sign in** | TC-6.1 |
| A6 | **Rename** button on an order row | TC-6.1 |
| A6 | dialog "New name (up to 25 characters)" — OK / Cancel | TC-1.1, TC-1.3 |
| A6 | message line under the table ("Saved" or the reason) | TC-1.1, TC-2.2 |
| A6 | Name cell of the orders table | TC-4.1 |

### Boundary values
| Field | Boundary | At boundary | Beyond boundary | Cases |
|---|---|---|---|---|
| Order name (after trimming) | ≤25 characters | 25 | 26 | TC-2.1, TC-2.2 |
| Order name (after trimming) | ≥1 character | 1 (`X`) | 0 (erased) | TC-2.8, TC-2.5 |

### Decision tables
#### R-REN-13 — The page offers Rename
| Condition | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Signed in as a manager | T | T | T | T | F |
| Order imported from the CRM | F | F | F | T | — |
| Order cancelled | F (open) | F (completed) | T | F | — |
| **Action** | Rename shown | Rename shown | no Rename | no Rename | no Rename on any row |
| **Case** | TC-6.1 | TC-6.1 | TC-6.1 | TC-6.1 | TC-6.2 |

#### R-REN-10 — Which answer a rename request gets (server order of checks)
| Condition | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| Name 1–25 characters after trimming | F | T | T | T | T | T |
| Order exists in the caller's shop | — | F | T | T | T | T |
| Order imported from the CRM | — | — | T | F | F | F |
| Order cancelled | — | — | — | T | F | F |
| Name free in the shop | — | — | — | — | F | T |
| **Action** | refused: name must be 1–25 characters | "order not found" | refused: CRM orders are read-only | refused: cancelled | refused: name taken | renamed |
| **Case** | TC-7.3, TC-5.2 | TC-7.1, TC-7.2 | TC-5.1 | TC-5.3 | TC-3.1 | TC-1.1 |

### Permission sweep
> A row — a protected action (each of its instances separately), columns — the permission flags of the role model (here
> the role itself and the shop), in a cell — the gate condition from the code.

| Action | manager | viewer | another shop | Cases |
|---|---|---|---|---|
| Rename — button on the page | shown when not CRM and not cancelled (client) | hidden (client) | never listed (server filter on the list) | TC-6.1, TC-6.2 |
| Rename — request to the server | allowed (no role check) | **allowed — no role check on the server** (docs: refused) | "order not found" (server) | TC-1.1, TC-6.4, TC-7.1 |
| See the order list | own shop (server) | own shop (server) | not visible (server) | TC-1.5, TC-1.6 |
| See one order | own shop (server) | own shop (server) | "order not found" (server) | TC-7.1 |

### Transitions
not applicable

---

## Cases

### TC-1.1 Manager renames an open order to a clearer name

**Priority:** Critical
**Severity:** critical
**Type:** smoke
**Behavior:** positive
**Role:** manager

**Tags:** orders, smoke, positive, manager, edit, critical-path

**Preconditions:**
- The database holds the seed: North Garage — `Brake service` (open), `Oil change` (open), `Fleet inspection` (completed), `Tyre swap` (cancelled), `CRM-1042 Clutch job` (open, from the CRM); South Garage — `Brake service` (open); no order has been renamed yet
- Maria (maria.manager@north.test, manager, North Garage) is signed in on the Orders page; the line next to **Sign in** shows "maria.manager@north.test (manager)"

**Steps:**
1. In the orders table find the row `Brake service` (status open, source app) and click **Rename**
   - the browser dialog "New name (up to 25 characters)" opens with "Brake service" already filled in
2. Replace the text with `Brake service — Van 7` (with the long dash) and click **OK**
   - the line under the table shows "Saved"
   - the table reloads: the same row (same number in the # column) shows "Brake service — Van 7", status open, source app
   - the row still has the **Rename** button
3. Reload the browser page and sign in again as Maria (a reload signs out)
   - the row shows "Brake service — Van 7"; no North row shows "Brake service"

**Expected final result:**
- Trace in the data: the North order with the same number is stored with the name "Brake service — Van 7", still open and from the app; its rename record names Maria and the time of this rename; the other four North orders keep their names
- What other roles see: Victor (viewer, North) sees the new name in his list (TC-1.5); Sam (South) still sees South's own "Brake service" and nothing of North's change (TC-1.6)

**Notes:** The ticket's own example. The name is 21 characters; "—" is one character, so the 25 limit is not in play here (boundaries — TC-2.1, TC-2.2). The rename dialog is the browser's native dialog: there is no browser tool in this project, so the UI steps are run by a human; the trace is read by Phase 5 through its own channel.


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: The code shows the whole path. The dialog is prefilled with the current name (`orders-api/src/static/app.js:36`). "Brake service — Van 7" is 21 symbols, so it passes the 1–25 check (`orders-api/src/routes_rename.py:13-14`). The order is North's own, open and from the app, so it passes the CRM and cancelled checks (`:17-24`). No other North order has this name, so the unique index does not fire (`orders-api/migrations/002_order_rename/up.sql:4`). The update writes the name, the time (UTC) and Maria's user id (1) and nothing else (`:27`). The page then shows "Saved" and reloads the list (`app.js:39-40`). The row keeps Rename because it is still open and from the app (`app.js:15`). The name has no HTML-special characters, so the cell built with `innerHTML` shows it as typed (`app.js:24`). What the code cannot settle: the native dialog, what the page actually shows, and keeping the name across a reload with a fresh sign-in on the real server and database.
  • Action: A human runs the UI steps 1–3. Phase 5 reads the stored row (name, status open, source app, renamed_by = 1, renamed_at about now in UTC) and checks that the other four North orders are unchanged.

---

### TC-1.2 Manager fixes a typo in a completed order's name

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** positive
**Role:** manager

**Tags:** orders, regression, positive, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Find the row `Fleet inspection` (status completed, source app)
   - the row has the **Rename** button
2. Click **Rename**, replace the text with `Fleet inspection — Van 7` and click **OK**
   - the line under the table shows "Saved"
   - the same row shows "Fleet inspection — Van 7", status still completed
3. Reload the page and sign in again as Maria
   - the row still shows "Fleet inspection — Van 7", completed

**Expected final result:**
- Trace in the data: the order is stored with the name "Fleet inspection — Van 7" and the status completed (a rename does not change the status); its rename record names Maria
- What other roles see: Victor (viewer, North) sees the new name

**Notes:** PM comment in the ticket: completed orders may still get a typo fix. Name — 24 characters.


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: A completed order gets the Rename button, because the page hides it only for cancelled or CRM orders (`orders-api/src/static/app.js:15`). The server blocks only cancelled and CRM orders, so completed passes (`orders-api/src/routes_rename.py:21-24`). "Fleet inspection — Van 7" is 24 symbols (`:14`). The update does not touch the status column (`:27`). What stays open: the page render and the reload with a fresh sign-in on the real server.
  • Action: A human runs the UI steps. Phase 5 checks the stored name, status = completed and renamed_by = 1, and that Victor's list shows the new name.

---

### TC-1.3 Manager presses Cancel in the rename dialog

**Priority:** Medium
**Severity:** minor
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page; the message line under the table is empty

**Steps:**
1. Click **Rename** on the row `Oil change`
   - the dialog "New name (up to 25 characters)" opens with "Oil change" filled in
2. Type `Oil change — Van 2` into the dialog, then click **Cancel**
   - the dialog closes
   - the message line stays empty (no "Saved", no error)
   - the row still shows "Oil change"

**Expected final result:**
- Trace in the data: the order keeps the name "Oil change" and has no rename record (nobody, no time)

**Notes:** The page sends nothing when the dialog returns no value (`orders-api/src/static/app.js:37`).


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: When the dialog returns nothing (null), the page stops before sending anything. It does not touch the message line and does not reload the list (`orders-api/src/static/app.js:36-37`). So the data cannot change. Whether the browser's Cancel button really returns null and not an empty text is browser behaviour. If it returned empty text, the page would send an empty name and show "name must be 1-25 characters" (`orders-api/src/routes_rename.py:14-15`).
  • Action: A human presses Cancel and confirms that the message line stays empty. Phase 5 confirms that order 2 still has the name "Oil change" and renamed_at / renamed_by are empty.

---

### TC-1.4 Manager confirms the rename dialog without changing the name

**Priority:** Medium
**Severity:** minor
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on the row `Oil change` and, without editing the prefilled "Oil change", click **OK**
   - the order is not refused: it does not clash with its own name
   - the row still shows "Oil change"
   - the message line shows: REQUIRES CLARIFICATION — today "Saved" (decision list item 3: is an unchanged OK a rename?)

**Expected final result:**
- Trace in the data: the order keeps the name "Oil change"
- Rename record: REQUIRES CLARIFICATION (decision list item 3) — today, by the code, the order records Maria and the time of this click as its last renamer although nothing changed; the case records what happens

**Notes:** BUG-3 (feature note §6). Code: the dialog is prefilled with the current name (`orders-api/src/static/app.js:36`) and the server writes the record without checking the name changed (`orders-api/src/routes_rename.py:27`).


**Static verdict:** 🔴 Code shows a bug — BUG-3 (inherited from P3)
  • Why: the dialog opens with the current name already typed in, and OK sends it back unchanged; the server does not compare it with the stored name, so it saves it, writes Maria and the current time as the last renamer and answers success — the page shows "Saved". The order does not clash with its own name, because the same-name check skips the row being updated. Mechanism: prefilled prompt sent as is (`orders-api/src/static/app.js:36-38`) → unconditional `UPDATE … renamed_at = datetime('now'), renamed_by = ?` (`orders-api/src/routes_rename.py:27`) → 200 → "Saved" (`orders-api/src/static/app.js:39`). Matches the Phase 3 wording.
  • Action: run it live: confirm "Saved", then read the order's rename record through the data channel before and after the click (it must change from empty to Maria + time). Whether this is a bug waits for the PM (decision list item 3).

---

### TC-1.5 A viewer of the same shop sees the new name

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** positive
**Role:** viewer

**Tags:** orders, regression, positive, viewer, list

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Victor (viewer, North Garage) is signed in on the Orders page in one browser window; the list shows "Oil change"
- Maria (manager, North Garage) is signed in in a second browser window

**Steps:**
1. As Maria: rename `Oil change` to `Oil change — Van 2` (Rename → type → OK)
   - Maria sees "Saved" and the new name
2. As Victor: without signing out, reload the page and sign in again with his token
   - Victor's list shows "Oil change — Van 2" in the row with the same number
   - no row shows "Oil change"
   - no row offers Rename

**Expected final result:**
- Trace in the data: one North order named "Oil change — Van 2"; the four other North orders unchanged
- What other roles see: the viewer sees exactly the name the manager saved

**Notes:** R-REN-16; the list reads the stored name of the caller's shop (`orders-api/src/routes_orders.py:14-17`). Victor's list does not refresh by itself: the reload is the step.


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: Maria's rename follows the same path as TC-1.1 ("Oil change — Van 2" is 18 symbols, `orders-api/src/routes_rename.py:13-29`). Victor's list returns all orders of his shop with their stored names (`orders-api/src/routes_orders.py:14-17`). He gets no Rename button, because the button needs the role manager (`orders-api/src/static/app.js:15`). What stays open: two browser windows, the render and the fresh sign-in on the real server.
  • Action: A human runs both windows. Phase 5 checks that exactly one North order is named "Oil change — Van 2" and that the other four are unchanged.

---

### TC-1.6 Another shop does not see the rename

**Priority:** Critical
**Severity:** critical
**Type:** regression
**Behavior:** permission
**Role:** manager

**Tags:** orders, regression, permission, manager, list

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in in one browser window; Sam (manager, South Garage) in another

**Steps:**
1. As Maria: rename North's `Brake service` to `Brake service — Van 7`
   - Maria sees "Saved" and the new name
2. As Sam: reload the page and sign in again
   - Sam's list has exactly one row: South's own "Brake service" (open, app), with Rename
   - nothing of North's orders or of the new name appears

**Expected final result:**
- Trace in the data: South's order keeps "Brake service" and has no rename record; North's order is "Brake service — Van 7"
- What other roles see: users of another shop see none of North's orders before or after the rename

**Notes:** R-REN-16 Edge #2; lists filter by the caller's shop (`orders-api/src/routes_orders.py:16`).


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: Every list is filtered by the caller's shop (`orders-api/src/routes_orders.py:16`), so Sam gets only South's single seeded order (`orders-api/src/db.py:20`). That order is open and from the app, so Sam, as a manager, sees Rename on it (`orders-api/src/static/app.js:15`). The rename looks up the order within Maria's shop and updates only that one row by its id (`orders-api/src/routes_rename.py:17-18,27`), so South's order 6 is never touched. The unique index is per shop (`orders-api/migrations/002_order_rename/up.sql:4`). What stays open: the render in two windows and the sign-in on the real server.
  • Action: A human runs both windows. Phase 5 checks that order 6 is still "Brake service" with empty renamed_at / renamed_by, and that order 1 is "Brake service — Van 7".

---

### TC-2.1 A 25-character name is accepted

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** validation
**Role:** manager

**Tags:** orders, regression, validation, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Oil change`, replace the text with `Oil change - Van 1 Diesel` (25 characters, plain hyphen) and click **OK**
   - the message line shows "Saved"
   - the row shows "Oil change - Van 1 Diesel" in full, nothing cut off

**Expected final result:**
- Trace in the data: the order is stored with all 25 characters "Oil change - Van 1 Diesel"

**Notes:** Boundary pair with TC-2.2 (25 accepted / 26 refused). Only plain Latin characters, so the count does not depend on decision list item 2.


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: "Oil change - Van 1 Diesel" is plain Latin text of exactly 25 symbols (10+3+5+1+6). The check refuses only more than 25, so the name passes (`orders-api/src/routes_rename.py:7,14`). It is stored in full (`:27`), and the cell shows it in full (`orders-api/src/static/app.js:24`; the text has no HTML-special characters). What stays open: the render and the real server.
  • Action: A human runs the step. Phase 5 checks that the stored name is the 25 characters "Oil change - Van 1 Diesel".

---

### TC-2.2 A 26-character name is refused

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** validation
**Role:** manager

**Tags:** orders, regression, validation, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Oil change`, replace the text with `Oil change - Van 12 Diesel` (26 characters) and click **OK**
   - the message line shows "name must be 1-25 characters"
   - the list reloads and the row still shows "Oil change"

**Expected final result:**
- Trace in the data: the order keeps "Oil change" and has no rename record

**Notes:** The page does not check the length itself; the refusal comes from the server (`orders-api/src/routes_rename.py:14-15`).


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: "Oil change - Van 12 Diesel" is 26 plain symbols. The length check fails before any lookup or write and answers 400 "name must be 1-25 characters" (`orders-api/src/routes_rename.py:14-15`). The page does not check the length itself; it shows the server's text and reloads the list (`orders-api/src/static/app.js:38-40`). Nothing is written. What stays open: the message and the list on the screen.
  • Action: A human runs the step and checks the message line. Phase 5 checks that order 2 is still "Oil change" with no rename record.

---

### TC-2.3 A 26-character name for a completed order is refused

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** validation
**Role:** manager

**Tags:** orders, regression, validation, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Fleet inspection` (completed), replace the text with `Fleet inspection - Van 123` (26 characters) and click **OK**
   - the message line shows "name must be 1-25 characters"
   - the row still shows "Fleet inspection", status completed

**Expected final result:**
- Trace in the data: the order keeps "Fleet inspection", status completed, no rename record


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: "Fleet inspection - Van 123" is 26 plain symbols (16+3+7). The length check refuses it before the order's status is read (`orders-api/src/routes_rename.py:14-15`), so a completed order gets the same 400. The update never runs (`:27`). What stays open: the message line and the row on the screen.
  • Action: A human runs the step. Phase 5 checks that order 3 is still "Fleet inspection", status completed, with no rename record.

---

### TC-2.4 A name with accents or an emoji that looks 25 characters long

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Rename `Oil change` to `Ölwechsel Van 7 Diesel 12` — 25 characters on the screen, "Ö" typed as one letter
   - the result is recorded: today expected "Saved" (25 symbols)
2. Rename `Brake service` to the same-looking `Ölwechsel Van 7 Diesel 21`, but with "Ö" pasted as "O" followed by a separate combining diaeresis mark (looks 25, is 26 symbols)
   - REQUIRES CLARIFICATION (decision list item 2): what the 25 counts; today, by the code, "name must be 1-25 characters"
3. Rename `Fleet inspection` to `Oil change Van 7 🚐 Diesel` (25 characters on the screen, the van emoji is one of them)
   - the result is recorded: today expected "Saved"

**Expected final result:**
- Trace in the data: every accepted name is stored exactly as typed; every refused one leaves the order's old name and no rename record
- The case records what happens until the PM answers item 2; no bug verdict is given on it

**Notes:** The decomposed accent in step 2 is hard to type by hand; Phase 5 may send the same name through another channel. Code counts stored symbols (`len()` on code points, `orders-api/src/routes_rename.py:14`) — read from code, not observed (decision list 🧪).


**Static verdict:** 🔵 Must be run live
  • Why: The result depends on how the server counts Unicode. The count is Python `len()` on code points (`orders-api/src/routes_rename.py:14`). There is no cheatsheet for this boundary, and the browser dialog may also normalize what is typed or pasted. By the code: step 1 with a one-symbol "Ö" is 25 → "Saved". Step 2 with "O" plus a separate accent mark is 26 → "name must be 1-25 characters". Step 3 is 25, because the van emoji is a single code point → "Saved". These predictions come from reading the code, not from a run.
  • Action: Run all three names. Send step 2 through curl with an explicit `Ö` so the browser cannot normalize it. Record each answer and the stored name, and compare with the predicted 25 / 26 / 25.

---

### TC-2.5 An erased name is refused

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** validation
**Role:** manager

**Tags:** orders, regression, validation, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Oil change`, delete all the text in the dialog and click **OK**
   - the message line shows "name must be 1-25 characters"
   - the row still shows "Oil change"

**Expected final result:**
- Trace in the data: the order keeps "Oil change" and has no rename record

**Notes:** Boundary pair with TC-2.8 (1 accepted / 0 refused). The page sends the empty text as typed; the server refuses it (`orders-api/src/routes_rename.py:13-15`). "Empty name refused = design" — gate P2.


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: An emptied dialog returns empty text, which is not null, so the page sends it (`orders-api/src/static/app.js:37-38`). The server reduces it to an empty name and answers 400 "name must be 1-25 characters" (`orders-api/src/routes_rename.py:13-15`). No write happens. What stays open: the dialog returning empty text, and the message on the screen.
  • Action: A human runs the step. Phase 5 checks that order 2 is unchanged and has no rename record.

---

### TC-2.6 A name of only spaces is refused

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** validation
**Role:** manager

**Tags:** orders, regression, validation, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Oil change`, replace the text with five spaces and click **OK**
   - the message line shows "name must be 1-25 characters"
   - the row still shows "Oil change"

**Expected final result:**
- Trace in the data: the order keeps "Oil change" and has no rename record


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: Five plain spaces are removed by the trim. The empty result gets 400 "name must be 1-25 characters" (`orders-api/src/routes_rename.py:13-15`). Plain spaces involve no Unicode question. What stays open: the message on the screen.
  • Action: A human runs the step. Phase 5 checks that order 2 is unchanged and has no rename record.

---

### TC-2.7 A name of only a tab and a non-breaking space is refused

**Priority:** Low
**Severity:** minor
**Type:** regression
**Behavior:** validation
**Role:** manager

**Tags:** orders, regression, validation, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page
- A text with only a tab and a non-breaking space is ready to paste (copied from a text editor)

**Steps:**
1. Click **Rename** on `Oil change`, replace the text with the pasted tab + non-breaking space and click **OK**
   - the message line shows "name must be 1-25 characters"
   - the row still shows "Oil change"

**Expected final result:**
- Trace in the data: the order keeps "Oil change" and has no rename record; no name made of invisible characters is stored

**Notes:** A browser's dialog may drop a pasted tab; then Phase 5 sends the same text through another channel. The server removes all kinds of spacing at both ends (`orders-api/src/routes_rename.py:13`).


**Static verdict:** 🔵 Must be run live
  • Why: The verdict rests on Python's trim over Unicode. `str.strip()` is expected to remove both a tab and a non-breaking space, which would leave an empty name and give 400 (`orders-api/src/routes_rename.py:13-15`). There is no cheatsheet for this boundary, and the browser dialog may drop or change the pasted tab before sending.
  • Action: Try it in the UI. Also send `{"name":"\t "}` through curl with Maria's token and expect 400 "name must be 1-25 characters". Check that order 2 is unchanged.

---

### TC-2.8 A one-letter name is accepted

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** validation
**Role:** manager

**Tags:** orders, regression, validation, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Oil change`, replace the text with `X` and click **OK**
   - the message line shows "Saved"
   - the row shows "X"

**Expected final result:**
- Trace in the data: the order is stored with the one-letter name "X"


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: "X" is 1 symbol, so it passes the 1–25 check (`orders-api/src/routes_rename.py:14`). No North order is named "x" in any letter case, so the unique index does not fire (`orders-api/migrations/002_order_rename/up.sql:4`). The name is stored and the page shows "Saved" (`orders-api/src/static/app.js:39`). What stays open: the render and the real server.
  • Action: A human runs the step. Phase 5 checks that the stored name is "X".

---

### TC-2.9 Spaces around a 25-character name are removed

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** validation
**Role:** manager

**Tags:** orders, regression, validation, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Oil change`, replace the text with three spaces + `Oil change - Van 1 Diesel` + three spaces (31 typed, 25 without the spaces) and click **OK**
   - the message line shows "Saved", not a length refusal
   - the row shows "Oil change - Van 1 Diesel"
2. Click **Rename** on the same row
   - the dialog is prefilled with "Oil change - Van 1 Diesel" — no spaces before or after

**Expected final result:**
- Trace in the data: the order is stored with exactly the 25 characters "Oil change - Van 1 Diesel", no spaces at either end


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: The plain spaces at both ends are trimmed before the length check, so 31 typed symbols become 25 and pass (`orders-api/src/routes_rename.py:13-14`). The trimmed text is what is stored (`:27`). After saving, the page reloads the list and builds new Rename buttons from the stored name (`orders-api/src/static/app.js:28,40`). So the second dialog is prefilled without the spaces (`app.js:36`). What stays open: whether the dialog keeps the typed leading spaces, the render, and the real server.
  • Action: A human runs steps 1–2. Phase 5 checks that the stored name is exactly the 25 characters, with no space at either end.

---

### TC-2.10 A non-breaking space at the end of a pasted name is removed

**Priority:** Low
**Severity:** minor
**Type:** regression
**Behavior:** validation
**Role:** manager

**Tags:** orders, regression, validation, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page
- The text `Van 7 service` followed by one non-breaking space is ready to paste (copied from a document)

**Steps:**
1. Click **Rename** on `Oil change`, paste the copied text and click **OK**
   - the message line shows "Saved"
   - the row shows "Van 7 service"

**Expected final result:**
- Trace in the data: the order is stored as the 13 characters "Van 7 service", without the trailing non-breaking space


**Static verdict:** 🔵 Must be run live
  • Why: The verdict rests on Python's trim removing a trailing non-breaking space (`orders-api/src/routes_rename.py:13`). That is a Unicode boundary with no cheatsheet. Pasting into the native dialog may also turn the non-breaking space into a plain one. By the code the result is the same either way: 13 characters stored and "Saved".
  • Action: Paste the text in the UI. Also send `{"name":"Van 7 service "}` through curl. Check that the stored name is 13 characters with no trailing character.

---

### TC-2.11 Double spaces in the middle of a name are kept

**Priority:** Low
**Severity:** minor
**Type:** regression
**Behavior:** validation
**Role:** manager

**Tags:** orders, regression, validation, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Oil change`, replace the text with `Oil  change — Van 2` (two spaces between "Oil" and "change") and click **OK**
   - the message line shows "Saved"
   - the Name cell: REQUIRES CLARIFICATION (decision list item 1) — today the browser shows one visible space, because a table cell collapses repeated spaces
2. Click **Rename** on the same row
   - the dialog is prefilled with the two spaces kept

**Expected final result:**
- Trace in the data: the order is stored as "Oil  change — Van 2" with both middle spaces

**Notes:** Found while writing this case: the list cannot show a double space, so "Oil  change" and "Oil change" look identical on the screen while the same-name check treats them as different — this feeds decision list item 1 (TC-3.7).


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: The trim removes only the ends, so both middle spaces are kept. The name is 19 symbols and is stored as typed (`orders-api/src/routes_rename.py:13-14,27`). The second dialog is prefilled from the stored name, with both spaces (`orders-api/src/static/app.js:36`). The table cell collapses the double space, because the page has no style that keeps spaces (`orders-api/src/static/index.html:4`, `app.js:24`). That is what the case records. What stays open: how the browser draws the cell and the dialog.
  • Action: A human runs steps 1–2. Phase 5 checks in the data that the stored name has two spaces between "Oil" and "change".

---

### TC-3.1 The name of another order of the same shop is refused

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** negative
**Role:** manager

**Tags:** orders, regression, negative, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Oil change`, replace the text with `Brake service` and click **OK**
   - the message line shows "another order in your organization already has this name"
   - the list reloads: `Oil change` and `Brake service` are both unchanged

**Expected final result:**
- Trace in the data: North still has exactly one order named "Brake service"; "Oil change" keeps its name and has no rename record


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: The server trims the name, finds the order in North, then tries the update. The shop's "one name, any letter case" rule is a database index on (shop, lowercased name), so "Brake service" clashes with the existing "brake service". The clash error becomes the message "another order in your organization already has this name", and the page shows that text and reloads the list. All names here are plain ASCII, so lowercasing is not in doubt. The refusal still depends on the database's clash error reaching that handler, which is on the boundary list with no cheatsheet. (orders-api/migrations/002_order_rename/up.sql:4, orders-api/src/routes_rename.py:26-31, orders-api/src/static/app.js:39-40)
  • Action: Run it live once and check that the answer is 409 with exactly that message and that "Oil change" has no rename record (renamed_at/renamed_by empty, via query.py). The list rendering does not need a separate check.

---

### TC-3.2 A taken name with spaces around it is refused

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** negative
**Role:** manager

**Tags:** orders, regression, negative, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Oil change`, replace the text with `  Brake service  ` (two spaces before and after) and click **OK**
   - the message line shows "another order in your organization already has this name"
   - the row still shows "Oil change"

**Expected final result:**
- Trace in the data: North still has one "Brake service"; "Oil change" unchanged, no rename record


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: The server strips the spaces around the name before any check, so "  Brake service  " becomes "Brake service" and clashes with the existing name exactly as in TC-3.1. Stripping ASCII spaces is not in doubt. The refusal relies on the same database clash-to-message mapping. (orders-api/src/routes_rename.py:13, :26-31; orders-api/migrations/002_order_rename/up.sql:4)
  • Action: Send the request live and confirm the 409 and its message. Check in the data that "Oil change" is unchanged and has no rename record.

---

### TC-3.3 The name of a cancelled order or a CRM order

**Priority:** High
**Severity:** normal
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit

**Preconditions:**
- The database holds the seed (see Principles): North has the cancelled `Tyre swap` and the CRM order `CRM-1042 Clutch job`
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Oil change`, replace the text with `Tyre swap` and click **OK**
   - REQUIRES CLARIFICATION (decision list item 4) — today, by the code, "another order in your organization already has this name"
2. Click **Rename** on `Oil change`, replace the text with `CRM-1042 Clutch job` and click **OK**
   - REQUIRES CLARIFICATION (decision list item 4) — today "another order in your organization already has this name"

**Expected final result:**
- Trace in the data: the case records whether "Oil change" got either name; the cancelled and the CRM orders keep their names in every outcome
- No bug verdict until the PM answers item 4


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: The uniqueness index covers every order of the shop, whatever its status or source. The cancelled "Tyre swap" and the CRM order "CRM-1042 Clutch job" therefore still hold their names, and the code predicts that both renames are refused with "another order in your organization already has this name". The rename code checks the status and source of the order being renamed, never of the order that holds the name. Whether that refusal is right is open (decision list item 4), so the case only records what happens. (orders-api/migrations/002_order_rename/up.sql:4, orders-api/src/routes_rename.py:21-31)
  • Action: Run both steps live and record the actual answers, expected today to be 409 with the clash message both times. Confirm in the data that "Tyre swap" and the CRM order keep their names. Give no bug verdict until the PM answers item 4.

---

### TC-3.4 A name freed by a rename can be taken again

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** positive
**Role:** manager

**Tags:** orders, regression, positive, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no North order is named "Oil service"
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Rename `Oil change` to `Oil service`
   - "Saved"; the row shows "Oil service"
2. Rename `Brake service` to `Oil change`
   - "Saved"; the row shows "Oil change"

**Expected final result:**
- Trace in the data: North has "Oil service" (the former "Oil change") and "Oil change" (the former "Brake service"), each name exactly once


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: The first rename commits, which removes "oil change" from North's name index and adds "oil service". The second rename then puts "oil change" on the other order with nothing to clash with. Both answers are 200, the page shows "Saved" and the reloaded list shows the new names (rendering read; plain ASCII text in the cell). No boundary values are involved, and the success path does not depend on how the clash error is handled. (orders-api/src/routes_rename.py:26-33, orders-api/migrations/002_order_rename/up.sql:4, orders-api/src/static/app.js:24, :39-40) Lowered from pass by the main agent for one threshold across the set: the steps go through the browser's own dialog (an unopened component) and the running server is not proven to be this code — the same reasons TC-2.1 (the same 25-character name) is partial.
  • Action: The code part (stored result, shop isolation, no clash) is decided; live — one quick UI pass of the steps and a data check of the stored names with query.py.

---

### TC-3.5 Two renames to the same name at the same moment

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no North order is named "Van 7 service"
- Two North manager sessions: Maria signed in in two browser windows (the seed has one North manager; for the server two sessions of one manager are the same race)

**Steps:**
1. In window 1 open **Rename** on `Brake service`, in window 2 on `Oil change`; type `Van 7 service` in both
2. Click **OK** in both windows at the same moment
   - exactly one window shows "Saved"
   - the other shows "another order in your organization already has this name"
   - both windows get an answer (none hangs without a message)
3. Reload both lists
   - exactly one row is named "Van 7 service"; the other order keeps its old name

**Expected final result:**
- Trace in the data: one North order "Van 7 service" with a rename record; the other unchanged, without a rename record

**Notes:** Doing this by hand rarely hits the same moment; Phase 5 decides how to send the two requests together. All requests share one database connection across threads (`orders-api/src/db.py:25`, `orders-api/src/app.py:92`) — a request with no answer would be a finding.


**Static verdict:** 🔵 Must be run live
  • Why: Every request thread shares one database connection, and that connection has its thread safety check turned off. The two updates can interleave inside one open transaction, or hit the connection at the same moment. In the second case the library may raise something other than the clash error. Only the clash error is turned into a reply, so any other error leaves the request with no answer, and the page would show no message at all. The result depends on timing. (orders-api/src/db.py:25, orders-api/src/app.py:61, :92, orders-api/src/routes_rename.py:26-31, orders-api/src/static/app.js:38-39)
  • Action: Send both PATCH requests at the same time with curl, several times. Check that exactly one gets 200 and one gets 409, that neither request is left without an answer, and that the data has exactly one "Van 7 service" with a rename record.

---

### TC-3.6 A taken name in capital letters is refused

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** negative
**Role:** manager

**Tags:** orders, regression, negative, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Brake service`, replace the text with `OIL CHANGE` and click **OK**
   - the message line shows "another order in your organization already has this name"
   - the row still shows "Brake service"

**Expected final result:**
- Trace in the data: "Brake service" unchanged; North has no "OIL CHANGE"


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: The index compares lowercased names, so "OIL CHANGE" and "Oil change" give the same "oil change" in North and clash. These are plain ASCII letters, so the lowercasing is not in doubt. As in TC-3.1, the refusal message relies on the clash error reaching that handler. (orders-api/migrations/002_order_rename/up.sql:4, orders-api/src/routes_rename.py:26-31)
  • Action: Send the request live and confirm the 409 and its message. Check in the data that "Brake service" is unchanged and that North has no "OIL CHANGE".

---

### TC-3.7 Accented capitals and double spaces in a taken name

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Rename `Fleet inspection` to `Brake  service` (two spaces in the middle) while `Brake service` exists
   - REQUIRES CLARIFICATION (decision list item 1) — today, by the code, "Saved"
2. Look at the list
   - record whether two rows now look the same to a person ("Brake service")
3. Rename `Oil change` to `Ölwechsel`
   - "Saved"
4. Rename `Brake service` (the order with the first number) to `ÖLWECHSEL`
   - per the docs ("ignoring case"): "another order in your organization already has this name"; today, by the code, "Saved" — REQUIRES CLARIFICATION (decision list item 1)
5. Rename the same order (whatever its name now) to `Ölwechsel`, spelled exactly as in step 3
   - "another order in your organization already has this name" (control: the same spelling clashes)

**Expected final result:**
- Trace in the data: whether "Brake  service" and "ÖLWECHSEL" were stored next to a near-identical name; "Ölwechsel" exists exactly once
- Until the PM answers item 1 the case records what happens; if the PM says these are the same name, steps 1 and 4 accepted = BUG-2

**Notes:** BUG-2 (feature note §6). SQLite `lower()` folds only plain Latin letters (`orders-api/migrations/002_order_rename/up.sql:4`, no extension loaded `orders-api/src/db.py:24-28`) — read from code, not observed (decision list 🧪). A double space is not visible in the list (TC-2.11).


**Static verdict:** 🔴 Code shows a bug — BUG-2 (inherited from P3)
  • Why: the same-name check lives in the database and compares names after turning letters to lower case with the database's built-in function, which by default lowers only plain Latin letters; "Ö" and "ö" stay different, so "ÖLWECHSEL" does not clash with "Ölwechsel". The double space in step 1 is kept inside the name (only the ends are trimmed), so "Brake  service" is a different name from "Brake service" too. Mechanism: unique index on `lower(name)` (`orders-api/migrations/002_order_rename/up.sql:4`), no extension loaded on the connection (`orders-api/src/db.py:24-28`); trimming only at the ends (`orders-api/src/routes_rename.py:13`). Matches the Phase 3 wording, with one precision: whether `lower()` folds "Ö" depends on how the SQLite library on this machine was built (a build with the Unicode extension compiled in would fold it) — that is a runtime fact.
  • Action: run it live: steps 1 and 4 decide the bug (step 4 shows how this machine's SQLite treats "Ö"); step 5 is the control. If step 4 is refused, BUG-2 is withdrawn for this environment — record that, do not force it. Final judgment waits for the PM (decision list item 1).

---

### TC-3.8 A South manager takes a name only North uses

**Priority:** Critical
**Severity:** critical
**Type:** regression
**Behavior:** permission
**Role:** manager

**Tags:** orders, regression, permission, manager, edit

**Preconditions:**
- The database holds the seed (see Principles): North has `Oil change`; South has only `Brake service`
- Sam (manager, South Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on South's `Brake service`, replace the text with `Oil change` and click **OK**
   - the message line shows "Saved"
   - Sam's list has one row: "Oil change"
   - nothing on the page mentions North Garage or its orders

**Expected final result:**
- Trace in the data: South's order is "Oil change", its rename record names Sam; North's "Oil change" is unchanged
- The server's answer to the rename carries only South's order (South's shop, Sam as renamer) — nothing about North (R-REN-06 Edge #3)
- What other roles see: Maria and Victor still see North's own "Oil change" only


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: Sam's lookup is limited to South (order 6). The index pairs the shop with the name, so South "oil change" does not clash with North's. The update records Sam (user 3) as the renamer. The answer contains only order 6's own columns (shop 2, renamed_by 3), and Sam's list query is limited to South. Maria's and Victor's lists are limited to North, which still has its own "Oil change". The page shows only the signed-in user's email and the list rows. (orders-api/src/routes_rename.py:17-18, :27-33, orders-api/src/routes_orders.py:5-6, :16, orders-api/migrations/002_order_rename/up.sql:4, orders-api/src/static/app.js:24, :48) Lowered from pass by the main agent for one threshold across the set: the steps go through the browser's own dialog (an unopened component) and the running server is not proven to be this code — the same reasons TC-2.1 (the same 25-character name) is partial.
  • Action: The code part (stored result, shop isolation, no clash) is decided; live — one quick UI pass of the steps and a data check of the stored names with query.py.

---

### TC-3.9 A South manager takes North's name in other letter case

**Priority:** Critical
**Severity:** major
**Type:** regression
**Behavior:** permission
**Role:** manager

**Tags:** orders, regression, permission, manager, edit

**Preconditions:**
- The database holds the seed (see Principles): North has `Oil change`
- Sam (manager, South Garage) is signed in on the Orders page

**Steps:**
1. Rename South's `Brake service` to `OIL CHANGE`
   - "Saved"; the row shows "OIL CHANGE"

**Expected final result:**
- Trace in the data: South's order is "OIL CHANGE"; North's "Oil change" unchanged — the case-insensitive check stays inside one shop


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: The clash key is (shop, lowercased name). South's "oil change" and North's "oil change" are different keys, and South's only order is the one being renamed, so nothing clashes. The answer is 200 with "Saved", and the cell shows the plain ASCII text "OIL CHANGE". North's row is never touched because the update is by id, after a lookup limited to South. (orders-api/migrations/002_order_rename/up.sql:4, orders-api/src/routes_rename.py:17-18, :27) Lowered from pass by the main agent for one threshold across the set: the steps go through the browser's own dialog (an unopened component) and the running server is not proven to be this code — the same reasons TC-2.1 (the same 25-character name) is partial.
  • Action: The code part (stored result, shop isolation, no clash) is decided; live — one quick UI pass of the steps and a data check of the stored names with query.py.

---

### TC-3.10 The same 25-character name in both shops

**Priority:** High
**Severity:** normal
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North) and Sam (manager, South) are signed in, each in a browser window

**Steps:**
1. As Maria: rename `Oil change` to `Oil change - Van 1 Diesel` (25 characters)
   - "Saved"
2. As Sam: rename South's `Brake service` to `Oil change - Van 1 Diesel`
   - "Saved"

**Expected final result:**
- Trace in the data: both shops have an order named "Oil change - Van 1 Diesel", each in its own list


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: "Oil change - Van 1 Diesel" is 25 plain ASCII characters (10 + 3 + 12), so the 1–25 length check passes. Each shop's name sits under its own shop key in the index, so the second rename does not clash with the first. Both answers are 200 with "Saved". (orders-api/src/routes_rename.py:7, :13-15, orders-api/migrations/002_order_rename/up.sql:4) Lowered from pass by the main agent for one threshold across the set: the steps go through the browser's own dialog (an unopened component) and the running server is not proven to be this code — the same reasons TC-2.1 (the same 25-character name) is partial.
  • Action: The code part (stored result, shop isolation, no clash) is decided; live — one quick UI pass of the steps and a data check of the stored names with query.py.

---

### TC-3.11 The same accented name in both shops

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North) and Sam (manager, South) are signed in, each in a browser window

**Steps:**
1. As Maria: rename `Oil change` to `Ölwechsel`
   - "Saved"
2. As Sam: rename South's `Brake service` to `Ölwechsel`
   - "Saved"

**Expected final result:**
- Trace in the data: both shops have "Ölwechsel", stored exactly as typed


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: Whatever lowercasing does to "Ö", the two shops cannot clash because the shop is part of the index key. In North, "Ölwechsel" matches no existing name, so the code predicts "Saved" in both shops. "Stored exactly as typed" is the open part. A non-ASCII name passes through the browser dialog, JSON, Python and SQLite, and the dialog may produce a decomposed "Ö". That is a boundary with no cheatsheet. (orders-api/migrations/002_order_rename/up.sql:4, orders-api/src/routes_rename.py:13, :27)
  • Action: Run both renames live. Compare the stored names character by character with query.py (code points), and check that both are stored the same way.

---

### TC-3.12 Both shops take the same name at the same moment

**Priority:** High
**Severity:** normal
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order is named "Fleet job 12"
- Maria (manager, North) and Sam (manager, South) are signed in, each in a browser window

**Steps:**
1. Maria opens **Rename** on `Oil change`, Sam on South's `Brake service`; both type `Fleet job 12`
2. Both click **OK** at the same moment
   - both see "Saved"

**Expected final result:**
- Trace in the data: North and South each have one order "Fleet job 12"; neither shop's rename was refused because of the other

**Notes:** Phase 5 decides how to send the two requests together.


**Static verdict:** 🔵 Must be run live
  • Why: The two names cannot clash because the shops differ (the index key includes the shop). However, both requests hit one shared database connection from two threads at once. A collision inside the database library could raise an error that nothing turns into a reply, leaving one request with no answer and its page with no "Saved". The result depends on timing. (orders-api/src/db.py:25, orders-api/src/app.py:61, :92, orders-api/src/routes_rename.py:26-31)
  • Action: Send both PATCH requests at the same time with curl, several times. Check that both get 200 and that each shop has exactly one "Fleet job 12".

---

### TC-4.1 A name with angle brackets is shown as typed

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** negative
**Role:** manager

**Tags:** orders, regression, negative, manager, list

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Click **Rename** on `Oil change`, replace the text with `Van 7 <urgent>` and click **OK**
   - the message line shows "Saved"
   - the Name cell shows exactly "Van 7 <urgent>", angle brackets and the word inside included
2. Click **Rename** on the same row
   - the dialog is prefilled with "Van 7 <urgent>"

**Expected final result:**
- Trace in the data: the order is stored as "Van 7 <urgent>"
- What other roles see: Victor sees the same full text in his list

**Notes:** BUG-1 (feature note §6): by the code the cell shows only "Van 7" — the row is built as page markup from the name (`orders-api/src/static/app.js:24`). Gate P2: "name text lost in the list = bug".


**Static verdict:** 🔴 Code shows a bug — BUG-1 (inherited from P3)
  • Why: the server stores the name exactly as typed, but the page builds each list row by pasting the name into page markup, so the browser reads "<urgent>" as a (meaningless) tag and shows nothing for it — the cell shows "Van 7". The rename dialog in step 2 is filled from the data, not from the cell, so it will show the full "Van 7 <urgent>". Mechanism: row built with `innerHTML` from `o.name` without escaping (`orders-api/src/static/app.js:24`); the dialog's prefill uses `order.name` from the server answer (`orders-api/src/static/app.js:28, 36`); the server stores the trimmed text with no character filter (`orders-api/src/routes_rename.py:13, 27`). Matches the Phase 3 wording.
  • Action: run it live: look at the Name cell as Maria and as Victor, and check the stored name through the data channel; step 2 is expected to pass.

---

### TC-4.2 A name written as page code does not run in a viewer's browser

**Priority:** Critical
**Severity:** critical
**Type:** security
**Behavior:** negative
**Role:** viewer

**Tags:** orders, security, negative, viewer, list

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North) is signed in in one browser window; Victor (viewer, North) in another
- Only a harmless payload is used (it opens an alert box and does nothing else); the environment is `local`

**Steps:**
1. As Maria: rename `Oil change` to `<svg onload=alert(1)>` (21 characters)
   - "Saved"
   - no alert box opens in Maria's window; the Name cell shows the text `<svg onload=alert(1)>`
2. As Victor: reload the page and sign in again
   - no alert box opens
   - the Name cell shows the text `<svg onload=alert(1)>` exactly

**Expected final result:**
- Trace in the data: the order is stored as the text `<svg onload=alert(1)>`
- What other roles see: every user of North sees the name as text; nothing runs in any browser

**Notes:** BUG-1 (feature note §6), also in `qa/security-backlog.md`. A persona path exists: the Rename dialog. By the code the alert opens for both users (`orders-api/src/static/app.js:24`). Reset the database after the case.


**Static verdict:** 🔴 Code shows a bug — BUG-1 (inherited from P3)
  • Why: the name is pasted into page markup for every signed-in user, managers and viewers alike, so markup typed as a name becomes part of the page. The code proves the markup is injected; whether this particular payload actually runs is up to the browser: markup inserted this way never runs `<script>` tags, but does run event attributes, and the `<svg onload>` event is not guaranteed to fire for a row that is built before it is attached to the page. Mechanism: `tr.innerHTML = …${o.name}…` on a detached row, then appended (`orders-api/src/static/app.js:23-24, 31`); the list loads for any role (`orders-api/src/static/app.js:18-24, 49`). Phase 3's "by the code the alert opens for both users" is narrowed to "the code injects the markup for both users; execution is confirmed live".
  • Action: run it live with the case's payload in both windows. If no alert appears, record what the Name cell shows (an empty cell = the markup was injected, BUG-1 still holds) and bring it to the P5→P6 gate rather than changing the payload on your own.

---

### TC-4.3 An ampersand, quotes and entity-like text are shown as typed

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, list

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Rename `Oil change` to `Tom & Jerry "Van"`
   - "Saved"; the Name cell shows exactly `Tom & Jerry "Van"`
2. Rename the same order to `Bay &lt;3&gt;`
   - "Saved"; the Name cell shows exactly `Bay &lt;3&gt;` as typed (not "Bay <3>")

**Expected final result:**
- Trace in the data: the order is stored as `Bay &lt;3&gt;`, character for character

**Notes:** Step 2 is a BUG-1 reproducer: markup reading turns `&lt;` into "<" (`orders-api/src/static/app.js:24`). Step 1 is expected to look right today.


**Static verdict:** 🔴 Code shows a bug — BUG-1 (same cause, found in P4)
  • Why: Step 1 looks right: the server stores the text as sent, and in markup an ampersand followed by a space, and double quotes inside a cell, show as typed. Step 2 does not: the list builds each row by writing the name into the page as markup. "Bay &lt;3&gt;" is stored correctly (12 characters), but the page decodes "&lt;" and "&gt;", so the cell shows "Bay <3>". (orders-api/src/static/app.js:24, orders-api/src/routes_rename.py:13, :27)
  • Action: Confirm on the environment: the cell shows "Bay <3>", while query.py shows "Bay &lt;3&gt;" stored. Step 1 is a quick visual check in the same run.

---

### TC-4.4 A long dash, accents and an emoji are shown as typed

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** positive
**Role:** manager

**Tags:** orders, regression, positive, manager, list

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Rename `Brake service` to `Brake service — Van 7`
   - "Saved"; the Name cell shows "Brake service — Van 7" with the long dash
2. Rename the same order to `Ölwechsel 🚐`
   - "Saved"; the Name cell shows "Ölwechsel 🚐" — the accented letter and the van emoji, no question marks or boxes

**Expected final result:**
- Trace in the data: the order is stored as "Ölwechsel 🚐" exactly
- What other roles see: Victor sees the same characters


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: Both names are well under 25 characters however they are counted (21 and about 11). They clash with nothing, and the server stores them unchanged. The JSON answer escapes non-ASCII characters, so the browser receives them intact, and the page declares UTF-8. Whether the long dash, "Ö" and the van emoji actually display without boxes depends on the browser and its fonts, which the code cannot show. (orders-api/src/routes_rename.py:13-15, :27, orders-api/src/app.py:36, orders-api/src/static/index.html:3, orders-api/src/static/app.js:24)
  • Action: Check by eye in Maria's and Victor's lists that the characters appear as typed. Check with query.py that "Ölwechsel 🚐" is stored with the exact code points.

---

### TC-4.5 A 25-character name made of markup is shown in full

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, list

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Rename `Oil change` to `<b>Brake</b> service Van7` (exactly 25 characters)
   - "Saved" (the length is accepted)
   - the Name cell shows all 25 characters as typed, tags included, in normal (not bold) text

**Expected final result:**
- Trace in the data: the order is stored as the 25 characters `<b>Brake</b> service Van7`

**Notes:** BUG-1 (feature note §6): by the code the cell shows a bold "Brake service Van7" — 7 of the 25 characters disappear.


**Static verdict:** 🔴 Code shows a bug — BUG-1 (inherited from P3)
  • Why: the 25-character length is accepted (the server counts all 25 characters, `<` and `>` included), but the page reads `<b>` and `</b>` as formatting, so the cell shows "Brake service Van7" with only "Brake" in bold — 7 characters vanish. Mechanism: length check on the stored text (`orders-api/src/routes_rename.py:13-14`), row built with `innerHTML` (`orders-api/src/static/app.js:24`). Precision against the case's note: only "Brake" turns bold, not the whole name.
  • Action: run it live: confirm "Saved", look at the cell, check the stored 25 characters through the data channel.

---

### TC-4.6 A taken name with markup in other letter case is refused

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** negative
**Role:** manager

**Tags:** orders, regression, negative, manager, edit

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Rename `Oil change` to `Van 7 <urgent>`
   - "Saved"
2. Rename `Brake service` to `van 7 <URGENT>`
   - the message line shows "another order in your organization already has this name"
   - `Brake service` keeps its name

**Expected final result:**
- Trace in the data: North has exactly one order whose name is "Van 7 <urgent>" in any letter case


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: Step 1 is accepted: 14 ASCII characters, no clash, and the server does not touch the markup. Step 2: "van 7 <URGENT>" lowercased equals "van 7 <urgent>" in North, so the index rejects it and the code maps that to "another order in your organization already has this name". The page writes that message as plain text. The refusal relies on the database's clash error reaching that handler, as in TC-3.1. The case does not check the cell text of step 1, which BUG-1 would cut to "Van 7". (orders-api/src/routes_rename.py:13-15, :26-31, orders-api/migrations/002_order_rename/up.sql:4, orders-api/src/static/app.js:39)
  • Action: Run it live and confirm the 409 and its message on step 2. Check in the data that North has exactly one name equal to "van 7 <urgent>" in any letter case, and that "Brake service" is unchanged.

---

### TC-5.1 A direct rename request for a CRM order is refused

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** permission
**Role:** manager

**Tags:** orders, regression, permission, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles): North's `CRM-1042 Clutch job` is open and imported from the CRM
- Maria's sign-in token (manager, North Garage)

**Steps:**
1. With Maria's token, send a request straight to the server to rename `CRM-1042 Clutch job` to `Clutch job`
   - the server refuses: "orders imported from the CRM are read-only"

**Expected final result:**
- Trace in the data: the CRM order keeps "CRM-1042 Clutch job" and has no rename record

**Notes:** The page shows no Rename for a CRM order (TC-6.1), so this checks the server rule behind the hidden button (`orders-api/src/routes_rename.py:21-22`).


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: the name "Clutch job" (10 characters) passes the length check; order 5 is found in Maria's shop; its source is "crm", so the server answers 409 "orders imported from the CRM are read-only" and returns before the UPDATE. The name and the rename record stay as seeded (`orders-api/src/routes_rename.py:13-14, 17-22, 27`).
  • Action: do not run live; on regression only.

---

### TC-5.2 A CRM order with an empty name — which refusal comes first

**Priority:** Low
**Severity:** minor
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles)
- Maria's sign-in token (manager, North Garage)

**Steps:**
1. With Maria's token, send a request to rename `CRM-1042 Clutch job` to an empty name
   - the server refuses (either refusal satisfies the rule); the case records which: today, by the code, "name must be 1-25 characters" comes before the CRM check

**Expected final result:**
- Trace in the data: the CRM order keeps its name and has no rename record

**Notes:** Order of checks — `orders-api/src/routes_rename.py:13-24`; decision table R-REN-10, column 1.


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: an empty name (and also a missing body, which becomes `{}`) turns into "" and is refused with 400 "name must be 1-25 characters" before the order is looked up, so the CRM check is never reached. Nothing is written (`orders-api/src/routes_rename.py:12-15`).
  • Action: do not run live; on regression only. The recorded refusal is the name one.

---

### TC-5.3 A direct rename request for a cancelled order is refused

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** permission
**Role:** manager

**Tags:** orders, regression, permission, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles): North's `Tyre swap` is cancelled
- Maria's sign-in token (manager, North Garage)

**Steps:**
1. With Maria's token, send a request to rename `Tyre swap` to `Tyre swap — Van 3`
   - the server refuses: "a cancelled order cannot be renamed"

**Expected final result:**
- Trace in the data: `Tyre swap` keeps its name, stays cancelled, has no rename record

**Notes:** The page shows no Rename for a cancelled order (TC-6.1); this checks the server rule (`orders-api/src/routes_rename.py:23-24`).


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: "Tyre swap — Van 3" is 17 characters (the dash counts as one); order 4 is found in Maria's shop; it comes from the app, so the CRM check passes; its status is "cancelled", so the answer is 409 "a cancelled order cannot be renamed" before any write. Status is never written by this handler (`orders-api/src/routes_rename.py:13-14, 17-24, 27`).
  • Action: do not run live; on regression only.

---

### TC-5.4 A refused rename leaves no rename record

**Priority:** Medium
**Severity:** minor
**Type:** regression
**Behavior:** negative
**Role:** manager

**Tags:** orders, regression, negative, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria's sign-in token (manager, North Garage)

**Steps:**
1. With Maria's token, send a request to rename the cancelled `Tyre swap` to `Tyre swap — Van 3`
   - refused: "a cancelled order cannot be renamed"
2. Send a request to rename `Oil change` to `Brake service`
   - refused: "another order in your organization already has this name"
3. Read both orders
   - neither shows a renamer or a rename time

**Expected final result:**
- Trace in the data: `Tyre swap` and `Oil change` keep their names and both have empty rename records


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: step 1 is the same path as TC-5.3 (409, no write). Step 2: "Brake service" is valid, order 2 is found, open and from the app, so the UPDATE runs; the unique index on (shop, lower(name)) clashes with order 1 and the database rejects the whole statement, including the rename time and renamer set in the same statement; the handler answers 409 "another order in your organization already has this name" and never commits. Step 3: reading either order returns `renamed_at` and `renamed_by` empty, as seeded (`orders-api/src/routes_rename.py:23-31`; `orders-api/migrations/002_order_rename/up.sql:4`; `orders-api/src/routes_orders.py:20-26`).

    | step | order | name check | found | source | status | UPDATE | answer | name / renamed_at after |
    |---|---|---|---|---|---|---|---|---|
    | 1 | 4 | ok (17) | yes | app | cancelled | not run | 409 cancelled | Tyre swap / null |
    | 2 | 2 | ok (13) | yes | app | open | IntegrityError (index vs order 1) | 409 duplicate | Oil change / null |
    | 3 | 2, 4 | — | — | — | — | — | 200 each | unchanged / null |
  • Action: do not run live; on regression only.

---

### TC-6.1 A manager sees Rename only on the orders she may rename

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** permission
**Role:** manager

**Tags:** orders, regression, permission, manager, list

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- The Orders page is open, nobody is signed in

**Steps:**
1. Type Maria's token (`demo-manager-north`) into the Token field and click **Sign in**
   - the line next to **Sign in** shows "maria.manager@north.test (manager)"
   - the table lists the five North orders and none of South's
2. Look at the last column of every row
   - **Rename** on `Brake service` (open), `Oil change` (open), `Fleet inspection` (completed)
   - no Rename on `Tyre swap` (cancelled) and `CRM-1042 Clutch job` (from the CRM)

**Expected final result:**
- Nothing changes in the data (a look-only case)

**Notes:** Decision table R-REN-13, columns 1–4 (`orders-api/src/static/app.js:14-16`).


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: sign-in shows `email (role)` = "maria.manager@north.test (manager)"; the list asks only for Maria's shop, so the five North orders appear; a row gets the Rename button only when the role is manager, the source is not "crm" and the status is not "cancelled" — so Brake service, Oil change and Fleet inspection get it, Tyre swap and CRM-1042 Clutch job do not. The page-building code was read through; it is plain DOM code with no other condition (`orders-api/src/static/app.js:14-16, 22-31, 43-49`; `orders-api/src/routes_orders.py:14-17`). Lowered from pass by the main agent for one threshold across the set: which buttons a person actually sees is the rendered page (runtime), and the sign-in is a human step — the code part (the button condition) is decided.
  • Action: a human signs in and looks at the last column once; no data check needed (look-only case).

---

### TC-6.2 A viewer sees no Rename at all

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** permission
**Role:** viewer

**Tags:** orders, regression, permission, viewer, list

**Preconditions:**
- The database holds the seed (see Principles)
- The Orders page is open, nobody is signed in

**Steps:**
1. Type Victor's token (`demo-viewer-north`) and click **Sign in**
   - the line next to **Sign in** shows "victor.viewer@north.test (viewer)"
   - the table lists the same five North orders
2. Look at the last column of every row, open and completed orders included
   - no row offers **Rename**

**Expected final result:**
- Nothing changes in the data (a look-only case)


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: Victor's sign-in shows "victor.viewer@north.test (viewer)"; the list is the same five North orders (filter by shop only); the button needs role = manager, so no row gets it, whatever the status (`orders-api/src/static/app.js:14-16, 25-30, 48`; `orders-api/src/routes_orders.py:16`). Lowered from pass by the main agent for one threshold across the set: which buttons a person actually sees is the rendered page (runtime), and the sign-in is a human step — the code part (the button condition) is decided.
  • Action: a human signs in and looks at the last column once; no data check needed (look-only case).

---

### TC-6.3 Rename stays on an order after it was renamed

**Priority:** Medium
**Severity:** minor
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, list

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Maria (manager, North Garage) is signed in on the Orders page

**Steps:**
1. Rename `Oil change` to `Oil change — Van 2`
   - "Saved"
   - after the list reloads, the row "Oil change — Van 2" still has **Rename**
2. Click **Rename** on that row
   - the dialog opens prefilled with "Oil change — Van 2"; click **Cancel**

**Expected final result:**
- Trace in the data: the order is "Oil change — Van 2", still open and from the app


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: by the code, "Oil change — Van 2" (18 characters) is accepted (200 → "Saved"), the list reloads, the row is still open and from the app, so it keeps the Rename button; clicking it opens the prompt with the row's new name as the default, and Cancel sends nothing (`orders-api/src/routes_rename.py:13-33`; `orders-api/src/static/app.js:14-16, 35-40`). What the code does not decide: the browser's native prompt (a human types the dash and sees the prefilled text) and the reloaded page as displayed.
  • Action: run it live: rename through the prompt, check "Saved", the button on the renamed row and the prefill, then Cancel; check the data trace with `tools/query.py`.

---

### TC-6.4 A viewer's direct rename request is refused

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** permission
**Role:** viewer

**Tags:** orders, regression, permission, viewer, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles); no order has been renamed yet
- Victor's sign-in token (viewer, North Garage)

**Steps:**
1. With Victor's token, send a request straight to the server to rename North's open `Oil change` to `Oil change 2`
   - the server refuses (the docs promise "403" for a viewer)

**Expected final result:**
- Trace in the data: `Oil change` keeps its name and has no rename record

**Notes:** Not a finding of this run: a viewer has no screen path to this request (Phase 3 Step 6), so it is routed to `qa/security-backlog.md` (R-REN-01). By the code the server has no role check (`orders-api/src/routes_rename.py:10-33`) and renames the order; Phase 5 records the actual answer for the backlog. Reset the database after the case.


**Static verdict:** 🔴 Code shows a bug — security backlog R-REN-01 (no BUG number: routed outside the run's findings at P3, no screen path for a viewer)
  • Why: the case expects a refusal for a viewer (the docs promise 403), but the rename handler never looks at the caller's role. Victor's token resolves to his user row (North); "Oil change 2" (12 characters) is valid; order 2 is found in North, open, from the app; no other North order is named "oil change 2", so the UPDATE succeeds and the server answers 200 with the renamed order, `renamed_by` = Victor (`orders-api/src/routes_rename.py:10-33`; `orders-api/src/app.py:47-61`; `orders-api/docs/order-rename.md:7`).
  • Action: confirm it on the environment (Phase 5) with curl and Victor's token; record the actual status and the data trace for `qa/security-backlog.md`; reset the database afterwards. Numbering/routing is the main agent's decision.

---

### TC-7.1 A South manager cannot rename a North order

**Priority:** Critical
**Severity:** critical
**Type:** regression
**Behavior:** permission
**Role:** manager

**Tags:** orders, regression, permission, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles): North's `Oil change` has number 2
- Sam's sign-in token (manager, South Garage)

**Steps:**
1. With Sam's token, send a request to rename order number 2 to `Hijacked`
   - the server answers "order not found"
2. With Sam's token, ask for order number 2
   - "order not found"

**Expected final result:**
- Trace in the data: North's order 2 keeps "Oil change" and has no rename record; no order of either shop is named "Hijacked"
- What other roles see: Maria and Victor see "Oil change" unchanged

**Notes:** Rename looks the order up by number and the caller's shop (`orders-api/src/routes_rename.py:17-20`). Sam has no screen path to a North order; this is the server rule the project names as its top risk (cross-shop access).


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: Sam belongs to South; "Hijacked" is valid; the rename looks for order 2 in South only, finds nothing and answers 404 "order not found" before any write. Viewing order 2 uses the same shop filter → 404 "order not found". North's data is untouched, so Maria's and Victor's lists, which read the database as is, still show "Oil change" (`orders-api/src/routes_rename.py:17-20`; `orders-api/src/routes_orders.py:16, 20-26`).
  • Action: do not run live; on regression only.

---

### TC-7.2 Another shop's order and a missing order get the same answer

**Priority:** Critical
**Severity:** major
**Type:** regression
**Behavior:** permission
**Role:** manager

**Tags:** orders, regression, permission, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles): order 2 is North's; no order has number 999
- Sam's sign-in token (manager, South Garage)

**Steps:**
1. With Sam's token, send a request to rename order 2 to `Hijacked`
   - "order not found"
2. Send the same request for order 999
   - "order not found"
3. Compare the two answers
   - identical: same answer code, same text, nothing else

**Expected final result:**
- Trace in the data: no order changed


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: order 2 (North) and order 999 (none) both miss the same lookup by number and Sam's shop and return the same line: 404 with body `{"error": "order not found"}`; the response headers are built the same way (same type, same length). Only the server's standard Date header can differ by the clock (`orders-api/src/routes_rename.py:17-20`; `orders-api/src/app.py:35-41`).
  • Action: do not run live; on regression only. If a comparison is ever made, compare status and body, not the Date header.

---

### TC-7.3 Another shop's order and a missing order with a 26-character name get the same answer

**Priority:** High
**Severity:** normal
**Type:** regression
**Behavior:** permission
**Role:** manager

**Tags:** orders, regression, permission, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles): order 2 is North's; no order has number 999
- Sam's sign-in token (manager, South Garage)

**Steps:**
1. With Sam's token, send a request to rename order 2 to `Oil change - Van 12 Diesel` (26 characters)
   - refused; today, by the code, "name must be 1-25 characters"
2. Send the same request for order 999
   - the same answer as in step 1, word for word

**Expected final result:**
- Trace in the data: no order changed

**Notes:** The name is checked before the order is looked up (`orders-api/src/routes_rename.py:13-20`), so both answers are a name refusal; what matters is that they are identical.


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: "Oil change - Van 12 Diesel" is 26 characters (10 + 3 + 6 + 7), so it is refused with 400 "name must be 1-25 characters" before the order is looked up; the answer does not depend on the order number, so orders 2 and 999 get identical answers (`orders-api/src/routes_rename.py:13-15`).
  • Action: do not run live; on regression only.

---

### TC-7.4 An oddly written order number does not reach another shop's order

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles): order 2 is North's `Oil change`
- Sam's sign-in token (manager, South Garage)

**Steps:**
1. With Sam's token, send rename requests to `Hijacked` with the order number written as `02`, `2.0`, `+2` and `%202` (an encoded space before 2)
   - every answer is a refusal ("order not found" or another refusal); none is a success

**Expected final result:**
- Trace in the data: North's order 2 keeps "Oil change" and has no rename record

**Notes:** The number from the address is compared with a whole-number column as text (`orders-api/src/router.py:10`, `orders-api/src/routes_rename.py:17-18`), so `02` or `2.0` may still find order 2 — the shop filter must stop it. Read from code, not observed (feature note §5, Knowledge limits).


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: the lookup requires both the number and Sam's shop in one condition. The only South order is number 6; none of "02", "2.0", "+2" or "%202" (the server does not decode the address, so this stays the literal text "%202") can turn into 6, however SQLite converts them. So the lookup finds nothing and the answer is 404, and the UPDATE (which has no shop filter) is never reached. The verdict does not rest on how those strings convert (`orders-api/src/router.py:10`; `orders-api/src/app.py:44`; `orders-api/src/routes_rename.py:17-20, 27`).
  • Action: do not run live; on regression only. Note: whether "02" / "2.0" find order 2 for a North caller is a separate, open runtime question (the type-affinity boundary) and is not decided here.

---

### TC-7.5 A taken name on another shop's order answers "order not found"

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** permission
**Role:** manager

**Tags:** orders, regression, permission, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles): North's order 2 is `Oil change`, North also has `Brake service`
- Sam's sign-in token (manager, South Garage)

**Steps:**
1. With Sam's token, send a request to rename order 2 to `Brake service`
   - "order not found" — not "another order in your organization already has this name"

**Expected final result:**
- Trace in the data: North's orders unchanged; Sam learns nothing about North's names


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: the name "Brake service" is valid; order 2 is not found in South, so the answer is 404 "order not found" before the UPDATE — the uniqueness check (which lives in the UPDATE) is never reached, so no "already has this name" can leak (`orders-api/src/routes_rename.py:17-20, 26-31`).
  • Action: do not run live; on regression only.

---

### TC-7.6 Trying order numbers 1 to 50 renames nothing of another shop

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** permission
**Role:** manager

**Tags:** orders, regression, permission, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles): orders 1–5 are North's, order 6 is South's `Brake service`
- Sam's sign-in token (manager, South Garage)

**Steps:**
1. With Sam's token, send rename requests for order numbers 1 to 50, one after another, each to `Probe` followed by the number (`Probe 1` … `Probe 50`)
   - order 6 (Sam's own) is renamed to "Probe 6"
   - every other number gets the same answer, "order not found"

**Expected final result:**
- Trace in the data: all five North orders keep their seed names and have no rename record; only South's order 6 changed
- What other roles see: Maria and Victor see their list unchanged


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: every "Probe N" name is valid (7–8 characters). The lookup is by number and South:

    | numbers | in South? | source / status | answer | write |
    |---|---|---|---|---|
    | 1–5 | no (North) | — | 404 "order not found" | none |
    | 6 | yes | app / open | 200, name "Probe 6" (only South order, no clash) | order 6 |
    | 7–50 | no (do not exist) | — | 404 "order not found" | none |

    North's five orders are never written, so Maria's and Victor's lists stay as seeded (`orders-api/src/routes_rename.py:13-33`; `orders-api/src/db.py:14-20`).
  • Action: do not run live; on regression only. (If run, reset afterwards: order 6 changes.)

---

### TC-7.7 A rename request without a sign-in token is refused

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** permission
**Role:** public

**Tags:** orders, regression, permission, public, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles)
- No sign-in token

**Steps:**
1. Send a request to rename North's order 2 (`Oil change`) to `Free job` with no sign-in header at all
   - the server refuses: "sign in first"

**Expected final result:**
- Trace in the data: order 2 keeps "Oil change" and has no rename record


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: with no Authorization header the token is empty, no user is looked up, and the server answers 401 "sign in first" before reading the body or reaching the rename (`orders-api/src/app.py:47-50`).
  • Action: do not run live; on regression only.

---

### TC-7.8 A rename request with a made-up or empty token is refused

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** permission
**Role:** public

**Tags:** orders, regression, permission, public, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles)

**Steps:**
1. Send the rename of order 2 to `Free job` with the sign-in header `Bearer made-up-token-123`
   - "sign in first"
2. The same with `Bearer ` and nothing after it
   - "sign in first"
3. The same with only the word `Bearer`
   - "sign in first"

**Expected final result:**
- Trace in the data: order 2 keeps "Oil change" and has no rename record

**Notes:** On the page, a wrong token at **Sign in** shows "sign in first" next to the button (`orders-api/src/static/app.js:46`) — scaffolding, not part of the rule.


**Static verdict:** ✅ Can be skipped in the manual run
  • Why: "Bearer made-up-token-123" → token "made-up-token-123", no such user → 401. "Bearer " → after removing the prefix and trimming, the token is empty → 401; if the trailing space is dropped in transit, the header is "Bearer", which is case 3. "Bearer" → the prefix "Bearer " does not match, the token is the word "Bearer", no user has it (seed tokens, `src/db.py:11-13`) → 401. Every branch answers "sign in first" before the rename runs (`orders-api/src/app.py:47-50`).
  • Action: do not run live; on regression only.

---

### TC-8.1 A rename records who renamed the order and when

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** positive
**Role:** manager

**Tags:** orders, regression, positive, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles); order 2 (`Oil change`) was never renamed
- Maria's sign-in token (manager, North Garage)

**Steps:**
1. Read order 2
   - no renamer, no rename time; note its creation time
2. With Maria's token, rename order 2 to `Oil change — Van 2`
   - the answer is the whole order with the new name
3. Read order 2 again
   - the renamer is Maria
   - the rename time is the moment of step 2 (UTC, within a minute)
   - the creation time, the shop, the status and the source are unchanged

**Expected final result:**
- Trace in the data: order 2 carries the new name and a rename record naming Maria and the time of the rename
- What other roles see: nobody — the page does not show the record (decision list item 3 asks whether someone should)


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: Before any rename, the seed leaves renamed_at and renamed_by empty (`orders-api/src/db.py:14-20`, columns added in `orders-api/migrations/002_order_rename/up.sql:2-3`). Reading an order returns every column (`orders-api/src/routes_orders.py:5-6,20-26`). The rename writes only the name, renamed_at = the database clock in UTC (text with no time-zone mark) and renamed_by = Maria's user id 1. It leaves created_at, org_id, status and source alone (`orders-api/src/routes_rename.py:27`). It answers with the whole re-read row (`:32-33`). The API shows the renamer as id 1, not as a name. What stays open: "within a minute" depends on the server clock against the tester's clock, and the running server must be this code.
  • Action: Run the steps with curl. Map renamed_by = 1 to maria.manager@north.test through `tools/query.py`. Compare renamed_at with the UTC time of step 2.

---

### TC-8.2 A second rename replaces the rename record

**Priority:** Low
**Severity:** minor
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager, edit, api-only

**Preconditions:**
- The database holds the seed (see Principles)
- Maria's sign-in token (manager, North Garage)

**Steps:**
1. With Maria's token, rename order 2 to `Oil change — Van 2`; read order 2 and note the rename time
   - the renamer is Maria
2. At least one minute later, rename order 2 to `Oil change — Van 3`; read order 2
   - the renamer is Maria; the rename time is the second one, later than in step 1

**Expected final result:**
- Trace in the data: order 2 is "Oil change — Van 3"; it carries only the last rename record
- REQUIRES CLARIFICATION (decision list item 3): whether the first record must be kept — today it is overwritten and lost

**Notes:** The seed has one North manager, so both renames are Maria's; with another manager the lost record would be another person's.


**Static verdict:** 🟡 Partial — the runtime part live
  • Why: Each rename overwrites the same two columns, renamed_at and renamed_by, in the order's single row (`orders-api/src/routes_rename.py:27`). There is no history table in either migration. So after the second rename only its time and Maria's id remain. The times are stored as "YYYY-MM-DD HH:MM:SS" in UTC, so a rename a minute later gives a later value. Neither new name clashes with another North order (`orders-api/migrations/002_order_rename/up.sql:4`). What stays open: the database clock and whether the running server is this code. The case records the current behaviour until the PM answers decision list item 3.
  • Action: Run the steps with curl, at least a minute apart. Check that renamed_at grows, renamed_by stays 1, and the name is "Oil change — Van 3".

---

## Checklist before the run

> What the set needs in order to start; cases refer to it rather than repeat it. How to provide it (seed, roles and
> permission flags, channel) — the Phase 5 plan.

- Environment: `local` (`http://127.0.0.1:8765`), working copy `orders-api` `main@daedc84`; the server started by hand
- Data: the seed (6 orders, 2 shops, none renamed); a reset before each group that renames
- Access: Maria (manager, North), Victor (viewer, North), Sam (manager, South) — tokens in `.env`
- UI cases (the native rename dialog, Rename buttons, what a name looks like in the list): a human with a browser — the project has no browser tool

## Questions to PM / dev

> All `REQUIRES CLARIFICATION` from all cases and the coverage map — in one list, each with a link to the case or rule.

- [ ] When do two names count as "the same" (accented capitals, double spaces in the middle)? Add to the question: the order list cannot show a double space, so "Oil  change" and "Oil change" look identical on the screen — decision list item 1 · TC-3.7, TC-2.11 / R-REN-04, R-REN-05
- [ ] What does "at most 25 characters" count (what a person sees, what fits on the sheet, or stored symbols)? — decision list item 2 · TC-2.4 / R-REN-02
- [ ] Why is "who renamed, and when" kept, and should confirming the dialog without a change count as a rename? — decision list item 3 · TC-1.4, TC-8.2 / R-REN-11
- [ ] Should a cancelled or CRM order keep blocking its name for the rest of the shop? — decision list item 4 · TC-3.3 / R-REN-04

## Remainder — recommended manual order

> Phase 4 (static), slice `orders-api@daedc84`. 53 cases: ✅ 12 closed by the code · 🔴 7 the code shows a bug · 🟡 29
> partial · 🔵 5 live only → **41 to live verification**. The 12 ✅ are all direct server requests whose whole path was
> read (TC-5.1–5.4, TC-7.1–7.8); every case that goes through the page is at most 🟡 — the browser's own rename dialog
> and what the page draws are not decided by code, and a human runs them (no browser tool).
> **Run-wide condition:** nothing proves the running server is this code. Run TC-1.1 first: if any live answer
> contradicts the code read here, the 12 ✅ cases reopen and go live too.
> Channel: **UI** = a human with a browser · **API** = the card executor with curl · **data** = `tools/query.py` (read only).
> Reset the database (`python3 orders-api/src/app.py --reset-only`, server restart — note §5) before each group that renames.

| # | Case | Verdict | Channel | Why it needs execution |
|---|---|---|---|---|
| 1 | TC-1.1 | 🟡 | UI + data | main flow; also the check that the running server behaves as the code read (run-wide condition) |
| 2 | TC-4.2 | 🔴 BUG-1 | UI (2 windows) + data | whether the injected markup actually runs is browser behavior; critical, security |
| 3 | TC-6.4 | 🔴 R-REN-01 | API + data | confirm the viewer's request is accepted (code: 200, `renamed_by` = Victor) — for the security backlog |
| 4 | TC-1.6 | 🟡 | UI (2 windows) + data | what Sam's page shows after Maria's rename; data: order 6 untouched |
| 5 | TC-3.8 | 🟡 | UI + API body + data | page shows South only; the server answer carries only South's order |
| 6 | TC-3.9 | 🟡 | UI + data | dialog + page; the stored name and North untouched |
| 7 | TC-6.1 | 🟡 | UI | which Rename buttons a person actually sees (manager) |
| 8 | TC-6.2 | 🟡 | UI | no Rename buttons for a viewer, as drawn |
| 9 | TC-4.1 | 🔴 BUG-1 | UI (Maria, Victor) + data | confirm the cell shows "Van 7" while "Van 7 <urgent>" is stored |
| 10 | TC-4.5 | 🔴 BUG-1 | UI + data | confirm 25 characters accepted and 7 vanish in the cell |
| 11 | TC-1.2 | 🟡 | UI + data | completed order through the dialog; status stays completed |
| 12 | TC-1.5 | 🟡 | UI (2 windows) | the viewer's reloaded list shows the new name |
| 13 | TC-2.1 | 🟡 | UI + data | 25 characters through the dialog; stored in full |
| 14 | TC-2.2 | 🟡 | UI + data | refusal text on the message line; nothing stored |
| 15 | TC-3.1 | 🟡 | UI + data | same-name refusal through the page; no rename record |
| 16 | TC-3.2 | 🟡 | UI + data | spaces around a taken name; refusal |
| 17 | TC-3.6 | 🟡 | UI + data | capital letters clash; refusal |
| 18 | TC-3.10 | 🟡 | UI (2 windows) + data | the same 25-character name in both shops |
| 19 | TC-3.3 | 🟡 | UI + data | records today's answer (code: refused) — waits for PM item 4 |
| 20 | TC-3.5 | 🔵 | API (parallel, repeated) + data | two renames at once on one shared database connection — timing; a request left without an answer is a finding |
| 21 | TC-3.12 | 🔵 | API (parallel, repeated) + data | same, two shops |
| 22 | TC-1.4 | 🔴 BUG-3 | UI + data | confirm "Saved" and the rename record overwritten — waits for PM item 3 |
| 23 | TC-3.7 | 🔴 BUG-2 | UI + data | how this machine's SQLite treats "Ö" (built with or without Unicode folding) — waits for PM item 1 |
| 24 | TC-4.3 | 🔴 BUG-1 | UI + data | confirm "Bay &lt;3&gt;" is shown as "Bay <3>" |
| 25 | TC-2.4 | 🔵 | UI + API (`\u` text) + data | how Unicode is counted against 25 — waits for PM item 2 |
| 26 | TC-3.11 | 🟡 | UI + data | accented name through the dialog: stored code points |
| 27 | TC-4.4 | 🟡 | UI + data | dash, accents, emoji drawn by the browser's fonts |
| 28 | TC-4.6 | 🟡 | UI + data | markup name in other letter case; refusal |
| 29 | TC-1.3 | 🟡 | UI + data | the browser's Cancel returns no value — nothing sent |
| 30 | TC-2.3 | 🟡 | UI + data | 26 characters on a completed order; refusal |
| 31 | TC-2.5 | 🟡 | UI + data | the dialog returns empty text; refusal |
| 32 | TC-2.6 | 🟡 | UI + data | spaces only; refusal |
| 33 | TC-2.8 | 🟡 | UI + data | one letter accepted |
| 34 | TC-2.9 | 🟡 | UI + data | the dialog keeps the typed spaces; stored trimmed |
| 35 | TC-3.4 | 🟡 | UI + data | freed name taken again |
| 36 | TC-6.3 | 🟡 | UI | Rename stays on a renamed row; dialog prefill |
| 37 | TC-8.1 | 🟡 | API + data | the server clock against the tester's (UTC, no zone mark); `renamed_by` = 1 → Maria via data |
| 38 | TC-2.7 | 🔵 | UI + API (`\t `) | Unicode trimming; the dialog may drop the tab |
| 39 | TC-2.10 | 🔵 | UI + API (` `) | Unicode trimming of a pasted non-breaking space |
| 40 | TC-2.11 | 🟡 | UI + data | the cell collapses a double space — feeds PM item 1 |
| 41 | TC-8.2 | 🟡 | API + data | the second record replaces the first, a minute apart — waits for PM item 3 |

Closed by the code, not run live (regression only): TC-5.1, TC-5.2, TC-5.3, TC-5.4, TC-7.1, TC-7.2, TC-7.3, TC-7.4,
TC-7.5, TC-7.6, TC-7.7, TC-7.8.
