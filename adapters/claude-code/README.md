# Claude Code adapter

The reference adapter: it connects the gate scripts to Claude Code hooks. It is part of the plugin; installing the
plugin installs it ([README → Install in Claude Code](../../README.md#install-in-claude-code)).

## Files

| File | Role |
|---|---|
| [`normalize.py`](normalize.py) | Claude Code hook payload → normalized event ([`docs/event-schema.md`](../../docs/event-schema.md)) → gate script → hook answer. Also prints the session id into the context at session start |
| [`transcript.py`](transcript.py) | replays a session transcript into run events (`extract`), compares an event file with a transcript (`diff`) |
| [`output-hygiene.py`](output-hygiene.py) | refuses whole-file reads of large notes and test-case files, caps the output of configured tools, limits screenshots per Phase 5 card |
| [`agent-model-guard.py`](agent-model-guard.py) | with `guards.require_agent_model = yes`, refuses a sub-agent spawn without an explicit model. It also refuses a spawn whose agent definition changed after the session started; that part needs the transcript's file birth time, which only macOS has, so elsewhere it is skipped |
| [`_claude.py`](_claude.py) | shared helpers (transcript scan, adapter state) |

## Hooks

[`hooks/hooks.json`](../../hooks/hooks.json) registers ten events: `SessionStart`, `UserPromptSubmit`, `PreToolUse`,
`PostToolUse`, `PostToolUseFailure`, `Stop`, `SubagentStart`, `SubagentStop`, `PostCompact`, `SessionEnd`. Each runs
`python3` with a script from `skills/qa-feature-flow/scripts/` through `normalize.py`. `PreToolUse` is one hook,
`normalize.py pre`: it matches the tool name against each pre-action gate (run events, gate wait, skeptic guard,
executor guard, model guard, output hygiene; `PRE_GATES` in `normalize.py`), searches for the config once and runs the
applicable gates in parallel; any denial becomes one deny with every reason.

- Every hook first looks for `feature-flow.toml`; without one it exits 0 at once and does nothing.
- A gate violation on `PreToolUse` denies the tool call with a reason; on `Stop` it returns the turn to the agent with
  the reason. A missing or failing script is reported as an error, never as a pass.
- Each hook starts one `python3` process; outside a feature-flow project it only looks for the config and exits.
  What the hooks read and write: [SECURITY.md](../../SECURITY.md).

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `QA_FEATURE_FLOW_CONFIG` | search from the session folder | path to `feature-flow.toml` |
| `QA_FEATURE_FLOW_HOME` | `~/.qa-feature-flow` | machine-local state: event buffers, gate counters, skeptic packets, adapter offsets |
| `QA_RUN_EVENTS_DIR`, `QA_STOP_GATE_STATE`, `QA_SKEPTIC_DIR`, `QA_HYGIENE_STATE` | under `QA_FEATURE_FLOW_HOME` | move one kind of state elsewhere |
| `QA_CLAUDE_PROJECTS` | `~/.claude/projects` | where `transcript.py` looks for session transcripts |

`CLAUDE_PLUGIN_ROOT` and `CLAUDE_PROJECT_DIR` are set by Claude Code.

## Turning it off

- For one project: do not create `feature-flow.toml` there (the hooks stay silent), or disable the plugin in that
  project's `.claude/settings.json` (`"enabledPlugins": {"qa-feature-flow@qa-feature-flow": false}`).
- Everywhere: `claude plugin disable qa-feature-flow@qa-feature-flow`, or uninstall it
  ([README → Update and uninstall](../../README.md#update-and-uninstall)).
- Single guards are config keys: output caps are off until `guards.output_cap_tool_patterns` names a tool, the frame
  budget is off until `guards.frame_tools` names one, and the model guard is off until `guards.require_agent_model = yes`
  ([`references/config.md`](../../skills/qa-feature-flow/references/config.md)).
