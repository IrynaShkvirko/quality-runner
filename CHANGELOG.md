# Changelog

All notable changes to this package are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the package uses [Semantic Versioning](https://semver.org/)
(before 1.0, a minor version may change the method or the config contract).

## [Unreleased]

### Added
- The web app has a read-only **Capabilities** page: the plugin's skills, its sub-agents with the model your config
  gives each and the tools withheld from them, and the guard scripts.
- The web app has a read-only **Config & limits** page: the budgets and other limits in force, what a run started from
  the page may do, and every setting of `quality-runner.toml`, with defaults marked.
- The web app has a **Connections** page: whether the Claude CLI and GitHub are signed in and whether the Jira, Figma
  and Playwright MCP servers answer, each with **Check again**. No check starts a model run.
- In the web app, security files, feature notes, test cases and reports open as collapsible sections, without HTML
  comments or empty quarantine tables, and wide tables scroll instead of breaking words. The files are unchanged.
- The web app lays out a context file for reading: dates without times, linked sources and changed files, a structured
  excerpt, and no connections table or empty links table. The file itself is unchanged.
- README is a short front page; the reference text moved to pages under `docs/`.
- When a run started from the web app needs a tool your settings do not allow, the page shows the call whole, with\n  **Allow once** and **Deny**.\n- The web app starts the next phase of a run in a fresh session, once the gate is answered.
- The web app shows the question a run waits on; your answer resumes the session.
- A run started from the web app asks its gate question with the tool `ask_owner`, so the question and its answers are
  recorded as a gate in the run's event file.
- While a run started from the web app goes on, the page lists its tool calls, a subagent's under it, with their state
  and duration.
- The web app starts a run with the same arguments as the command, shows how it ended, and stops it. Server options
  `--allow-tool` and `--pass-env` say what such a run may use.
- The web app updates by itself when runs or documents change, shows whether it is connected, and asks for the new
  token after the server is restarted.
- The UI server has a live feed, `GET /api/stream`, that names the runs and documents that changed.
- The web app has a Token usage table: tokens per run and phase, with cost when prices are configured. The numbers
  are those of `run-events.py usage`.
- The web app shows where each of a run's six phases stands, and when a gate is waiting for your answer.
- The web app has a Documents screen with tabs for context files, feature notes, test cases and reports. Tabs adapted
  from jarvis-agent.
- The web app opens feature notes and renders their Markdown. Raw HTML stays text, images are not loaded and only web
  links are followed. Adapted from jarvis-agent.
- A web app for the UI server, in `ui/web`: it lists runs and shows each run's header. Build it with
  `npm --prefix ui/web ci && npm --prefix ui/web run build`. Design tokens adapted from jarvis-agent. Needs Node 22.
- The UI server serves runs, their events and the QA documents, read-only: `python3 ui/ui_server.py --project DIR`.
- `ui/ui_server.py`: the local web UI server, for now with a health check only. It listens on 127.0.0.1 and refuses
  a request without the token printed at start-up, so the agent cannot call it. Owner check adapted from jarvis-agent.
- `adapters/claude-code/_cli_runner.py`: starts, feeds and stops a headless `claude` process, for the web UI. The
  process gets an allowlist of environment variables. Adapted from jarvis-agent.
- `adapters/claude-code/_stream_json.py`: reads the stream-JSON output of a headless `claude` run, for the web UI.
  Adapted from jarvis-agent.
- `adapters/claude-code/_cli_args.py`: builds the arguments of a headless `claude` run (new or resumed session,
  limits, tool allowlist), the first piece of the web UI. Adapted from jarvis-agent (`THIRD_PARTY_NOTICES.md`).
- **Phase 1 Step 0 — Gather context.** Before mapping the code, the run probes the Jira and GitHub connections, reads
  the ticket (configured fields, every page of comments), its parent, epic, subtasks, issue links, remote links and pull
  requests into one context file (`context.file`), each item with a source, a last-update time and a read status
  (`complete` / `truncated` / `not-accessible` / `skipped`). A failed connection is reported with an offer to connect;
  declined, the run continues with the gap shown at the gate. A context-collector sub-agent (fast tier) does the
  reading; Phase 2 cites items as `CTX-n` (PR text never confirms a rule alone).
- `[context]` config section: `store` (`excerpt` default, `full`, `links`), `excerpt_chars`, `link_depth` (default 1),
  `max_items`, `secret_env`, `context.jira.read` / `probe` / `fields` (one row per Jira field — a new field needs no
  code change), `context.github.read` / `probe` / `repos` / `parts`.
- `scripts/check-context.py`: `check` — every connection, item, link, configured field and PR part is accounted for,
  truncation is stated, no diff hunks, no tokens; every source (jira, github) has a Connections row even when not
  configured, with its fallback; prints one `Context gaps:` line (sources not connected, items not read fully, links
  not read — or `none`); `secrets` — the token variables are set and no project file
  (`.mcp.json`, config, context files, run journals) carries a literal token. Tests in `tests/test_check_context.py`.
- `references/setup.md` §"Connect Jira and GitHub": Atlassian Rovo MCP (OAuth), GitHub local server with OAuth
  (Docker) or remote read-only with `${GITHUB_PAT}`; `assets/templates/_CONTEXT_TEMPLATE.md`; the context collector
  brief in `references/roles/briefs.md`; fixed strings in `references/markers.md` §"Context file".

- **Start a run from a pull request** (`/quality-runner:quality-runner https://github.com/acme/orders/pull/412 web`).
  `scripts/pr-ref.py` classifies the argument (PR / ticket key / name) and finds ticket keys in the PR's branch name,
  title and body. One key → a normal ticket run with the PR as an item; none → the run stops and asks for the ticket,
  and on "there is none" continues as `{repo}-pr{n}` with `ticket: none (human confirmed)`, which heads the
  `Context gaps:` line and makes Phase 2 send every rule without an outside source to the decision list. Default scope:
  the change and what it affects. The code is read at the PR's head commit (`read_via` action `pr`).
- `task-commits-check.py --range REPO:BASE..HEAD`: the commits of a pull request as the independent list.
- `[[envs.list]]` optional `pr_base_url` / `pr_api_url` (`{pr}` = PR number): a PR-started run uses the default
  environment's preview when set, otherwise the default environment, and checks the PR's head commit runs there.
- `check-context.py`: header `entry: pr …` (that PR must be an item) and `ticket: none (…)`; a `pr` item needs
  `head <sha>`.

- **Context freshness check at every phase (Phases 2–6, and before the first Phase 5 card).** Each read issue item
  carries a content fingerprint (`check-context.py digest`: whitespace-normalised sha256 of its configured fields and
  comments), so a status move is not a change and a text edit is. `check-context.py fresh --current JSON --note NOTE`
  compares fresh observations with the context file: changed content, changed link count, a moved PR head (with the
  files changed from the local clone), new PRs; names the Phase 2 rules that cite a changed `CTX-n`; prints one
  `Context freshness:` line; exit 2 on a change. The run then stops and asks: continue on the snapshot (recorded as
  `**Accepted:**`, asked again only for something new) · refresh and re-check the affected rules or cases · go back to
  an earlier phase. A `## Freshness` log in the context file keeps each check and decision.

- **Phase 6 writes through the Atlassian MCP server.** Duplicate search with `searchJiraIssuesUsingJql`: per finding a
  text query (project, issue type, key words, `created >= tracker.dedup_window`, default `-180d`) capped at
  `tracker.dedup_max_results` (10), an optional component/label query, and at most `tracker.dedup_open` (3)
  candidates read in full. Bugs are created one at a time after the human's OK on the exact final ticket
  (`createJiraIssue` + `createJiraIssueLink` to the feature ticket, `tracker.link_type`); evidence paths are listed
  under `Evidence (attach by hand):`. At closure, after the human's OK, the run summary is posted once as a comment on
  the feature ticket (`tracker.summary_comment`).
- Config: `tracker.project`, `issue_type`, `dedup_window`, `dedup_statuses`, `dedup_max_results`, `dedup_open`,
  `link_type`, `priority_map` (empty = priority not set), `[[tracker.bug_fields]]` (none by default),
  `summary_comment`, `write_log`.
- `scripts/check-writes.py` and `assets/templates/_WRITES_TEMPLATE.md`: the writes file records every duplicate search
  (exact query, result count, keys opened, the human's decision) and every write; the check fails on a missing search,
  an approved bug neither filed nor marked `human:` / `not-filed:`, a bug created twice, or a second summary comment.
  `check-context.py secrets` scans the writes files too.

- **Figma designs in the context file.** With Figma's remote MCP server (`https://mcp.figma.com/mcp`, OAuth sign-in,
  probe `whoami`) Step 0 reads the Figma frames linked from the ticket, its linked issues and its pull requests — at
  most `context.figma.max_frames` (default 10): visible texts, states and variants, components, as text (no images,
  no generated code). A `design` item has a `**Design:**` line and a content fingerprint, so the freshness check
  catches a design change. Phase 2 may cite a design for UI rules (labels, buttons, states, messages), never for
  business logic; a design that contradicts the ticket goes to the decision list. `figma` gets a Connections row on
  every run. Config `[context.figma]`: `read`, `probe`, `max_frames`; setup §"Connect Jira and GitHub" covers Figma.

- **Shareable run report** (`scripts/run-report.py`, Phase 6 closure). `build` writes `{reports.dir}/{key}.md` and a
  JSON sidecar (`quality-runner/run-report@1`): header, case counts (live buckets ✅ 🔴 🟡 🟣 ⚪ ❌, confirmed from the
  code only, deferred, no verdict), bugs and duplicates from the writes file, not-covered cases, the context lines,
  links. The agent writes only `## Summary` and `## Risks and open questions`; `check` refuses an edited generated
  block, an unwritten section, code addresses or method jargon, and copies the text into the JSON; `publish` runs a
  `[[reports.publish]]` command target (no shell; `{md}` `{json}` `{key}` `{feature}`) and returns its URL for the Jira
  summary comment. Publishing asks the human the first time per target and is recorded in the writes file.
- Config `[reports]`: `dir`, `key` (default `{project}/{module}/{feature}/{run}` — also the object key in a central
  store), `publish` (none by default).

- **Project knowledge from Phase 2 answers** (`qa.knowledge`, default `{root}/knowledge/`). After the Phase 2 gate
  each escalated answer is classified — domain rule, permission, knowledge conflict, or feature-specific / bug (not
  saved) — and, after one OK on the exact entries, written to `invariants.md` (`INV-{scope}-{n}`) or `permissions.md`
  (`PERM-{scope}-{n}`) with its source (feature, gate, date). Later runs cite confirmed entries as a source; a
  contradiction becomes a `knowledge conflict` decision-list item (keep / supersede / retire); entries are never
  deleted. Note §3 records a `📚 Knowledge from the P2 gate` disposition for every escalated item.
- `scripts/check-knowledge.py` (unique ids, complete entries, valid statuses and supersede targets, no two confirmed
  permissions for one role × action × scope, a disposition for every escalated item once the gate passed);
  templates `_INVARIANTS_TEMPLATE.md`, `_PERMISSIONS_TEMPLATE.md`. `check-decision-list.py` ends the 🔴 block at the 📚
  block.

- **Model selection per role** (`[models]`): tiers `fast` (Sonnet) and `strong` (Opus), `models.roles` for
  `context-collector`, `code-mapper`, `rules-skeptic`, `static-verifier`, `live-verifier` (a tier, `inherit` or a model),
  optional `models.effort` per role, and `models.phases` — the recommended main-session model (default strong for P2
  and P6), printed in the closing line of the phase before and by the conductor. `scripts/models.py resolve | phase |
  list`. A sub-agent's description starts with its role name.
- `agent-model-guard.py`: with `guards.require_agent_model = "yes"` a spawn of a package role whose model differs from
  `models.roles` is refused; otherwise the model used is only recorded. The run events record the requested effort
  (`run-events.py show` prints model and effort per sub-agent).
- **Tokens and API-equivalent cost.** The run event file records tokens per model — input, output, cache write,
  cache read — for every turn of the main session (`turn`, `end`) and every sub-agent (`agent-end`, cumulative over
  its transcript); the Claude Code adapter reads them from the transcripts (live hooks with `--scan`, and
  `transcript.py extract`). `run-events.py usage {journal} --phase P<N>` prints the `Tokens:` line for the gate report
  (the phase and the run, with the API-equivalent cost and a budget warning); without `--phase` it prints the run's
  table, and `show` has a tokens section. Arithmetic in `scripts/_usage.py`.
- `[pricing]` config section: `models` (per model: input, output, cache write, cache read per 1M tokens; empty by
  default = tokens only), `as_of`, `source`, `stale_days`, `budget_per_phase`, `budget_per_run`, `budget_warn_at`,
  `budget_action` (`warn` | `ask` — over budget, `usage` exits 2 and the gate's first decision is whether to go on).
  The cost is labelled "API-equivalent": tokens × list prices, not a bill. Setup can fill the table from the pricing
  page with the human's OK (`references/setup.md` §"Token prices").
- **Phase 5 cost and robustness** (from a real run where Phase 5 used 72M of 123M tokens):
  - `scripts/preflight.py --env NAME`: machine checks before any card — the environment answers, the secrets file names
    every role variable (values never read), the browser tool's prefix is known to the guards, the login method needs
    no credential reads by the executor, the state channel (Docker) answers within 10 s. Its `Preflight:` line goes to
    the plan gate.
  - Known browser tools map to their real tool-name prefix (`chrome-mcp` → `mcp__claude-in-chrome__…`; before, the
    guards guessed `chrome` and refused the executor's browser calls); `channels.web.tool_prefix` for others. Both
    guards share `_config.channel_tool_prefixes`.
  - `scripts/api-call.py --role R --env E METHOD PATH`: logs in from `roles.secrets_file` itself, caches the token
    outside the repository, prints status and body (`channels.api.login_path`, `login_body`, `token_path`).
    `channels.web.login = "session-reuse"`: each role signed in once, the executor never reads a credential. The
    security guard refuses sub-agents reading the secrets file or stored tokens (except under `ui-login`) and everyone
    reading the token cache.
  - `guards.context_budget` (150k): Phase 5 closes a card batch when the main session's context passes it;
    `adapters/claude-code/transcript.py context {session}` is the context meter (exit 2 over the budget); the gate's
    `Tokens:` line adds `⚠ peak context … > budget …` and `re-launched sub-agents …`; `run-events.py usage --top N`
    lists the heaviest turns and sub-agents.
- **Run command arguments** (`scripts/run-args.py`): the run starts from a **ticket URL** as well as a key, a PR or a
  name (`…/browse/KEY`, `…?selectedIssue=KEY`, `…/issues/KEY`; refused when not on `tracker.base_url`), and takes
  `--env NAME` (`--env=NAME`, `env=NAME`) — the environment to check on, **`envs.default` when omitted**. Arguments in
  any order; an unknown environment is refused with the known names; the environment is written into the run journal
  and kept for the whole run (a later phase with another `--env` stops and asks). New key `tracker.base_url`.
- **Prompt injection and malicious scripts** (`references/security.md`):
  - `scripts/check-injection.py`: `scan` moves paragraphs of the context file or a Phase 5 card file that address an
    agent, hide characters, carry data out in a link or hand over a dangerous command into a quarantine outside the
    repository (`security.quarantine_dir`), leaving a placeholder, and stops the run (exit 2) until the human answers
    release / keep / stop per id (`decide`); `code` lists suspicious lines in the code under test and changed build /
    install / CI files of the PR (`## Code suspects`, never the text) for the mapper briefs and the Phase 1 gate;
    `line` prints the `Security:` line; `check` fails on a pending item, quarantined text back in a run file, or a
    decision without the human's message in the run events. Patterns in `scripts/_injection.py`.
  - `scripts/security-guard.py` (pre-action, every tool): the quarantine is off limits for every role; the main session
    reads a context or card file only after the scan; tools per role (`security.role_tools`); a network allowlist
    (localhost, built-in sources, `envs.list` and `repos.list` hosts, `security.egress_allow`) with refusals recorded as
    `blocked host …`; dangerous commands and commands copied from the context file are refused.
  - Plugin agents `context-collector`, `code-mapper`, `static-verifier`; a general sub-agent described as a package
    role is refused (it must run as the role's agent, so its tool list applies).
  - Every gate report carries the `Security:` line (`check-gate-report.py`); `[security]` config section.
- **Observability.** Two layers sent over OTLP to one local backend:
  - `observability/`: a Docker Compose file for `grafana/otel-lgtm` (Collector, Prometheus, Tempo, Loki, Grafana) and
    a provisioned **quality-runner** dashboard (cost, tokens, phase durations, sub-agents, gates, check failures, guard
    blocks, run traces, plus a Claude Code row); `observability/README.md`.
  - Claude Code's own telemetry (metrics, events, beta traces) — setup shows the `.claude/settings.local.json` block,
    metadata only (`references/setup.md` §"Observability").
  - `run-events.py otel {journal} --phase P<N> [--final] [--dry-run]`: QA traces (run → phase → turns, sub-agents,
    gates with the answer, check runs, guard refusals, compactions, commits) and gauges, as OTLP/HTTP JSON in plain
    Python (`scripts/_otel.py`). Sent at every gate and at closure; spans already sent are not sent again; disabled
    or unreachable is a status, never a failure. `[observability]` config section.
- The event file records **check-script runs** (`check` rows: script, subcommand, exit code, status, first reason —
  from the shell call's output, main session and sub-agents) and **guard refusals** (`guard` rows: the gates, the
  tool, the reason — the adapter sends a new `guard.block` event when a pre-action or stop gate refuses).
  `run-events.py show` has "Checks" and "Guard blocks" sections.
- Run report: a `## Tokens and API-equivalent cost` block and `usage` in the JSON, counted up to the moment of the
  build so `check` recounts the same rows.

### Changed
- Scripts: shared logic moved into one module per concept — `_events.py` (reading the event file, the phase rule,
  the run summary), `_envs.py` (environments, roles, secrets files), `_paths.py` (machine-local places: tokens,
  quarantine, state), `_md.py` (sections and tables), `_prref.py` (PR references and ticket keys, importable). One
  phase rule now serves the gate's `Tokens:` line, the run report, the telemetry export and `run-events.py show`; the
  security check of human decisions reads the events the same way as `show` (replays applied). No CLI or JSON change.
- Guards: one answer cycle for all six (`_guard.py`: `Verdict`, `answer`, `run_hook`). `security-guard.py` runs its
  checks as an ordered chain of rules (quarantine → credentials → tools → scan-first → egress → command); a refusal
  names its rule (`"rule": …`), and `security-guard.py rules` lists the chain. Released stop-gate answers now carry an
  empty `violations` list like every other answer.
- Config reads go through typed accessors on `_config.Config`: `value` (missing, empty, `none` in any case and a
  `{placeholder}` all read as unset), `is_set`, `date_floor`, `env`, `env_names`, `default_env`, `channel_prefixes`;
  about a dozen ad-hoc `"none"` checks replaced. The context-check logic moved to `_context.py` and the gate-report
  wording patterns to `_wording.py`, so `run-report.py` no longer loads other scripts with `importlib`. Markdown table
  rows (`_md.cells`, `is_row`) are shared by the knowledge and coverage-map checks. The usage object and event rows
  have named types (`_usage.Usage`, `ModelUsage`, `_events.EventRow`). Unused imports removed. No CLI or JSON change.
- **Linting and CI.** `ruff check .` with `ruff.toml` (pycodestyle, pyflakes, bugbear, pyupgrade for Python 3.12;
  long lines, `l` names and small lambdas allowed; no import sorting, because the version guard and the `sys.path`
  line must come first). Fixed what it found: unused imports and variables, exceptions re-raised without their cause
  (`raise … from e`), unused loop variables, a closure over a loop variable in `run-report.py`, `zip()` with an
  explicit `strict`. CI: a `lint` job, and the unit tests on Python 3.12 only (the 3.11 / 3.13 matrix dropped).
  **The minimum Python is now 3.12** (was 3.11): the version guard, setup and the docs say so; on 3.11 the scripts
  stop with one line asking for 3.12+.
- **Tool calls.** The Claude Code adapter counts every tool call from the session transcripts at turn end and
  sub-agent end (no extra hook): tool name, the program of a shell call, outcome (ok / failed / denied) and time;
  never arguments. The counts ride on `turn`, `agent-end` and `end` rows (`tc`), `run-events.py tools` prints them,
  and the export adds `qr.tool.calls`, `qr.tool.duration`, `qr.tool.duration.max` and `qr.tool.choice` (browser
  jobs on the configured browser MCP, API jobs through `api-call.py` vs `curl` / `wget`); turn and sub-agent spans
  carry `qr.tools`. Dashboard: a Tools row (calls by phase and actor, top tools, shell programs, tool choice, and
  Claude Code's own `tool_result` events from Loki). Shared logic: `scripts/lib/_tools.py`; tests:
  `tests/test_tools.py`.
- **Dashboard:** the cost panels say why they are empty (`[pricing.models]` not filled) instead of "No data"; the
  tables name their columns (Sub-agents, Gates, Runs / Failures, Blocks, Tokens) instead of Grafana's `Value`, hide
  the time column and sort; "Guard blocks by gate" is now "Guard blocks by guard"; the Claude Code row adds totals
  for the time range, uses `$__rate_interval` and says what to set when empty. `observability/README.md` and setup add
  `OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE=cumulative` (Claude Code's default delta counters are dropped by
  Prometheus) and a way to check that metrics arrive. Dashboard tests in `tests/test_observability.py`.
- **Scripts grouped by purpose.** `scripts/run/` (run-args, pr-ref, preflight, api-call, models, run-events,
  run-report), `scripts/guards/` (the six hook guards), `scripts/checks/` (gate and artifact checks),
  `scripts/cases/` (test cases and coverage), shared modules in `scripts/lib/`. The method text, the CI example, the
  generic adapter and the README name the new paths; the Claude Code adapter finds a hook script by name, so
  `hooks/hooks.json` is unchanged. The model-resolution logic moved to `lib/_models.py` and the test-case parser to
  `lib/_tc.py` (the agent-model guard and `tc-export.py` imported them from other commands).
  The old top-level paths `scripts/<name>.py` are gone (the forwarding stubs were removed before release): update CI
  jobs and notes that call them, and re-copy `assets/templates/` into a workspace set up before this change.
- One HTTP helper (`_http.py`: `request`, `send_json`, `Unreachable`, `HttpError`) for the telemetry export,
  `preflight.py` and `api-call.py`. Publish targets are classes by `kind` (`_publish.py`, `KINDS`; `command` today),
  so a new kind such as a native S3 upload is one class; an unknown kind's error lists the known kinds, and a bad
  `command` placeholder is reported before anything runs. The telemetry send is `_otel.OtlpHttpExporter`.
  `_common.utc_now()` and `_common.slug()` replace three local copies. No CLI or JSON change.
- `check-gate-report.py`: every gate report (P1–P6) must carry the `Tokens:` line; it does not count toward the size
  limits. The example reports carry it. `docs/event-schema.md` documents the usage object.
- `check-gate-report.py`: reports of Phases 2–6 must carry the `Context freshness:` line; the `Context gaps:` and
  `Context freshness:` lines do not count toward the size limits. The example reports carry the line.
- `check-gate-report.py`: a Phase 1 report must carry the `Context gaps:` line, copied verbatim from
  `check-context.py` (or `Context gaps: no context file — <reason>`); it also goes to note §5 "Knowledge limits".
- Phase 1 "Contract drift" is now Step 0.5. Step 1 reads the ticket from the context file; Step 1.5 starts from its
  pull requests.
- Renamed from `qa-feature-flow` to `quality-runner`: the plugin, the marketplace, the skill folder and its command
  (`/quality-runner:quality-runner` with the plugin, `/quality-runner` as a plain skill), the project config
  (`quality-runner.toml`, template `assets/quality-runner.toml.template`), the default run folders
  (`{qa.root}/quality-runner/runs/`, `{qa.root}/quality-runner/improvements.md`) and the environment variables
  (`QUALITY_RUNNER_*`).
- The repository is `IrynaShkvirko/quality-runner` and is private; access is granted per person. Manifests, README,
  adapter guides, the issue-template link and the CI example use this address. The CI example checks the package out
  with a `QUALITY_RUNNER_TOKEN` secret.
- `channels.web.tool` for Playwright MCP is documented as `"playwright-mcp"` everywhere; `guards.device_tool_prefixes`
  is no longer needed for it.

### Removed
- The demo app (`examples/demo-app/`: the orders service, its ticket, config and `make-history.sh`), the Phases 1–4
  sample run (`examples/sample-run/`) and their tests. The README quick start now starts from your own run folder. A
  new, smaller demo project will be added separately.
- The workspace template (`quality-runner-workspace`): the README's "Use on your own project" starts from any
  folder and the setup interview, and `make-history.sh` no longer has its `--workspace` mode.
- The Codex and Cursor adapters, their plugin manifests and `agents/openai.yaml`.
- Ukrainian-language support in the scripts: the gates no longer accept Ukrainian headings, markers, field names and
  phrases, or the old Cyrillic phase numbering of early run journals. `CONTRIBUTING.md` no longer has its exception
  for them.

### Migration from qa-feature-flow
1. Uninstall the old plugin (`/plugin uninstall qa-feature-flow@qa-feature-flow`, and
   `/plugin marketplace remove qa-feature-flow`), then install `quality-runner` (README, "Install in Claude Code").
   A project that enabled the old plugin in `.claude/settings.json` needs the new marketplace and plugin names there.
2. Rename `feature-flow.toml` to `quality-runner.toml`. The old name is still found for now, so gates stay on, but
   support for it will be dropped.
3. Rename environment variables: `QA_FEATURE_FLOW_CONFIG` → `QUALITY_RUNNER_CONFIG` and the same for the other
   `QA_FEATURE_FLOW_*` names (CI secret: `QUALITY_RUNNER_TOKEN`). The old names are ignored.
4. Run folders: a config that sets `qa.runs` / `qa.improvements` keeps its paths. A config that relied on the defaults
   now writes to `{qa.root}/quality-runner/…`: move the old `{qa.root}/feature-flow/` folder there, or set the two keys
   to the old paths.
5. Use the new command in place of `/qa-feature-flow:qa-feature-flow`.
6. Close or finish any run whose journal, note or test-case file uses Ukrainian headings and markers or the old
   Cyrillic phase numbers: the gates now read only the English forms. Set `project.language` for prose only.

## [0.5.1] — 2026-11-08

Fixes from a re-audit of 0.5.0. No change to the method or the config contract.

### Changed
- Templates copied into a user's workspace no longer carry examples from another product: the bug-report examples
  (web ticket body and backend draft), the `blocked-by-bug-…` tag example, the run-journal header example and the setup
  tracker hint use the orders demo and `PROJ-123`-style ids. The Phase 2 filled-block example and the Phase 5 /
  mobile-layer examples use the same demo domain; the teaching points and structure are unchanged.
- `SECURITY.md` and the issue-template link keep the private GitHub report and add a fallback for when private
  reporting is not enabled: a minimal public issue that asks for a private contact and carries no details.
- `phases/5-execute.md` no longer says the reality filter "works in Phase 5, not in Phase 6": Phase 5 replays
  a BUG-candidate in a fresh context and reconciles it with the code; routing of a no-UI finding by `qa.no_ui_findings`
  happens at Phase 6.
- Comments, docstrings and `docs/event-schema.md` no longer use internal jargon for "older run journals"; no behavior
  change. Added the missing `COMPAT` marks to five Ukrainian patterns and softened the matching sentence in
  `CONTRIBUTING.md`. Test fixtures use `PROJ-` ticket ids.
- `route-no-ui.py` shows `--config` in its usage line.
- CI example pins `v0.5.1`; the README repository layout lists `examples/ci/`, `.github/`, `SECURITY.md`,
  `CONTRIBUTING.md`, `CHANGELOG.md`, `LICENSE`; the three plugin manifests carry `keywords`.

## [0.5.0] — 2026-11-08

Fixes from a full Phase 1–6 acceptance run on the demo, started from the workspace template.

### Changed
- **How a no-UI finding is counted is a project setting, `qa.no_ui_findings`.** A no-UI finding is one a role reaches
  only by a direct request under its own credentials (curl, DevTools, the API). Values: `bug-with-oracle` (default) —
  a bug of the feature when the ticket, docs or permission matrix state the refusal the server breaks, else the
  security backlog; `ui-only-bug-in-security` — always the security backlog (the old reality filter);
  `always-bug` — always a bug, the expectation marked "from code, to confirm" without an oracle; `ask` — the human
  decides each one at the Phase 6 gate. Phases 2, 3, 6, `principles.md`, `mobile-layer.md` and the Phase 1 output form
  read the setting instead of a fixed rule; setup Block B asks about it (with the risk of the proposed value) and
  `setup check` validates it. Phase 6 labels `🔑 no UI · oracle`, `🔑 no UI · code`, `⛔ no UI`; a `🔑` draft has the
  request as steps, a control case and the oracle quote with source. The bug template's `Basis:` accepts `ticket`.
- **The security backlog is never silent:** the Phase 6 report always carries `Security backlog: N` with the entries
  the run added, the human may move any of them to the bugs at the gate, and `check-gate-report.py` requires the line.
- The demo README says what each setting does with the planted bug (default: a feature bug); the sample run is marked
  as produced under the old rule, today's `ui-only-bug-in-security` (its files are unchanged).
- Setup Block D: with web in scope and no browser tool callable, setup offers Playwright MCP right away (a project
  `.mcp.json` in the write plan, or `claude mcp add --scope project playwright -- npx @playwright/mcp@latest`), sets
  `channels.web.tool` and `guards.device_tool_prefixes`, and the smoke check marks it "after restart". The README quick
  start and the demo README have the same step.
- `gate-wait-hook.py`: a text gate is recognised from the harness-recorded `turn` event (`gate_form`) and stays open
  until the human's next message; an open gate in the events blocks whatever the journal markers say, and a
  `GATE-OPEN` marker still blocks after an earlier gate of the session was closed.
- `run-events.py`: a gate question is detected by the gate report's fixed strings (`**Decision:**` plus `Details:` or
  the `## P{N} ·` heading), not by a question mark; `turn` events carry `gate_form`, `ask` and `cont`; `show` keeps a
  text gate over a stop hook's continuation turn. API calls made by an inline HTTP sender (python `http.client`,
  `urllib`, `requests`, `httpx`, node `fetch`/`axios`, `wget`, HTTPie) and by the `channels.api.tool` wrapper count as
  `rest`.
- Phase 6 gate report carries a `Module matrix:` line (the row updated at closure, or skipped with the reason), and
  `check-gate-report.py` fails a Phase 6 report without it.
- Phase 5 closing rule, one wording in `markers.md`, the phase file and `live-stop-gate.py`: `P5-CLOSED` only when the
  P5→P6 gate passed and every planned card is reported; a phase the human closes with cards left is `P5-ABORTED` with
  `reason="human: …"`.
- Setup Block D: commands proposed for the API, state and seed channels must run under the session's permission rules
  as one allowed program (no `set -a; . ./.env`), e.g. `curl -H @{header-file}` or a `python3` sender that reads the
  secrets file itself. Setup also replaces the example roles in `_TAGS.md` with `roles.list`.
- The executor saves the helper scripts it writes to act (a concurrent sender, a polling loop) into the card's evidence
  folder and runs them from there.
- Phase 6 with `tracker.create = human` offers to save the approved ticket drafts to
  `{feature}.bug-drafts.md` next to the note, so a headless session does not lose them.

### Added
- `scripts/route-no-ui.py --oracle yes|no`: the disposition of one no-UI finding by `qa.no_ui_findings`; an unknown
  value is a config error (exit 3). Tests: the same observation per each of the four values.
- `examples/demo-app/make-history.sh --workspace <template-clone>`: puts the demo app into `repos/orders-api/`, the
  ticket into `tickets/` and the tokens into `.env` of a workspace-template clone, and leaves `quality-runner.toml` and
  `qa-work/` to the setup interview; README section "The demo in the workspace template". Tests in
  `tests/test_make_history.py`.
- README: Claude Code labels an intended stop-gate block "Stop hook error occurred"; how to tell it from a crash.

### Fixed
- Demo: `--reset-only` does not reach a running server (it keeps its open database); the channels table says to
  restart with `--reset`, and the demo config sets `envs.seed` / `envs.cleanup` to `human`.
- `live-stop-gate.py` printed `<__main__.Zone object …>` instead of the journal path in its JSON output.
- `blocked-claim-gate.py`: channel words from `channels.*.tool` are taken only from a tool or script name, never from
  inline code in a command, and match whole words only (the word `split` from a python sender made "a split-second
  race cannot be clicked" a claim).

## [0.4.0] — 2026-11-08

### Added
- `CONTRIBUTING.md` (the rules for changes, the checks, why some scripts keep Ukrainian patterns), `SECURITY.md`
  (what the hooks read and write, no network, how to report a vulnerability), issue templates (bug, adapter request)
  and a pull-request template.
- CI: `.github/workflows/test.yml` runs the unit tests on Python 3.11, 3.12 and 3.13, plus the manifest consistency
  and config contract tests.
- `examples/ci/`: a GitHub Actions workflow that runs the artifact checks over a QA repository's committed run
  artifacts (enforcement level L3).
- `adapters/claude-code/README.md`: the hooks, the environment variables, how to turn the plugin off, and that the
  model guard's "definition changed after the session started" check works only on macOS (file birth time).
- README: platforms, update and uninstall, what the method leaves in your project, the cost of a demo run, the hook
  overhead per tool call.
- `tests/test_config_contract.py`: every config key the scripts read is documented.
- `homepage` in the three plugin manifests.

### Changed
- Claude Code: one PreToolUse hook instead of six. `normalize.py pre` matches the tool name against each gate's former
  matcher, searches for `quality-runner.toml` once and runs the applicable gates in parallel; any denial becomes one deny
  with every reason. Outside a quality-runner project a tool call now starts one `python3` for the pre-action gates
  instead of up to five.
- `SKILL.md`: scripts resolve against the skill folder (`${CLAUDE_SKILL_DIR}` in Claude Code), and
  `allowed-tools: Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/*)` pre-approves the skill's own scripts for the turn that
  runs the command.
- README "Install in Claude Code": project scope is the recommended install, how updates reach an installed copy, and
  what the permission prompts are.
- The method is self-contained: optional project cheatsheets (`qa.cheatsheets`) are never required reading, and rules
  that pointed to a cheatsheet section are stated in place.
- Method text and templates no longer tell the history of the project the method came from; measurements that justify
  a rule stay, phrased neutrally. Templates copied into your workspace carry instructions only.
- `repos.local_run` defaults to `no` when the key is missing, as in the template (Phase 1 is static analysis only).
- `examples/sample-run/README.md` names the package version the run was made with; its findings about the skill are
  marked as fixed before 0.2.0.

### Fixed
- The config search no longer crashes (exit 1, a loud hook error) when a directory below the session's folder is
  unreadable, such as root-owned folders in `/tmp` on Linux. Found by the new CI on Ubuntu.

### Removed
- The root `CLAUDE.md` (its rules moved to `CONTRIBUTING.md`): it failed `claude plugin validate --strict` on the plugin
  manifest and was copied into the user's project by a clone install.
- Empty `.gitkeep` placeholders and the empty `evals/` folder.

## [0.3.0] — 2026-11-08

### Added
- A porting guide for any other agent: [`adapters/PORTING.md`](adapters/PORTING.md) — what the method needs from an
  agent (capabilities C1–C11), the procedure an agent follows to build its own adapter, live checks with negative
  controls and a support-table template.
- `tests/test_manifests.py`: the version fields agree.

## [0.2.2] — 2026-11-08

### Fixed
- Python older than 3.11: hooks no longer fail with a traceback on every tool call. Outside a quality-runner project
  they stay silent on any Python; inside one they report "quality-runner needs Python 3.11+, found X.Y" once per
  session, and the agent is told to pass it on. A script run directly on an old Python prints the same line and
  exits 3.

### Changed
- README "Install" and the setup smoke check state the Python requirement and how to check it.

## [0.2.1] — 2026-11-08

### Added
- The Claude Code plugin tells the agent its session id at session start and after a compaction. Gate and Phase 5
  markers carry `session=<id>`, and the gate hooks match them against the hook's session id.

### Changed
- README recommends starting from the workspace template
  [`IrynaShkvirko/quality-runner-workspace`](https://github.com/IrynaShkvirko/quality-runner-workspace).

## [0.2.0] — 2026-11-08

Initial public release.

### Added
- The method as an Agent Skill ([`skills/quality-runner/`](skills/quality-runner/SKILL.md)): six phases (Explore, Define, Design, Verify static, Execute, Report) with a human gate between phases; web
  and mobile layers, Phase 5 references, roles, conductor mode, the config contract, setup, gate-report forms and six
  artifact templates. Everything project-specific is a key in `quality-runner.toml`.
- Setup for a new project: a read-only scan, at most five blocks of questions with proposed answers, then the config,
  templates and QA folders after the human's OK; `setup check` compares an existing config with the contract.
- 19 gate and check scripts (Python ≥ 3.11, standard library only): `--help`, JSON on stdout, exit `0` pass ·
  `2` violation · `3` config · `4` input · `64` usage. Among them `anchors-check.py` (SQL and Alembic migrations,
  Python and JS routers), `task-commits-check.py` (with shallow-clone limits) and `tc-export.py` (test cases and live
  results as CSV for a test management system).
- The Claude Code plugin: hooks on ten events that run the gates (`hooks/hooks.json`), the payload normalizer,
  transcript replay, output hygiene, a sub-agent model guard, and the two role wrappers (rules skeptic, live
  verifier). Hooks stay silent in folders without `quality-runner.toml`.
- The agent-neutral event schema ([`docs/event-schema.md`](docs/event-schema.md)) and the L1 guide for agents
  without hooks ([`adapters/generic/README.md`](adapters/generic/README.md)).
- A demo orders service with one feature to test and a planted bug ([`examples/demo-app/`](examples/demo-app/README.md)),
  and Phases 1–4 of a real run on it ([`examples/sample-run/`](examples/sample-run/README.md)).
- Unit tests for every script and adapter.
- MIT licence.

[Unreleased]: https://github.com/IrynaShkvirko/quality-runner/compare/v0.5.1...HEAD
[0.5.1]: https://github.com/IrynaShkvirko/quality-runner/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/IrynaShkvirko/quality-runner/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/IrynaShkvirko/quality-runner/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/IrynaShkvirko/quality-runner/compare/v0.2.2...v0.3.0
[0.2.2]: https://github.com/IrynaShkvirko/quality-runner/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/IrynaShkvirko/quality-runner/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/IrynaShkvirko/quality-runner/releases/tag/v0.2.0
