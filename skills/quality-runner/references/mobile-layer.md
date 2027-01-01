# Mobile layer — method delta for `{platform}` = mobile

> Method delta for `{platform}` = mobile. Phases point here when the platform is mobile, so the delta lives in one
> place. The layer holds only what differs on mobile; the web method stays as is. Ignored on web.
> The layer is tool-neutral: the execution tool is `cfg.channels.mobile.tool`. Advice that only makes sense for one tool
> lives in a separate file per tool; for `maestro` — [mobile-maestro.md](mobile-maestro.md), and each passage below
> that has a tool-specific half ends with a pointer to it.
> No mobile channel (`cfg.channels.mobile.tool` = `none`) → the layer acts only as a planning lens: cases of this class
> are planned as `manual` (Phase 3) and do not go to Phase 5 ([config.md](config.md), "Degradation").

## Contents
When it is in effect · 1. 7th anchor — Native surface (Phase 1) · 2. iOS ↔ Android parity · 3. Web-note reuse (Phase 1) ·
4. Mobile bug classes (Phases 3/4) · 5. Phase 5 — execution mode · 6. Execution channel and oracle (Phase 5) ·
7. Depth and stop criterion (Phase 1 / Phase 6) · 8. Test data and determinism · 9. Mechanical iOS-delta trigger
(Phase 3) · 9.1 "iOS-delta" mode (when it applies, steps, record format, batch mode, prerequisites, limits) ·
Touches by phase · Origin

## When it is in effect
The platform is set at Phase 1 Step 1.2. `mobile` (or `both`) → apply this layer end to end.
Mobile code — the repository with role `mobile` in `cfg.repos` (its `stack` says what it is built with: React Native /
Expo, Flutter, …; only the examples below depend on the stack, not the method). No repository with role `mobile` →
the project has no mobile surface, and the layer does not apply.

---

## 1. 7th anchor — Native surface (Phase 1)
The six web completeness anchors (entry points / states+transitions / fields+constraints / permission surface /
integration edges / UI affordances) **have no slot for native**. On mobile add a **7th anchor — a
finite list of the feature's native surfaces** (`Native surface`, anchor id `A7`):
- push notifications (e.g. Expo) + OS permission flow (grant/deny);
- iOS Live Activity / Android notification shade (live timers, deep links `app://`);
- camera / scanners (barcode, QR), microphone / voice AI;
- home-screen widgets;
- offline / connectivity degradation (often **absent by design** — check exactly how it degrades);
- background ↔ foreground (behavior of subscriptions/timers when minimized);
- onboarding / deep-link cold+warm start.

Like the other anchors, it is a **carrier of completeness**: Phase 3 covers each native element with a TC or deliberately
leaves a blind spot.

## 2. iOS ↔ Android parity — a lens over EVERY anchor
Parity is not a separate anchor but an **axis of checking over all of them**. The client often has two different native
implementations of one state → a bug may live in only one. Parity **is checked on the simulator/emulator** (which OS
axes this machine has — `cfg.channels.mobile.platforms` and `cfg.channels.mobile.devices`, overview in
`cfg.guards.env_overview`; signing in under a role works on both where `cfg.channels.mobile.login` allows it) — except
what hits physics: camera, optics, real gestures. Typical break points: tab bar (iOS native tabs vs a custom Android tab
bar), timer (Live Activity vs notification), widgets (different libraries/sizes), platform stubs (`*.ios.ts` no-op).
In the TC — a `Parity:` line where behavior diverges; where it is the same, no line is needed, so the set stays compact.
`cfg.channels.mobile.platforms` = one OS → the parity lens does not apply, and the note says so explicitly, not silently.

**"Platform unavailable" is two different cases, and the basis differs between them.**
- **The axis exists on this machine** (per `cfg.channels.mobile.platforms`) → "unavailable" is accepted when the journal
  has a recorded attempt to bring it up **via the documented channel** (`cfg.channels.mobile.device_up`, not a bare
  platform tool such as `xcrun` or `adb`): command and error text (the `attempt:` line,
  [principles.md](principles.md)). What is required is an attempt with a reason, not success: failed to come up due to
  memory — that is also a recorded result.
- **The axis is excluded on this machine by decision** (e.g. Phase 5 on iOS is not run from Linux) → the basis already
  exists, and it is a reference to the config key or the owner's decision (the `basis:` line), not an attempt.
  Demanding "command and error" here means demanding a ritual instead of a valid basis; such rules get bypassed silently.

Without either of the two lines this is not a fact about the environment but an assumption used to narrow scope.

**Which label the OS axis gets in the coverage matrix** (not a TC in Phase 5: there an unexecuted TC is `❌`) — separate
explicitly, because reading "unavailable" without a label gives different coverage accounting under identical
conditions:

| Case | Label | What goes in the reason |
|---|---|---|
| tried, environment did not come up | `blocked-env` | command + verbatim error text |
| axis excluded by decision | `blocked-env` | reference to the config key (`cfg.channels.mobile.platforms`) or the owner's decision |
| deliberately postponed for lack of time | `deferred(date, reason, by: source)` | what exactly displaced it and when we return |

The first two are `blocked-env` by the same logic that §9.1 "Limits" already applies to technically unreachable iOS.
`deferred` stays reserved for deliberate postponement (§7, condition 5): it is a third color, not a synonym for
unreachability. Tell them apart by the promise: `deferred` promises a return, `blocked-env` does not.

**A platform finding counts when both platforms ran the very same flow.**
Compare with **one scenario file** (a saved flow in `cfg.channels.mobile.flows_dir`) — the parity-run wrapper
`cfg.guards.parity_run` runs it on both platforms and returns: `0` match · `1` platform-finding candidate ·
`2` scaffolding failed. `cfg.guards.parity_run` = `none` → "same scenario file, same order" is done by hand, and the
journal says so.

Reason: comparing different flows changes two variables at once — platform and scenario shape — and yields
a convincing contrast that proves nothing; when both platforms run from one file,
a flow difference is impossible by construction.
Tool specifics: [mobile-maestro.md](mobile-maestro.md) §8.

## 3. Web-note reuse (Phase 1)
For mobile, **backend and business logic are reused from the web feature note** (`cfg.qa.feature_notes`) — mobile
mirrors web functions on a shared backend. So Phase 1 on mobile **takes business logic from the web note as reference
(info bank)** and digs only the **mobile delta** (screens/routes, native surface, parity). The note links
the web note, does not retell it. The two explorations (mobile frontend + shared backend) must agree — otherwise the
delta is incomplete.

**⚠️ The inherited oracle level does not carry over with the rule.** A rule taken from the web note
**without this run rereading the quote** has no source quoted by this run — so
it falls under the general downgrade ([2-define.md](../phases/2-define.md) "Three roles": no cited
independent source → below `corroborated`) and cannot stay `corroborated`. The label stays one of the existing ones:
the level enum is exactly three (`corroborated | candidate | code-only`), and the coverage summary line counts exactly
three buckets. Instead of a separate label — `evidence:` points to the web note, not the primary source: that is enough
to see that the quote was not reread.

## 4. Mobile bug classes (Phases 3/4 — additions to declared≠runtime + new ones)
- **Duplicate surface, different gating** — the same state, ≥2 UI entries with different rules
  (one run: a panel enforced a 30-minute break gate, the tab-bar widget for the same timer did not). Test from both
  entries.
- **Horizontal authz via data-layer write permissions** (`cfg.truth.data_layer`) — the ordinary user role has
  insert/update/delete with a filter on the organization only, no user scope → touches colleagues' records. Pattern
  "`set` on insert masks a missing row filter on update/delete" (two findings of one run). **No UI path for the executor
  persona** (e.g. a field worker) → a no-UI finding, routed by `cfg.qa.no_ui_findings` (oracle = the permission
  matrix or the docs state the row scope the write breaks; [config.md](config.md) "No-UI findings"): a bug of the run
  or a `cfg.qa.security_backlog` entry, never dropped. Detection technique: diff the data-layer permissions against the predecessor
  table + compare insert-`set` vs update/delete-`filter`. `cfg.truth.data_layer` = `none` → the same class is checked
  on the API layer (role scope of write endpoints).
- **Frontend floor computation → gate fires early** (one run: `Math.floor` of minutes released the 30-minute gate
  at 29:00). → a line in `{cfg.qa.cheatsheets}/runtime-vs-declared.md`; `none` → the line lives in note §5.
- **JS↔native bridge boundaries** (React Native bridge and its analogs) — as the 6th declared≠runtime class: a value
  across the bridge (native module, platform API, on-device key-value storage) is a claim, not a runtime fact.
  Unknown shape → `needs-runtime`.

## 5. Phase 5 — execution mode (live verification on mobile)
**UI channel = `cfg.channels.mobile.tool`** (the mobile analog of the browser channel `cfg.channels.web.tool`).
State verdict — the shared read-only state channel `cfg.channels.state.tool`, as on web. Drive artifacts — the selector
registry (`cfg.channels.mobile.locators`), deterministic saved flows (`cfg.channels.mobile.flows_dir`) and a checklist
next to them. `cfg.channels.mobile.flows_dir` = `none` → flows are inline, not reused between runs (a risk line in the
journal).

**Both platforms are driven the same way** (when `cfg.channels.mobile.platforms` = `both`): one tool drives both the
Android emulator and the **iOS simulator**. The tool usually has conditions for seeing each platform (toolchain
location, explicit device addressing); wire them into the device toolkit (`cfg.channels.mobile.device_up`,
`cfg.channels.mobile.devices`), so you need not remember them. A limit that remains is physical: a tool may not support
**physical iOS devices** — this concerns only channel C3 (§6), not the simulator.
Tool specifics: [mobile-maestro.md](mobile-maestro.md) §1.

**Execution mode (3 obligations — cuts over-inspection, the main bottleneck):**
1. **One batch run over known selectors** instead of a series of separate taps — each tap = a round-trip to the driver.
2. **Visibility / invisibility assertions inside the flow** = sync+verify, so a separate screen read is unnecessary.
3. **Verdict via state** (`cfg.channels.state.tool`), not UI parsing. A screen read (`cfg.channels.mobile.inspect`) —
   only for an unknown screen / a failed selector / an unpredictable transition. Artifact = a deterministic flow file
   (reuse/CI).

`cfg.channels.state.tool` = `none` → the verdict rests on UI evidence only (the screenshot rule below), and the oracle
level is no higher than `candidate`.
Tool specifics: [mobile-maestro.md](mobile-maestro.md) §2.

**A toast is proven by a screenshot inside the flow, not by an assertion.** Visibility assertions and waits
**do not see a toast at all**, even though it is on screen (measured with Maestro). So "the toast is not
visible" is a property of the channel, not an observation about the product, and one step from a false ticket
"the app does not show a confirmation".
Recipe after a successful mutation: wait for a marker of the **next** screen → screenshot.
A screenshot right after the tap catches the spinner — the mutation is still in flight.
An assertion on the toast text does not serve as an oracle, because it does not see the toast. The second half of the
rule: **when the case subject is the appearance of the message itself** ("after saving, `Location updated` is shown"),
the oracle is the screenshot inside the flow, not item 3. State in the backend proves the mutation happened and says
nothing about whether the user saw the confirmation — closing a message case with such evidence means closing it with
evidence of a different subject.
When the message is incidental and the case subject is the mutation itself, item 3 applies unchanged.
Tool specifics: [mobile-maestro.md](mobile-maestro.md) §3.

**What kills the UI driver is an app restart, not "mixing channels".** A broad "do not mix the shell CLI and the
driver against one device" cannot hold: mixing is always necessary — seed, permissions and session live in shell
channels (`cfg.envs.seed`, `cfg.channels.permissions`, `cfg.channels.mobile.login`), the UI in the driver. The exact
boundary is narrower: session injection, reinstalling the build and a forced activity start restart the app and take
down the instrumentation with it; the driver does not see this and keeps answering "unavailable" to any call, including
a screenshot.
Reading state, permission reads, and selector lookup (`cfg.guards.locator_lookup`) do not touch the driver. After an app
restart the driver session is invalid — either the whole UI channel through one tool, or reinstall the driver. Hence:
**sign in under the card's role before the first driver call**, not between them
([5-executor-standard.md](5-executor-standard.md)).
A second, separate case — two driver processes on one device: this is driver contention, and the failure reads as a
product defect.
Tool specifics: [mobile-maestro.md](mobile-maestro.md) §4.

**State between cases is restored by re-entering the screen, not by clearing fields.**
In-place cleanup is unreliable: swipes over an open keyboard type text by gesture, erasing text without a character
count leaves a tail, the system "back" on iOS does not leave the product screen.
Before analyzing a dump, check the input field contents — otherwise you analyze someone else's query.
Tool specifics: [mobile-maestro.md](mobile-maestro.md) §5.

**Selector discipline (live lessons — mobile declared≠runtime):**
- **A UI `title`/label from code ≠ matchable text.** Tabs often render as buttons with an identifier and an icon
  (`menu-tab`, `orders-tab`) — take the **identifier from the live tree** (`cfg.channels.mobile.inspect`), not text
  from code.
- **Text matching has the tool's own semantics** (whole string or substring, case, regex) — check it by a smoke step,
  do not assume. Tool specifics: [mobile-maestro.md](mobile-maestro.md) §6.
- **⚠️ Text selectors on iOS ≠ Android.** On iOS the label and number are merged into one accessibility node
  (`'Low stock, 4'`), while on Android they are two separate nodes. So a whole-string text match on "Low stock" fails on
  iOS; a pattern `"Low stock.*"` is needed. Identifiers (`option-*`, `header-*`) carry over 1:1 — it is the text ones
  that diverge.
- **iOS needs no separate selectors where there is an explicit test identifier**: React Native `testID` becomes
  `resource-id` on Android and the accessibility id on iOS, and the driver reads both the same way. Risk remains where
  there is no identifier in the code: text matches (localization) and native components (iOS native tabs vs a custom
  Android tab bar). Rule: **new screen → dump the tree** (`cfg.channels.mobile.inspect`), because neither a match nor a
  divergence is known in advance.
- **Disambiguate text by position/state, not by index hacks** (a duplicate surface gives identical text on
  panel and widget → switch to the tab where only one surface is visible).
- **"Element absent" is closed by a screenshot, not just by the tree.** The tree does not see all surfaces —
  the toast above is exactly the proof that the class is wider than selectors. An empty match is a fact about the query
  (selector, slice, moment) until a screenshot shows the screen without the element.
- A composite selector is looked up with `cfg.guards.locator_lookup` in the registry `cfg.channels.mobile.locators`;
  `none` → only the tree dump, and "not found" is worded "not in this dump", not "not in the app".

**Phase 5 hands (infrastructure):** a real Android device over network adb (warm device + immunity to USB drops) +
Developer options "Stay awake"; auth — a sign-in flow without clearing app state (the session persists); a reconnect
protocol for when the device disappears. **On the iOS simulator the reconnect protocol is not needed** — the device
is local and does not drop; instead it has its own requirement: start the app without clearing its state, otherwise
the injected session is wiped together with the state. The driver is driven by the card-executor role
([roles/live-verifier.md](roles/live-verifier.md); one executor per device); the dispatcher drives it only on an exception
card (Phase 5 Step 4).
Tool specifics: [mobile-maestro.md](mobile-maestro.md) §7.

## 6. Execution channel and oracle (Phase 5 — a mandatory card-planning attribute)

Some cases **physically cannot run** on an emulator, some — only via substitution. These are different
channels with different evidence strength, so record the channel explicitly: otherwise you get a false ✅. Every mobile
Phase 5 card is planned with `(channel · oracle · residual)` ([5-seeding.md](5-seeding.md)).

> **This is a planning attribute: it lives in the Phase 5 card, not in the case header.** The card records channel and
> oracle (Phase 5 Step 2); the rule and lifecycle transition — the coverage map of the TC file (Phase 3).
> The case itself keeps the canonical form (`_TEST_CASE_TEMPLATE.md` in `cfg.qa.templates` — five fields
> on separate lines), and mobile specifics are limited to the first item of `Preconditions`:
> `- Environment: **stage** · Platform: **shared|iOS-delta**`; a case that depends on a hardware layer also
> names it (`- Hardware layer: camera`) — that is a fact of the case, while the card picks the channel level C1–C3.
> For a case without a hardware layer this is noise.
> Reason: planning fields moved into the case header make the set unreadable for a developer.

| Channel | What it is | Oracle | Residual |
|---|---|---|---|
| **C0** pure-logic | no physical layer | UI assertion + state (`cfg.channels.state.tool`) | — |
| **C1** virtual-injection | substitution at the **environment** level (e.g. an emulator virtual camera scene) | derived: input/output on the substituted frame | optics, focus, lighting |
| **C2** surrogate-hook | substitution by a **test hook in code** (e.g. a "simulate scan" modal) | specified/derived on post-channel logic | what the camera physically decodes |
| **C3** real-input | real input on a real device | implicit + human | other device models |

Evidence strength for physically dependent cases: **C3 > C1 > C2**. C3 has two subchannels: **C3-cloud** (a cloud
device farm — does not see the camera) and **C3-hand** (device in hand — the only one for optics).
`cfg.channels.mobile.devices` has no real device → only C3-hand remains, and without a device the case is `blocked-env`.

**Algorithm (Phase 5, card slicing):** hardware surface? → no = C0 · yes → what are we checking: post-channel logic = C2,
the channel itself = C1/C3 → which strongest channel is available on this platform.

**Splitting (Phase 3, by subject):** a hardware-surface case splits into `TC-XXXa` — what the app does with
the received signal — and `TC-XXXb` — whether the device physically receives the signal; Phase 5 assigns each its channel
(typically `-a` → C2/C1, `-b` → C3). **`-a` does not close the subject of `-b`** — this is the core against false ✅.

**Three recording rules:** `✅` is written with a channel tag (`✅C2`), because evidence strength depends on the channel ·
C1/C2 → at most `touched-shallow` + residual · C2 counts only with a fresh
**parity-check** (real-device evidence that the hook and the real path give the same callback).

> Full taxonomy, environment limitation inventory, oracle table — `{cfg.qa.mobile_registry}/coverage-balance.md`
> (`none` → this section is the whole reference).

## 7. Depth and stop criterion (Phase 1 / Phase 6)

**Phase 1 — depth band:** module type (`CRUD` / `process` / `hub`) × risk (`Likelihood×Impact`)
→ `deep` / `standard` / `smoke`. A ready classification of modules + wave order —
`{cfg.qa.mobile_registry}/module-classification.md` (taken as is; reassessment — after 5–6 runs). `none` → classify the module in the note at Phase 1, with the reason.

**Ceiling by channel:** `depth = min(requirement by type, ceiling by channel)`. A process module may
require `owned-deep`, but if the physical slice was passed only via C2 — the depth is `touched-shallow`.

**Phase 6 — stop criterion**, 8 AND conditions (details — `{cfg.qa.mobile_registry}/coverage-balance.md` Step 8).
Mobile-specific:
- **condition 4** — the iOS delta is done (the 6-axis rule: gestures · native component · permission · layout ·
  lifecycle · native API). Applies even under time shortage.
- **condition 5** — no C3 case is left unexecuted without `deferred(date, reason, by: source)`.
- **condition 8** — for modules with C2 cases a current parity-check exists.

`deferred` is a **third color**: neither green nor red, reads as "deliberately postponed".

**Coverage metrics (two, by case class):** shared logic → **derived oracle** from the web feature note
(% of business rules that have a mobile TC; take it with a date — the note may lag) · mobile delta →
**specified** from code (% of Phase 1 element anchors with a TC). We do not measure "% of passed TCs".

## 8. Test data and determinism (Phase 5 plans and executes)

**The run environment is one of `cfg.envs` (e.g. `dev` or `stage`), pinned at Phase 1 together with the platform.**
One mobile branch, different targets: each environment has its own build (its own app id,
`cfg.channels.mobile.build_source`), its own API host (`api_url` of the `cfg.envs` entry) and its own credentials
(`cfg.roles.secrets_file` — the agent reads variable names and never prints values). Builds for different environments
can be installed on the emulator at the same time — switching then needs no rebuild. The whole device toolkit accepts the
environment as a flag or a variable; permission baselines are kept per environment, because these are **different
accounts in different orgs** (`cfg.envs.org_scope`). Schemas differ too (e.g. the number of permission
flags may differ between dev and stage) — so everything that depends on the schema is read by introspection, not
hardcoded. Build details — `cfg.channels.mobile.build_source`; `human` → the agent words the build request and waits.

**Permissions whose fields are commented out in the client are unavailable on every environment.** If the fields of a
permission are **commented out, not deleted** in the client's permissions fragment (a "Temp remove" comment), that
permission is unavailable on every environment, even where the database columns exist. A case specifically on such
permissions is `blocked-env` on every environment, until the fields are uncommented — check the fragment on the branch
under test before planning, because such a block can be lifted at any time. This is not "didn't get to it", it is
blocked not by us.

**The run platform is both OSes by default.** A mobile run covers **both Android and
iOS**: one note, one TC set, **two slices in the header** — `os: both` in the run journal frontmatter.

**A single-platform run remains possible — but as a deliberate narrowing with a reason**, in the form of
`deferred`: in the header `os: android` + a line in `gaps` on why the second OS is not covered (e.g. "iOS
technically impossible: the simulator is not issued a push token"). A silent single-platform
run is invalid: in the matrix it depersonalizes the slice and overrides the assessment made on the other OS.

**What the platform axis changes:** the device (`cfg.channels.mobile.device_up` brings up the emulator or the simulator),
the session injection transport, device addressing for the driver (`cfg.channels.mobile.devices`). The device toolkit
accepts the platform and the environment as flags in any order.
**What stays shared:** the app id of an environment (the same on both platforms), backend, accounts, seed
channel, oracle — the whole substantive part of the run is shared, and the note does not split by platform.

**"Both OSes" means a subset of the set on the second platform, not the whole set twice.** How many cases go to the
second platform is computed by the rule `(Critical + High) ∪ (6 platform axes)`
(`{cfg.qa.mobile_registry}/coverage-balance.md` Step 7; Phase 3 computes it per [3-mobile-sets.md](3-mobile-sets.md)).
Two decisions on different axes: **§8 — whether we cover the second OS** (yes, always) · **the Phase 3 set — what
exactly we cover it with** (a subset).

**The seed channel is our toolkit, not the UI or the developers' helpers.** Prepare state through the same channel as on
web — identity provider → role token → REST / data layer:
- `cfg.channels.api.tool` — mint the role's token (`cfg.channels.api.auth` says how it is passed);
- `cfg.channels.mobile.login` — a session on the device without the UI form, **works on both platforms**.
  Login via the form is scaffolding, not the case subject: injection sets the same session in ~2 s
  and deterministically, without keyboard and hydration. For example, with one storage (the app's
  on-device key-value storage — the auth library has no custom token storage) the transport differs:
  Android — the storage database via `adb` (needs an emulator image with root), iOS — the app container files via the
  simulator CLI (no root needed, so on iOS injection is more reliable). UI login stays a fallback, not the default.
  Tool specifics: [mobile-maestro.md](mobile-maestro.md) §7;
- `cfg.envs.seed` — seed entities **via legitimate REST under the role's token** with the run marker
  → the register of created objects; `cfg.envs.cleanup` lists what was created; a who-am-I read under the token checks
  the role before each mutation;
- `cfg.channels.permissions` (show · snapshot · set · diff · restore for a role) — **permissions scaffolding** (the
  permission flags; their number — per the environment schema; mutation via the same channel as the product).
  `restore` after the run is mandatory: role accounts are shared, and the next run inherits changed permissions.
  `none` → permission cases only on `cfg.roles.clean_accounts`, otherwise `blocked-env`;
- `cfg.channels.state.tool` — reading state (oracle), read-only;
- guard: all actions **only on the run environment** (an entry of `cfg.envs` with `live_allowed = yes`), prod — never.

Mobile changes nothing here — only the **consumer** of the state changes (the app instead of the browser).

**The developers' own end-to-end flows are an oracle, not an instrument.** When the mobile repository holds the
developers' flows and API-seed helpers, they are read **when forming TCs** as a reference of expected behavior (what they
covered = what is considered the norm). **Do not reuse and do not edit** — the folder is read-only, the credentials in it
are the developers'. Our flows live in `cfg.channels.mobile.flows_dir`. Their app id may point to a different environment
than ours (e.g. the stage build); ours — the app of our run environment; mixing them up = running the
test in someone else's app. Tool specifics: [mobile-maestro.md](mobile-maestro.md) §8.

⚠️ **The register of created objects is kept only by `cfg.envs.seed`** (the file appears on the first seed). Everything
seeded **around** it — provisioning scripts, direct REST, UI — does **not get** into the register, and there is nothing
to clean it up with later when `cfg.envs.cleanup` by design only **lists** (e.g. when there is no REST
channel for deletion). So: seeded around the toolkit → **append a line to the register by hand** (same format:
date · marker · entity · id · how to clean up). Otherwise the object becomes an orphan on the environment, and the next
run catches someone else's state as "product data".

**Run isolation:** a unique per-run marker in the names of created entities
(`<prefix>{YYYYMMDD}-{HHMMSS}`, prefix = `channels.test_data_prefix`) → cleanup by marker, without touching others' data.
Clearing app state — only in flows that deliberately start without a session (login, onboarding): it wipes the
injected session. Tool specifics: [mobile-maestro.md](mobile-maestro.md) §7.

**Anti-flaky — three rules:**
- **Sync — via visibility assertions inside the flow** (sync+verify, see §5 execution mode) and the driver's
  auto-retry, not via `sleep` — in our flows too: a fixed pause either wastes time or does not wait long enough. The
  developers' flows may have a sleep helper; it is a smell, do not carry it into our flows.
- **Selectors — test identifiers (`resource-id`/`testID`), not text** (text is localized and changes; details and
  live lessons — §5 "Selector discipline"; registry — `cfg.channels.mobile.locators`).
- **Verdict — via state** (`cfg.channels.state.tool`), not UI parsing.

Tool specifics: [mobile-maestro.md](mobile-maestro.md) §2, §6.

## 9. Mechanical iOS-delta trigger (Phase 3)

The 6-axis rule (native component · permission · layout · lifecycle · native API · gestures) lives in
`{cfg.qa.mobile_registry}/coverage-balance.md` Step 7, and Phase 3 computes the set by it
([3-mobile-sets.md](3-mobile-sets.md)). The problem is not the rule but **who decides** whether a case touches an
axis: eyeballing quietly drifts under a deadline — and always drifts the same way, toward
"it's just shared". Platform branching is **measurable**, so take the trigger from code, not from opinion.

**There are two circles of checking, and the second is the easiest to skip.** A module forks not only by itself: it
renders through shared primitives and a navigation shell that are forked **for everyone**. A grep only over the
module path gives a confident `shared` where the fork is inherited — the same false green the trigger
was built against.

The commands below are for React Native; another stack has other markers (Flutter: `Platform.isIOS`, `*_ios.dart`).
`$MOBILE` is the path of the repository with role `mobile` in `cfg.repos`.

### Circle 1 — the module's own fork

```bash
grep -rlE "Platform\.(OS|select)" "$MOBILE/src/<module-path>"
find "$MOBILE/src/<module-path>" \( -name "*.ios.*" -o -name "*.android.*" \)
```

### Circle 2 — inherited fork (shared surfaces; for ANY module with screens)

```bash
grep -rlE "Platform\.(OS|select)" "$MOBILE/src/components/ui" "$MOBILE/src/app"
find "$MOBILE"/src/{components/ui,app,components/navigation} \
     \( -name "*.ios.*" -o -name "*.android.*" \)
```

(The shared-surface folders above are an example layout; use the project's own UI-primitives, app-shell and navigation
folders.)

### Verdict — by both circles

| Circle 1 (own) | Circle 2 (inherited) | Verdict |
|---|---|---|
| yes | anything | **`iOS-delta` full** — a functional delta in its own surfaces |
| no | yes (almost always) | **`iOS-delta: shell/layout slice`** — not full, but also **not `shared`** |
| no | no | `shared, verified on Android` |

**The `shared` verdict is set after a pass over both circles.** A module without its own screens (pure logic,
a store without UI) is the only realistic case for the third row.

**Example (one real project):** `components/orders` — circle 1 is empty, but circle 2
gives 10 files in `components/ui` + the `app/(app)` shell → **not `shared`, but a shell/layout slice**.
`stores/userTimer` — circle 1 gives 1 + 5 → **full `iOS-delta`**.

**Fork map — build it once with the same greps and keep it in `{cfg.qa.mobile_registry}/fork-map.md`** (`none` → in the note §2), so
as not to rediscover it every time. One real project's map, as an example of the shape:

| Where | Fork | Belongs to |
|---|---|---|
| `components/ui` | 10 files with `Platform.OS` | **shared — inherited by every module with screens** |
| `app/(app)` | 3 × `Platform.OS` + `_layout.android.tsx`, `BottomTab.android.tsx` | **shared shell + navigation** |
| `stores/userTimer` · `ActiveTimerProvider` · `components/timer` | 2 × `Platform.OS` + 8 platform files | timer family |
| `NotificationsProvider` · `WidgetsProvider` · `components/widgets` | 1 + 3 | push and widgets |
| `stores/location` · `hooks/location` · `components/map` | 1 + 4 | geolocation and map |

In total over the mobile source tree: 17 files `*.ios.*`/`*.android.*` + 19 with `Platform.OS` + 2 with
`Platform.select`. The 6-axis rule **matches the actual map** — the forks sit exactly in native
components, lifecycle and the layout shell. Planning consequence: timers, notifications, widgets,
geolocation, scanner → **full delta**; CRUD modules (customers, order and shipment forms)
→ **shell/layout slice**, not zero.

⚠️ **Grep does not catch the layout axis.** Safe area, Dynamic Island, keyboard
behavior and orientation arise from **device geometry**, not from forked code: one file,
different render. So a zero grep **does not cancel** the layout delta. Signs by which a screen gets
`iOS-delta` despite a clean grep: sticky footer, full-screen modal, long scroll under the keyboard,
absolute positioning, anything flush against the screen edges.

## 9.1 "iOS-delta" mode — PAYING OFF HISTORICAL DEBT, not the standard way of working

> **Mode status:** a cure for historical debt, not the standard method — so the section does not normalize
> a single-platform run. The mode applies to modules already closed on one platform before the project adopted the
> both-OS default of §8; a new module per §8 covers both OSes right away.
> `cfg.channels.mobile.platforms` ≠ `both` → the mode does not apply at all.

**Why.** Some modules were closed only on Android, so their `owned-deep` statuses are **inflated** —
Android was closed, the module got the name.

**Which phases run.** Composing the set by the rule and adding exploration cases is Phase 3 work,
so Phase 3 runs in this mode, but abbreviated:

| Phase | In catch-up mode |
|---|---|
| **Phases 1 / 2** | **not repeated**. The code map and business rules are platform-independent — rewriting them for iOS is pointless |
| **Phase 3** | ✅ **runs abbreviated**: not "write cases from scratch", but (a) **select** from the existing set per `{cfg.qa.mobile_registry}/coverage-balance.md` Step 7 — `(Critical + High) ∪ (6 platform axes)`; (b) **add exploration cases** for each surface (both — [3-mobile-sets.md](3-mobile-sets.md)). Both artifacts are new, so this is real Phase 3, just without coverage axes and reconciliation (Steps 2–6) |
| **Phase 4** | not repeated — static verdicts are platform-independent |
| **Phase 5** | ✅ in full, with the other platform |
| **Phase 6** | ✅ in full + a line in `{cfg.qa.mobile_registry}/parity-experiment.tsv` + `os:` in the run header |

**Planning consequence:** catching up one module = **abbreviated Phase 3 → Phase 5 → Phase 6**. This answers the
question "how to handle modules without saved flows": the set is determined anew by the rule (not
taken from labels), and flows for it are written in Phase 5 — not improvisation, but the phase's normal work.

### When it applies
The module is closed on Android (Phase 6 passed), iOS is not covered or covered partially.

### Steps

> The screen walkthrough goes first, and the set is not selected by platform label: labels inherit
> the verdict obtained by an incomplete grep, while the screen walkthrough (twice as cheap) yields **its own class
> of findings** that a functional run does not see.

1. **Screen walkthrough — first.** Walk all module surfaces under each role (screens, empty
   states, sheets, menus, modals). On each: a tree dump (`cfg.channels.mobile.inspect`) + screenshot +
   `cfg.guards.geometry_check` (`none` → geometry by eye from the screenshot) + **reading the tree for anomalies**
   (labels that are not a human name). Where there is an input field — raise the keyboard and take the dump again.
   The walkthrough only reads — no data is created.
   Cost — measured at **~37 min per module** in one real project.
2. **Compose the functional set** by the rule `{cfg.qa.mobile_registry}/coverage-balance.md` Step 7:
   **(Critical + High) ∪ (cases of the 6 platform axes)**. The criterion is exactly this rule, not the platform
   label (labels inherit the verdict of an incomplete grep). Order of magnitude — ~40 of 69 on a real set.
3. **Run the existing saved flows** (`cfg.channels.mobile.flows_dir`), if any. Test-identifier selectors carry over 1:1; text ones on iOS — check (§5: label and number in one node).
4. **Execute the rest of the set** — what the flows do not cover. Addressing: test identifier, without it — text with
   disambiguation by position/state (§5), not coordinates and not an index, because coordinates shift on every list
   redraw.
5. **Append the verdict**, do not overwrite (format below).
6. **Update the matrix** — edit the run header (`os:`, `channel`, `depth` — the assessment of this
   slice, not of the module), then regenerate with `cfg.guards.coverage_matrix_gen`. The matrix is derived — the
   generator updates it, not a hand. `none` → the matrix (`cfg.qa.coverage_matrix`) is updated by hand in Phase 6.
7. **A line in `{cfg.qa.mobile_registry}/parity-experiment.tsv`** — one per arm, at closing (Phase 6). Without it
   the abbreviation rule will remain an estimate from a single module. `none` → the line goes into the run journal.

Tool specifics (tree dump, rerunning flows): [mobile-maestro.md](mobile-maestro.md) §6, §8.

### Record format — APPEND, not replace

```
**Live verdict:** ✅C2 … (Android, 2026-08-04)
**Live verdict (iOS):** ✅C2 … (iPhone 15 simulator, 2026-08-07)
```

The Android line stays **unchanged** — it is the evidence of its own run. Two lines side by side show
that it was checked on both, and it is immediately visible where the second line is missing
(`scripts/cases/check-tc-verdicts.py` with `--ios` prints such cases by name).

### Batch mode
The scaffolding is shared (simulator + build + injection), so **one session for several modules in a row**
is cheaper than a separate session for each. Edits are purely **additive**, so the risk of conflict with a parallel
session is low — but touching several notes at once still means agreeing who owns them.

### Prerequisites (without them the batch will not start)
- the app id in saved flows is a **parameter**, not hardcoded: flows with a hardcoded app id of a build that does not
  exist for the simulator do not start on iOS (e.g. a stage build with no simulator variant — a known
  build-setup trap). Tool specifics: [mobile-maestro.md](mobile-maestro.md) §8;
- **flows are order-independent**: each one brings the state itself at the start. Otherwise "green on
  Android, red on iOS" would only mean a different launch order;
- only **one** device stand is up on the host — host memory may not suffice for two in parallel.
  This is a hardware limit, not permission to skip a platform: the second stand is brought up after the first,
  and "failed" is recorded per §2 — an attempt with a reason where the axis exists on this machine, and a basis
  (config key or owner decision) where it is excluded.

### Limits — what this mode does NOT include
- modules where iOS is technically blocked (**notifications** — until token registration works
  on the simulator): not "the delta is not needed", but `blocked-env` with a reason;
- cases that need a **physical iPhone** (Live Activity in real conditions, compact Dynamic Island,
  Focus): per the `blocked` test this is `❌ not executed` if a device exists, and `blocked-env`
  if there is no device at all;
- camera — absent on the simulator, C3 by hand only (§6).

> The trigger mechanizes **entering** the delta, not its scope: what exactly to check on iOS —
> still per the surface table (`{cfg.qa.mobile_registry}/coverage-balance.md` Step 7).

---

## Touches by phase
- **Phase 1** — +7th anchor (native surface), parity lens over the anchors, web-note reuse (backend from the web note);
  **+module type / risk / depth band** (§7, `module-classification.md`); which surfaces touch
  hardware channels (§6); **+run environment from `cfg.envs`** — pin it next to the platform
  (sets build, backend, accounts; §8). Not set → default `cfg.envs.default`, but record the choice in the note explicitly.
- **Phase 3** — mobile bug classes (duplicate surface; horizontal authz → routed by `cfg.qa.no_ui_findings`);
  **+second-platform set and exploration track — [3-mobile-sets.md](3-mobile-sets.md)** (the number and the reverse
  check — at the gate); `-a`/`-b` split (§6); case form — strictly `_TEST_CASE_TEMPLATE.md`,
  mobile delta — in `Preconditions` (§6); tag `shared` / `iOS-delta` —
  **assigned by the mechanical trigger over module code (§9), not by judgment**, plus the layout exception.
- **Phase 4** — frontend floor / JS↔native bridge boundaries in declared≠runtime verdicts.
- **Phase 5** — **+channel·oracle·residual for each card (§6) and a seeding plan (§8: channel, role, marker) —
  [5-seeding.md](5-seeding.md)**; execution-mode harness (`cfg.channels.mobile.tool`, 3 obligations, selector
  discipline, network adb; for Maestro — [mobile-maestro.md](mobile-maestro.md)); **execution in the assigned
  channel**. Journal items about the execution mode carry the tag `[mobile-exec]`. **A tool that does not support
  physical iOS devices** (Maestro does not; simulators — it does, §5) means C3 on iOS is run by QA by hand (cloud
  device / device in hand) from a checklist provided by the agent; C3 on Android — by the agent.
  **The agent brings up the device stand itself** — this is its job, not QA's, so it does not ask permission each time:
  before the run bring up the stand **per platform** with `cfg.channels.mobile.device_up` (emulator for Android,
  simulator for iOS; addressing — `cfg.channels.mobile.devices`). It should be headless and idempotent: if already up,
  it does nothing. `human` → ask the human once; `none` → the stand is assumed up before the run, and a missing device
  is `blocked-env`. Check that the build of your run environment is installed (§8; `cfg.channels.mobile.build_source`,
  freshness — `cfg.channels.mobile.build_manifest`; mixing them up = running the wrong environment); after the run stop
  the stand, if not continuing. Screenshots/video — through the same device toolkit. **Keep up only the stand of your
  platform** — someone else's emulator in the background eats CPU and slows everything down, down to the build.
  Building the app is separate, per `cfg.channels.mobile.build_source`, and **it does need permission** (long,
  resource-heavy), unlike bringing up the stand.
- **Phase 6** — carry parity coverage and native blind spots into the verdict and closing (no silent caps);
  **+8-condition stop criterion (§7), channel tag in the matrix entry**, `deferred(date, reason, by: source)`; a slice
  passed only via C2 is capped at `touched-shallow` (not `owned-deep`), parity-check — present.
  **Mobile bug report format:** the review draft — per `cfg.tracker.bug_template` **§3.1** (in `cfg.project.language`;
  sections What happens / Why it is a problem / Reproduction / Expected result / Actual result / Technical
  localization; sample — §6.1, mobile sample — §6.2).
  In the title — the prefix **`[MOB]` before the layer** (`[MOB][FE]`, `[MOB][BE]`): this is the only sign
  by which the bug is routed to the mobile developer (`cfg.tracker.assignee_rule`) and by which verification traces the
  mobile code. The mobile meta block adds **`Build` + `Platform`** (§2). The "Why it is a problem" block lives
  **only in the draft**; the tracker body does without such a separate section (§4).

## Origin
Derived from a pilot run of one process feature (a work-session timer) × mobile, Phases 1–5 in full, with artifacts
validated on the environment.
