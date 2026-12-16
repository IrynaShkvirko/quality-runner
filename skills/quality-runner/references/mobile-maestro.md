# Mobile layer — Maestro specifics

> Read this file when `cfg.channels.mobile.tool` = `maestro`, together with [mobile-layer.md](mobile-layer.md): the
> layer holds the tool-neutral method, this file only what makes sense when Maestro drives the device (flow YAML,
> commands, selector semantics, driver pitfalls). Each section names the mobile-layer section it extends. Another tool
> (`appium`, `detox`, …) needs its own file of this kind next to this one, with the same section map; until it exists,
> the layer's rules hold and the tool's own conditions are found by a smoke step, not assumed. Friction with the tool
> goes into the run journal under the tag `[mobile-exec]`.

## Contents
1. Two platforms, one tool · 2. Execution mode: one run, zero inspects · 3. Toast: a screenshot inside the flow ·
4. What kills the driver · 5. Resetting state between cases · 6. Selectors and testID in flows ·
7. Device, session and app state · 8. Saved flows (`cfg.channels.mobile.flows_dir`) · 9. Gesture steps in flows ·
10. Known pitfalls — checklist

## 1. Two platforms, one tool
Extends [mobile-layer.md](mobile-layer.md) §5 "Both platforms are driven the same way" and §6 (C3).

Maestro drives both the Android emulator and the **iOS simulator**. Two conditions, both to be wired into the device
toolkit (`cfg.channels.mobile.device_up`, `cfg.channels.mobile.devices`), so you need not remember them:
- `DEVELOPER_DIR` set to the Xcode toolchain — without it Maestro says "Device … is not connected", while in fact it
  simply does not see Xcode;
- explicit device addressing with `--device` on iOS (two devices → addressing is mandatory on any platform).

One limit remains, and it is physical: **Maestro does not support physical iOS devices** — this concerns only channel C3
(mobile-layer §6), not the simulator. So C3 on iOS is run by QA by hand from the agent's checklist; C3 on Android — by
the agent.

## 2. Execution mode: one run, zero inspects
Extends [mobile-layer.md](mobile-layer.md) §5 "Execution mode (3 obligations)" and §8 "Anti-flaky".

As Maestro practice (MCP or CLI):
1. **One `run` batch over known selectors** instead of a series of separate taps — each tap through MCP is a JSON-RPC
   round-trip.
2. **`assertVisible` / `assertNotVisible` in the flow** = sync+verify, so a separate `inspect_screen` is unnecessary.
3. **Verdict via state** (`cfg.channels.state.tool`), not UI parsing. `inspect_screen` (or a hierarchy dump,
   `cfg.channels.mobile.inspect`) — only for an unknown screen / a failed selector / an unpredictable transition.
   Artifact = a deterministic `*.yaml` flow in `cfg.channels.mobile.flows_dir` (reuse/CI, §8).

Sync is done by these assertions and Maestro's built-in auto-retry, not by fixed pauses: a `sleep` step (or a
`helpers/sleep.yaml` in the developers' flows) is a smell and is not carried into our flows.

## 3. Toast: a screenshot inside the flow
Extends [mobile-layer.md](mobile-layer.md) §5 "A toast is proven by a screenshot inside the flow".

`assertVisible` and `extendedWaitUntil` **do not see a toast at all**, even though it is on screen; neither does the
hierarchy dump. Recipe after a successful mutation:

```yaml
- tapOn:
    id: "save-button"
- extendedWaitUntil:
    visible:
      id: "next-screen-marker"   # a marker of the NEXT screen, not of the toast
    timeout: 10000
- takeScreenshot: after-save
```

A `takeScreenshot` right after the tap catches the spinner — the mutation is still in flight. An `assertVisible` on the
toast text is not an oracle; when the case subject is the message itself, the screenshot is the oracle (mobile-layer §5).

## 4. What kills the driver
Extends [mobile-layer.md](mobile-layer.md) §5 "What kills the UI driver is an app restart".

Session injection (`cfg.channels.mobile.login`), reinstalling the build, and `am start` (forced activity start on
Android) restart the app and take down the Maestro instrumentation with it. Maestro MCP does not see this and keeps
answering `UNAVAILABLE` to any call, including `take_screenshot`. Reading state, permission reads and
`cfg.guards.locator_lookup` do not touch the driver.

After an app restart the MCP session is invalid — either run the whole UI channel through the CLI (`maestro test`
over the flow file), or reinstall the driver. Sign in under the card's role **before** the first MCP call.

A second, separate case — two Maestro processes on one device (e.g. an MCP session and a CLI run at once): this is driver
contention, and the failure reads as a product defect. One Maestro process per device.

## 5. Resetting state between cases
Extends [mobile-layer.md](mobile-layer.md) §5 "State between cases is restored by re-entering the screen".

What went wrong when cleaning up in place:
- `adb` swipes over an open keyboard **type text by gesture**;
- `eraseText` without a number leaves a tail — give it the character count, or better, re-enter the screen;
- `back` on iOS does not leave the product screen.

Reset by navigation: re-enter the screen. Before analyzing a dump, check the input field contents.

## 6. Selectors and testID in flows
Extends [mobile-layer.md](mobile-layer.md) §5 "Selector discipline", §8 "Anti-flaky" and §9.1 Steps 1, 3, 4.

- **Prefer `id:` over `text:`.** React Native `testID` becomes `resource-id` on Android and the accessibility id on iOS;
  Maestro's `id:` reads both the same way, so `testID` selectors carry over between platforms 1:1.
- **Tabs and icon buttons:** take the `resource-id` from the live hierarchy (`menu-tab`, `orders-tab`), not the `title`
  from code — the title is not matchable text.
- **Maestro `text` = a FULL-STRING regex, case-insensitive.** A partial `minute` does not match "...in 30 minute(s)" →
  `.*minute.*`.
- **iOS merges label and number into one node** (`'Low stock, 4'`; two nodes on Android). Since `text:` is a
  full-string regex, `tapOn: "Low stock"` fails on iOS; `"Low stock.*"` is needed. Identifiers (`option-*`,
  `header-*`) carry over 1:1 — the text ones diverge.
- **New screen → dump the tree** (`maestro hierarchy`, with `--device` on iOS), because neither a match nor a divergence
  is known in advance. Where there is an input field, raise the keyboard and dump again (§9.1 Step 1 of the layer).
- **Disambiguate by position/state** (switch to the tab where only one surface is visible), not by `index:` and not by
  `point:` coordinates — coordinates shift on every list redraw.
- **An empty match is a fact about the query** until a `takeScreenshot` shows the screen without the element.
- A composite selector is looked up with `cfg.guards.locator_lookup` in the registry `cfg.channels.mobile.locators`
  (generated from the code's `testID`s where the project has a generator); `none` → the hierarchy dump only.

## 7. Device, session and app state
Extends [mobile-layer.md](mobile-layer.md) §5 "Phase 5 hands" and §8 (seed channel, run isolation).

- **Android, real device:** adb over TCP (warm device + immunity to USB drops) + Developer options "Stay awake"; a
  reconnect protocol for when the device disappears from `adb devices`.
- **Sign-in flow without `clearState`** (`login.yaml` or its equivalent) — the session persists between flows.
- **iOS simulator:** no reconnect protocol is needed (the device is local and does not drop), but `launchApp` must run
  **without `clearState`**, otherwise the session injected by `cfg.channels.mobile.login` is wiped together with the app
  state.
- **`clearState`** — only in flows that deliberately start without a session (login, onboarding).
- The card-executor role ([roles/live-verifier.md](roles/live-verifier.md)) drives Maestro MCP, one executor per device;
  the dispatcher only on an exception card (Phase 5 Step 4).

## 8. Saved flows (`cfg.channels.mobile.flows_dir`)
Extends [mobile-layer.md](mobile-layer.md) §2 (parity run), §8 (developers' flows) and §9.1 (Step 3, Prerequisites).

- **Where:** our deterministic `*.yaml` flows, the `_selectors-*.md` notes and a `README.md` checklist live in
  `cfg.channels.mobile.flows_dir`. `none` → flows are written inline in the card and are not reused (a risk line in the
  journal).
- **App id is a parameter:** `appId: ${APP_ID}` at the top of every flow, set per run environment and platform
  (`maestro test -e APP_ID=… flow.yaml`). A hardcoded app id of a build that has no simulator variant makes the flow
  fail to start on iOS — a known build trap.
- **Order-independent:** each flow brings its state itself at the start (seed through `cfg.envs.seed`, then navigate);
  otherwise "green on Android, red on iOS" means only a different launch order.
- **Parity run:** one flow file on both platforms — `cfg.guards.parity_run` wraps it (exit `0` match · `1`
  platform-finding candidate · `2` scaffolding failed); `none` → run the same file with `--device` on each platform by
  hand, same order.
- **Rerun in iOS-delta mode:** existing flows run first (§9.1 Step 3 of the layer); `id:` selectors carry over, `text:`
  ones are checked against §6.
- **The developers' own flows** (in the mobile repository, `cfg.repos`) are read-only and are an oracle, not an
  instrument: their `appId` may point to another environment's build, their credentials are the developers'. Do not run
  or edit them; write our own in `cfg.channels.mobile.flows_dir`.

## 9. Gesture steps in flows
Extends [mobile-layer.md](mobile-layer.md) §5 and the gesture part of [5-verdicts.md](5-verdicts.md)
("the gesture was intercepted by another layer").

- **`hideKeyboard` immediately before every `- back`**: on Android an open keyboard eats the first "back", and the
  flow then asserts on the wrong screen (`harness-induced`, not a bug).
- **`swipe` / `scroll` / `scrollUntilVisible`** name the target element and the direction explicitly; a swipe over an open
  keyboard types text (§5).
- **Swipe-to-dismiss on a full-screen modal** does not exist by design — read the screen declaration before a "the
  gesture doesn't work" verdict (5-verdicts).
- Machine gate: `cfg.guards.gesture_check` checks the saved flows statically (keyboard hide before `back`, swipe/scroll
  targets and directions); `none` → review the gesture steps by reading before the run. The check covers only these
  surfaces — the class is wider.

## 10. Known pitfalls — checklist
Before blaming the product for a Maestro observation, go down this list (each item → its section):

| Symptom | Likely cause | Section |
|---|---|---|
| "Device … is not connected" on iOS | `DEVELOPER_DIR` not set, no `--device` | §1 |
| every MCP call answers `UNAVAILABLE`, including `take_screenshot` | the app was restarted (injection, reinstall, `am start`) | §4 |
| random failures that look like product defects | two Maestro processes on one device | §4 |
| "no confirmation shown" | toast invisible to `assertVisible` / hierarchy | §3 |
| `tapOn: "<text>"` fails on iOS only | label and number merged into one node; full-string regex | §6 |
| a field holds unexpected text | swipe over the keyboard, `eraseText` tail | §5 |
| `back` lands on the wrong screen | keyboard ate the first `back` | §9 |
| injected session gone after launch | `launchApp` with `clearState` | §7 |
| flow does not start on iOS | hardcoded `appId` | §8 |
| a restricted-keyboard field accepts a value a human cannot type | `inputText` is string injection, not typing ([5-execute.md](../phases/5-execute.md) Step 2, input reachability) | — |
