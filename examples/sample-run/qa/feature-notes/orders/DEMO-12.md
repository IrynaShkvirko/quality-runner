# DEMO-12 · Rename an order

> Created: 2026-11-07
> Updated: 2026-11-07
> Status: 🔄 in progress
> Run: `qa/feature-flow/runs/2026-11-07-orders-web.md`

> **Structure — three kinds of data, each in its own place** (skill `SKILL.md` §"Cross-cutting objects"):
> **state** — §1 · **knowledge** — §2–§5 · **events** — §6, §7. Provenance — one line per fact here, in full — in the
> run journal, block "Provenance". All code paths below are relative to the `orders-api` repository.

---

## 1. Progress — what was done and where we stopped

### Done
- [x] P1 — gate passed 2026-11-07: scope = renaming (Rename button + server rules: role, CRM, cancelled, length, duplicate name) and the name in the order list; list and single-order view — regression only; CRM sync and work sheet print — excluded (no code)
- [x] P2 — gate passed 2026-11-07: the 4 PM questions (what counts as "the same name", what the 25 counts, why the "who renamed" record is kept, whether cancelled orders block names) are sent now — the human sends them (tracker create = human); testing goes ahead on current behavior meanwhile, affected cases record what happens. Interpretations OK: name text lost in the list = bug; empty name refused = design
- [x] P3 — gate passed 2026-11-07: the set of 53 cases and the coverage map accepted as is (no cuts, nothing deferred); sample TC-1.1 form accepted (save proven by the name after reload + sign-in, the other orders unchanged; length boundaries as pairs 25/26 and 1/0); no known-bugs list exists — reproducers come only from this run's candidates (BUG-1…3)
- [x] P4 — gate passed 2026-11-07: live plan accepted as recommended — 41 cases in the Remainder order (12 server-only cases closed by the code, re-opened if TC-1.1 shows the running server differs from the code), the 3 seeded accounts, env `local` only, database reset before each renaming group; the two request-body defects (null → "None", non-object body → no answer) stay as notes outside the run, like the viewer gap
- [ ] P5 — card plan YYYY-MM-DD: {permission for actions} · gate P5→P6 YYYY-MM-DD: {decision on findings}
- [ ] P6 — closed YYYY-MM-DD: {dispositions}

### Where we stopped
> Phase 4 (Verify, static) closed: gate P4→P5 passed 2026-11-07 — 53 verdicts in `qa/test-cases/orders/regression-v1.0.md` (12 ✅ · 7 🔴 · 29 🟡 · 5 🔵), Remainder of 41 at the end of the file; BUG-1 widened (TC-4.3) and narrowed (execution live), BUG-2 runtime-dependent (ICU), BUG-3 mechanism confirmed; TRACE for 8 boundaries in §2. Next — Phase 5 (Execute).

### Next
- [ ] Phase 5 — live verification of the 41 Remainder cases (card plan gate first; UI cases need a human with a browser), in a fresh session
- [ ] PM answers to decision-list items 1–4 → update the affected rules' edges and cases TC-1.4, TC-2.4, TC-3.3, TC-3.7, TC-8.2 before Phase 5

---

## 2. Where it lives in the code

### Explore fixations
- Spec: ticket DEMO-12 (`tickets/DEMO-12.md`: description + 2 comments — PM, Dev) · parent / subtasks: none (tracker = files, no hierarchy) · 0 subtasks read
- Platform: web (given in the command)
- Source of truth: default order of `cfg.truth` — ticket → API docs (`docs/`) → backend handlers (`src/`) → migrations; no deviation
- Scope (ownership): the whole `orders-api` repository is the product (one backend + one static page). The external CRM is a foreign product: no CRM code exists in the repository; only the `source = 'crm'` value represents it. No legacy marker (`cfg.truth.legacy_marker` = none) — all code is equal.
- Feature type: CRUD — one field (`orders.name`) of one entity is edited; the feature reads `status`/`source` as gates but writes no state (the only `UPDATE` in the repo is `src/routes_rename.py:27`).
- Slice: BE `daedc84` (working copy, branch `main`, clean) · FE `daedc84` (same repository) · drift 0/0 — env `local` runs from this working copy; no remote, `cfg.repos.deployed_ref` = none; served `app.js` and `index.html` are byte-identical to the working copy
- Commits under the ticket: `5287bcb` (API + rules + migration 002 + docs, 2026-10-14) · `e5553d0` (Rename button, 2026-10-15) — both in the slice
- Docs: `docs/order-rename.md` — the six rename rules (who / name 1–25 after trim / unique per org ignoring case / CRM read-only / cancelled closed / other org → 404) + the UI rule "Rename button for allowed orders, none for a viewer" · `docs/api.md` — roles, 404 for another org, order fields; its endpoint table has no `PATCH` and its field list has no `renamed_at`/`renamed_by`

### Backend
- Routes: `PATCH /api/orders/{order_id}` → `rename_order` (`src/routes_rename.py:10-33`). Neighbours used by the screen: `GET /api/me` (`src/routes_orders.py:9-11`), `GET /api/orders` (`src/routes_orders.py:14-17`), `GET /api/orders/{order_id}` (`src/routes_orders.py:20-26`)
- Services: none — the handler talks to SQLite directly
- Schemas / Validators: inline in the handler, `src/routes_rename.py:12-15` (`MAX_NAME = 25`, `src/routes_rename.py:7`)
- Request pipeline: `src/app.py:43-62` — token → user, JSON body parse, route match, handler; methods served: `GET`, `PATCH` only (`src/app.py:72`)
- Migrations: `migrations/001_init/up.sql:15-22` (table `orders`), `migrations/002_order_rename/up.sql:2-4` (columns `renamed_at`, `renamed_by`; index `orders_org_name_ci`)
- DB objects: `index orders_org_name_ci · current: 002_order_rename · revisions total: 1 · historical: none` — present in the live database (journal, Provenance)

### Frontend
- Pages: `src/static/index.html:1-14` — one page: token field + Sign in, orders table (#, Name, Status, Source, action column), message line
- API client: `api()` in `src/static/app.js:5-12` — `fetch` with `Authorization: Bearer` and JSON body
- Hooks: not applicable (plain JS)
- Validation: none on the client — `prompt` text says "up to 25 characters" (`src/static/app.js:36`), nothing checks it; visibility gate `canRename` (`src/static/app.js:14-16`)

### Actual behavior
- **Sign-in (page):** the token from the field is trimmed and checked with `GET /api/me`; on non-200 the error text is shown, otherwise `email (role)` and the list loads (`src/static/app.js:43-50`). The token lives only in a JS variable — a reload signs out (`src/static/app.js:2`).
- **Authentication (server):** `Authorization` minus the `Bearer ` prefix, trimmed, looked up in `users.token`; no match or empty → `401 {"error":"sign in first"}` before anything else (`src/app.py:47-50`).
- **Body parse:** body read only when `Content-Length` > 0; invalid JSON → `400 "body is not JSON"` (`src/app.py:51-57`). No body → `body = None`.
- **Unknown route** → `404 "no such endpoint"` (`src/app.py:58-60`). Any method other than GET/PATCH is not handled by the app (`src/app.py:72`) — answered by the stdlib server (no app code).
- **Rename — order of checks** (`src/routes_rename.py:11-33`):
  1. `name = str(body.get("name", "")).strip()`; empty or `len > 25` → `400 "name must be 1-25 characters"` (`:12-15`). This runs **before** the order is looked up, so an invalid name on someone else's or a missing order answers 400, not 404.
  2. order looked up by `id` AND the caller's `org_id`; none → `404 "order not found"` (`:17-20`).
  3. `source == 'crm'` → `409 "orders imported from the CRM are read-only"` (`:21-22`).
  4. `status == 'cancelled'` → `409 "a cancelled order cannot be renamed"` (`:23-24`). `open` and `completed` pass.
  5. `UPDATE orders SET name, renamed_at = datetime('now'), renamed_by = caller id WHERE id = ?` + commit (`:27-29`); any `sqlite3.IntegrityError` → `409 "another order in your organization already has this name"` (`:30-31`).
  6. `200` with the whole row, re-read by `id` (`:32-33`; `order_json` = all columns, `src/routes_orders.py:5-6`).
- **No role check in the rename handler**: `src/routes_rename.py:10-33` never reads `ctx.user["role"]`; the caller's role is used nowhere on the server path (`src/app.py:43-62` passes the user row through). The only role condition is the page's `canRename` (`src/static/app.js:15`).
- **Uniqueness** is held by the database, not by code: unique index on `(org_id, lower(name))` (`migrations/002_order_rename/up.sql:4`). The stored value is the trimmed name, so the index compares trimmed names. Renaming an order to its own current name updates the same row and does not clash with itself.
- **Name type:** `str(...)` turns any JSON value into text before the checks — a number, `true`, `null` (`"None"`), an object or a list all become a string (`src/routes_rename.py:13`). A body that is JSON but not an object (array, string, number) has no `.get` → the handler raises; there is no exception handling around the handler call (`src/app.py:61`).
- **Audit fields:** `renamed_at` (SQLite `datetime('now')`, UTC text) and `renamed_by` (user id, FK to `users`) are written on every successful rename (`src/routes_rename.py:27`); they come back in all order answers (`GET` too) but the page does not show them (`src/static/app.js:24`).
- **Order list (page):** each order is a row; the cell text is built by `innerHTML` from `o.id`, `o.name`, `o.status`, `o.source` without escaping (`src/static/app.js:24`). A **Rename** button is added when `canRename(o)`: role `manager` and `source !== 'crm'` and `status !== 'cancelled'` (`src/static/app.js:14-16, 25-30`).
- **Rename (page):** a native `prompt("New name (up to 25 characters)", current name)` (`src/static/app.js:36`); Cancel → nothing is sent (`:37`); otherwise `PATCH` with `{name}` as typed (empty string included); the message line shows `Saved` on 200, otherwise the server's `error` text; the list reloads in both cases (`:38-40`).
- **Visibility of other organizations:** list and view filter by the caller's `org_id` (`src/routes_orders.py:16, 22-23`); rename too (`src/routes_rename.py:17-18`).
- **Seed** (`src/db.py:14-20`): North (org 1) — `Brake service` open/app, `Oil change` open/app, `Fleet inspection` completed/app, `Tyre swap` cancelled/app, `CRM-1042 Clutch job` open/crm; South (org 2) — `Brake service` open/app. The live database has exactly these 6 orders, none renamed yet.
- **Alive/dead:** all rename code is reachable — the route is registered at start (`src/app.py:19-20`), the page calls it (`src/static/app.js:38`).

### System boundaries
- JSON body (client / any HTTP caller) · declared: `{"name": "<string>"}` (`docs/order-rename.md:3`) · used: `str(body.get("name",""))` coerces any type to text (`src/routes_rename.py:13`); a non-object body breaks `.get` (`src/routes_rename.py:12-13`)
- Validation — Python `str.strip()` + `len()` · declared: "leading and trailing spaces are removed; 1–25 characters" (`docs/order-rename.md:8`) · used: `src/routes_rename.py:13-14` — `strip()` removes all Unicode whitespace (not only spaces), `len()` counts code points, not what the user sees as characters
- DB function — SQLite `lower()` in the unique index · declared: "ignoring case" (`docs/order-rename.md:9-10`) · used: `migrations/002_order_rename/up.sql:4` — built-in `lower()` folds ASCII letters only (no ICU extension is loaded, `src/db.py:24-28`)
- DB driver — path parameter `order_id` is a string (`[^/]+`, `src/router.py:10`) compared with an `INTEGER` column (`src/routes_rename.py:17-18, 27, 32`) — SQLite type affinity decides the match
- DB driver — `sqlite3.IntegrityError` · declared meaning in code: "same name" · used: `src/routes_rename.py:30-31` maps every integrity error of the `UPDATE` to the duplicate-name message
- DB clock — `datetime('now')` · declared: "when" (`docs/order-rename.md:17`) · used: `src/routes_rename.py:27` — UTC text without a zone marker
- Browser native dialog — `window.prompt` returns `string | null` · used: `src/static/app.js:36-38` (null → stop; anything else, untrimmed, goes to the server)
- Server text → HTML — order fields inserted with `innerHTML` (`src/static/app.js:24`) and the error text with `textContent` (`src/static/app.js:39`)

**TRACE (P4, slice `daedc84`; `cfg.qa.cheatsheets` = none → an untraced boundary defaults to needs-runtime):**
- boundary JSON body → `name` (client / any caller, declared `{"name": "<string>"}`) → static-fail (server-only path, no case): `name = str(body.get("name", "")).strip()` (`src/routes_rename.py:13`) — `{"name": null}` stores the order name "None" (4 characters pass); a non-empty non-object body (`[1]`, `"x"`, `true`) has no `.get` → the exception leaves `handle_any` unguarded (`src/app.py:61`) → the request gets no answer. Falsy bodies (`null`, `[]`, `""`, `0`) become `{}` via `ctx.body or {}` (`:12`) → 400. The page always sends `{name: <string>}` (`src/static/app.js:38`) → no screen path; §6 "routed outside"
- boundary Python `strip()` / `len()` over Unicode (declared "spaces removed; 1–25 characters") → needs-runtime: `str(...).strip()` / `len(name) > MAX_NAME` (`src/routes_rename.py:13-14`) — by the code all Unicode whitespace is trimmed and code points are counted; TC-2.4, TC-2.7, TC-2.10 confirm live
- boundary SQLite `lower()` in `orders_org_name_ci` (declared "ignoring case") → needs-runtime: `lower(name)` (`migrations/002_order_rename/up.sql:4`), no extension loaded (`src/db.py:24-28`) — ASCII-only unless the library was built with ICU; BUG-2, TC-3.7 step 4
- boundary path `order_id` text vs `INTEGER PRIMARY KEY` (`src/router.py:10`) → cleared for cross-shop reach: lookup `WHERE id = ? AND org_id = ?` (`src/routes_rename.py:17-18`) — no spelling can match another shop's row (TC-7.4 ✅); needs-runtime for own-shop spellings (`02`, `2.0` → order 2?) — not asked by any case
- boundary `sqlite3.IntegrityError` → "same name" (declared: duplicate) → cleared: for this `UPDATE` only `orders_org_name_ci` can fail — `name` non-empty (NOT NULL holds), `renamed_by` = the caller's existing id (FK holds), `status`/`source` not written (CHECKs hold) (`src/routes_rename.py:27`, `migrations/001_init/up.sql:15-22`). Side effect: no rollback after the refusal (`src/routes_rename.py:30-31`) — the statement leaves no change; the open transaction matters only for TC-3.5 / TC-3.12 (🔵)
- boundary DB clock `datetime('now')` (declared "when") → cleared for the page: no consumer shows it (`src/static/app.js:24` renders id, name, status, source only); API readers get UTC text without a zone mark — TC-8.1 compares it live
- boundary `window.prompt` → `string | null` → cleared: `if (name === null) return;` (`src/static/app.js:37`); any string, untrimmed, goes to the server, which trims (`src/routes_rename.py:13`); whether the browser's Cancel really yields `null` — TC-1.3 live
- boundary server text → HTML → static-fail: `` tr.innerHTML = `…<td>${o.name}</td>…` `` (`src/static/app.js:24`) — BUG-1; the error line is cleared: `.textContent = … data.error` (`src/static/app.js:39`)

### Interacts with / depends on
- Orders list and view (`src/routes_orders.py`) — the renamed name is what the list and the order view return
- Users / roles (`users.role`, `users.org_id`, `users.token`) — who may rename and which organization's orders they see
- External CRM — represented only by `orders.source = 'crm'`; no sync code in the repository (the ticket's "CRM overwrites the name on every sync" has no implementation here)
- Work sheet print (ticket: "the name is printed on the work sheet") — no print code in the repository

### Anchors (full list — carrier of completeness, input to Phase 3)
Mechanical checks (Phase 1 Step 3a): anchors-check — table `orders`: 7 of 7 constrained columns in the map, uncovered 0; shared `users`: 3 named, all exist · routes: **no verdict** from the script (it parses only JS/TS routers) → counted by hand: 4 `@router` routes in `src/`, 4 in "Entry points", uncovered 0 · task-commits-check — 2 commits, 5 files, 5 mentioned, 0 not mentioned, 0 outside the slice, no SCOPE BOUNDARY line · excluded: none · not checked mechanically: data-layer operations · states · permissions · integration edges · UI affordances · validation-schema names · SQL outside migrations/**/up.sql · surfaces the map did not mention at all
Reverse check against the task: 8 of the task's requirements, 8 in the map — (1) manager renames from the order list → Rename button + `PATCH`; (2) at most 25 characters → `MAX_NAME`; (3) no two orders of one shop with the same name → unique index; (4) CRM orders keep the CRM name → 409 for `crm` (the sync itself has no code — §5 limits); (5) viewers only look → page hides the button, server has no role check; (6) PM: cancelled left alone → 409 for `cancelled`; (7) PM: completed may get a typo fix → allowed on server and page; (8) Dev: `PATCH /api/orders/{id}` + `docs/order-rename.md` → present.
Surfaces in the user's words: Sign-in with a token; order list (name, status, source); Rename button on an order row; the browser's "New name" popup with OK / Cancel; the message line under the list ("Saved" or the reason).
Excluded: none.
- Entry points (routes / data-layer operations / webhooks / schedulers):
  - `PATCH /api/orders/{order_id}` — `src/routes_rename.py:10`
  - read paths that show the result: `GET /api/orders` (`src/routes_orders.py:14`), `GET /api/orders/{order_id}` (`src/routes_orders.py:20`), `GET /api/me` (`src/routes_orders.py:9`)
  - data-layer operations: `SELECT … FROM orders WHERE id AND org_id` (`src/routes_rename.py:17`), `UPDATE orders SET name, renamed_at, renamed_by` (`src/routes_rename.py:27`), re-read `SELECT … WHERE id` (`src/routes_rename.py:32`)
  - webhooks / schedulers / queues: not applicable (none in the repository; CRM sync has no code)
- States + transitions:
  - `orders.status`: `open` · `completed` · `cancelled` (CHECK, `migrations/001_init/up.sql:19`) — the feature reads it, writes no transition; rename allowed for `open`, `completed`; refused for `cancelled` (`src/routes_rename.py:23`)
  - `orders.source`: `app` · `crm` (CHECK, `migrations/001_init/up.sql:20`) — rename refused for `crm` (`src/routes_rename.py:21`)
  - "renamed" marker: `renamed_at`/`renamed_by` empty → set on every successful rename, overwritten on the next (`src/routes_rename.py:27`)
- Fields + constraints (validation schemas / DB constraints):
- Request body field `name`: coerced to text, trimmed, 1–25 code points (`src/routes_rename.py:13-14`); client side — no validation (`src/static/app.js:36-38`)
- `orders` (own table; `migrations/001_init/up.sql:15-22` + `migrations/002_order_rename/up.sql:2-4`):
  - `id` — INTEGER PRIMARY KEY (`migrations/001_init/up.sql:16`)
  - `org_id` — NOT NULL, FK → orgs (`migrations/001_init/up.sql:17`)
  - `name` — TEXT NOT NULL (`migrations/001_init/up.sql:18`); unique per org on lower(name) — index `orders_org_name_ci` (`migrations/002_order_rename/up.sql:4`)
  - `status` — NOT NULL DEFAULT 'open' CHECK in (open, completed, cancelled) (`migrations/001_init/up.sql:19`)
  - `source` — NOT NULL DEFAULT 'app' CHECK in (app, crm) (`migrations/001_init/up.sql:20`)
  - `created_at` — NOT NULL DEFAULT datetime('now') (`migrations/001_init/up.sql:21`)
  - `renamed_at` — TEXT, nullable, no default (`migrations/002_order_rename/up.sql:2`)
  - `renamed_by` — INTEGER, nullable, FK → users (`migrations/002_order_rename/up.sql:3`)
- Shared: `users.role` (CHECK manager/viewer), `users.org_id`, `users.token` (`migrations/001_init/up.sql:9-12`)
- Permission surface (role × action):
  - Role mapping: application role = `users.role` (`cfg.roles.app_role_source`); the token is an opaque string looked up in `users.token` (`src/app.py:47-48`), so the request's role is exactly the DB row's role — checked live via `GET /api/me` for all 3 seeded users (journal)
  - manager × rename own-org order — server: allowed (no role check, `src/routes_rename.py:10-33`); page: button shown when `canRename` (`src/static/app.js:15`)
  - viewer × rename own-org order — server: **no role check** — the same path as a manager (`src/routes_rename.py:10-33`); page: button hidden (`src/static/app.js:15`); docs: `403` (`docs/order-rename.md:7`)
  - any role × rename another org's order — server: `404` via `org_id` filter (`src/routes_rename.py:17-20`); page: such orders are never listed (`src/routes_orders.py:16`)
  - no token / unknown token × any `/api` call — `401` (`src/app.py:47-50`)
  - any role × view/list — own org only (`src/routes_orders.py:16, 22-23`)
- Integration edges (where it writes / where it reads from):
  - writes `orders.name`, `orders.renamed_at`, `orders.renamed_by` — call site: `src/routes_rename.py:27`
  - reads `orders` (gate on `org_id`, `source`, `status`) — call site: `src/routes_rename.py:17`
  - reads `users` (caller id, org) — call site: `src/app.py:48`
  - `renamed_by` → `users.id` FK — no consumer on this platform (the page never shows it; returned by the API only)
  - renamed name → order list — call site: `src/static/app.js:19, 24`
  - renamed name → CRM — no consumer on this platform (no sync code)
  - renamed name → work sheet print — no consumer on this platform (no print code)
- UI affordances (buttons / fields / actions):
  - Token field + **Sign in** (`src/static/index.html:7`, `src/static/app.js:43-50`) — scaffolding for the feature
  - **Rename** button — one render point only, per order row, shown when role = manager AND source ≠ crm AND status ≠ cancelled (`src/static/app.js:25-30`)
  - Native prompt "New name (up to 25 characters)", prefilled with the current name; OK / Cancel (`src/static/app.js:36-37`)
  - Message line — `Saved` or the server's error text (`src/static/index.html:11`, `src/static/app.js:39`)
  - Name cell in the orders table — where the new name appears after the reload (`src/static/app.js:24, 40`)

---

## 3. Define (Phase 2 — validated oracle for Phase 3)

> Filled by **Phase 2** by the method in the skill's `phases/2-define.md`.
> Block order: **🔍 decision list → purpose → rules**. Full format — in the method.

### 🔍 Decision list (the human validates judgments, not text)
⛔ Disposition ≠ ticket: 🟢 is only an interpretation; the candidate is confirmed live in Phase 5, the ticket — only in Phase 6 after the human's approval.

**🟢 You can decide (QA) — ✓bug / ✓design:**
- **A name with angle brackets is not shown as it was typed.** A manager can name an order, for example, "Van 7 <urgent>". The order list then shows only "Van 7": the part in angle brackets disappears. A name written as a piece of web page code is even run by the browser of every colleague who opens the list. Names imported from the CRM are shown the same way. The name exists so the team can read it, so my decision is: **bug**. The list must show exactly the text that was saved. What it changes: the test cases expect the name to be shown character for character, and the case "page code in a name" is also recorded in the security backlog.
- **A name made only of spaces is refused.** The system trims spaces from both ends of a new name and refuses an empty result with "name must be 1-25 characters". The ticket does not say this; the developer documentation does. An order without a name cannot be found in the list. My decision: **design** (correct behavior).

**🔴 Escalate to client/PM:**
_Not checked against the tracker for duplicates: the project has no tracker search._
1. **When do two names count as "the same"?** The ticket says two orders of one shop must not have the same name, because the team mixes them up. Right now the system treats "Oil change" and "oil change" as the same name and refuses the second. It does not treat as the same: names that differ only in extra spaces in the middle ("Oil  change" with two spaces), and names with accented capital letters ("ÖLWECHSEL" and "ölwechsel"). Should these also count as the same name and be refused, or is the current rule (plain letters, any case) enough for the shop? The answer decides whether such near-duplicates are a defect or accepted behavior.
   *Legacy silent:* no previous implementation exists (no-legacy) · Disposition: 🔴 residual — a rule for the future
2. **What does "at most 25 characters" count?** The limit exists because the name is printed on the work sheet, and printing is not part of this system, so we cannot check what really fits on the sheet. The system counts stored symbols. Some letters and all emoji take more than one symbol, so a name that looks 24 characters long on the screen can be refused, and such a name may print wider or narrower than a plain one. Should the 25 count what a person sees on the screen, what fits on the printed sheet, or is the current counting acceptable? The answer sets the expected result for names with accented letters or emoji.
   *Legacy silent:* no previous implementation exists (no-legacy) · Disposition: 🔴 residual — why the business needs this
3. **Who renamed the order, and when: only the last time, and nobody can see it.** On every rename the system stores who did it and when. A new rename overwrites the previous record, so only the last one is kept, and the order list does not show this information to anyone. Why does the business keep it: for a dispute ("who changed my order?"), for an audit, or for nothing yet? If someone must be able to see it, or the full history must be kept, the current behavior is incomplete. If not, it is accepted as is.
   *Legacy silent:* no previous implementation exists (no-legacy) · Disposition: 🔴 residual — why the business needs this
4. **Does a cancelled order keep its name forever?** A cancelled order cannot be renamed, and today it still counts when the system looks for a name that is already taken. So if "Tyre swap" was cancelled, no other order of the same shop can ever be called "Tyre swap". The same is true for names of orders imported from the CRM. Is that what the shop wants, or should cancelled orders stop blocking their name? The answer decides whether this is a defect or accepted behavior.
   *Legacy silent:* no previous implementation exists (no-legacy) · Disposition: 🔴 residual — a rule for the future

**🧪 Decided on an empirical assumption:**
- Item 1 above describes accented capital letters as "not the same name", and item 2 describes some letters as taking more than one symbol. Both come from reading how the database and the programming language behave, not from watching this system run. Phase 5 checks it through the server: rename one North order to "Ölwechsel" and another to "ÖLWECHSEL", and send a name that looks 25 characters long but has accents typed as separate marks. If the system behaves differently, items 1 and 2 are rewritten before they go to the PM. `assumption`

### Purpose (feature purpose)
- What/who/why: Renaming lets a shop manager replace the quick name of an order ("Brake service") with a clearer one ("Brake service — Van 7"), so the team finds the right job in the order list. Managers change names; front-desk viewers only read them. The name is also printed on the work sheet (outside this system), and for orders imported from the CRM the name belongs to the CRM. · Distinction: the order **name** (free text the shop chooses, editable) ≠ the order **number** (`#id`, fixed, what the system identifies the order by) ≠ the **CRM name** (owned by the external system, read-only here).
- Consumers: the order list of every user of the same organization (manager and viewer); the single-order answer of the server; the printed work sheet (outside this system, no code); the CRM (overwrites the names of its own orders — no code here).
- Edges (FK): `orders.renamed_by → users` — the last renamer; this system has no way to delete a user, so the fate of the record on user deletion is not reachable · `orders.org_id → orgs` — the order belongs to one shop, a rename does not change it. Orders are never deleted or merged in this system → no data-fate question.

### Rules
#### R-REN-01  A viewer cannot rename an order
- statement:   A user with the viewer role cannot change the name of any order.
- evidence:    `src/routes_rename.py:10-33` — the handler never reads the caller's role; `src/static/app.js:15` — the page hides the button for a viewer
- oracle:      corroborated — ticket DEMO-12: "viewers (front-desk staff) only look, they do not change orders"; permissions matrix `orders-api/docs/api.md:11`: "`viewer` | see the orders of their organization; changes nothing"
- consequence: front-desk staff change a job's name, and managers no longer find the order or open the wrong one [data]. **Affordance check:** the page offers a viewer no Rename button, so a viewer reaches this only by calling the server directly → server characterization (defense-in-depth), recorded in the security backlog.
- risk:        L2×I4=8 → Medium
- ↯ oracle≠is: oracle=a viewer is refused (`docs/order-rename.md:7`: "A `viewer` gets `403`"); is=the server applies no role check and renames for a viewer → flag (Phase 3 formalizes BUG-N)
- edges:       Edge Case #1 — A viewer looks for a way to rename   [class: authorization · new]
               Given: Victor, a viewer of North Garage, has signed in and sees the North order list.
               When:  he looks at every order row, including open and completed orders.
               Then:  no row offers him a way to rename the order.
               Edge Case #2 — A viewer sends the rename request directly   [class: authorization · new]
               Given: Victor, a viewer of North Garage, has his sign-in token.
               When:  he sends a request to rename the open order "Oil change" to "Oil change 2" straight to the server.
               Then:  the system refuses the request and the order keeps the name "Oil change".
               Edge Case #3 — A manager who becomes a viewer   [class: boundary · new]
               Given: a user's role is the only thing that separates a manager from a viewer, and this system has no screen that changes a role.
               When:  we look for a way to change a role during a session.
               Then:  n/a: no role change exists in this system; the boundary is only the two seeded roles.
               n/a (Medium, class not touched by the rule): uniqueness · cascade on delete · concurrency · volume · encoding/i18n
- questions:   —

#### R-REN-02  A name is at most 25 characters long
- statement:   A new order name longer than 25 characters is refused.
- evidence:    `src/routes_rename.py:7` `MAX_NAME = 25`; `src/routes_rename.py:13-15` — trim, then `len(name) > 25` → refused; `src/static/app.js:36` — no check on the page
- oracle:      corroborated — ticket DEMO-12: "the name is short (it is printed on the work sheet): at most 25 characters" (skeptic: lower → candidate for the earlier wording with "counted after removing spaces"; that part is now R-REN-14)
- consequence: a long name does not fit on the printed work sheet, the mechanic gets a cut-off job title [data]
- risk:        L4×I2=8 → Medium
- edges:       Edge Case #1 — Exactly 25 characters   [class: boundary · new]
               Given: a North manager renames the open order "Oil change".
               When:  the manager enters a new name of exactly 25 characters and confirms.
               Then:  the order gets the new name, all 25 characters of it.
               Edge Case #2 — 26 characters   [class: boundary · new]
               Given: a North manager renames the open order "Oil change".
               When:  the manager enters a new name of 26 characters and confirms.
               Then:  the system refuses the name, says the name must be 1–25 characters, and the order keeps "Oil change".
               Edge Case #3 — Accented letters and emoji in a long name   [class: encoding/i18n · new]
               Given: a North manager renames the open order "Oil change".
               When:  the manager enters a name that looks 25 characters long on the screen and contains accented letters or an emoji.
               Then:  the system counts the name the way the PM decides (decision list, item 2); until then the case only records what happens.
               n/a (Medium, class not touched by the rule): uniqueness · cascade on delete · concurrency · volume · authorization
- questions:   🔴 2

#### R-REN-03  A name cannot be empty
- statement:   A new order name that is empty after removing spaces at both ends is refused.
- evidence:    `src/routes_rename.py:13-15` — trim, then empty → refused; `src/static/app.js:38` — the page sends an empty string as typed
- oracle:      candidate — developer documentation of the same change, `orders-api/docs/order-rename.md:8`: "leading and trailing spaces are removed; the result must be 1–25 characters"
- consequence: an order without a visible name cannot be found or told apart in the list [data]
- risk:        L3×I2=6 → Medium
- edges:       Edge Case #1 — The name is erased   [class: boundary · new]
               Given: a North manager opens Rename on the open order "Oil change".
               When:  the manager clears the field completely and confirms.
               Then:  the system refuses the name and the order keeps "Oil change".
               Edge Case #2 — Only spaces   [class: boundary · new]
               Given: a North manager opens Rename on the open order "Oil change".
               When:  the manager replaces the name with five spaces and confirms.
               Then:  the system refuses the name and the order keeps "Oil change".
               Edge Case #3 — Only invisible spacing characters   [class: encoding/i18n · new]
               Given: a North manager opens Rename on the open order "Oil change".
               When:  the manager pastes a name made only of a tab and a non-breaking space and confirms.
               Then:  the system refuses the name, because nothing readable remains, and the order keeps "Oil change".
               Edge Case #4 — A single character   [class: boundary · new]
               Given: a North manager opens Rename on the open order "Oil change".
               When:  the manager enters the one-letter name "X" and confirms.
               Then:  the order gets the name "X".
               n/a (Medium, class not touched by the rule): uniqueness · cascade on delete · concurrency · volume · authorization
- questions:   —

#### R-REN-04  Two orders of one shop cannot have the same name
- statement:   Within one organization no two orders have the same name.
- evidence:    `migrations/002_order_rename/up.sql:4` — unique index on organization + name; `src/routes_rename.py:30-31` — the clash is answered "another order in your organization already has this name"
- oracle:      corroborated — ticket DEMO-12: "two orders of one shop must not have the same name, otherwise the team mixes them up"
- consequence: two jobs with one name in one shop — the team works on the wrong vehicle or bills the wrong customer [data]
- risk:        L4×I3=12 → High
- edges:       Edge Case #1 — The name of another order of the same shop   [class: uniqueness · new]
               Given: North Garage has the orders "Brake service" and "Oil change".
               When:  a North manager renames "Oil change" to "Brake service".
               Then:  the system refuses, says another order of the organization already has this name, and the order keeps "Oil change".
               Edge Case #2 — The same name with spaces around it   [class: uniqueness · new]
               Given: North Garage has the order "Brake service".
               When:  a North manager renames "Oil change" to "  Brake service  " with spaces at both ends.
               Then:  the system refuses the name as a duplicate of "Brake service".
               Edge Case #3 — Renaming an order to its own name   [class: uniqueness · new]
               Given: North Garage has the order "Oil change".
               When:  a North manager renames "Oil change" to "Oil change" without changes.
               Then:  the system accepts it and the order keeps its name; the order does not clash with itself.
               Edge Case #4 — The name of a cancelled or CRM order   [class: uniqueness · new]
               Given: North Garage has the cancelled order "Tyre swap" and the CRM order "CRM-1042 Clutch job".
               When:  a North manager renames "Oil change" to "Tyre swap".
               Then:  the system follows the PM's answer (decision list, item 4); until then the case records what happens (today: refused, the cancelled order still holds the name).
               Edge Case #5 — A freed name can be taken again   [class: boundary · new]
               Given: North Garage has the order "Oil change" and no order named "Oil service".
               When:  a North manager renames "Oil change" to "Oil service", and then renames "Brake service" to "Oil change".
               Then:  both renames succeed: the old name is free as soon as its order got a new one.
               Edge Case #6 — Two managers take the same name at once   [class: concurrency · new]
               Given: two managers of North Garage rename two different orders at the same moment.
               When:  both enter the new name "Van 7 service" and confirm at the same time.
               Then:  exactly one rename succeeds; the other manager is told the name is taken.
               Edge Case #7 — Deleting an order   [class: cascade on delete]
               Given: orders cannot be deleted in this system.
               When:  —
               Then:  n/a: no delete exists, so no name is freed by a delete.
               Edge Case #8 — Many orders in one shop   [class: volume]
               Given: the shop has five orders in the seed.
               When:  —
               Then:  n/a: the clash check is done by the database for one name at a time; the number of orders does not change the rule. Recorded as not tested.
               Edge Case #9 — Accented capitals and double spaces   [class: encoding/i18n · new]
               Given: North Garage has an order named "Ölwechsel".
               When:  a North manager renames another order to "ÖLWECHSEL", or to "Brake  service" with two spaces in the middle.
               Then:  the system follows the PM's answer (decision list, item 1); until then the case records what happens.
               Edge Case #10 — A viewer tries a taken name   [class: authorization]
               Given: —
               When:  —
               Then:  n/a: who may rename is R-REN-01; uniqueness does not depend on the role.
- questions:   🔴 1, 🔴 4

#### R-REN-05  The same-name check ignores letter case
- statement:   Two names that differ only in upper or lower case letters count as the same name within one organization.
- evidence:    `migrations/002_order_rename/up.sql:4` — index on `lower(name)`; SQLite `lower()` folds only plain Latin letters (no extension loaded, `src/db.py:24-28`)
- oracle:      candidate — developer documentation of the same change, `orders-api/docs/order-rename.md:9-10`: "ignoring case (\"Oil change\" and \"oil change\" clash)"
- consequence: "Oil change" and "oil change" side by side in one list — the team mixes them up [data]
- risk:        L3×I3=9 → Medium
- ↯ oracle≠is: oracle=any case difference is ignored; is=only plain Latin letters are folded, "ÖLWECHSEL" and "ölwechsel" do not clash (read from code and tool documentation, not observed) → flag (Phase 3 formalizes BUG-N), pending decision list item 1
- edges:       Edge Case #1 — Plain letters in another case   [class: uniqueness · new]
               Given: North Garage has the order "Oil change".
               When:  a North manager renames "Brake service" to "OIL CHANGE".
               Then:  the system refuses the name as a duplicate.
               Edge Case #2 — Accented letters in another case   [class: encoding/i18n · new]
               Given: North Garage has an order named "Ölwechsel".
               When:  a North manager renames another order to "ÖLWECHSEL".
               Then:  the system follows the PM's answer (decision list, item 1); until then the case records what happens.
               n/a (Medium, class not touched by the rule): boundary · cascade on delete · concurrency · volume · authorization
- questions:   🔴 1

#### R-REN-06  Different shops may use the same name, and do not learn each other's names
- statement:   Orders of different organizations may have the same name, and a rename never tells a user which names another organization uses.
- evidence:    `migrations/002_order_rename/up.sql:4` — the index includes the organization; `src/db.py:14-20` — North and South both have "Brake service"; `src/routes_rename.py:30-31` — the clash message names only "your organization"
- oracle:      corroborated — ticket DEMO-12: "two orders of one shop must not have the same name" (the rule is per shop); permissions matrix `orders-api/docs/api.md:13`: "A user sees only the orders of their own organization"; project risk defaults: "cross-organization data access". Skeptic: confirmed; "may share a name" is inferred from the ticket's "of one shop" and said outright only in the developer docs of the same change (`orders-api/docs/order-rename.md:10`: "Orders of different organizations may share a name.") — the "do not learn" half rests directly on the permissions matrix
- consequence: a shop is refused a name because another shop uses it, and so learns what another shop works on [cross-entity]
- risk:        Critical by project default (cross-organization data access); L2×I5=10
- edges:       Edge Case #1 — A name used only by another shop   [class: uniqueness · new]
               Given: North Garage has the order "Oil change"; South Garage has no order with that name.
               When:  Sam, a South manager, renames South's "Brake service" to "Oil change".
               Then:  the rename succeeds; South now has "Oil change" and North still has its own "Oil change".
               Edge Case #2 — The same name in another case in another shop   [class: uniqueness · new]
               Given: North Garage has the order "Oil change".
               When:  Sam, a South manager, renames South's "Brake service" to "OIL CHANGE".
               Then:  the rename succeeds; the case-insensitive check stays inside one shop.
               Edge Case #3 — The answer does not reveal the other shop   [class: authorization · new]
               Given: North Garage has the order "Oil change"; South Garage has only its order "Brake service".
               When:  Sam, a South manager, renames South's "Brake service" to "Oil change".
               Then:  the answer contains only South's order and nothing about North Garage or its order.
               Edge Case #4 — Two shops take the same name at once   [class: concurrency · new]
               Given: a North manager and a South manager each rename one of their own orders.
               When:  both enter "Fleet job 12" and confirm at the same moment.
               Then:  both renames succeed, each in its own shop.
               Edge Case #5 — Exactly 25 characters in two shops   [class: boundary · new]
               Given: North Garage has an order with a 25-character name.
               When:  a South manager renames a South order to the same 25 characters.
               Then:  the rename succeeds.
               Edge Case #6 — Accented name in two shops   [class: encoding/i18n · new]
               Given: North Garage has an order named "Ölwechsel".
               When:  a South manager renames a South order to "Ölwechsel".
               Then:  the rename succeeds.
               Edge Case #7 — Deleting a shop or an order   [class: cascade on delete]
               Given: —
               When:  —
               Then:  n/a: neither shops nor orders can be deleted in this system.
               Edge Case #8 — Many shops   [class: volume]
               Given: —
               When:  —
               Then:  n/a: the seed has two shops; the rule is per shop and does not depend on their number. Recorded as not tested.
- questions:   —

#### R-REN-07  An order imported from the CRM cannot be renamed
- statement:   An order whose source is the CRM keeps its name: no user can rename it in this system.
- evidence:    `src/routes_rename.py:21-22` — refused "orders imported from the CRM are read-only"; `src/static/app.js:15` — no button for a CRM order
- oracle:      corroborated — ticket DEMO-12: "orders that came from the CRM keep the CRM's name — the CRM overwrites it on every sync anyway"
- consequence: the shop renames a CRM order, the next sync silently puts the old name back, and the team searches for a name that no longer exists [data]
- risk:        L3×I3=9 → Medium
- edges:       Edge Case #1 — No button on a CRM order   [class: authorization · new]
               Given: Maria, a North manager, sees the order "CRM-1042 Clutch job" imported from the CRM.
               When:  she looks at its row in the order list.
               Then:  the row offers no way to rename it.
               Edge Case #2 — A direct request for a CRM order   [class: authorization · new]
               Given: Maria, a North manager, has her sign-in token.
               When:  she sends a request to rename "CRM-1042 Clutch job" to "Clutch job" straight to the server.
               Then:  the system refuses, says CRM orders are read-only, and the order keeps its name.
               Edge Case #3 — A CRM order with an invalid name   [class: boundary · new]
               Given: Maria, a North manager, has her sign-in token.
               When:  she sends a request to rename the CRM order to an empty name straight to the server.
               Then:  the system refuses, and the order keeps its name (which refusal comes first is recorded).
               n/a (Medium, class not touched by the rule): uniqueness · cascade on delete · concurrency · volume · encoding/i18n
- questions:   —

#### R-REN-08  A cancelled order cannot be renamed
- statement:   An order with the status "cancelled" keeps its name: no user can rename it.
- evidence:    `src/routes_rename.py:23-24` — refused "a cancelled order cannot be renamed"; `src/static/app.js:15` — no button for a cancelled order
- oracle:      corroborated — ticket DEMO-12, PM comment: "cancelled orders are history, leave them alone"
- consequence: the history of a cancelled job changes after the fact, and a later dispute about it has no reliable record [data]
- risk:        L3×I3=9 → Medium
- edges:       Edge Case #1 — No button on a cancelled order   [class: authorization · new]
               Given: Maria, a North manager, sees the cancelled order "Tyre swap".
               When:  she looks at its row in the order list.
               Then:  the row offers no way to rename it.
               Edge Case #2 — A direct request for a cancelled order   [class: authorization · new]
               Given: Maria, a North manager, has her sign-in token.
               When:  she sends a request to rename "Tyre swap" to "Tyre swap — Van 3" straight to the server.
               Then:  the system refuses, says a cancelled order cannot be renamed, and the order keeps its name.
               Edge Case #3 — An order cancelled while the rename dialog is open   [class: concurrency]
               Given: —
               When:  —
               Then:  n/a: this system has no way to cancel an order; the status comes only from the seed.
               n/a (Medium, class not touched by the rule): boundary · uniqueness · cascade on delete · volume · encoding/i18n
- questions:   —

#### R-REN-09  A completed order can still be renamed
- statement:   A manager can rename an order with the status "completed".
- evidence:    `src/routes_rename.py:23` — only "cancelled" is refused; `src/static/app.js:15` — the button is shown for a completed order
- oracle:      corroborated — ticket DEMO-12, PM comment: "Completed ones may still get a typo fix"
- consequence: a typo in a completed job's name stays on the work sheet and the invoice [data]
- risk:        L3×I2=6 → Medium
- edges:       Edge Case #1 — Fixing a typo on a completed order   [class: authorization · new]
               Given: Maria, a North manager, sees the completed order "Fleet inspection".
               When:  she renames it to "Fleet inspection — Van 7".
               Then:  the order gets the new name and stays completed.
               Edge Case #2 — Completed order, name too long   [class: boundary · new]
               Given: Maria, a North manager, renames the completed order "Fleet inspection".
               When:  she enters a 26-character name.
               Then:  the system refuses the name like for any other order.
               n/a (Medium, class not touched by the rule): uniqueness · cascade on delete · concurrency · volume · encoding/i18n
- questions:   —

#### R-REN-10  Another shop's order cannot be renamed and looks as if it does not exist
- statement:   A user cannot rename an order of another organization, and the answer does not reveal that such an order exists.
- evidence:    `src/routes_rename.py:17-20` — the order is looked up by number and the caller's organization, otherwise "order not found"; `src/routes_rename.py:12-15` — an invalid name is refused before the lookup
- oracle:      corroborated — permissions matrix `orders-api/docs/api.md:13-14`: "an order of another organization answers `404`, as if it did not exist"; project risk defaults: "cross-organization data access"
- consequence: one shop changes another shop's job names, or learns which order numbers another shop has [cross-entity]
- risk:        Critical by project default (cross-organization data access); L2×I5=10
- edges:       Edge Case #1 — Renaming another shop's order   [class: authorization · new]
               Given: Sam, a South manager, knows the number of North's order "Oil change".
               When:  he sends a request to rename that order to "Hijacked" straight to the server.
               Then:  the system answers that the order does not exist, and North's order keeps "Oil change".
               Edge Case #2 — Another shop's order and an order that does not exist answer the same   [class: authorization · new]
               Given: Sam, a South manager, knows the number of a North order and a number no order has.
               When:  he sends the same valid rename request for both.
               Then:  both answers are identical, so he cannot tell which number exists.
               Edge Case #3 — Another shop's order with an invalid name   [class: boundary · new]
               Given: Sam, a South manager, knows the number of a North order and a number no order has.
               When:  he sends a rename request with a 26-character name for both.
               Then:  both answers are identical (today both are refused for the name before the order is looked up).
               Edge Case #4 — A strangely written order number   [class: encoding/i18n · new]
               Given: Sam, a South manager, knows the number of a North order, for example 2.
               When:  he sends the rename request with the number written as "02", "2.0" or " 2".
               Then:  the system still does not rename North's order.
               Edge Case #5 — A taken name in another shop's order   [class: uniqueness · new]
               Given: North Garage has the orders "Oil change" and "Brake service".
               When:  Sam, a South manager, sends a request to rename North's "Oil change" to "Brake service".
               Then:  the system answers that the order does not exist; it does not say the name is taken.
               Edge Case #6 — Two managers of different shops on one order number   [class: concurrency]
               Given: —
               When:  —
               Then:  n/a: an order belongs to one shop; the other shop's request never reaches it, so timing changes nothing.
               Edge Case #7 — Deleting an order or a shop   [class: cascade on delete]
               Given: —
               When:  —
               Then:  n/a: no delete exists in this system.
               Edge Case #8 — Trying many order numbers   [class: volume · new]
               Given: Sam, a South manager, has his sign-in token.
               When:  he sends rename requests for order numbers 1 to 50 one after another.
               Then:  none of North's orders is renamed and every foreign or missing number gets the same answer.
- questions:   —

#### R-REN-11  The system records who renamed the order and when
- statement:   After a successful rename the order records the user who renamed it and the time of the rename.
- evidence:    `src/routes_rename.py:27` — `renamed_at = datetime('now')`, `renamed_by = caller`; `src/static/app.js:24` — the page does not show them
- oracle:      candidate — developer documentation of the same change, `orders-api/docs/order-rename.md:17`: "`renamed_at` and `renamed_by` record when and by whom"
- consequence: after a disputed rename nobody can say who changed the order and when [compliance]
- risk:        L2×I2=4 → Low
- edges:       Edge Case #1 — Two renames in a row   [class: boundary · new]
               Given: Maria, a North manager, renamed "Oil change" an hour ago.
               When:  Maria renames the same order again.
               Then:  the order records Maria and the time of the second rename (what happens to the first record follows the PM's answer, decision list item 3).
               Edge Case #2 — A refused rename leaves no record   [class: authorization · new]
               Given: the North order "Tyre swap" is cancelled and was never renamed.
               When:  Maria tries to rename it and is refused.
               Then:  the order still shows no renamer and no rename time.
               n/a: Low (only boundary and authorization are run): uniqueness · cascade on delete · concurrency · volume · encoding/i18n
- questions:   🔴 3

#### R-REN-12  The order list shows the name exactly as it was saved
- statement:   The order list shows each order's name as plain text, character for character, whatever characters the name contains.
- evidence:    `src/static/app.js:24` — the row is built with `innerHTML` from the name without escaping; `src/static/app.js:39` — the message line uses plain text
- oracle:      code-only — skeptic: lower → code-only: no project source says how special characters or markup in a name are shown (searched: the ticket, `orders-api/docs/api.md`, `orders-api/docs/order-rename.md`, project terms and risk defaults). The ticket's own example "Brake service — Van 7" supports at most showing non-English characters as typed. The markup part is a general web-security expectation → security backlog; the 🟢 decision "bug" is QA's interpretation for the human to validate
- consequence: a name with angle brackets loses part of its text, and a name written as page code runs in every colleague's browser in the shop — including a viewer's [data]
- risk:        L3×I4=12 → High
- ↯ oracle≠is: oracle=the name is shown as typed; is=the name is inserted into the page as markup, so "<…>" parts vanish or run → flag (Phase 3 formalizes BUG-N)
- edges:       Edge Case #1 — Angle brackets in a name   [class: encoding/i18n · new]
               Given: Maria, a North manager, renames "Oil change".
               When:  she enters "Van 7 <urgent>" and confirms.
               Then:  the order list shows "Van 7 <urgent>" exactly.
               Edge Case #2 — A name that looks like page code   [class: authorization · new]
               Given: Maria, a North manager, renames "Oil change" to a 25-character name that is a piece of web page code.
               When:  Victor, a viewer of North Garage, opens the order list.
               Then:  Victor sees the name as text and nothing runs in his browser.
               Edge Case #3 — Ampersand and quotes   [class: encoding/i18n · new]
               Given: Maria, a North manager, renames "Oil change".
               When:  she enters "Tom & Jerry \"Van\"" and confirms.
               Then:  the order list shows the name exactly, with the ampersand and the quotes.
               Edge Case #4 — Dash, accents and emoji   [class: encoding/i18n · new]
               Given: Maria, a North manager, renames "Brake service".
               When:  she enters "Brake service — Van 7" (with a long dash), and later "Ölwechsel 🚐".
               Then:  the order list shows each name exactly.
               Edge Case #5 — 25 characters of markup   [class: boundary · new]
               Given: Maria, a North manager, renames "Oil change".
               When:  she enters a name of exactly 25 characters made of angle brackets and letters.
               Then:  the order list shows all 25 characters.
               Edge Case #6 — A taken name with markup   [class: uniqueness · new]
               Given: North Garage has an order named "Van 7 <urgent>".
               When:  a North manager renames another order to "van 7 <URGENT>".
               Then:  the system refuses it as a duplicate, like any other name.
               Edge Case #7 — Another person renames while the list is open   [class: concurrency · new]
               Given: Victor, a viewer of North Garage, has the order list open.
               When:  Maria renames an order and Victor reloads the list.
               Then:  Victor sees the new name exactly as Maria saved it.
               Edge Case #8 — Many orders with special characters   [class: volume]
               Given: —
               When:  —
               Then:  n/a: each row is shown independently; the number of rows does not change the rule. Recorded as not tested.
               Edge Case #9 — Deleting   [class: cascade on delete]
               Given: —
               When:  —
               Then:  n/a: no delete exists in this system.
- questions:   —

#### R-REN-13  A manager sees Rename exactly on the orders they may rename
- statement:   For a manager the order list offers Rename on every order of their organization that is neither cancelled nor imported from the CRM, and on no other order; a viewer sees it on none.
- evidence:    `src/static/app.js:14-16, 25-30` — `canRename`: role manager AND source ≠ crm AND status ≠ cancelled
- oracle:      candidate — developer documentation of the same change, `orders-api/docs/order-rename.md:21-22`: "A manager sees a **Rename** button next to every order they may rename (not for imported or cancelled orders). A viewer sees no button." Skeptic's new source, read by the drafter: ticket DEMO-12: "a manager can rename an order from the order list" (with the CRM, viewer and cancelled lines) — corroborates offering Rename on every allowed order; hiding it on refused orders is a screen choice the ticket does not make, so the rule as a whole stays candidate
- consequence: a manager cannot find how to fix a name they are allowed to fix, or is offered a rename that is then refused [data]
- risk:        L3×I2=6 → Medium
- edges:       Edge Case #1 — Maria's list   [class: authorization · new]
               Given: Maria, a North manager, signs in.
               When:  she looks at the five North orders.
               Then:  Rename is offered on "Brake service", "Oil change" and "Fleet inspection", and not on "Tyre swap" or "CRM-1042 Clutch job".
               Edge Case #2 — Victor's list   [class: authorization · new]
               Given: Victor, a viewer of North Garage, signs in.
               When:  he looks at the five North orders.
               Then:  Rename is offered on none of them.
               Edge Case #3 — The list after a rename   [class: boundary · new]
               Given: Maria renamed "Oil change" to "Oil change — Van 2".
               When:  the list reloads.
               Then:  Rename is still offered on the renamed order.
               n/a (Medium, class not touched by the rule): uniqueness · cascade on delete · concurrency · volume · encoding/i18n
- questions:   —

#### R-REN-14  Spaces at both ends of a name are removed
- statement:   Spaces before and after a new name are removed before the name is checked and saved.
- evidence:    `src/routes_rename.py:13` — `.strip()` before the checks; the trimmed value is stored (`src/routes_rename.py:27`); `src/static/app.js:38` — the page sends the name untrimmed
- oracle:      candidate — developer documentation of the same change, `orders-api/docs/order-rename.md:8`: "leading and trailing spaces are removed" (split out of R-REN-02 after the skeptic's lowering)
- consequence: a name with a stray space looks the same as another one, slips past the same-name check, or is refused as too long although the visible text fits [data]
- risk:        L3×I2=6 → Medium
- edges:       Edge Case #1 — 25 characters surrounded by spaces   [class: boundary · new]
               Given: a North manager renames the open order "Oil change".
               When:  the manager enters a 25-character name with three spaces before it and three after it.
               Then:  the order gets the 25-character name without the spaces.
               Edge Case #2 — A copied name with a non-breaking space at the end   [class: encoding/i18n · new]
               Given: a North manager copies a name from a document, and it ends with a non-breaking space.
               When:  the manager pastes "Van 7 service" with that space and confirms.
               Then:  the order is saved as "Van 7 service" without the trailing space.
               Edge Case #3 — Spaces in the middle stay   [class: boundary · new]
               Given: a North manager renames the open order "Oil change".
               When:  the manager enters "Oil  change — Van 2" with two spaces in the middle.
               Then:  the spaces in the middle are kept as typed.
               n/a (Medium, class not touched by the rule): uniqueness (R-REN-04 Edge #2) · cascade on delete · concurrency · volume · authorization
- questions:   —

#### R-REN-15  A rename without a valid sign-in is refused
- statement:   A rename request without a valid sign-in token is refused and changes nothing.
- evidence:    `src/app.py:47-50` — no token or unknown token → "sign in first" before any route
- oracle:      corroborated — permissions matrix `orders-api/docs/api.md:3-4`: "Every `/api` request carries `Authorization: Bearer <token>`; without a valid token the answer is `401`." (missed rule, added from the skeptic)
- consequence: anyone who can reach the server renames shop orders [data]
- risk:        L1×I4=4 → Low
- edges:       Edge Case #1 — No token   [class: authorization · new]
               Given: someone has no sign-in token.
               When:  they send a request to rename the North order "Oil change" to "Free job" straight to the server.
               Then:  the system refuses, asks to sign in, and the order keeps "Oil change".
               Edge Case #2 — A made-up or empty token   [class: boundary · new]
               Given: someone uses a made-up token, or only the word "Bearer" with nothing after it.
               When:  they send the same rename request.
               Then:  the system refuses, asks to sign in, and the order keeps its name.
               n/a: Low (only boundary and authorization are run): uniqueness · cascade on delete · concurrency · volume · encoding/i18n
- questions:   —

#### R-REN-16  Everyone in the shop sees the new name
- statement:   After a rename, every user of the same organization, viewers included, sees the new name in the order list.
- evidence:    `src/routes_orders.py:14-17` — the list returns the stored name of the caller's organization; `src/static/app.js:19, 24, 40` — the list reloads after a rename
- oracle:      corroborated — ticket DEMO-12: "later want a clearer one (\"Brake service — Van 7\") so the team finds it in the list"; permissions matrix `orders-api/docs/api.md:11`: "`viewer` | see the orders of their organization" (missed rule, added from the skeptic)
- consequence: front-desk staff look for the job under its old name and tell a customer the order does not exist [data]
- risk:        L2×I3=6 → Medium
- edges:       Edge Case #1 — A viewer sees the manager's rename   [class: authorization · new]
               Given: Maria, a North manager, renamed "Oil change" to "Oil change — Van 2".
               When:  Victor, a viewer of North Garage, signs in and opens the order list.
               Then:  Victor sees "Oil change — Van 2" and no longer sees "Oil change".
               Edge Case #2 — The other shop does not see it   [class: authorization · new]
               Given: Maria renamed North's "Brake service" to "Brake service — Van 7".
               When:  Sam, a South manager, opens his order list.
               Then:  Sam sees only South's own "Brake service" and nothing of North's rename.
               Edge Case #3 — The list open during a rename   [class: concurrency · new]
               Given: Victor has the North order list open.
               When:  Maria renames an order, and Victor reloads his list.
               Then:  Victor sees the new name after the reload.
               n/a (Medium, class not touched by the rule): boundary · uniqueness · cascade on delete · volume · encoding/i18n (R-REN-12)
- questions:   —

#### R-REN-17  An open order can be renamed
- statement:   A manager can rename an order with the status "open" that was created in this system.
- evidence:    `src/routes_rename.py:21-29` — only CRM and cancelled are refused; `src/static/app.js:15` — the button is shown for an open order
- oracle:      corroborated — ticket DEMO-12: "a manager can rename an order from the order list" (missed rule, added from the skeptic — the base case)
- consequence: a manager cannot give a running job a clearer name, which is the whole purpose of the feature [data]
- risk:        L2×I3=6 → Medium
- edges:       Edge Case #1 — The ticket's own example   [class: authorization · new]
               Given: Maria, a North manager, sees the open order "Brake service".
               When:  she renames it to "Brake service — Van 7".
               Then:  the order gets the name "Brake service — Van 7", stays open, and the message says it was saved.
               Edge Case #2 — Cancel in the rename dialog   [class: boundary · new]
               Given: Maria opens Rename on the open order "Oil change".
               When:  she presses Cancel in the dialog.
               Then:  nothing is sent and the order keeps "Oil change".
               n/a (Medium, class not touched by the rule): uniqueness (R-REN-04) · cascade on delete · concurrency (R-REN-04 Edge #6) · volume · encoding/i18n (R-REN-12)
- questions:   —

Summary: 17 rules | 4 critical/high (Critical: R-REN-06, R-REN-10 · High: R-REN-04, R-REN-12) | oracle: 11 corroborated / 5 candidate / 1 code-only | 7 decisions in the list (2 🟢 · 4 🔴 · 1 🧪) | 3 divergence flags (R-REN-01, R-REN-05, R-REN-12)
Skeptic: role `rules-skeptic` behind the guard (`skeptic-guard.py check` → pass: 11 decisions, 2 refused incl. the canary, feature code closed with `--deny`) · 13 audited: 11 confirmed, 2 lowered (R-REN-02 → split, R-REN-12 → code-only), 0 rephrase · 1 new source applied (R-REN-13 — read, level kept) · 3 missed rules added (R-REN-15, R-REN-16, R-REN-17); the 4 added rules were not audited.
Schema check (Step 6): fields `orders.name`, `orders.status` (open/completed/cancelled), `orders.source` (app/crm), `orders.org_id`, `orders.renamed_at`, `orders.renamed_by` → `users.id`, `users.role` — all present in the live database (`tools/query.py` over `pragma_table_info`) and in `migrations/001_init/up.sql`, `migrations/002_order_rename/up.sql`; endpoint `PATCH /api/orders/{order_id}` — present in the handlers (`src/routes_rename.py:10`; no machine API spec). Highlighted: none.
Risk bands used: ≥15 Critical · 10–14 High · 5–9 Medium · ≤4 Low; cross-organization rules are Critical by project default.

### Lifecycle
Not applicable: the order status has three values, but this feature changes no status — it only reads "cancelled" and the CRM source as conditions for the rename (R-REN-07, R-REN-08, R-REN-09). No transition is written by the feature (the only write is the name and the rename record, `src/routes_rename.py:27`).

---

## 4. Relevant test flows

### How it works in essence (process narrative)
Not applicable — CRUD feature (one field edited; no status transitions written).

### User flows
1. **Manager renames an order.** Maria (manager, North Garage) signs in with her token, sees the 5 North orders; **Rename** stands next to `Brake service`, `Oil change`, `Fleet inspection` (completed), and not next to `Tyre swap` (cancelled) or `CRM-1042 Clutch job` (CRM). She clicks Rename, the browser asks for a new name with the old one filled in, she types `Brake service — Van 7`, OK → `Saved`, the list reloads with the new name.
2. **Manager hits a refusal.** Same path; the typed name is too long, empty, or equal (ignoring case) to another North order → the message line shows the server's reason, the list reloads unchanged.
3. **Manager cancels.** Clicks Rename, then Cancel in the prompt → nothing is sent, nothing changes.
4. **Viewer looks.** Victor (viewer, North) signs in, sees the same 5 orders and no Rename button anywhere.
5. **Two shops, one name.** Sam (manager, South) sees only South's `Brake service`; North's orders are invisible to him, and North and South may hold the same name.

Factual scope cut: CRM sync and work sheet print are not in this repository (foreign product / no code); `GET` list and view are existing behavior the feature only feeds.

### Edge cases to check
- [ ] 

### What not to check in this feature
> So attention is not spread thin

---

## 5. Insights

### Development view
- Uniqueness lives only in the database index; the handler learns about a clash from `IntegrityError` and maps every integrity error to "same name" (`src/routes_rename.py:30-31`).
- Name validation runs before the order lookup (`src/routes_rename.py:13-20`): the status code a caller gets depends on the check order, not only on the order's state.
- One SQLite connection is shared by all threads of `ThreadingHTTPServer` (`src/db.py:25`, `src/app.py:92`) — two simultaneous renames run on the same connection.
- The handler call has no exception guard (`src/app.py:61`): any error inside a handler leaves the request without an app-level answer.
- `docs/api.md` was not updated with the new endpoint and the two new fields; `docs/order-rename.md` is the only description of the rename.

### Business view
- The 25-character limit exists because the name is printed on the work sheet (ticket); the print itself is not in this repository, so the limit cannot be checked against the sheet here.
- CRM orders are locked because the CRM would overwrite the name anyway (ticket, `docs/order-rename.md:11-12`); the lock is a decision about ownership of the name, not a technical limit.
- Completed orders stay renamable on purpose — typo fixes before the invoice (PM comment, `docs/order-rename.md:13-14`).

### Testing view
- The rename dialog is the browser's native `prompt` (`src/static/app.js:36`): browser automation cannot click it without a stub; and the project has no browser tool (`cfg.channels.web.tool` = none, login = human). UI-side cases need the human or a stub; the server side is fully reachable through the API (`curl`) and the read-only DB channel (`tools/query.py`).
- The live database starts from the seed; `cfg.envs.seed` resets it (`python3 orders-api/src/app.py --reset-only`) — a reset under a running server: the server holds its own open connection to the old file (`src/db.py:33-35` unlinks and recreates it) — behaviour of the running process after a reset is unverified.
- Accounts: three seeded users cover manager North, viewer North, manager South — enough for role and cross-organization cases; no second viewer, no South viewer.
- Data the page renders goes through `innerHTML` (`src/static/app.js:24`) — the name is user input that reaches HTML.

### Environment defects
Empty — no other feature notes in `qa/feature-notes/`, and `cfg.tracker.search` = none (no environment tickets to search). Env `local` answers `200`, the database holds the seed (journal, Provenance).

### Knowledge limits
- Time position: backend process ↔ working copy — **unverified**: the server was started by hand, there is no endpoint that names the running commit (`cfg.repos.deployed_ref` = none). The static page is proven identical (served bytes = files); the Python handlers are assumed to be the working copy's.
- No remote for `orders-api`: the env branch cannot be resolved through a remote; the slice is the working copy `main@daedc84`.
- Tracker search: no channel (`cfg.tracker.search` = none); the ticket number was given, so no reconstruction was needed. No parent/subtask hierarchy exists for file tickets.
- CRM sync: no code — the ticket's claim "the CRM overwrites the name on every sync" cannot be observed; `source = 'crm'` rows exist only from the seed. REQUIRES CLARIFICATION if a CRM case is ever needed beyond the lock.
- Work sheet print: no code — the reason for the 25-character limit cannot be checked against the printout.
- Browser channel: `cfg.channels.web.tool` = none → UI affordances (button visibility, prompt, message line) are observable only by the human or by reading code; Phase 3 marks such cases `manual`.
- Permissions channel: `cfg.channels.permissions` = none → role cases run only on the 3 clean seeded accounts.
- SQLite behaviour at the boundaries (ASCII-only `lower()`, type affinity for the `order_id` text parameter, Unicode `strip()`) is read from code and documentation of the tools, not observed on this environment — runtime unverified.
- Second home for DDL: `cfg.truth.ddl_extra` = none — not searched; the repository has only `migrations/`.
- Drift between docs and note: Step 0 not applicable (note created in this run).

---

## 6. Bugs found / questions

### Suspected bugs
- [ ] BUG-1: a name with angle brackets loses part of its text in the order list ("Van 7 <urgent>" shows as "Van 7"), and a name written as page code becomes part of the page for everyone in the shop who opens the list, viewers included — markup with an event attribute can run there (whether a given payload runs is confirmed live) · severity: major (the team cannot read the saved name; code from one manager runs on colleagues' screens — 25 characters limit what it can do) · technique: equivalence classes + i18n (R-REN-12, ↯ from Phase 2; 🟢 bug at gate P2) · citation `orders-api/src/static/app.js:24` (row built with `innerHTML` from `o.name`, no escaping) vs the message line `orders-api/src/static/app.js:39` (`textContent`) · cases TC-4.1, TC-4.2, TC-4.5 (+ TC-4.3, P4) · also in `qa/security-backlog.md`
  - mechanism (P4): each row is built on a detached `<tr>` with `innerHTML` from `o.name` unescaped, then appended (`orders-api/src/static/app.js:23-24, 31`); the list loads for every signed-in role (`orders-api/src/static/app.js:18-24, 49`); the server stores the trimmed text with no character filter (`orders-api/src/routes_rename.py:13, 27`). `innerHTML` never runs `<script>` but does run event attributes; whether `<svg onload>` fires on a row built detached is browser behavior → P3's "by the code the alert opens" narrowed to "the code injects the markup" (TC-4.2). TC-4.5 precision: only "Brake" turns bold, 7 characters vanish. Same cause, one more consequence found in P4: text that looks like an HTML entity is decoded — "Bay &lt;3&gt;" is stored as typed but shown as "Bay <3>" → case TC-4.3 (step 2) joins BUG-1
- [ ] BUG-2: names that differ only in the case of accented letters ("Ölwechsel" / "ÖLWECHSEL") do not count as the same name, so both can sit in one shop's list · severity: minor (pending the PM: decision list item 1 may make it accepted behavior) · technique: equivalence classes + i18n (R-REN-05, ↯ from Phase 2) · citation `orders-api/migrations/002_order_rename/up.sql:4` (`lower(name)`) + no extension loaded `orders-api/src/db.py:24-28` vs `orders-api/docs/order-rename.md:9-10` ("ignoring case") · runtime unverified (decision list 🧪) · case TC-3.7
  - mechanism (P4): unique index `orders_org_name_ci` on `(org_id, lower(name))` (`orders-api/migrations/002_order_rename/up.sql:4`); `connect()` loads no extension (`orders-api/src/db.py:24-28`) → the built-in `lower()` folds A–Z only — unless the SQLite library itself was compiled with ICU, which only the live run shows (TC-3.7 step 4); a refusal there withdraws BUG-2 for this environment. Matches P3
- [ ] BUG-3: opening Rename and pressing OK without changing anything counts as a rename: "Saved" is shown and the rename record is overwritten with this user and time, so the person who really renamed the order last is lost · severity: minor (pending the PM: decision list item 3 — what the record is for) · technique: equivalence classes (R-REN-04 Edge #3 checked against the screen code) · citation `orders-api/src/static/app.js:36-38` (the dialog is prefilled with the current name and sends whatever OK returns) + `orders-api/src/routes_rename.py:27` (writes `renamed_at`/`renamed_by` with no check that the name changed) · case TC-1.4 · `REQUIRES DISCOVERY UPDATE` (§2 says the record is set on every successful rename, but not that an unchanged OK is one)
  - mechanism (P4): prompt prefilled with `order.name`, any non-null result sent as is (`orders-api/src/static/app.js:36-38`) → `UPDATE … renamed_at = datetime('now'), renamed_by = ?` with no comparison to the stored name (`orders-api/src/routes_rename.py:27`); the unique index does not clash a row with itself → 200 → "Saved" (`orders-api/src/static/app.js:39`). Matches P3
- Routed outside the run's findings (no screen path for the persona — Phase 3 Step 6): a viewer's direct request renames an order (the server has no role check, docs promise a refusal) — `qa/security-backlog.md`, R-REN-01; case TC-6.4 records the server's answer · P4: the code confirms it — 🔴 on TC-6.4: the handler never reads the role, Victor's request passes every check, 200 with `renamed_by` = Victor (`orders-api/src/routes_rename.py:10-33`) vs 403 in `orders-api/docs/order-rename.md:7`; confirm live with curl
- Routed outside, found in P4 at the request-body boundary (server-only, no screen path, no case — §2 TRACE): a direct request with `{"name": null}` renames the order to "None"; a body that is JSON but not an object (e.g. `[1]`) gets no answer at all (`orders-api/src/routes_rename.py:12-13`, `orders-api/src/app.py:61`) — the human decides at gate P4 whether they enter the run

### Questions to PM / devs (CL)
- [ ] Decision list items 1–4 (§3) — sent to the PM at gate P2; affected cases: TC-3.7, TC-2.4, TC-1.4, TC-8.2, TC-3.3
- [ ] Addition to item 1, found in Phase 3 (Step 8): the order list cannot show a double space (a table cell collapses repeated spaces, `orders-api/src/static/index.html:4` has no rule against it), so "Oil  change" and "Oil change" look identical on the screen while the same-name check treats them as different — worth sending to the PM with item 1 · TC-2.11, TC-3.7
- [x] Known bugs in the rename area: asked at gate P3 — the human answered there is no known-bugs list; reproducer cases come only from this run's candidates

---

## 7. Artifacts

- Screenshots: 
- Test cases: 
- Run journal: `qa/feature-flow/runs/2026-11-07-orders-web.md`
- Logs: 

### Live execution log
> Written by Phase 5 (Step 6): RESULT tables per card + the 🚨 block, cleanup log.
