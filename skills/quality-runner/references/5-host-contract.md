# Phase 5 — reference: host contract and PROD-OVERRIDE

> Reference for the core [5-execute.md](../phases/5-execute.md) (sections "Channels", "Hard prohibitions"). Read in full before
> any action not on the default environment (`cfg.envs.default`). The execution standard ([5-executor-standard.md](5-executor-standard.md), Step 1) relies on it.

Environments, their hosts and their `live_allowed` / `write_allowed` flags come from `cfg.envs`. Below, "dev", "stage" and "prod"
are the generic names of the three levels; the project config says which of its environments plays which role.

- **The host contract has three levels, not one.** An action on a host outside the contract = refusal, as before.
  - dev (`cfg.envs.default`) — **default**. Nothing needs to be declared. A run started from a pull request acts on
    the default environment's PR preview when its row has `pr_base_url` / `pr_api_url` (`{pr}` filled in), otherwise
    on the default environment itself; the preflight confirms the PR's head commit is what runs there
    (`cfg.repos.deployed_ref`). Not there → Phase 5 does not start; the human decides (deploy, or another host).
  - stage — **two legitimate cases**, and the mobile one is the more frequent:
    1. **mobile run** — the axis lives there by construction: the stage build of the app, the stage accounts (`cfg.roles`),
       data ([mobile-layer.md](mobile-layer.md) §8). dev is also legitimate for mobile; which one is used is
       fixed in Phase 1 and stands in the run journal header in short form — `env: dev` / `env: stage`,
       not as a host, because checks parse the value;
    2. **regression track** — when another workflow of the project invokes this phase on stage under its own,
       workflow-local override with a fallback executor.
  - prod (the environment with `live_allowed: no`) — **forbidden by default**. Allowed ONLY when a `PROD-OVERRIDE` block
    is present in the run record, and only while ALL seven lines below are in it. No block,
    a missing line, or an untrue line → refuse the action.

  **`PROD-OVERRIDE` — mandatory lines:**
  1. **Who allowed it and when** — the owner, the date. Verbal permission in chat without a record in the run does not count.
  2. **Org** — a dedicated QA organization (name/ID) + confirmation that it holds no third-party client data.
     Not confirmed → the phase does not start (this is an entry guard, not a formality).
  3. **Roles** — the list of the run's roles. **The human performs the login**; the agent does not authenticate on prod.
  4. **Action channel — UI only.** The project's script channels (`cfg.channels.state.tool`, `cfg.channels.state.write`,
     `cfg.channels.api.tool`, `cfg.channels.web.login`) are **NOT extended** to prod — their host guards stay dev + stage.
  5. **Reading state** — the app and REST under the session. **The state channel with admin rights is forbidden**: it
     ignores the org scope, i.e. it exposes the data of every organization on the platform, not just ours.
  6. **Prohibitions beyond the general standard:** payments of any kind · any action that sends
     an email/SMS/invitation outward · changing or deleting entities not created by this run.
  7. **Marker and teardown** — everything created carries the `REG-` prefix; cleanup **in the same run**,
     not "some time later".

  ⚠️ **The prod override does NOT extend to other workflows that reuse this phase's standard** (their host stays dev) and **does not extend to
  script channels**. The extension is narrow: for this phase only, and only under a declared block.

  > **Why this, and not simply "allow prod".** A prohibition that was once erased comes back
  > by accident: the next session does not know there were conditions. So the permission here is **conditional and self-documenting** —
  > it exists exactly as long as the block lives in the run record, and is read together with it.
