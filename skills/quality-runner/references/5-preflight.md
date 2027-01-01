# Phase 5 — reference: Step 1, Environment preflight

> Reference for the core [5-execute.md](../phases/5-execute.md), Step 1. The phase doesn't start until green. Read in full before Step 1
> and before unblocking cases mid-run (item (4)).

## Contents
- Before start and mid-run — items (1)–(4)
- Checks 1–7 and what to do on failure
- Setup boundary — what preflight doesn't cover

## Before start and mid-run — items (1)–(4)

> **Items (1)–(3) block the phase start; item (4) — unblocking cases mid-run.**
>
> **(1) Who else is on this environment.** Preflight checks the environment but doesn't ask whether someone is already
> working on the same `env`. **The first instrument — the environment lock status, `cfg.guards.env_lock`** (it exists exactly for this)
> and is available to the executor too (it runs commands). **The agent runtime's list of live sessions** —
> the second signal and only for the dispatcher in an interactive session: the executor doesn't have it. A grep for
> `status: in-progress` in `cfg.qa.runs` — the third and weakest: it lies both ways — gives
> false matches on runs that ended long ago and didn't set the status, and **misses a real one** whose
> header isn't written yet or that writes to another folder. A live session list doesn't have this by construction.
> Order: `cfg.guards.env_lock` status → (dispatcher) the live session list → for matches, compare `env` in their
> journals (`cfg.guards.env_lock = none` → the order starts from the next signal). A match → agree on a window or separate
> accounts/markers. Risk classes: driver contention · someone else's seed breaks preconditions (a neighboring run mutates
> the same entities) · permission restores (`cfg.channels.permissions` restore) on shared accounts overwrite each other.
>
> **(2) Environment availability — through the toolkit, not bare tools.** `xcrun`/`simctl`/`adb`/
> `maestro`, called bypassing the toolkit, can fail for reasons unrelated to the environment: e.g. when
> `xcode-select` points to CommandLineTools, a bare `xcrun simctl` fails **always**, while the project's scripts set
> `DEVELOPER_DIR` themselves. So we check availability through the project's device toolkit,
> `cfg.channels.mobile.device_up` (`human` → ask the human; `none` → the device is considered brought up by the human before the run).
>
> **(3) Channel probe: does it see the signals the cases rely on.** What's needed is exactly a **probe**, not
> a list of "what captures it". Before the phase starts: one known-successful action with a known toast and
> one opening of a known modal; try to catch both with the channel you'll use in the cases.
> A paper list of "what captures it" is passed confidently even when the channel doesn't see the signal;
> blindness is removed only by a control attempt to catch a known-successful toast.
> Not caught — this signal class is unreachable by this channel: cases on it are `❌ not executed` already at
> planning (or another channel), not "the app is silent" in the report. A proven example: a toast doesn't get into the
> tree dump at all, the evidence is only a screenshot inside the flow ([mobile-layer.md](mobile-layer.md) §5).
>
> **(4) Lifting a blocker mid-run = a change of time position.** When a dev fixed a defect and
> cases are being unblocked, the Phase 1 map and the Phase 4 static verdicts were taken before the fix — i.e. they describe code
> that is no longer on the environment. Before unblocking: reread the **fix zone** (files named in the
> ticket) and check the build on the environment against the branch (item 6 below). Without this the case runs against a stale
> map, and the discrepancy reads as a product defect. Rereading is cheap, a repeated Phase 1 is not.
> ⚠️ Read git of the product repos (`cfg.repos`) the way `cfg.repos.read_via` says: the fix zone — the file at
> `{branch|sha}` and the diff, through that access path, not from a working copy that may be stale; if that path doesn't work either —
> retry, then `❌ not executed` with the verbatim error (the `blocked` test, Step 7), not a silent continuation against the stale map.

## Item (5) — sign-in per role, without credentials in the agent

`cfg.channels.web.login = session-reuse`: before the first card, each role the plan needs is signed in once in the
browser the executor will use — by the human (a profile or tab per role, per `cfg.channels.web.role_switch`), or by the
dispatcher with the human watching. Cards then use that session; the executor never reads `cfg.roles.secrets_file` or
a stored token (the security guard refuses it, and agent permission checks may refuse it mid-run anyway — in a real run
that stopped two card batches). A card that tests logging in itself (wrong password, a switched-off account) asks the
human to type, or runs on the API through `scripts/run/api-call.py`. API cards under a role always go through
`python3 scripts/run/api-call.py --role {role} --env {env} METHOD PATH` (`cfg.channels.api.login_path` set): the script logs
in and prints only the status and the body.

## Checks 1–7 and what to do on failure

Check and quote the result of each item:
1. The state channel (`cfg.channels.state.tool`) responds to a trivial query (e.g. on a GraphQL data layer `{ __typename }` → `query_root`).
2. Login of each role needed in the cards (exactly these, not all of them by default; `cfg.channels.api.tool`) + whoami
   (read the user record by the token's subject under that session) — the email in the response = the account's email.
3. Org scope: record the org id from the token claim; all actions — within this org.
   ⚠️ **The org filter — in every query of the run, both in data-scout and outside it.** A state channel with admin rights
   sees all orgs, so a query without the filter silently mixes other orgs' data with yours: "duplicate
   numbers", "extra items", "wrong status" — all of these are artifacts of a missing filter, not product
   defects. Especially in **control checks after actions** (how many were created, what changed) —
   that's exactly where the filter is forgotten most often, because the query looks "minor".
   An implausible number in the response → first hypothesis: **a forgotten org filter**, not a bug.
   Current scope (`cfg.envs.org_scope`): one org → cross-tenant cases immediately `blocked-env: no second org` (blind spot, Step 7).
4. The org's account/subscription state lets the API work (e.g. an inactive subscription can cut off the API before any check).
5. **Data-scout org-scoped + targets exist.** Search for card target data with the org filter
   under the run's org from the first query. **⚠️ A state channel with admin rights sees all orgs** → an unfiltered
   query returns targets from other orgs, which under the run's role = "not found" (a wasted card plan).
   Before slicing cards, confirm that **clean targets for each card exist in their own org**
   (e.g. items in the `ordered` status for a receive card); none → either prepare them via the standard UI flow (e.g.
   a "mark ordered" draft), or `❌ not executed` with a cause (lack of data is not grounds for `blocked`, the 🌱 block of the Phase 5 core, [5-seeding.md](5-seeding.md)).
6. **Build on the environment against the environment branch** (mobile: a build manifest exists only for mobile builds; on web
   the frontend version on the environment is `unverified`, Phase 1 Step 1.5, and this item is not run).
   Phase 1 Step 1.5 checks the **code** against the environment branch. That's a different quantity from **what's installed
   on the device**: between them are commits nobody rolled out. A manifest for this already exists —
   the build manifest `cfg.channels.mobile.build_manifest` (`{env}-{os}.json`) contains `gitSha` and `builtAt`.
   - **first make sure the binary next to the manifest exists** (`cfg.git.worktree_setup`, rc=0).
     The freshness gate (`scripts/checks/check-blocked-freshness.py`) reads only the `.json`, and if the manifests are
     tracked by git, then in a fresh worktree they exist but the binary doesn't, and the gate silently passes on
     a build that isn't on this machine;
   - write `build:` into the run header = the manifest's `builtAt` (the freshness gate reads it from there);
   - check the manifest's `gitSha` against the environment branch: does the branch of the frontend repo contain `{gitSha}`
     (through `cfg.repos.read_via`, not a direct read of a possibly stale working copy, Phase 1 Step 1.5) — whether the environment lags or
     the branch lags, you need to know before the cases;
   - a mismatch is a reason to **quote from the build's code**, not from the branch; no need to stop over it.

7. **Case selectors against this build's registry** (mobile: the registry `cfg.channels.mobile.locators` is generated from the mobile build;
   on web it is not run). Collect the names the card's cases rely on
   and look each one up with `cfg.guards.locator_lookup` (name + `{env}`). Three answers — three different actions:
   - **LITERAL** → can be used in the flow as an exact id;
   - **TEMPLATE** → no exact name in the code by construction; in the flow — a regex, and any
     "element is missing" on it is proven by a screenshot — via the absence-claim gate
     ([5-verdicts.md](5-verdicts.md)), not by a separate rule of this branch;
   - **NOT IN REGISTRY** → first check across all builds: often this is a **build mismatch** dev↔stage
     — and then the flow fails and looks like a product defect.

   The registry is generated from the commit **of the build on the environment** (the build manifest above),
   so it matches exactly the app you're looking at. Environment rebuilt → regenerate the registry for that
   `{env}` (`cfg.channels.mobile.locators`), otherwise it describes code that isn't on the device.

Failure of items 1–4, and on mobile also 6 and 7 (after going through fallbacks) → phase `blocked` with a cause: on
a half-alive environment an observation can't be told apart from an environment failure. Lack of data (item 5) doesn't block the phase: prepare or `❌` (item 5).

## Setup boundary — what preflight doesn't cover

> **Name the setup boundary explicitly, otherwise a green preflight reads as a guarantee.**
> Preflight doesn't cover everything, and that's not a flaw but a property: some questions have no cheap
> answer before the run. Pretending everything is covered gives a worse result than an honest dash —
> it's the same uncalibrated check that lies both ways.
>
> | What to know before the run | Preflight | Covered by |
> |---|---|---|
> | environment alive, roles log in, org and subscription correct | ✅ **fully** | items 1-4 |
> | target data exists in ITS OWN org | ✅ **fully** | item 5 |
> | the build is made from the version under test | ✅ **mobile** · ❌ **web** — `unverified` | manifest + Phase 1 Step 1.5 |
> | element names exist in this build | ✅ **literals** · 🟡 **templates — only "the family exists"** | item 7 |
> | the channel sees toasts / modals / keyboard | 🟡 **partially** — a one-off probe, not a list | Step 1 (3) |
> | the element is actually VISIBLE to a person | ❌ **no** | only a screenshot during the run |
> | the element actually RESPONDS to touch | ❌ **no** | only the run |
> | business rules match reality | ❌ **no** | that's the subject of testing, not setup |
>
> **The last three rows can't be moved into setup by construction.** A green preflight means exactly
> one thing: "the scaffolding won't lie". It doesn't say the cases will pass, and each
> Phase 5 verdict still proves it separately.
