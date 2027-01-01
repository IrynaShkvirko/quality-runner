# Setup — first run in a new project (folder scan + interview)

> Run by the dispatcher (`SKILL.md`, Step 0) when no project config is found, or explicitly:
> `/quality-runner setup` (fill again) · `/quality-runner setup check` (check the config against the contract).
> The result is ONE file, `quality-runner.toml`, written into the project by the contract in [config.md](config.md).
> Without it no phase starts: the method does not know where the code is, where the environment is, or what to act with.

## Contents
- Setup principles
- Step 0 — Where the config is
- Step 1 — Folder scan (read-only)
- Step 2 — Show findings and confirm
- Step 3 — Questions in blocks
- Step 4 — Gate: echo → OK → write
- Step 5 — Tool smoke check
- Step 6 — Summary in chat
- `setup check`
- Connect Jira and GitHub
- Token prices
- Observability
- What setup does NOT do

## Setup principles

1. **Look first, then ask.** The skill runs in the folder that holds the repositories, so most answers are already on disk
   (stack, migrations, API specification, test tools, variable names in `.env.example`). Ask the human only about what the
   folder does not have or what is ambiguous. Every automatic finding is shown with its source (`file:line` or `ls`) and is
   confirmed by the human at the gate — an unconfirmed finding does not enter the config.
2. **`none` is an honest answer.** Do not invent a tool that does not exist. Every `none` has a described degradation
   ([config.md](config.md) §"Degradation"), and the human sees it already at setup, not in the middle of Phase 5.
3. **Secrets do not pass through chat.** Ask only the NAME of the file or variable that holds credentials. If the human
   pastes a value into chat — do not write it; ask them to move it into the file and name the variable.
4. **One file, one gate.** Setup writes nothing until the human says OK to the config shown (echo the resolved path → plan
   → OK). No exceptions.
5. **Ask in blocks, not one by one.** The five blocks below are at most five messages. If the agent has a structured-question
   tool, each block is one call of it with options, always including `none` / `human` where the contract allows them.
   When every question of Blocks C, D and E has a proposed answer (principle 6), the three may go out as one message,
   each block under its own heading; a block with an open question (no proposal) keeps its own message. Merging
   blocks never merges the gate: nothing is written before the OK on the real TOML (Step 4).
6. **Propose, then ask.** Every question carries the agent's proposed answer in brackets, built from the scan with its
   source (`[none; nothing found in …]`, `[curl + Bearer, api/deps.py:17]`). The human answers `ok` or corrects; a
   whole block can be accepted with one `ok`. A question with no proposal is only for what nothing on disk hints at.

## Step 0 — Where the config is

Search order (the first found wins):
1. `quality-runner.toml` at the root of the run folder;
2. `{qa.root}/quality-runner.toml` for the default `qa.root`;
3. any `*/quality-runner.toml` at depth ≤ 3 from the run folder;
4. a path the human named in the argument (`/quality-runner setup --config <path>`).

Found → `setup check` (below) and on to the phases. Not found → Step 1.

## Step 1 — Folder scan (read-only, nothing is run)

Everything by reading files and `ls`/`git`; nothing is installed or run (`npm`, `docker`, builds — no). The result is a table
"key → finding → source".

| What we look for | How (read-only) | Where in the config |
|---|---|---|
| Repositories | folders with `.git` (depth ≤ 2), `git -C <folder> remote -v`, `git log -1`, `git rev-parse --is-shallow-repository` (history, shallow clone or snapshot) | `repos.list`, `history` |
| Stack of each repo | `package.json` (deps: express/fastify/nest → backend; next/react/vue → frontend; react-native/expo/flutter → mobile), `requirements.txt`/`pyproject`, `go.mod`, `pubspec.yaml`, `Gemfile` | `repos.list[].stack`, `role`, `repos.source_dir` (the backend's source folder: `src`, `app`, …) |
| Branches | `git -C <repo> branch -r` (is there `stage`/`release-*`/`develop`?), default branch from `remote show` | `repos.list[].main_branch`, `git.product_flow` |
| API specification | `openapi*.{json,yaml}`, `swagger*`, `docs/**/llms.txt`, `postman*` | `truth.api_spec`, `truth.sources` |
| DB schema | folders `migrations/`, `prisma/schema.prisma`, `db/schema*`, `alembic/` | `truth.sources` (migrations), `truth.ddl_extra`, `repos.migrations_dir` (SQL `*/up.sql` or Alembic `versions/`; other formats → the anchors gate has no verdict, say so) |
| Validation | deps `zod`/`yup`/`joi`/`class-validator`/`pydantic` + folders `validation`/`schemas` | `truth.validation.*` |
| Data layer | a GraphQL engine's metadata folder (e.g. `metadata/` with table permissions), `prisma/`, `postgraphile`, a GraphQL schema | `truth.data_layer`, `truth.sources` |
| Permission matrix | files with `permission`/`roles` in the name (md/json/yaml), role constants in code | `truth.permissions_matrix`, `roles.list` |
| Legacy marker | layout like `v2/` or `legacy/`, mixed `.js`/`.tsx`, the project's README or agent instructions file | `truth.legacy_marker` |
| Tracker | prefixes in `git log --oneline -200` (`PROJ-123:`, `#123`), `.github/`, commitlint config, tracker tools available to the agent (jira/clickup/linear) | `tracker.kind`, `tracker.prefix`, `tracker.read` |
| Environments | `.env.example`, README, CI configs (`*_URL`, `BASE_URL`, `API_URL`), `healthz`/`version` routes in code | `envs.list`, `repos.deployed_ref` |
| Roles / accounts | `.env.example` (variable names `*_EMAIL`/`*_PASS`), seeds with test users | `roles.list`, `roles.secrets_file` |
| Mobile tools | `.maestro/`, `maestro/`, `*.maestro.yaml`, `detox.config`, `wdio.conf` (appium), a mobile-automation tool available to the agent | `channels.mobile.tool` |
| Web channel | the agent's MCP/tool config (`playwright`, `chrome`), `playwright.config` | `channels.web.tool` |
| API / state channel | login and query scripts in the QA folder (`*login*.sh`, `*query*.sh`), `curl` recipes in README | `channels.api.tool`, `channels.state.tool` |
| QA workspace | an existing QA folder (the default `qa.root` from the template, `qa/`, `tests/docs`), folders with `test-cases`/`feature-notes` | `qa.*` |
| Mechanisms | the agent's hook config (stop / session-start hooks), `check-*`/`gen-*` scripts | `guards.*`, `git.sync` |
| Language | language of the project's README or agent instructions file | `project.language` |

A shallow clone (`--is-shallow-repository` → `true`) is a finding of its own: show where the history is cut (the oldest
commit and its date) and propose that the human runs `git fetch --unshallow` in that repository (setup itself does not
fetch). Kept shallow → `history = "shallow"` with a comment naming the cut; Phase 1 and `task-commits-check.py` then
say where the history ends instead of reading "no commits" as a fact.

A finding without a source is not written. An empty search result is a fact about the QUERY, not about the project: the
table says "not found in {where exactly I looked}", and this becomes a question to the human.

## Step 2 — Show findings and confirm (one message, together with Block A)

The Step 1 table in chat: **key · finding · source · confidence** (`certain` — from code/config · `likely` — from indirect
signs). The request: "correct what is wrong; I take the rest as confirmed". There is no silent consent — an answer is
needed. The human's corrections always win over a finding. Block A goes in the same message, under the table: the scan
already proposes most of it, and one round trip less is one message less for the human.

## Step 3 — Questions in blocks (only what the scan did not give)

Each block is one message (or one call of the question tool; C–E may share one, principle 5). Questions the scan
already answered and the human confirmed are skipped. The block order is fixed.

**Block A — Project and people** → `project.*` (asked with the Step 2 table)
- What is the product and for whom (one sentence)? Who are the users (people roles)?
- Language of artifacts (notes, test cases, reports)? Language of tickets (may differ)?
- Is there a glossary of domain terms or a list of central entities? (path or the list here; `none` — Phase 1 collects it)
- Which classes are Critical by default in risk scoring (`project.risk_defaults`; e.g. money, access control, data of
  other users; `none` → risk only by the formula)?

**Block B — Sources of truth, tracker, TMS** → `truth.*`, `tracker.*`, `tms.*`
- Priority order of the sources on conflict (show those found, ask for the order and what is missing).
- **Findings reachable only by a direct request** (`qa.no_ui_findings`): "When a role can do something only with a
  direct request under its own token — curl, DevTools — and no screen offers it, how do we count it? And does someone
  regularly triage the security backlog?" Proposal: someone triages it → `ui-only-bug-in-security` or `bug-with-oracle`;
  nobody does → `bug-with-oracle` or `always-bug`. Show the one-line risk of the proposed value (config.md "No-UI
  findings"); the default is `bug-with-oracle`.
- Permission matrix: is there a file? Say what `none` means in one line: the permission cases are still mapped, written
  and run, but each permission rule waits for the human's answer on the Phase 2 decision list. Offer the alternative: the
  human dictates a short role × action table now (the agent drafts it from the code, every row with its `file:line`, the
  human corrects); it is written to `{qa.root}/permissions-matrix.md` at the gate.
- Tracker: which one, prefix, how to read a ticket (tool / script / the human pastes the text), how to search for
  duplicates, how to create a bug (default — a draft to chat, creation after OK), who to assign. With the Atlassian
  MCP server: `tracker.search` and `tracker.create` = `mcp:atlassian` — every bug is still created only after the
  human's OK on it. Duplicate search window (`tracker.dedup_window`, proposed `-180d`), results per query (10) and
  candidates opened per finding (3); fields a new bug needs (`[[tracker.bug_fields]]`, none by default); severity →
  priority names (`tracker.priority_map`, empty by default); a summary comment on the ticket at closure (proposed yes).
- Context (Phase 1 Step 0, `context.*`): read Jira and GitHub through their MCP servers? If yes — §"Connect Jira and
  GitHub" below (OAuth sign-in; a token only as an environment variable). Which repositories hold the pull requests
  (`context.github.repos`)? Extra Jira fields to read besides Description and Comments — one `[[context.jira.fields]]`
  row each (name and field id). Figma designs linked from tickets — read them through Figma's MCP server
  (`context.figma.*`)? How much text to keep in the committed context file: `excerpt` (proposed), `full` or
  `links`. Link depth: `1` (proposed).
- Test management system: where do test cases live besides files (TestRail / Zephyr / Xray / Qase / … / `none`)? How
  do cases get there (`csv` — the human imports the exported file; a tool or command; `human`; `none`) and do live
  results go there too? Propose `csv` with `layout = case` when the TMS has a CSV import; the column mapping is done
  once in the TMS wizard ([config.md](config.md) "tms").

**Block C — Environments, roles, secrets** → `envs.*`, `roles.*`
- Environments with URLs; which is the default Phase 5 ground; where writing is allowed; **prod is forbidden by default —
  confirm**.
- One organization/tenant, or is there a second (cross-tenant cases)?
- Application roles (list + what each can do, one phrase). Where does the application role live (DB / token)?
- The credentials file (gitignored; several files are allowed, comma-separated) and variable names per role. Are there
  "clean" accounts (only one role)? A credentials file that is tracked in git is shown as a risk; propose a gitignored
  one for QA accounts.
- Seeding and cleanup of test data: command / human / `none`.

**Block D — Phase 5 channels ("hands")** → `channels.*`
- API under a role: a login command → token? `curl`? A tool? `none`?
- **Every command you propose for a channel (API, state read/write, seed) must run under this session's permission
  rules as one allowed program**, not through shell built-ins that a typical allowlist (`Bash(python3:*)`,
  `Bash(curl:*)`, …) refuses: no `set -a; . ./.env; set +a; …`, no `source`, no `export`, no `$(…)` that reads the
  secrets file. Read secrets inside the allowed program instead — e.g. `curl -H @{header-file}` with a header file the
  agent writes from the secrets file once per session (outside the repo, deleted afterwards), or a `python3` one-liner
  that reads the secrets file itself and sends the request (`urllib.request`). Say in the proposal which program the
  command needs allowed (e.g. "needs `Bash(curl:*)`").
- Reading backend state for cross-checks (SQL / GraphQL / admin API / `none`)? May the state be written past the UI
  (scaffolding) — `no` / command / human?
- Web: which browser tool is canonical? List only the browser tools this session can call right now; a tool that exists
  only in another host (e.g. a browser pane of a desktop app, absent from a CLI session) is offered with that condition
  spelled out, so the human does not pick a channel that Step 5 then reports missing. How to sign in under a role
  (storage-state script / UI login / human)? Can the role change mid-session?
  **No browser tool callable and the platform includes web** → propose adding Playwright MCP now, not in Phase 5
  (without a browser every page case becomes a manual card): either write a project `.mcp.json` in the Step 4 write
  plan, after OK —
  `{"mcpServers": {"playwright": {"command": "npx", "args": ["@playwright/mcp@latest"]}}}` — or give the human the
  command `claude mcp add --scope project playwright -- npx @playwright/mcp@latest`. Then `channels.web.tool =
  "playwright-mcp"` (the guard matches every `mcp__playwright__*` tool from it). Say what it needs: Node with `npx`,
  a browser download on first use, a restart of the agent session (Claude Code asks once to approve the project MCP
  server). `none` stays a valid answer; then show its degradation line with the number: "N page cases become manual"
  (N from the scan, or "all page cases").
- Mobile: tool (maestro / appium / detox / manual / `none`), platforms, how to address devices, where the build comes from
  and how to check its freshness, how to sign in under a role on the device, is there a selector registry.
- Email / payments / webhooks: sandbox / human / `none`.

**Block E — Workspace, git, mechanisms** → `qa.*`, `git.*`, `guards.*`, `reports.*`
- Run reports (`reports.*`): keep the default folder and key? A central place for them (an S3 bucket, a reports
  repository)? If yes — one `[[reports.publish]]` row with the command the human already uses (e.g. `aws s3 cp {md}
  s3://…/{key}.md`); credentials stay in their environment. None (default) → reports stay in the repository.
- Root of QA artifacts (default `qa.root`); layout of notes, test cases and journals (show the defaults, ask "keep?");
  the list of product modules (for folder names and `Module` tags) — from the scan or from the human.
- Git: where QA artifacts are committed. The method commits at every gate, so if the run folder is not a git repository
  propose `git init` of the run folder with a `.gitignore` that lists the product repositories, the credentials file
  and `{qa.root}/.tool-output/` (or name another repository); `no` → gate commits are skipped and every gate report
  says the run files are unversioned. Then: trunk, worktree per run (`yes`/`no`), sync wrapper or plain git, commit
  format, and how product code reaches each environment (`git.product_flow`, `repos.deployed_ref`).
- Skeptic isolation (Phase 2 cannot launch its skeptic without it): the code under test the skeptic must not read —
  propose `guards.skeptic_zones_web` / `_mobile` from the source folders of the `backend`/`frontend`/`mobile` rows, and
  what stays open inside them (`guards.skeptic_open_prefixes`: shared UI kit, legacy oracle; `skeptic_open_substrings`:
  the initial migration). Empty zones → `skeptic-guard.py arm` exits 2 and Phase 2 stops.
- Mechanisms: a stop gate for Phase 5 (exists / `none`), a coverage-matrix generator (exists / `none`), a decision-list
  check (exists / `none`), doctor (exists / `none`). For each `none` — show its degradation line.

## Step 4 — Gate: echo → OK → write

1. Show the **full config** in the form of [`quality-runner.toml.template`](../assets/quality-runner.toml.template) with the
   values filled in and the source of each (`auto` / `asked` / `default`) in `[meta].sources`. The human approves the
   file that will be written, so the echo is real TOML, byte for byte what goes to disk — not a summary with shortened
   paths. To keep it readable, a key left at the package default may be listed by name only ("at default: …"); every
   other key is shown in full. A draft kept in the agent's own scratch folder is not a substitute: the human may not be
   able to open it.
2. Show the **write plan** (only NEW files; existing ones are not touched):
   - `quality-runner.toml` — the config;
   - `{cfg.qa.templates}/` — copies of the eleven templates from the skill's `assets/templates/` if they are not there yet
     (`_FEATURE_NOTE_TEMPLATE.md`, `_TEST_CASE_TEMPLATE.md`, `_TEST_PLAN_TEMPLATE.md`, `_TAGS.md`, `_COVERAGE_MATRIX_TEMPLATE.md`,
     `_BUG_REPORT_TEMPLATE.md`, `_RUN_JOURNAL_TEMPLATE.md`, `_CONTEXT_TEMPLATE.md`, `_WRITES_TEMPLATE.md`, `_INVARIANTS_TEMPLATE.md`,
     `_PERMISSIONS_TEMPLATE.md`);
   - `{cfg.qa.tags}` — a copy of `_TAGS.md` in which section "1. Module" is replaced by the `cfg.qa.modules` list and
     the example roles of section "4. Role" (`super-admin`, `admin`, `user`) by one tag per `roles.list` entry,
     kebab-case (the special role `public` stays only if the product has unauthenticated pages); the template itself
     stays unchanged, the rest of the dictionary is universal;
   - empty folders for feature notes, test cases, test plans and run journals (`cfg.qa.feature_notes`, `cfg.qa.test_cases`,
     `cfg.qa.test_plans`, `cfg.qa.runs`);
   - `{cfg.qa.improvements}` and `{cfg.qa.security_backlog}` — empty files with a heading (the security backlog may hold
     items the human named during setup);
   - `{qa.root}/permissions-matrix.md` — only if the human dictated a matrix in Block B;
   - `git init` of the run folder and its `.gitignore` — only if the human agreed in Block E;
   - `.mcp.json` with the Playwright server — only if the human chose it in Block D and the file does not exist (an
     existing `.mcp.json` is not overwritten: show the entry to add instead);
   - the Atlassian and GitHub entries in `.mcp.json` — only if the human chose them in Block B (§"Connect Jira and
     GitHub"); the same rule for an existing file.
3. Wait for **OK**. Without OK — write nothing. The human's corrections → echo again.
4. Write. A file that already exists with content is NOT overwritten (say so and skip it).

## Step 5 — Tool smoke check (only "exists", no live actions)

First, the interpreter the scripts need: `python3 --version` must print 3.12 or newer (the gate and check scripts
need `tomllib`). An older one is a blocker — no gate or check script runs on it (they exit 3 with "quality-runner needs
Python 3.12+, found X.Y at <path>"), and the plugin's hooks are off. Tell the human the fix (install 3.12+, e.g.
`brew install python@3.12` on macOS, and make `python3` point to it) and put it first in the smoke table.

Then, for every `channels.*.tool`, `guards.*`, `git.sync`, `repos.read_via` key that holds a command: check that it resolves
(`command -v` / the file exists / the tool is available to the agent). Make NO live calls (login, requests to an
environment, devices) — that is the work of Phase 5 Step 1 (environment preflight) and it needs its own OK. The result is a
table "channel · command · found yes/no" (its first row: `python3` · `python3 --version` · the version), appended to the end of the config as a comment block "setup smoke {date}". A browser channel added in Block D in this session is
`after restart` (its tools appear only in a new session), with `npx --version` as the check of its prerequisite. `no`
does not block setup; it becomes a blocker in Phase 5.

## Step 6 — Summary in chat

- the config path;
- a table of the `none`/`human` keys with the degradation line of each (so the human sees WHAT the skill will not do by
  itself in this project);
- what next: the command that started setup, with `{feature} {platform}` instead of `setup` (e.g.
  `/quality-runner:quality-runner {feature} {platform}` with the Claude Code plugin).

## `setup check` — checking an existing config against the contract

1. Every key from [config.md](config.md) is in the config (missing → a list; add them through a mini-interview on the
   missing ones only).
2. Every key has a source mark (`auto`/`asked`/`default`); none → ask.
3. Values that are paths exist on disk (missing → show it, ask: moved or remove). Exception: a credentials file from
   `roles.secrets_file` that setup asked the human to create is listed as "to be created by the human", not as broken;
   it blocks only Phase 5.
4. No secrets in the file (regex for `password=`, `token=`, long base64/hex) → if found, stop and ask the human to remove
   them; a config with secrets is not used.
4a. Enumerated values are valid: `qa.no_ui_findings` is one of `bug-with-oracle` · `ui-only-bug-in-security` ·
   `always-bug` · `ask` (`python3 scripts/cases/route-no-ui.py` exits 3 on any other value) → a wrong value is listed as
   broken, with the four allowed ones.
5. Prints: "checked N keys · missing M · broken paths K · list". Changes nothing without OK.

## Connect Jira and GitHub

Used by setup (Block B) and by Phase 1 Step 0 when a connection fails. The agent writes the `.mcp.json` entry itself,
with the human's OK, and never handles a token: no token in the chat, in `.mcp.json`, in the config or in any file the
run writes. Write `.mcp.json` directly rather than through `claude mcp add`: the CLI has been seen to rewrite
existing `${VAR}` references in the file with their resolved values. An existing entry is never overwritten — show the
entry to add instead.

**Jira Cloud — Atlassian Rovo MCP server, OAuth sign-in** (no key stored):

```json
{"mcpServers": {"atlassian": {"type": "http", "url": "https://mcp.atlassian.com/v2/mcp"}}}
```

Then: restart the session, run `/mcp`, pick `atlassian`, sign in in the browser and allow access to the Jira site.
Config: `context.jira.read = "mcp:atlassian"`, `context.jira.probe = "atlassianUserInfo"`. The server needs a Jira
Cloud site; Server and Data Center need a self-hosted server instead.

**GitHub.** Browser sign-in works only with GitHub's local server run in Docker; the remote server takes a personal
access token. Offer by what the machine has:
- Docker available — the local server with OAuth sign-in (the sign-in is held in memory, so it repeats each session):

  ```json
  {"mcpServers": {"github": {"command": "docker",
    "args": ["run", "-i", "--rm", "-p", "127.0.0.1:8085:8085", "-e", "GITHUB_OAUTH_CALLBACK_PORT", "ghcr.io/github/github-mcp-server"],
    "env": {"GITHUB_OAUTH_CALLBACK_PORT": "8085"}}}}
  ```
- No Docker — the remote server, read-only, with the token from an environment variable:

  ```json
  {"mcpServers": {"github": {"type": "http", "url": "https://api.githubcopilot.com/mcp/readonly",
    "headers": {"Authorization": "Bearer ${GITHUB_PAT}"}}}}
  ```

  Add `"GITHUB_PAT"` to `context.secret_env`. Tell the human to create a fine-grained token with read access to the
  repositories in `context.github.repos` (pull requests, contents, metadata) and to export `GITHUB_PAT` in their own
  shell profile or a gitignored env file before starting the agent — not here.

Config: `context.github.read = "mcp:github"`, `context.github.probe = "get_me"`.

**Figma — Figma's remote MCP server, OAuth sign-in** (no key stored):

```json
{"mcpServers": {"figma": {"type": "http", "url": "https://mcp.figma.com/mcp"}}}
```

Then: restart the session, run `/mcp`, pick `figma` and sign in in the browser; the run reaches the files your Figma
account can open. Config: `context.figma.read = "mcp:figma"`, `context.figma.probe = "whoami"`. The remote server
reads a design only from a link to a frame or layer (copy link to selection in Figma); a link to a whole file is
listed as skipped. Its rate limits depend on the Figma plan, hence `context.figma.max_frames`.

After writing: `python3 scripts/checks/check-context.py secrets` must pass (the variables are set, no literal token in any
project file), and the Step 5 smoke table lists each server as `after restart` until its probe succeeds in a new
session. Server URLs and tool names change; when a probe fails with "unknown tool" or a URL is refused, check the
vendor's current setup page before editing the entry.

## Token prices

`[pricing.models]` is empty by default: gate reports then show tokens and `API-equivalent cost: not configured`.
To show a cost, ask the human in Block A or at the end of setup: "fill token prices from Anthropic's pricing page?"
On yes, fetch the current pricing page (the human may name another source), propose one row per model the run uses
(`models.fast`, `models.strong`, any role's own model, the main session's model) with input, output, 5-minute cache
write and cache read per 1M tokens, set `pricing.as_of` to today and `pricing.source` to the page, and write them
only after the human's OK in the Step 4 echo. Never guess a price from memory; a model the page does not list stays
without a row (the line names it). Budgets (`pricing.budget_per_phase`, `budget_per_run`, `budget_action`) are the
human's numbers — ask, do not propose. Prices change: when the gate line says the prices are older than
`pricing.stale_days`, offer the same refresh.

## Observability

Optional; ask once in Block A: "send the run's telemetry to a local Grafana?" On yes:
1. Show the command that starts the backend — `docker compose -f {plugin}/observability/docker-compose.yml up -d`
   (Grafana on <http://localhost:3000>, admin / admin; the quality-runner dashboard is the home page). Setup runs no
   containers: the human starts it.
2. Show the block for `.claude/settings.local.json` from `observability/README.md` §2 with `qr.project={project.name}`
   — Claude Code's own metrics, events and (beta) traces to `http://localhost:4318`, with cumulative metric
   temporality (Prometheus drops Claude Code's default delta counters). Setup does not change the
   agent's settings: the human adds it and restarts Claude Code. The content switches (`OTEL_LOG_USER_PROMPTS`,
   `OTEL_LOG_ASSISTANT_RESPONSES`, `OTEL_LOG_TOOL_DETAILS`, `OTEL_LOG_TOOL_CONTENT`, `OTEL_LOG_RAW_API_BODIES`) stay
   unset: metadata only.
3. Write `[observability] enabled = "yes"` (and the endpoint, if not local) in the Step 4 echo. A hosted backend's
   token goes into an environment variable named by `observability.headers_env`, never into a file.
4. Smoke (Step 5): `python3 scripts/run/run-events.py otel {any journal} --dry-run` builds the payload; with the backend
   up, a real export answers `status: sent`.

## What setup does NOT do

- does not run the application, builds, containers, `npm`/`yarn`/`pip`;
- does not sign in anywhere and does not go to environments;
- does not change files in the product repositories;
- does not change the agent's settings or hooks (if the human wants a stop gate, that is their own action — or the
  plugin's; setup only records `guards.stop_gate = "none"` and shows the degradation);
- creates no tickets.
