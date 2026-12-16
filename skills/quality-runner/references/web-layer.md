# Web layer

> Method delta for `{platform}` = web. Mirror of [mobile-layer.md](mobile-layer.md): contains only what is **different**
> on the web or what the web **lacked**; phases link here, they do not duplicate. Ignored on mobile.
> The rules below are self-contained. Channel recipes the table in §2 does not have are found on the spot and recorded
> in the run journal. If the project keeps an optional channel cheatsheet (`cfg.qa.cheatsheets`, e.g.
> `live-verification-grounding.md`), the agent may read it for more recipes; the method does not depend on it.
> The file exists because web lessons had no address in the method — and they got lost in run journals.
> **Boundary:** web **method** rules (what to plan, how to record) and the channel rules the method relies on — here; a
> project's own channel recipes (how to drive its tools) may live in its cheatsheet.

## Contents
- When it applies
- 1. Browser channel — one canon, auxiliary channels (Phase 5)
- 2. What the channel does not reproduce — and how to record it honestly (Phase 3 marks · Phase 5 executes)
- 3. Web selector and oracle discipline (Phase 5)
- 4. Web bug classes (Phases 3/4 — additions to declared≠runtime)
- 5. Time position `web × stage` (Phase 1 Step 1.5)
- 6. Depth and scope (Phases 1/6) — what exists and what does not
- Touches by phase
- Origin

## When it applies
The platform is determined at Phase 1 Step 1.2. `web` (or `both`) → apply throughout. Code — the web frontend repo
(`cfg.repos`, role `frontend`); legacy and the current implementation are told apart by `cfg.truth.legacy_marker` (the
own/foreign product boundary — [Phase 1](../phases/1-explore.md) Step 1.4; the rule "legacy as the spec for a port" —
[Phase 2](../phases/2-define.md) "Input"; a project cheatsheet `legacy-vs-current.md` in `cfg.qa.cheatsheets`,
if kept, may add grey zones).

---

## 1. Browser channel — one canon, auxiliary channels (Phase 5)

A session often has **several** browser tools (the channel table in
[5-execute.md](../phases/5-execute.md)); without a selection rule the run wanders between them.
Exactly one of them is the canon — the value of `cfg.channels.web.tool` (e.g. `playwright-mcp`, `chrome-mcp`,
`builtin-browser`); any other browser tool the session has is auxiliary, with one of the two roles below.

| Tool | Role in Phase 5 | Why |
|---|---|---|
| **Canon** — `cfg.channels.web.tool` | **canon for actions and verdicts** | actionability gate and retrying (web-first) asserts — [5-execute.md](../phases/5-execute.md) "Web UI action-grounding"; the channel setup (headless, window `cfg.channels.web.viewport`, session `cfg.channels.web.login`) — the project config, `quality-runner.toml`, not retold here |
| Backup action channel (e.g. a real-browser extension such as `chrome-mcp`) | **backup action channel** — when the canon is unavailable and after reconnecting; and the only one when a **real** user session is needed; in Phase 5 any switch to it is a card with the human (the human connects the browser), a dispatcher exception (Phase 5 Step 4) | the switch is a **deviation said out loud** ("driving through {backup} instead of {canon}"), a journal entry "what went wrong"; a two-role layout (two browsers, one per role) means switching the browser **+ the human connecting it** |
| Look-only pane (e.g. a built-in browser pane such as `builtin-browser`) | **look only** (screenshots, reading) | the channel splits in two: screenshots and reading work with the pane hidden, clicks and input do not → in one real project two cases ended `❌ not executed` because of it |

**Three prohibitions:** actions via the look-only pane (clicks and input get lost there — the row above) · a forced click
(`force: true`) · injecting **session/tokens** by code into the browser (code-execution tools such as Playwright's
`browser_run_code_unsafe` or a page JavaScript tool expose them in the thread; session — only `cfg.channels.web.login`
for the role + close the browser context → navigate, see below). The prohibition is about **tokens**, not about the
tool: synthetic events for signals the channel does not deliver (§2) do not fall under it; their evidence is marked
`synthetic`.

**Isolation — one per tool session, not per case.** A browser tool launched with one isolated context and a stored
session (e.g. Playwright MCP with `--isolated` + `--storage-state`) gives one context for the whole launch
(not a fresh context per case). Therefore isolation for console and messages
is done by hand: a new tab or a full navigation + a baseline before the conclusion (§3, console), and state between cases —
by repeated navigation (§3).

**Role change — inside the session, without reconnecting the tool.**
`cfg.channels.web.login` for `{role}` → close the browser context → navigate to `{origin}` (with Playwright MCP:
`browser_close` → `browser_navigate`): the closed context is replaced by a new isolated one that rereads the fresh stored
session. The role after switching **is proven by reading** (`cfg.channels.web.session_check` — the signed-in user's email
in the browser; `cfg.channels.mobile.session_check` is for a device only), not by trusting the login command. The
executor does not type a password into the form and does not call the human to log in — this is the channel. Grouping
cards by role is still worthwhile (fewer switches), but a "plan per session under one role" is not needed.
`cfg.channels.web.role_switch` = `new-session` → this does not work on the project: Phase 5 cards go in blocks per role,
a role change = a new session.

## 2. What the channel does NOT reproduce — and how to record it honestly (Phase 3 marks · Phase 5 executes)

The web lacks the mobile C0–C3 channel taxonomy (there is almost no physical layer), but it has **its own** surfaces
browser automation does not reach. Each — with a recipe and the real runs where it was observed:

| Surface | What automation does | Recipe | Observed in |
|---|---|---|---|
| **Keyboard-wedge scanner** | a key-press tool (e.g. `computer.key`) does not deliver an isolated Shift to the window listener | a synthetic `KeyboardEvent` to the window listener; **capture the risk at Phase 1** by grepping the scan hook / scan trigger | three web runs on scanner-driven features |
| **Native dialogs** (`window.print`, file picker, `alert/confirm`, camera) | hangs — the OS dialog cannot be clicked | stub the dialog call BEFORE navigation; **capture the risk at Phase 1** by grep (the call site of `window.print` etc.) | a print-feature run |
| **Sub-second races** (double click, repeated submit) | a double-click action selects text and does not reproduce the race | a human-driven click + a verdict through the state channel `cfg.channels.state.tool` ("1 order, the guard holds") | an orders run |
| **Responsive / narrow view** | a window-resize action of a browser extension may not change the content viewport (it stayed 1504 px); a `mobile` preset bigger than the pane — input gets lost | resize the viewport through the canon **per card** of the narrow view, with its own width (`500×800`; a breakpoint such as `sm` = 600); after the card restore `cfg.channels.web.viewport` (e.g. `1440×900`) | an orders run and a price-table run |

**Recording rule:** the channel does not reproduce the input signal → first the recipe from the table above (synthetic
signal, stub): it is an action, so per the `blocked` test the case is executed, and the evidence is marked `synthetic`.
No recipe → say so plainly, because groping will either miss the bug or falsely accuse. Such a case
goes to `blocked-harness` with a reason (in Phase 6 — 🖐 non-automatable), not to a false pass.
Evidence obtained by a synthetic signal (`KeyboardEvent`, stub) is marked `synthetic`: it proves post-channel logic, not
the channel itself. The word is the same as for synthetic payment-provider events in the Phase 5 channel table, but only
the **evidence mark** is shared — the "escalation only" status is not inherited from there.

A case that hits a surface from the table names it as the first item of `**Preconditions:**` (`- Surface: …` — a fact of
the case, like the mobile hardware layer in [mobile-layer.md](mobile-layer.md) §6); the recipe and channel are chosen by
the Phase 5 card. For ordinary cases this is noise.

## 3. Web selector and oracle discipline (Phase 5)

- **Locators** — by role / label / test id (`getByRole` / `getByLabel` / `getByTestId`), not CSS "because it was found".
  There is **no** web locator registry (`cfg.channels.mobile.locators` and
  `cfg.guards.locator_lookup` cover mobile only) → take them from the accessibility snapshot on the spot
  (`cfg.channels.web.inspect`); phrase "the element is absent" **in what exactly** ([principles.md](principles.md) —
  four absence sources).
- **Wide/narrow double render.** One page can hold **two full sets of controls in the DOM** (in one real project a
  price table had 32 fields for 4 ranges, and every range action button was present twice already in the bundle). A text
  locator gives 2 matches → disambiguate **by visibility and container**, not by `index`; and the narrow set is a
  separate surface for rules (analog of the mobile "duplicate surface, different gating").
- **Messages.** A toast is not an oracle of success; an OK state without a message = a separate ux-feedback bug.
  But when **the message is the case subject**, there is an oracle: a `role="alert"` / aria-live
  node, **counted after a clean baseline** (reload → one action → count), and **such a case is not closed by state in the
  data layer** — state proves the mutation, not the display (the same class as [mobile-layer.md](mobile-layer.md) §5 with
  the screenshot). Without a baseline a "doubled" message can turn out to be your own — a failed input run twice on a
  screen where errors do not disappear. Errors that **do not disappear on their own** mean: before reading "the last text
  on the page" — close ✕ or reload, otherwise an old error reads as a reaction to the new action.
- **Console** — accumulated session history; SPA navigation does not clear it → new tab or full navigation → empty
  baseline → action → read.
- **State between cases** is restored **by repeated navigation to the route**, not by clearing fields — the same reason
  as on mobile ([mobile-layer.md](mobile-layer.md) §5): "tidying up in place" spoils your own data.
- **Channel observability is checked by a probe at preflight** (Phase 5 Step 1 item (3), [5-preflight.md](5-preflight.md)):
  a known toast + a known modal BEFORE the cards, not when the signal has already become a case subject.

## 4. Web bug classes (Phases 3/4 — additions to declared≠runtime)

- **Asymmetry of two inputs into the same entity** — in one real project a line-item drawer rounded
  (`.toFixed(2)`), while creation from the product card wrote the multiplication result as is → `125.60000000000001` in
  a money field. Technique to catch it at Phase 3: list **all** write points of the field (grep by mutation) and compare
  the normalization in each.
- **Double render with different gating** — check rules in the narrow set separately (§3).
- **Guard vs no-op** — a click on `disabled` / `aria-disabled` is not "nothing happened", but the question "is the guard
  legitimate" ([5-verdicts.md](5-verdicts.md), `blocked-by-guard`).
- **Visible and functional where it should be blocked** — severity is calibrated only live, in both directions
  (`normal→major` and `minor→drop`).
- **Non-disappearing error messages** — an improvement, not a defect: the product loses nothing, but the success/failure
  signal becomes unreadable.

## 5. Time position `web × stage` (Phase 1 Step 1.5)

> Web on stage — only under the regression track ([5-host-contract.md](5-host-contract.md)); the web default is
> `cfg.envs.default`.

The repo may have **no** environment branch for the web: e.g. a frontend repo with only `main`, `mobile/stage`,
`mobile/prod` + `feat/*` (Phase 1 Step 1.5) and a backend repo with `main` + `feat/*` / `fix/*`; the frontend working
copy may even be on **another client's** branch. The environment ref can **disappear from the clone**
— "not in the clone" ≠ "not in the repo", so resolve the branch through the remote (`cfg.repos.read_via`, action
`branches` — `ls-remote`, works from a worktree). Not there either → the `ahead/behind` number is not written (it is a
number against a nonexistent ref); per Phase 1 Step 1.5 — compare with the trunk `cfg.git.main_branch` and write
"environment matches branch `{trunk}` — unverified"; the rest of Step 1.5 — as usual.

Stronger evidence than comparing branches is **the environment's deployed bundle**: grep the served chunks for the
module's unique labels and permission keys → "what the environment serves now", not "which branch should have been
rolled out". For a web run this is an **allowed Phase 1 observation channel** (read-only, no actions), until the method
has a better way to match the build with the code (`cfg.repos.deployed_ref` = `none` for the front end).

## 6. Depth and scope (Phases 1/6) — what exists and what does not

- There is **no** classification of web modules "type × risk → waves" (mobile:
  `{cfg.qa.mobile_registry}/module-classification.md`); no web run queue either. The module is chosen by the owner's
  decision.
- Depth tracking — the module-level `cfg.qa.coverage_matrix` (one per module), platform-agnostic; the template has no
  platform column, so a web run names the platform in the note of its sub-domain row. `cfg.qa.coverage_matrix` = `none`
  → no depth tracking across runs.
- There is **no** web stop criterion (analog of the 8 conditions of `{cfg.qa.mobile_registry}/coverage-balance.md`) —
  Phase 6 closes by the coverage matrix and by `REQUIRES CLARIFICATION`. It is worth introducing when web runs show what
  exactly it should catch.

---

## Touches by phase
- **Phase 1** — platform `web` → this layer; time position `web × stage` per §5 (no number against a nonexistent ref;
  the bundle as an observation channel); capture the risks of native dialogs and keyboard-wedge input by grep already
  here (§2).
- **Phase 3** — web bug classes (§4); cases that hit the §2 surfaces name the surface as the first item of
  `**Preconditions:**` (recipe — Phase 5); double render — separate cases for the narrow set; **group Phase 5 cards by
  role** (§1).
- **Phase 4** — input asymmetry and double render — in declared≠runtime verdicts; `synthetic` evidence does not raise the
  verdict for the channel itself above `partial` (the channel part — at Phase 5).
- **Phase 5** — channel canon (§1), observability probe at preflight, selector and oracle discipline (§3), three
  prohibitions; environment — the project config (`cfg.channels.web.*`).
- **Phase 6** — every web channel fact from the journal that **does not yet have an address** gets one as a line in
  `cfg.qa.improvements` with a target: a **channel** rule (how to drive, what it does not deliver, recipe) → the
  project's channel cheatsheet (`cfg.qa.cheatsheets`) if it keeps one, otherwise §2 here; a web **method** rule (what to plan, how to record, when to stop) → here; without an address the fact
  is lost. A fact with an existing address stays where it is (one address per fact). Web bug format — the standard
  `cfg.tracker.bug_template`, without the mobile title prefix; assignee by platform (`cfg.tracker.assignee_rule`).

## Origin
The layer was derived from the journals of real web runs (`cfg.qa.runs`).
