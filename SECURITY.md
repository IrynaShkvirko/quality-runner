# Security

## What the package runs on your machine

The Claude Code plugin registers hooks ([`hooks/hooks.json`](hooks/hooks.json)) on ten agent events. Each hook is a
`python3` process that reads one JSON payload from the agent on stdin, runs a gate script from
`skills/quality-runner/scripts/` and answers on stdout. In Claude Code a tool call starts one such process before it (`normalize.py pre` runs every
pre-action gate) and one or two after it.

- **Only in a quality-runner project.** Every hook first looks for `quality-runner.toml` (from the session's folder
  upward, and up to three levels down). Without one it exits at once and does nothing else.
- **No network from the hooks.** The hooks make no network calls and send nothing anywhere. They use the Python
  standard library only; nothing is downloaded or installed. Two scripts the agent runs can use the network, both
  opt-in: `run-events.py otel` sends metadata-only telemetry to `observability.endpoint` when `[observability]
  enabled = "yes"`, and `run-report.py publish` runs a `[[reports.publish]]` command you configured, after your OK.
- **No secrets in the config.** `quality-runner.toml` holds only the names of the files and variables that hold
  secrets. The scripts do not read those files; the agent reads them when a phase needs a login.

## What the hooks read

- The hook payload from the agent (tool name and input, session id, working directory, transcript path).
- `quality-runner.toml` and the QA files it points to: run journals, feature notes, test cases, gate markers.
- The agent's session transcript (Claude Code: `~/.claude/projects/…/*.jsonl`), on `Stop`, `PostCompact` and
  `SessionEnd`, to measure context size and read the last message of a turn; `transcript.py` reads it on request.
- Agent definitions (`.claude/agents/*.md`, `~/.claude/agents/*.md`), to check that a sub-agent has a model.

## What the hooks write, and where

| What | Where | In git? |
|---|---|---|
| Run events: sessions, prompts, turns, gates, sub-agents, commits | `~/.quality-runner/run-events/<session>.jsonl` (machine-local buffer) | no |
| The same events, once a session writes a run journal | `<qa.runs>/<run>.events.jsonl` beside the journal | **yes**, committed at every gate |
| Gate state (stop-gate counters, skeptic packets, adapter offsets) | `~/.quality-runner/` (`QUALITY_RUNNER_HOME` moves it) | no |
| Text a run kept out of the agent's context (prompt-injection quarantine) | `~/.quality-runner/quarantine/<project>/<feature>.md` (`security.quarantine_dir`), file mode 600; no role may read it | no |
| Quarantine decisions and code suspects (ids, sources, patterns — never the text) | `<qa.root>/context/<feature>.security.md` | yes |
| Telemetry export state (span ids already sent) | `~/.quality-runner/otel/` | no |
| Web app only: the last 20 started runs of each project (command, notes, question, report, conversation, step labels), recognisable secrets masked | `~/.quality-runner/web/<project hash>.json`, file mode 600 | no |
| Full output of tools whose output is capped (`guards.output_cap_tool_patterns`, off by default) | `<qa.root>/.tool-output/` | not by the package; add it to `.gitignore` if you do not want it committed |

**`{run}.events.jsonl` is committed and contains:** the host name and the working directory of each session, branch
names, session ids, sub-agent descriptions, commit subjects, an excerpt (≤ 200 characters) of each human message, and
the tail (≤ 240 characters) of the agent's last message in a turn. Tool output and file contents are not stored. If
your QA repository is public, the host name and home-folder paths reach the public; keep the repository private or
remove those fields before publishing.

The skill itself (not the hooks) writes the QA artifacts you asked for — notes, test cases, journals, bug drafts — into
the folders named in `quality-runner.toml`, and commits them at the gates.

## Untrusted input

Tickets, comments, pull requests, designs, the code under test and the product's pages can carry text aimed at the
agent or commands aimed at your machine. The run treats them as data: isolated readers, a quarantine the human
reviews, tools per role, a network allowlist and refused dangerous or copied commands
([`skills/quality-runner/references/security.md`](skills/quality-runner/references/security.md)). The event file
records each check-script result and each guard refusal (`check`, `guard` rows).

## What the agent does

The hooks only check and record. The agent that runs the skill reads your code, runs commands (`git`, `python3`,
`curl` and whatever channels you configure) and may drive a browser or a device on the environments you list in
`quality-runner.toml`. Production environments default to `live_allowed = no` and `write_allowed = no`. Review the
permissions you grant to the agent as you would for any coding agent.

## The web UI server

`python3 ui/ui_server.py` is started by you, never by a hook. It listens on 127.0.0.1 only. Every API request needs
the token printed at start-up, which is kept in memory and not written to disk or passed to a `claude` run, because the
agent can reach localhost and must not be able to answer its own gate. Requests with another `Host` name, and changes
from another origin, are refused. The web app's own files are served without the token, since they hold no project data;
the page keeps the token you paste in memory only. Its live feed (`/api/stream`) needs the token like the rest of the API
and sends only the names of what changed.

It can start a run (`/api/launch`) and answer the question that run asked (`/api/launch/answer`), which resumes the
session, and start the next phase of that run (`/api/launch/next`), with the same arguments. Only the arguments of the run command and the text of the answer come from the page, one session at a time unless you start the server with `--parallel` (what is sent meanwhile starts by itself when a session ends), and
permission checks are never skipped. Such a run may, without asking, do what your agent settings allow, plus the tools you name with
`--allow-tool` and `ask_owner`, which only records a question; `--pass-env` hands it an environment variable. An answer
closes a gate, so keep the token away from the agent. Of its tool calls the page gets the name and a short label, not the
input or the result. Apart from that the server only reads: run journals, their event files (which hold host names and
message excerpts, see above), and the `.md` and `.json` files in the context, feature-note, test-case and report folders,
also those under `.claude/worktrees/` when runs use worktrees.
The Connections page (`/api/connections`) runs `claude --version`, `claude auth status`, `claude mcp list` and
`gh auth status` in the run folder; `claude mcp list` starts the MCP servers it checks. Of what they print, only the
state, version, account name, plan and server name are sent to the page, never a server's command or address.
The Config & limits page (`/api/config`) reads `quality-runner.toml` and sends its settings to the page. Keep only the
names of secrets in that file: values that look like secrets are masked, but not every secret can be recognised.
Files attached to a run are saved under `<qa.root>/attachments/` and the run is told their paths. Text files are
checked for injection first; images and PDFs cannot be checked, so attach only files you trust.
This is not a sandbox: do not redirect the server's output to a file the agent can read.

Anything else is a permission request: the run asks at `/api/permission` with a ticket made for that
run. The agent may be able to read the ticket from the process list; with it a caller can only ask, never answer, since
answering takes the token, and an answer goes only to whoever asked. The page gets the whole input of a request, so
that nothing is approved unseen; an input over 64 KiB is denied, as is a request nobody answers within 30 minutes.
The one exception is **Allow all**, which you choose on a request: until that phase ends or you stop the run,
later requests are allowed without being shown. Your deny rules and the plugin's guards still apply; use it only for a
run whose ticket, files and code you trust.

## Reporting a vulnerability

Please report it privately. Preferred: GitHub private vulnerability reporting — the repository's **Security** tab →
**Report a vulnerability** (if the button is not there, the maintainer has not enabled it yet; use the fallback below).

Fallback: open a minimal public issue titled "Security contact request" that says only that you have a security report
and asks for a private way to send it. Put **no details** in the issue — no description, no steps, no affected
component. The maintainer will answer with a private channel.

Either way, include the package version, the agent and its version, and the steps to reproduce — in the private
report, never in a public issue.
