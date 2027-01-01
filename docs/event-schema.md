# Normalized event schema (v1)

The gate scripts in `skills/quality-runner/scripts/` never parse an agent's native hook payload. They read one
**normalized event** — a JSON object — on stdin. An adapter produces it:

- Claude Code: `adapters/claude-code/normalize.py` translates the hook payload and then calls the gate.
- Any other agent (or a human at level L1): write the JSON by hand or from the agent's own hook, then pipe it in.

```
echo '{"kind":"tool.before","session_id":"s1","cwd":"/work/app","actor":"main",
       "tool":{"name":"Bash","kind":"shell","input":{"command":"adb shell input tap 1 2"}}}' \
  | python3 scripts/guards/live-executor-guard.py hook
```

The schema is deliberately small. A field an agent cannot supply is simply omitted; each gate documents which
fields it needs and fails with exit code 4 (input error, never a silent pass) when one is missing.

## Envelope

| Field | Type | Meaning |
|---|---|---|
| `schema` | int, optional | Schema version. `1` if present. |
| `kind` | string, required | Event kind, see below. |
| `session_id` | string | Id of the working session. Gates scope their markers by it. |
| `cwd` | string | Absolute working directory of the session. The scripts search `quality-runner.toml` upward from here. |
| `actor` | string, default `main` | `main` for the top-level session, otherwise the **role name** of the sub-session or sub-agent that makes the call (for example `live-verifier`, `rules-skeptic`). Role names are matched against `guards.executor_actor` / `guards.skeptic_actor` in the config. |
| `actor_id` | string, optional | Instance id of the sub-agent (to count its tool calls apart from the main session's). |
| `ts` | string, optional | ISO-8601 UTC time of the event. |
| `text` | string, optional | `prompt`: the user's message. `turn.end`: the assistant's last message of the turn. |
| `continuation` | bool, optional | `turn.end` only: `true` when this stop follows a reminder the stop gate itself produced (Claude Code: `stop_hook_active`). |
| `transcript_path` | string, optional | Path to a transcript file. **Optional everywhere**: gates that can use it also have a journal-based path. |
| `tool` | object | Present for `tool.*` events, see below. |
| `data` | object, optional | Event-specific extras (see `session.start`, `actor.end`, `compact`). |

## Event kinds

| `kind` | When | Used by |
|---|---|---|
| `session.start` | A session begins. `data`: `source` (`startup`/`resume`/`compact`), `host`, `branch`. | `run-events.py` |
| `session.end` | A session ends. `data.reason`; optional `data.usage` (calls after the last `turn.end`). | `run-events.py` |
| `prompt` | The user (or another session) sends a message. `text`. | `run-events.py` |
| `tool.before` | Before a tool call runs; the exit code of the gate decides whether it runs. | `live-executor-guard.py`, `gate-wait-hook.py`, `skeptic-guard.py`, `run-events.py` (event-file protection) |
| `tool.after` | After a tool call succeeded. `tool.output` optional. | `run-events.py` |
| `tool.failed` | After a tool call failed. `tool.error` optional. | `run-events.py` |
| `turn.end` | The assistant finished a turn and would stop. `text` = last message. Optional `data.ctx` (peak context), `data.usage` and `data.tool_calls` (see below). | `live-stop-gate.py`, `blocked-claim-gate.py`, `run-events.py` |
| `actor.start` / `actor.end` | A sub-agent / sub-session starts / ends. `actor` = its role, `actor_id`. `data` (end): `tokens`, `usage` (cumulative over the sub-agent), `calls`, `ms`, `tool_calls`. | `run-events.py` |
| `guard.block` | Sent by an adapter after a guard refused an action (a pre-action gate denied a tool call, a stop gate sent the turn back). `data`: `gates` (script names), `reason`, `tool`. Not sent to the guards themselves. | `run-events.py` |
| `compact` | The context was compacted. `data`: `trigger`, `pre`, `post` (token counts). | `run-events.py` |

**Usage object** (`data.usage`): tokens per model, `{"<model id>": {"in": N, "out": N, "cw": N, "cr": N}}` - input,
output, cache write and cache read tokens of the API calls the event covers. An adapter that cannot tell them apart
leaves `usage` out and reports only `tokens`; the run then shows those tokens without a cost.

**Tool calls** (`data.tool_calls` on `turn.end`, `session.end` and `actor.end`): `{"<tool>": [calls, failed, denied,
total ms, max ms]}`, where `<tool>` is the tool name, or `Bash|<program>` for a shell call (`Bash|git`,
`Bash|python3 api-call.py`). `failed` = the call ran and returned an error; `denied` = it never ran (a hook guard or a
permission refusal; no duration). On `turn.end` / `session.end` the tally covers the main session since the previous
one; on `actor.end` it covers the sub-agent's whole transcript (a reader keeps the last). Names only - never arguments,
paths or output. An adapter that cannot count tools leaves it out. Helpers: `scripts/lib/_tools.py`.

## `tool` object

| Field | Meaning |
|---|---|
| `name` | The agent's own tool name, unchanged (`Bash`, `mcp__browser__navigate`, `apply_patch`, …). |
| `kind` | The neutral class: `read` · `write` · `edit` · `shell` · `search` · `spawn` · `ask_human` · `gate` · `web` · `mcp` · `other`. Gates match on `kind`, never on `name` (except channel prefixes from the config). |
| `input` | Normalized input, by `kind` (table below). Unknown extras may stay next to the normalized keys. |
| `output` | Tool result (`tool.after`), any JSON value. |
| `error` | Error text (`tool.failed`). |

| `tool.kind` | Normalized `input` keys |
|---|---|
| `read` | `path` |
| `write`, `edit` | `path`, `content` (the new text written or inserted; for several edits, their concatenation), `old` (replaced text, optional) |
| `shell` | `command` |
| `search` | `pattern`, `path` (optional), `content` (bool, default `true`: searches file contents like grep; `false`: lists file names like glob) |
| `spawn` | `role` (the sub-agent's role name), `prompt`, `description`, `model` (optional) |
| `ask_human` | `question`, `options` (list of labels); `tool.after` may add `answers` |
| `gate` | A phase gate shown to the human with options (Claude Code: the app's `wrap_up` box with a question and buttons). `ask`, `options` |
| `web` | `url` |
| `mcp` | the tool's raw input |
| `other` | the tool's raw input |

## Gate protocol

A gate script reads one event from stdin and answers with its **exit code**:

| Exit | Meaning |
|---|---|
| `0` | allow / pass |
| `2` | violation — the agent must not continue as planned. The reason is on stderr (shown to the model) and in the stdout JSON |
| `3` | config missing or invalid |
| `4` | the event or a required input is missing or unreadable |
| `64` | usage error |

stdout always carries one JSON document: `{"gate": "...", "status": "pass"|"violation", "violations": [...], ...}`.

## Which fields each gate needs

| Script | Events | Needs |
|---|---|---|
| `live-stop-gate.py` | `turn.end` | `session_id`, `cwd`; `continuation` |
| `blocked-claim-gate.py` | `turn.end` | `text` (preferred) — else the latest run journal via `--journal`; `transcript_path` is optional |
| `live-executor-guard.py` | `tool.before` | `session_id`, `cwd`, `actor`, `tool.kind`, `tool.input` |
| `gate-wait-hook.py` | `tool.before` | `session_id`, `cwd`, `tool.kind`, `tool.input.path` / `command`; the open-gate state from the event file / journal (see below) |
| `skeptic-guard.py hook` | `tool.before` | `cwd`, `actor`, `tool` |
| `run-events.py hook` | every kind | `session_id`, `cwd` |

### `gate-wait-hook.py` and the open gate

The original gate read the agent transcript to learn whether a gate question was answered. That is agent-specific, so
the portable rule is file-based. "Gate open for this session" is read from, first source that knows wins:

1. the harness-written event file `<journal>.events.jsonl`: a `gate` record (written by `run-events.py` from a
   `tool.after` event of kind `gate`, or `ask_human` without an answer) that is not followed by a human `prompt`
   record (`kind` = `human`, `click`, `relayed`, `session-msg`); an `ask_human` that already carries its answer is closed;
2. markers the session writes in the run journal: `<!-- GATE-OPEN session=<id> -->` when it asks the human a gate
   question and `<!-- GATE-CLOSED session=<id> -->` after the answer (for agents without hooks that feed the event file);
3. optionally a Claude Code JSONL transcript (`--transcript FILE` or the event's `transcript_path`).

Writing to the feature notes or test cases while the gate is open is blocked (exit 2). No source knows of a gate:
nothing to wait for, exit 0.

## Run-journal markers (`<!-- … -->`)

Journals use phase numbers `P1…P6` (Phase 5 = live verification). Markers are HTML comments, invisible in rendered
Markdown:

| Marker | Meaning |
|---|---|
| `<!-- P5-PLAN session=<id> cards=<N> -->` | The plan is approved; N cards will run. |
| `<!-- P5-CARD session=<id> n=<k> -->` | Card k is reported. |
| `<!-- P5-DISPATCHER session=<id> n=<k> reason="human: …" -->` | Exception: the main session drives the device itself (`human:` or `unstable:` reason). Valid until the next `P5-CARD`. |
| `<!-- P5-CLOSED session=<id> -->` | The phase is done. |
| `<!-- P5-ABORTED session=<id> reason="…" -->` | Deliberate stop, with a reason. |

## Event file (`<journal>.events.jsonl`)

`run-events.py` appends one JSON object per line next to the journal; the harness writes it, the model never does.
Common fields: `ts` (UTC), `sid` (session id), `ev`. Kinds: `session`, `prompt`, `turn`, `gate`, `agent`,
`agent-start`, `agent-end`, `agent-done`, `tools`, `skill`, `journal`, `marker`, `commit`, `compact`, `end`. The
reader command is `run-events.py show <journal.md|file.events.jsonl> [--json]`.

A `turn` event carries `q` (the turn ends with a question to the human: a `?` in its tail, or a gate report),
`gate_form` (the last message is a gate report by its fixed strings — `**Decision:**` plus a `Details:` line or a
`## P{N} ·` heading, [markers.md](../skills/quality-runner/references/markers.md) §"Gate report" — so a text gate is
recorded without relying on punctuation), `ask` (the first decision line of that report), `cont` (the stop followed a
stop hook's own reminder) and `tail`. `gate-wait-hook.py` treats a `gate_form` turn as an open gate until the human's
next `prompt`; `run-events.py show` lists it among the gates, and a `cont` turn keeps the gate it follows.
