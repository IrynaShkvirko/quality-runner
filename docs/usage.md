# Using quality-runner

[← README](../README.md)

## The command

```
/quality-runner:quality-runner {feature} [platform] [--env NAME]     # with the plugin
/quality-runner {feature} [platform] [--env NAME]                    # as a plain skill
```

Examples:

```
/quality-runner:quality-runner https://acme.atlassian.net/browse/PROJ-123
/quality-runner:quality-runner https://acme.atlassian.net/browse/PROJ-123 web --env stage
/quality-runner:quality-runner PROJ-123 mobile env=stage
/quality-runner:quality-runner https://github.com/acme/orders/pull/412 web
```

| Argument | Values |
|---|---|
| `{feature}` | a ticket key (`PROJ-123`), a **ticket URL** (`…/browse/PROJ-123`, a board link with `?selectedIssue=PROJ-123`, `…/issues/PROJ-123`), a pull request (its URL or `owner/repo#412`) or a feature name. A ticket URL must be on your tracker (`tracker.base_url`, when set). From a PR the run finds its ticket (in the branch name, title or body); with none it asks you for it, and continues without one only on your word, with a warning at every gate. |
| `[platform]` | `web`, `mobile` or `both`; asked if omitted |
| `[--env NAME]` | the environment to check on, a `name` from `[[envs.list]]` (also `--env=NAME` or `env=NAME`). **Omitted → `envs.default`.** An unknown name is refused with the list of known ones. The environment is written into the run journal and kept for the whole run; a later phase command with a different `--env` stops and asks you. `prod` (`live_allowed = no`) is fine for Phases 1–4; Phase 5 acts there only with an explicit override from you. |
| `setup` / `setup check` | fill the config / check it against the contract |

Arguments may come in any order. The agent reads them with `scripts/run/run-args.py`, not by eye.

The skill never starts by itself: only the command starts a run.

## From the web app

```
npm --prefix ui/web ci && npm --prefix ui/web run build             # once
python3 ui/ui_server.py --project <run folder> [--allow-tool NAME]  # prints the address and a token
```

The page takes the same arguments as the command, starts one phase session headless with the plugin, and shows how it
ended. The session may use what your Claude Code settings allow and what you name with `--allow-tool` (repeatable); for
anything else the page shows the call and waits up to 30 minutes for **Allow once** or **Deny**. `--pass-env NAME` hands
the session an environment variable. When the run asks its gate question, answer it on the page: the session resumes
with your words. **Start next phase** then opens a fresh session with the same arguments. The server keeps the question
in memory, so after a restart, or to answer in more detail, resume the session in a terminal: the page shows the command.
Closing the server stops the run.

**Capabilities** lists the plugin's skills, sub-agents and guard scripts, read from its own files.

**Config & limits** shows `quality-runner.toml` as it is now, with its defaults and the limits in force. It is
read-only, and a value that looks like a secret is masked.

**Connections** asks `claude` and `gh` who is signed in and which MCP servers answer (Jira, Figma, Playwright), with the
run folder and environment a run would get. Claude Code checks a project's servers only in a folder you have trusted.

## A run, step by step

1. **Start the run** with the command in the run folder, e.g. `/quality-runner:quality-runner
   https://acme.atlassian.net/browse/PROJ-123 web --env stage`. The agent reads the arguments with a script, tells you
   which environment the run uses (yours, or the default), and writes it into the run journal. It determines the phase
   from the files (the feature note, the run journal, git) — you never name the phase.
2. **The agent works** through the phase. It may stop mid-phase to ask you something that cannot wait — e.g. the
   ticket changed since Phase 1 (`Context freshness`), or text it read was quarantined (see
   [Safety and security](safety.md)).
3. **The gate.** The phase ends with a short report — a line of figures, a conclusion, a table "what we found · why it
   matters", the decisions for you (each with a recommendation), the context, tokens and security lines, and where the
   details are. Answer in your own words or pick an option. The report's form is checked by a script before you see it.
4. **After your answer** the agent records the decision, commits the QA files and ends with a closing line that names
   the next phase and the recommended model for it.
5. **Start the next phase in a fresh session** (one phase = one session) with the same command — the closing line
   prints it, environment included. Without `--env` the next session keeps the run's environment from the journal. In the Claude Code
   desktop app a **conductor** session can start each phase session for you and relay the gates
   ([`references/conductor.md`](../skills/quality-runner/references/conductor.md)).

## Where things are written (defaults under `qa-work/`)

| What | Where |
|---|---|
| Context file and its security file | `context/{feature}.md`, `context/{feature}.security.md` |
| Feature note | `feature-notes/{module}/{feature}.md` |
| Test cases + coverage matrix | `test-cases/{module}/…` |
| Run journal + event file | `quality-runner/runs/{run}.md`, `{run}.events.jsonl` (written by the hooks only) |
| Phase 5 card observations | `cards/{feature}/CARD-n.md` |
| Tracker writes log | `writes/{feature}.md` |
| Project knowledge | `knowledge/invariants.md`, `knowledge/permissions.md` |
| Run report | `reports/{project}/{module}/{feature}/{run}.md` + `.json` |

**Project knowledge.** Domain rules and permissions you decide at a Phase 2 gate are saved, after one OK, to
`knowledge/`; later runs cite them instead of asking you again. Entries are never rewritten — a change supersedes, a
removal retires — and a contradiction comes back to you on the decision list.

**Run report.** Phase 6 closes with one page per run for people who were not at the gates, plus a JSON copy of the
same facts. Every number comes from the artifacts (`scripts/run/run-report.py`); the agent writes only the summary and the
risks. Publish targets (`[[reports.publish]]`) copy it to a central place after your OK.

## Useful commands

| Command (from `skills/quality-runner/scripts/`) | What it does |
|---|---|
| `run/run-args.py parse -- "{arguments}"` | how the run reads a command line: feature, platform, environment (with its URLs and limits) |
| `run/run-events.py show {journal.md}` | the facts of a run: sessions, phases, sub-agents, gates and answers, checks, guard blocks, tokens |
| `run/run-events.py tools {journal.md} [--phase P5]` | tool calls by phase, actor and tool (calls, failed, denied, time; shell calls by program) and whether the browser and API jobs used the expected tool |
| `run/run-events.py usage {journal.md} [--phase P3] [--top 10]` | tokens and API-equivalent cost (the gate's `Tokens:` line with `--phase`); `--top` lists the heaviest turns and sub-agents, re-launched sub-agents and phases whose context went over the budget |
| `run/preflight.py --env {name}` | Phase 5 machine checks before any card: the environment answers, secrets variables present, browser tool recognised, login method, Docker |
| `run/api-call.py --role {role} --env {name} GET /api/…` | an API request under a role; the script logs in itself, so no credential passes through the agent |
| `../../../adapters/claude-code/transcript.py context {session}` | the session's current and peak context (exit 2 over `guards.context_budget`) |
| `checks/check-injection.py line --feature {KEY} --journal {journal.md}` | the gate's `Security:` line |
| `checks/check-context.py check --feature {KEY}` | is the context file complete; prints `Context gaps:` |
| `checks/check-gate-report.py --file {report.md}` | check a gate report's form |
| `run/run-report.py build …` / `check …` / `publish …` | the shareable run report |
| `run/run-events.py attach {session} {journal.md}` | bind a session's events to a run by hand |
