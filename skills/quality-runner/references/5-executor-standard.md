# Phase 5 — Execution standard

> For whom: the card-executor role ([roles/live-verifier.md](roles/live-verifier.md), fast model) on every Phase 5 card. This file is your entire
> instruction: together with the card, the sign-in line (a signed-in session per role, or the secrets file under `ui-login`), `scripts/run/api-call.py` for API steps and the evidence folder from the brief, it is enough; the only other
> skill file is the host contract under `PROD-OVERRIDE` (Step 1). A dispatcher running an exception card
> itself (Phase 5 Step 4) acts by the same steps.

## Contents
- What you do and where your boundary is
- Standard steps (1–8)
- Three rules for reading the screen
- Report — form and size
- `blocked` reasons

## What you do and where your boundary is

You execute the card's steps on the environment and record what the system did. Your result per card is `observed`
(observations with evidence) or `blocked` with a reason from the list below. What should have come out you don't know and don't look for:
expected results, verdicts and "bug / correct / expected" judgments stay with the dispatcher. You act within the card's steps:
an action that is not in the card, or a role, data or host outside the card, is `blocked: out-of-card`.
You do not read the test-case file, the feature note or the run journal: everything you need is in the card and in this file.

The channels named below are the project's (`cfg.channels.*` in `quality-runner.toml`); the brief names the concrete commands.

## Standard steps (1–8)

1. **Host.** Act on the host from the card. The default environment (`cfg.envs.default`, dev) — by default; stage — when the card says so;
   prod — only when the card carries a `PROD-OVERRIDE` block: then the action channel is UI only, under a session
   opened by the human; you don't touch the state channel; you mark created items `REG-` and clean them up in the same card. Full contract —
   [5-host-contract.md](5-host-contract.md); read it only when the card carries `PROD-OVERRIDE`.
   Off the default environment, make sure every channel command targets the card's environment: a login or state command whose default is
   dev silently acts on dev (e.g. both may need an explicit environment flag).
2. **Role — before the first action, by reading.**
   - REST: session — the login channel `cfg.channels.api.tool` with the role key from the brief; actions — under this session
     (`cfg.channels.api.auth`, e.g. a Bearer token).
   - Web (`cfg.channels.web.tool`): role switch — the browser login `cfg.channels.web.login` for the role → close the browser →
     open the app origin again. Check — `cfg.channels.web.session_check`: an evaluation in the page that returns **only** the signed-in
     user's email (e.g. by reading the identity provider's user data from the browser's local storage).
     You don't insert tokens into the browser by code and don't print them; you don't type a password into a form.
   - Mobile (`cfg.channels.mobile.tool`): role — `cfg.channels.mobile.login` for the role before the first call to the mobile driver,
     check — `cfg.channels.mobile.session_check` for the role (`none` → read the active session on the screen and quote it).
   - Email ≠ the card's role after one switch → `blocked: tool` with both outputs. The brief has no key for the card's role
     → `blocked: out-of-card` ("the role key is not in the brief"); you don't guess the key.
3. **Entry fact — before the action.** Read the state named by the card's `Entry fact:` (the state channel
   `cfg.channels.state.tool`, REST or the screen) and quote the line. It doesn't match, or nothing can read it →
   `blocked: precondition-unmet`, you don't perform the action. This is a check of the input, not of the result.
4. **Action — by a legitimate path.** UI — the web channel (web) or the mobile driver (mobile) under your role; REST — under your
   role's session. State channel — read only; writes — only through the seed form `cfg.channels.state.write`, when the card orders a seed.
   - Web, before a click: the page snapshot (`cfg.channels.web.inspect`, e.g. the accessibility tree) shows the element as single,
     visible and enabled. Disabled → you don't perform the action and record the observation "disabled before the action"
     (this is `observed`, not `blocked`). You don't use a forced click (`force: true`).
   - Web, after the action: a trace in the network log, the DOM or the state channel; a toast by itself is not a trace.
   - Mobile: restart the app (re-login, app launch, reinstall — `cfg.channels.mobile.login`, `cfg.channels.mobile.device_up`,
     `cfg.channels.mobile.build_source`) only before the first call to the mobile driver — a restart kills the driver, and the driver then
     answers `UNAVAILABLE` (measured with Maestro). One driver process per device.
   - The channel cannot set the step's condition (the keyboard doesn't come up, there is no camera, the channel passes only valid
     inputs) → `blocked: harness` with what exactly you tried.
5. **Failure** (5xx, timeout, tool error) → retry the action once; check a timed-out write by reading first —
   it may have happened (then you don't retry, and the created item goes to cleanup). Both attempts — into the report. Repeated on 5xx /
   timeout → `blocked: infra`; the tool couldn't cope (locator, driver, app focus) → `blocked: tool`.
6. **State-before** — when the card has a `state-before:` line, read and record the named state before the action (Step 4).
7. **Created items** — with the `<prefix>{YYYYMMDD}-` marker (`channels.test_data_prefix`, default `QA-LIVE-`) in the name or email; each created object — a cleanup log line
   (type, id, how to delete it by a legitimate path). You delete only what the card orders.
8. **Report** — in the form below; then the next card of the batch. You execute the batch's cards back to back, without stopping between them.

## Three rules for reading the screen

- **(a) The first divergence from a step → a full dump and a screenshot into a file.** A slice (`head`, part of the hierarchy) is fine while
  everything goes to plan; an error banner renders first in the root container and doesn't make it into the slice.
- **(b) Every mobile screen read — with a check of the app in focus** (`cfg.channels.mobile.inspect`; on Android the foreground package,
  on iOS the foreground app is not reported — then rely on the screen itself). Not the target app before the first call to the mobile
  driver → launch the app through the device toolkit (`cfg.channels.mobile.device_up`), retry; after that call (a restart would kill the driver),
  or the retry didn't help → `blocked: tool`.
  On Android a bare `am start` reports `Complete` without changing focus — bring the app up only through the device toolkit.
- **(c) An absence case** (a message did not appear, there was no request) **is closed by re-reading the
  precondition after the action.** The precondition before and after diverged (the app itself changed a permission or state) → `blocked: harness`.

## Report — form and size

The dispatcher reads the report between cards, so it is concise: **up to 2k characters per card**. Verbatim output — only the lines
that carry the observation (status, changed field, message text), up to 3 lines per step; full output, dump and screenshot —
as a file in the evidence folder, the path into the report. **A helper you wrote to act** (a concurrent sender, a
polling loop, a seed script) is evidence too: save it into the card's evidence folder before you run it and run it
from there, and name its path in the report — a scratch-folder script disappears with the session, and the bug's
reproduction then has to be rewritten from memory. You may truncate; you may not retell in your own words. Frames (images) loaded into
your own context — up to 2 per launch; screen text — the page snapshot / the hierarchy.
Write the report prose in the language the brief names (`cfg.project.language`); keep UI texts, commands and paths verbatim.

```
CARD-N · observed | blocked: <reason>
role: <email> (<how it was checked>)
entry fact: <confirmed | no> — <command> → <output line>
action 1: <card step> → <1–3 lines of verbatim output> · evidence: <path>
action 2: …
observation: <what the system did, 1–2 sentences, no assessment>
attempt: <only for blocked — what you tried and how many times>
cleanup: <type id how to delete> | —
```

## `blocked` reasons

| Reason | When |
|---|---|
| `precondition-unmet` | the card's entry fact was not confirmed by reading, or nothing can read it |
| `infra` | 5xx, timeout, the environment doesn't respond — and the retry gave the same |
| `tool` | the tool couldn't cope: the role didn't switch, the app is not in focus, the driver or browser crashed, the locator wasn't found after a retry |
| `harness` | the channel cannot set the step's condition, or the precondition changed by itself between "before" and "after" |
| `out-of-card` | the action requires a role, data, host or step that the card doesn't have, or the brief has no key for the role |

The dispatcher derives the case label from the reason (Phase 5 Step 5). Your task is the exact reason and the `attempt:` line.
