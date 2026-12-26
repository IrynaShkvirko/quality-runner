# Other agents and platforms

[← README](../README.md)

## Use in other agents

**Ready adapters.** Each one translates the agent's hook payloads into the normalized event
([`docs/event-schema.md`](event-schema.md)) and runs the same gate scripts.

| Agent | Status | Main limitation | How to install |
|---|---|---|---|
| Claude Code | full, verified live (see [Status](../README.md#status)) | — | [Install in Claude Code](setup.md#install-in-claude-code) |

**Port it to your agent.** For any other agent the package ships a porting guide written for agents themselves:
give your agent the prompt from [`adapters/PORTING.md`](../adapters/PORTING.md). It checks its own
capabilities against what the method needs (session id, blocking hooks, sub-agents, …), builds
`adapters/<agent>/` with a translation layer and agent notes, tests it, and reports what runs automatically, what
must be done by hand and what is lost.

**Or use it by hand** — any agent that reads Agent Skills and can run shell commands can use the method:

1. Copy `skills/quality-runner/` into the agent's skills folder — `.agents/skills/quality-runner/` in your project,
   or wherever your agent looks for skills.
2. Put `quality-runner.toml` into your project (see [Set up on your own project](setup.md#set-up-on-your-own-project)).
3. Ask the agent to run the skill for `{feature} [platform] [--env NAME]` (`SKILL.md` is the entry point; the agent
   reads the arguments with `scripts/run/run-args.py parse`).
4. Run the gates by hand: without hooks **you** (or the agent) are the hook. The moments and command lines are in
   [`adapters/generic/README.md`](../adapters/generic/README.md). That is level L1 below.

If your agent has hooks, translate its events into [`docs/event-schema.md`](event-schema.md) and pipe them into
the same scripts (L2).

## Enforcement levels L0–L3

The method is the same at every level; what changes is who makes sure a gate is not skipped.

| Level | What runs the checks | Who has it |
|---|---|---|
| **L0** | nothing: the agent follows the markdown | any agent that can read the skill |
| **L1** | the agent (or you) runs `scripts/*.py` at the moments the phases name | any agent with a shell — [`adapters/generic/README.md`](../adapters/generic/README.md) |
| **L2** | hooks run the same scripts on agent events | Claude Code with the plugin |
| **L3** | CI checks the committed run artifacts | any CI: copy the GitHub Actions example in [`examples/ci/`](../examples/ci/README.md) |

What is lost below L2, gate by gate:

| Gate | L2 (plugin) | L1 (by hand) | L0 (markdown only) |
|---|---|---|---|
| Phase 5 stop gate (`live-stop-gate.py`): no stopping between cards | checked on every stop | holds only if the agent runs it before ending a turn | prose only; stops at a card boundary come back |
| Executor guard (`live-executor-guard.py`): only the executor drives the device; no forecast in its brief | every tool call checked | only the brief is checked, before each launch | prose only |
| Skeptic isolation (`skeptic-guard.py`): the Phase 2 skeptic cannot read the drafter's notes or the code under test | every read checked; `check` proves it acted | a separate session given only the packet — weaker, labelled at the gate | none: the rules go out labelled `unaudited` |
| Gate wait (`gate-wait-hook.py`): no note or test-case writes until the human answers | writes blocked while a gate is open | the agent obeys its own `GATE-OPEN` / `GATE-CLOSED` markers | prose only |
| "Blocked" claims (`blocked-claim-gate.py`): no "unavailable" without an `attempt:` line | checked at every turn end | checked if the agent runs it on its final message | prose only |
| Run facts (`run-events.py`): sessions, sub-agents, channels, gates in `{run}.events.jsonl` | written by hooks | not recorded; the journal says so | not recorded |
| Security guard (`security-guard.py`): quarantine off limits, scan before read, tools per role, network allowlist, dangerous and copied commands | every tool call checked | the scan and `check-injection.py check` run by hand; tools and network are not enforced | prose only |
| Artifact checks (`check-*.py`, `anchors-check.py`, `task-commits-check.py`, `insert-static-verdicts.py`) | plain commands at L1 and L2 | the same | not run |

Output hygiene and a sub-agent model guard are Claude Code specifics; they live in
[`adapters/claude-code/`](../adapters/claude-code/).

> **"Stop hook error occurred" is usually not a crash.** When a stop gate (`live-stop-gate.py`,
> `blocked-claim-gate.py`) sends a turn back on purpose, Claude Code shows that label (with "ctrl+o to see"). Open it:
> an intended block names the gate and what to do (e.g. "Phase 5 is NOT FINISHED", "STOP: the turn ends with a claim
> …"), and the agent continues by itself. A real failure prints a Python traceback or "quality-runner needs Python
> 3.12+".

## When a capability is missing

Every config key may be `none` (the project does not have it) or `human` (a person does it when the agent asks). Each
such value has a described consequence: e.g. no API channel → those cases are planned for manual execution; no tracker
search → duplicates are not checked and the report says so; no TMS → test cases live only in markdown files (with a
TMS, `tc-export.py` writes cases and live results as CSV for its import); no permission matrix → every permission case is
`REQUIRES CLARIFICATION`. The full table is in
[`references/config.md` → "Degradation"](../skills/quality-runner/references/config.md#degradation--what-the-skill-does-when-a-capability-is-missing).

## Platforms

| Platform | Status |
|---|---|
| macOS | verified (Claude Code plugin, live runs, unit tests) |
| Linux | expected to work (unit tests run on Ubuntu in CI); a live agent run is not verified |
| Windows | use WSL. The hooks call `python3`, which native Windows usually lacks (it has `python` / `py`) |

The scripts need Python 3.12+ and nothing else.
