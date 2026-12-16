# Phase 5 — reference: seed, scaffolding and the card execution plan

> Reference for the core [5-execute.md](../phases/5-execute.md) (section "Channels", 🌱 block; Step 2). Read in full before slicing
> cards and before any seed. Principles — [principles.md](principles.md) ("Case subject ≠ scaffolding", seed fidelity).

## Card execution plan

Phase 3 writes what to check and what to expect; how to set up the state and execute is the card plan, and Phase 5 builds it
while slicing (Step 2). Next to the card's cases:
- **Scaffolding is planned explicitly:** role · **the permission flag set** · input data · the channel
  for each (data — `cfg.envs.seed`; permissions — `cfg.channels.permissions`, a change through the same channel as the product;
  session — persisting/injection, `cfg.channels.mobile.login` / `cfg.channels.web.login`).
  **A permission case without a flag set is incomplete** — the role is a default, the gate goes by flags. The flags
  stand in the card's `Role:` row.
- **Reachability** — the persona's gesture to the entry state and, for a case on a specific value in a field, the row
  `input: … · method: … · available on: …` (core, Step 2).
- **Mobile — evidence channel and oracle** `(channel · oracle · residual)` per the algorithm in [mobile-layer.md](mobile-layer.md) §6.
  Is the case subject an invalid input? Ask whether the channel can produce it. The channel is chosen by input
  quality, but the case is cut by another property — the **input set** (`{cfg.qa.mobile_registry}/coverage-balance.md` §3.1, the row about
  the set). For example, a `C2` channel that is a simulated scan modal offering a choice from entities already in
  the database makes an "unknown code" or a "non-existent address" unreachable through it by construction. The route "then C1 or C3"
  on iOS means **a physical device in hand**: the iOS simulator has no camera, C1 does not exist there. So the cost
  of such a case on iOS is not "a different channel" but C3-by-hand.

## We seed the precondition ourselves

**🌱 We seed the precondition ourselves — it is not a reason to defer.**
"No data" means "seed it", not `blocked`/`deferred`: we create the data ourselves.
This follows directly from flow independence — if a case does not depend on the previous one, then the state for it
is set up by the run itself.
- **Seed channels — both:** REST under a role (preferred, because then the seed itself is also a smoke) **and a write past the UI**
  via `cfg.channels.state.write` (the explicit seed form of the state channel). Read-only stays the default; a seed is a deliberate,
  marked call. `cfg.channels.state.write = no` → a seed past the UI is forbidden; preconditions are created via UI/API under a role
  or `cfg.envs.seed`. `cfg.envs.seed = none` → preconditions only via UI/API under a role; long preconditions → `deferred` with a reason.
- **When the state channel fits better than REST:** the state has no legitimate UI/REST path (shifting the start time of
  a time-dependent case, permissions, an artificial "before" state), or the REST path costs half an hour of setup.
- **The discipline is unchanged:** marker `<prefix>{YYYYMMDD}-` (`channels.test_data_prefix`, default `QA-LIVE-`) in what is created · an entry in the cleanup log (note §7;
  plus the project's own cleanup log if `cfg.envs.cleanup` keeps one) **at the moment of creation** · mutate minimally ·
  roll back right after the case.
- **Seed fidelity ([principles.md](principles.md)):** seed only states that the product **can** produce itself. A state
  unreachable for a real actor yields a bug unreachable for a real actor.
- **Scaffolding — by state writes and the project's libraries** ([principles.md](principles.md) — "Case subject ≠ scaffolding"): permissions
  are seeded through `cfg.channels.permissions` (snapshot → set → **restore**), data — `cfg.envs.seed`,
  login — once per device session. The UI is driven only for the case subject. Exception — when the subject
  is itself the UI (login screen / permission management / navigation gate).
  `cfg.channels.permissions = none` → permission cases run only on `cfg.roles.clean_accounts`, otherwise `blocked-env`.

## Seed fidelity for back-channel data

- **Seed fidelity (back-channel data ≠ real state)** — [principles.md](principles.md). When data is seeded by an
  admin-rights write / direct SQL / import (bypassing the app write path): (a) **reproduce the form the app itself
  writes** for each field (especially nullable-without-default / JSON / array / enum / FK) — establish it
  by reading the code or by an empirical insert through the real path — every field in the form the app writes;
  (b) **anomaly attribution**: any crash/anomaly on back-channel-seeded data is suspect-until-proven;
  before classifying it as a run bug, prove that the triggering state is reachable by a real actor (UI/legitimate
  ingest). Unreachable other than by your seed → a robustness note + explicit attribution to the seed, not a finding.
  (c) **name the product path before seeding** — the screen + role + action by which this state is born without
  a seed, or mark the row `synthetic` right in the card. The same requirement as (b), but up front rather than
  after the fact following an anomaly: an order of magnitude cheaper and needs no post-hoc proof.
