# Project config — the contract

The project config, `quality-runner.toml`, is the **only** place where the method learns about the project: paths, tools,
environments, roles, tracker, test management system. Phases refer to its keys as `cfg.<section>.<key>` and hold no project specifics themselves.
The first run creates the file ([setup.md](setup.md)); the template is
[`assets/quality-runner.toml.template`](../assets/quality-runner.toml.template). Scripts read the same file.

- `none` is a legitimate value: "this project has no such capability". Every phase has a described degradation for it
  (table at the end of this file).
- `human` means "a person does this action at the agent's request": the agent words the request and waits for the result.
- ⛔ No secrets in the config (passwords, tokens, keys). Only the **name** of the file or variable that holds them.

## Contents
- File location and shape
- project · repos · truth · tracker · tms · context · reports · models · pricing · observability · security · envs · roles · channels · qa · git · gates · automation · guards
- Filled-in provenance
- No-UI findings — `qa.no_ui_findings`
- Degradation — what the skill does when a capability is missing

## File location and shape

Search order (the first found wins): `quality-runner.toml` at the root of the folder the skill runs in →
`{qa.root}/quality-runner.toml` for the default `qa.root` → any `*/quality-runner.toml` at depth ≤ 3 → a path the human
passes explicitly (`/quality-runner setup --config <path>`). Details: [setup.md](setup.md) Step 0.

TOML, one table per top-level section: `project`, `repos`, `truth`, `tracker`, `tms`, `context`, `reports`, `models`, `envs`, `roles`, `channels`, `qa`, `git`,
`gates`, `automation`, `guards`. A dotted key is a nested table: `cfg.channels.web.tool` is `tool` in `[channels.web]`. Row lists (repositories,
sources of truth, environments, roles) are arrays of tables: `[[repos.list]]`, `[[truth.sources]]`, `[[envs.list]]`,
`[[roles.list]]`. Values are strings unless stated (`none`, `human`, `yes`, `no` are written as strings); the script
settings marked *list* or *table* take a TOML array or inline table.

## project

| key | value | meaning |
|---|---|---|
| `project.name` | {name} | short product name |
| `project.description` | {one sentence} | what the product is and for whom (domain) |
| `project.users` | {people roles} | who uses it (e.g. "service-shop managers and mechanics") |
| `project.language` | {en / uk / …} | language the agent writes notes, test cases, reports and journals in, and talks to the human in. Fixed strings ([markers.md](markers.md)) stay English |
| `project.terms` | {path or inline} | glossary of domain terms (central entities), or `none` |
| `project.risk_defaults` | {list of classes} | classes that are Critical automatically in risk scoring (Phase 2 Step 5, Phase 3 Step 3, Phase 6 Step 2); e.g. money and cross-entity integrity; `none` → risk only by the L×I formula |

## repos — repositories in the run folder

One `[[repos.list]]` entry per repository. The skill **always** runs in the folder that holds the repositories (or their clones).
A monorepo with a backend and a frontend inside gets one entry per part (`path = "./repo/backend"`, `role = "backend"`;
`path = "./repo/frontend"`, `role = "frontend"`): the scripts look for the entry with role `backend`, and the platform
choice of Phase 1 reads the `frontend`/`mobile` rows. Role `monorepo` is for a repository whose parts are not split.

| field | value | meaning |
|---|---|---|
| `name` | {backend} | short name used in the text and in slices |
| `path` | {./backend} | path from the run folder |
| `role` | backend · frontend · mobile · shared · docs · monorepo | |
| `stack` | {Node/Express, Next.js, React Native, …} | |
| `main_branch` | {main} | |
| `history` | `full` · `shallow` · `snapshot` | `full` — git log/blame exist, code can be dated; `shallow` — a shallow clone: history exists back to the cut, older code cannot be dated; `snapshot` — no history, so the time grounding of Phase 1 Step 1.5 is unavailable and is stated explicitly |

| key | value | meaning |
|---|---|---|
| `repos.read_via` | {direct / <command>} | how to read code and git: `direct` (plain `git -C`, file reads) or a wrapper when direct access is blocked. A wrapper provides the actions `branches` · `ticket` · `pr` · `contains` · `log` · `drift` · `show` · `grep` · `where` · `archive`, called as `{read_via} <action> …`; their plain-git equivalents for `direct` are in Phase 1 Step 1.5 (`pr {repo} {n}` = `git -C {repo} fetch origin pull/{n}/head`) |
| `repos.deployed_ref` | {command / endpoint / none} | how to learn which commit or branch is deployed on an environment (e.g. a health endpoint returning the sha); also the input for drift (deployed vs branch) |
| `repos.migrations_dir` | `migrations` | script setting: the migrations folder inside the `backend` repo of `repos.list`; `scripts/cases/anchors-check.py` reads SQL `*/up.sql` or Alembic revisions `*.py` there (e.g. `app/alembic/versions`). Other schema sources (Prisma `schema.prisma`, Django or Rails migrations) give the script no verdict (exit 4), which is the honest answer: anchor completeness is then checked by hand at the Phase 1 gate. A reader for such a format is added when a project on that stack uses the package |
| `repos.source_dir` | `src` | script setting: the source folder inside the `backend` repo that `anchors-check.py` scans for routers |
| `repos.local_run` | {yes / no} | whether the application runs locally; `no` → Phase 1 is static analysis only, the live system is an environment. Default `no` (also when the key is missing): the safer value, the agent never tries to start the application unless told it can |

## truth — sources of truth, by priority

One `[[truth.sources]]` entry per source; order = priority on conflict. A mismatch between layers is a potential bug
(Phase 1 principle).

| field | example | meaning |
|---|---|---|
| `name` | {API documentation} | |
| `path` | {docs/api/ or none} | |
| `describes` | business rules, status transitions, validations | what this layer is authoritative for |

Typical order: API documentation → shared API client (what the frontend really calls) → backend handlers →
migrations / DB schema → data-layer permissions.

| key | value | meaning |
|---|---|---|
| `truth.api_spec` | {path to openapi/swagger · `runtime:<url>` · none} | machine API specification; `runtime:<url>` when the framework serves it only from the running app (FastAPI, NestJS Swagger); setup does not fetch it, and a phase that needs it while the app is not up falls back as for `none` (endpoints checked against the backend handlers) and says so |
| `truth.validation.frontend` | {path or none} | frontend validation schemas (Zod/Yup/…) |
| `truth.validation.backend` | {path or none} | backend validation schemas |
| `truth.permissions_matrix` | {path or none} | role × action permission matrix written by people (not derived from the code); `none` → permission cases are still mapped, written and run, but their expected result comes from the code only and goes to the Phase 2 decision list as `REQUIRES CLARIFICATION` |
| `truth.data_layer` | {graphql-engine / prisma / postgraphile / none} | a separate data-access layer over the DB, if any (it is a separate authorization surface) |
| `truth.legacy_marker` | {rule or none} | how to tell legacy code from the current implementation (paths, extensions, routes); `none` → all code is equal |
| `truth.invariants` | {path or none} | registry of the project's domain invariants, if kept |
| `truth.ddl_extra` | {comma-separated paths or none} | DDL outside the migrations folder (release scripts, redefined objects) — a "second home" of the schema that Phase 1 must walk |

## tracker — task tracker

| key | value | meaning |
|---|---|---|
| `tracker.kind` | {jira / clickup / github / linear / none} | |
| `tracker.prefix` | {PA / # / …} | ticket key prefix |
| `tracker.base_url` | {https://acme.atlassian.net / none} | the tracker's site; a ticket URL given to the run command must be on this host (`scripts/run/run-args.py`). `none` — any host is accepted |
| `tracker.read` | {mcp:<tool> / <command> / human} | how to read a ticket's title, description and comments |
| `tracker.search` | {mcp:<tool> / <command> / human / none} | how to search for duplicates before a ticket |
| `tracker.create` | {mcp:<tool> / <command> / human} | how to create a bug; by default the draft goes **to chat**, creation only after the human's OK |
| `tracker.bug_template` | {path} | bug report template (default: a copy of `assets/templates/_BUG_REPORT_TEMPLATE.md` in `qa.templates`) |
| `tracker.bug_language` | {en / uk} | ticket language (may differ from `project.language`) |
| `tracker.assignee_rule` | {rule or none} | default assignee (e.g. "mobile — X, backend/web — Y") |
| `tracker.ticket_branch_pattern` | {regex or none} | how a ticket links to a branch or commit (Phase 1 Step 1.5 "are the task's commits in the tree") |
| `tracker.project` | {PROJ / none} | the Jira project key for the duplicate search and for new bugs; `none` (default) = `tracker.prefix` |
| `tracker.issue_type` | {Bug} | the issue type of a new bug |
| `tracker.dedup_window` | {-180d / -52w / none} | how far back the Phase 6 duplicate search looks, as a JQL relative date (`created >= -180d`); default 6 months; `none` = all time. A wider window does not slow the search (each query is capped by `dedup_max_results`); it trades recall for noise |
| `tracker.dedup_statuses` | {all / open} | `all` (default) includes closed and done tickets — an old fixed bug that came back is a duplicate too |
| `tracker.dedup_max_results` | {10} | results per query (summary, status and dates only) — caps the tokens |
| `tracker.dedup_open` | {3} | candidates read in full per finding — the main time lever of the search |
| `tracker.link_type` | {relates to / none} | the link from each new bug to the feature ticket |
| `tracker.priority_map` | *table* severity → priority, e.g. `{critical = "Highest", major = "High", normal = "Medium", minor = "Low"}` | `{}` (default) → the priority is not set on a new bug |
| `tracker.bug_fields` | *array of tables* `name`, `id`, `value` | extra fields a new bug needs (components, labels, a custom field): one `[[tracker.bug_fields]]` row each, no code change; default none |
| `tracker.summary_comment` | {yes / no} | `yes` (default) — at closure, offer the run summary as a comment on the feature ticket; posted only after the human's OK |
| `tracker.write_log` | {path with `{feature}`} | the record of the duplicate searches and of every write to the tracker (`scripts/checks/check-writes.py`); default `{root}/writes/{feature}.md` |

## tms — test management system

Where test cases live besides the markdown file (TestRail, Zephyr, Xray, Qase, Testmo, …). The markdown test-case file
stays the **source of truth**: the agent writes and checks cases there; the TMS gets a copy. `scripts/cases/tc-export.py`
turns test-case files into CSV that the TMS import wizard maps once (column names are the package's own; rename them
with `tms.columns`). The export writes only a local file; anything that reaches the TMS goes through `tms.handoff` /
`tms.results` and **only after the human's OK** at the gate.

| key | value | meaning |
|---|---|---|
| `tms.kind` | {testrail / zephyr / xray / qase / testmo / other / none} | which TMS; `none` — cases live only in the markdown files |
| `tms.handoff` | {none / csv / mcp:<tool> / <command> / human} | how Phase 3 cases reach the TMS after the gate: `csv` — the agent exports and names the file, the human imports it; `mcp:<tool>` / `<command>` — the agent exports and passes the file (a command gets the CSV path as its last argument); `human` — the agent hands the cases over in chat |
| `tms.results` | {none / csv / mcp:<tool> / <command> / human} | how Phase 5 live verdicts reach the TMS at Phase 6 closure (`tc-export.py --results`); same forms as `tms.handoff` |
| `tms.export_dir` | `<root>/tms-export/` | where the CSV files go (add it to `.gitignore` if the copies should not be versioned) |
| `tms.layout` | {case / step} | `case` — one row per case, steps and their expectations numbered in two cells; `step` — one row per step, case fields on the first row, `ID` on every row (for importers that take steps as separate rows) |
| `tms.id_field` | `TMS ID` | case header field where the TMS id is written after import (`**TMS ID:** C1042`); `--only-new` skips cases that have it, so a second export does not duplicate cases |
| `tms.columns` | `{}` *table* | rename or drop columns: `{ Title = "Summary", Severity = "" }`. Canonical columns: `ID`, `Title`, `Section` (module folder), `Priority`, `Severity`, `Type`, `Behavior`, `Role`, `Tags`, `Preconditions`, `Steps`, `Expected`, `Final expected`, `Notes`, `TMS ID`, and with `--results` `Result`, `Result comment` |
| `tms.result_map` | `{}` *table* | live verdict mark → TMS status, merged over the default `✅ 🟣 → passed`, `🔴 ⚠️ → failed`, `⚪ → blocked`, anything else → `retest` (verdicts: [5-verdicts.md](5-verdicts.md)) |
| `tms.markdown` | {keep / strip} | keep `**bold**` and `` `code` `` marks (most TMSs render markdown) or strip them |
| `tms.csv_delimiter` | `,` | CSV delimiter (`;` for spreadsheet locales that expect it) |
| `tms.csv_encoding` | `utf-8` | `utf-8-sig` adds a BOM for tools that need one to read non-Latin text |

## context — the context file (Phase 1 Step 0)

Phase 1 Step 0 ([1-explore.md](../phases/1-explore.md)) probes the connections, reads the ticket, its links and its
pull requests, and writes one file per feature; `scripts/checks/check-context.py` checks it. Form and fixed strings —
[markers.md](markers.md) §"Context file", template `assets/templates/_CONTEXT_TEMPLATE.md`.

| Key | Values | Meaning |
|---|---|---|
| `context.file` | {path with `{feature}`} | the context file; default `{root}/context/{feature}.md` |
| `context.store` | {excerpt / full / links} | how much of each item's text is kept: an excerpt (default), the full text, or only the link and metadata. The file is committed: ticket and PR text can be sensitive |
| `context.excerpt_chars` | {number} | the longest excerpt per item when `store = excerpt` (default 1500) |
| `context.link_depth` | {0 / 1 / 2 …} | `0` — the ticket only; `1` (default) — its links (parent, epic, subtasks, issue links, remote links, pull requests) are read, and their own links are only listed; `2` — one level further |
| `context.max_items` | {number} | the most items in one file (default 60); more → the rest are `skipped` with the reason |
| `context.secret_env` | {list of names} | names of the environment variables that hold tokens for the sources (for example `["GITHUB_PAT"]`). `check-context.py secrets` checks they are set and that their values appear in no project file; values are never printed |
| `context.jira` | table | how Jira is read (keys below) |
| `context.jira.read` | {tracker / mcp:&lt;server&gt; / &lt;command&gt; / human / none} | `tracker` (default) = the value of `tracker.read`. With the Atlassian MCP server: `mcp:atlassian` |
| `context.jira.probe` | {tool name} | a harmless "who am I" call that proves the connection (Atlassian MCP: `atlassianUserInfo`) |
| `context.jira.fields` | *array of tables* `name`, `id`, `kind`, `use` | the Jira fields to read, one row each. Default: Description (`description`) and Comments (`comment`). A new field is one more row (`id` such as `customfield_10042`); setting the list replaces the default rows, so keep Description and Comments in it. `kind`: text / list / user / link; `use`: rules / scope / design / info — a hint for Phase 2 |
| `context.github` | table | how pull requests are read (keys below) |
| `context.github.read` | {mcp:&lt;server&gt; / &lt;command&gt; / human / none} | with the GitHub MCP server: `mcp:github`; default `none` |
| `context.github.probe` | {tool name} | GitHub MCP: `get_me` |
| `context.github.repos` | {list of owner/repo} | where the ticket's pull requests are searched (by the ticket key in the branch name, title or body) |
| `context.figma` | table | how designs are read (keys below) |
| `context.figma.read` | {mcp:&lt;server&gt; / human / none} | with Figma's MCP server: `mcp:figma`; default `none`. Only the Figma links found in the ticket, its linked issues and its pull requests are read — a frame or layer link, since the remote server needs one |
| `context.figma.probe` | {tool name} | Figma MCP: `whoami` |
| `context.figma.max_frames` | {number} | the most design links read in one run (default 10); the rest are `skipped` with the reason. Figma's MCP rate limits depend on the plan |
| `context.github.parts` | {list} | the parts of a pull request that must be accounted for: `description`, `comments`, `reviews`, `review_comments`, `commits`, `files`, `diff`. The diff is recorded as a file list with line counts, never as code |

How to connect the servers (OAuth sign-in, tokens only as environment variables) — [setup.md](setup.md) §"Connect
Jira and GitHub".

## reports — the shareable run report (Phase 6 closure)

`scripts/run/run-report.py` writes one Markdown page and a JSON sidecar per run, every number taken from the artifacts;
the agent writes only the summary and the risks. The local files are the source of truth; publish targets copy them
to a central place.

| Key | Values | Meaning |
|---|---|---|
| `reports.dir` | {path} | where the reports are written; default `{root}/reports/` |
| `reports.key` | {template} | the path of a report under `reports.dir` — and its object key in a central store. Placeholders: `{project}`, `{module}`, `{feature}`, `{run}`, `{date}`, `{platform}`; default `{project}/{module}/{feature}/{run}` (one report per run) |
| `reports.publish` | *array of tables* `name`, `kind`, `command` | publish targets, none by default. `kind = "command"`: the command is split like a shell line and run without a shell, with `{md}`, `{json}`, `{key}`, `{feature}` filled in — e.g. `aws s3 cp {md} s3://bucket/{key}.md`. The last URL it prints (`https://…` or `s3://…`) becomes the report's link. Credentials come from the environment (AWS profile, SSO, an IAM role, env variables), never from the config. Each publish needs the human's OK the first time per target and is recorded in the writes file |

The JSON schema is `quality-runner/run-report@1` (`run-report.py --help`): a central store can index and chart runs
from it without reading the prose.

## models — sub-agent models per role

The model of each sub-agent role, resolved by `scripts/run/models.py` and checked by the Claude Code adapter's model guard.
The main session's model stays the human's choice (`/model`); `models.phases` only recommends one.

| Key | Values | Meaning |
|---|---|---|
| `models.fast` | {sonnet} | the "fast" tier (default Sonnet — the package's measurements were made with it) |
| `models.strong` | {opus} | the "strong" tier (default Opus) |
| `models.roles` | *table* role → `fast` / `strong` / `inherit` / a model alias or id | the model of each role: `context-collector` (Phase 1 Step 0), `code-mapper` (Phase 1), `rules-skeptic` (Phase 2), `static-verifier` (Phase 4), `live-verifier` (Phase 5), `work-reviewer` (`single-approval`, after Phases 3 and 5), `test-writer`, `test-reviewer` (`automate`). Defaults: fast · fast · strong · strong · fast · strong · strong · strong. `inherit` = the session's model. The `model:` lines in the plugin's `agents/*.md` are the fallback when the call passes none |
| `models.effort` | *table* role → `low` / `medium` / `high` / … | optional reasoning effort per role; `{}` (default) = the session's effort. Best-effort: Claude Code applies a per-call effort only in recent versions and with thinking enabled, and silently ignores it otherwise; the run events record the requested effort next to the sub-agent's tokens, so its effect is visible |
| `models.phases` | *table* `P1`…`P6` → a tier or model | the recommended model for the main session of a phase, printed in the closing line of the phase before it; default `P2 = strong`, `P6 = strong`, none for the others |

A sub-agent's description starts with its role name (`code-mapper: backend layer`): that is how the model guard
recognises roles that run as general sub-agents. With `guards.require_agent_model = "yes"` a spawn whose model differs
from its role's is refused; otherwise the model actually used is only recorded in the run events.

## pricing — tokens and API-equivalent cost

The run event file records tokens per model for the main session and every sub-agent (input, output, cache write,
cache read). `scripts/run/run-events.py usage` turns them into the `Tokens:` line every gate report carries, and
`run-report.py` puts the run totals in the shareable report. The cost is **API-equivalent**: tokens × the list
prices below — what the same calls would cost billed through the API. It is not a bill: a subscription has no
per-token bill, and batch or priority tiers, long-context rates, the 1-hour cache-write rate, regional pricing and
per-call fees of server tools are not modelled.

| Key | Values | Meaning |
|---|---|---|
| `pricing.currency` | {USD} | the currency of the prices |
| `pricing.as_of` | {YYYY-MM-DD} / empty | when the prices were copied; empty → the line says "no date" |
| `pricing.source` | {URL} / empty | where they were copied from |
| `pricing.stale_days` | {90} | the line flags prices older than this; `0` = never |
| `pricing.models` | *table* model → `input`, `output`, `cache_write`, `cache_read` (per 1M tokens) | a key is a full model id, an id prefix or one word of the id (`opus`); the longest match wins. Empty (default) → tokens only, `API-equivalent cost: not configured`. A model without a row is named in the line and the cost becomes a lower bound (`≥`) |
| `pricing.budget_per_phase` | {0} | API-equivalent cost per phase; `0` = no budget |
| `pricing.budget_per_run` | {0} | for the whole run |
| `pricing.budget_warn_at` | {0.8} | the share of a budget at which the line gets `⚠ budget: …` |
| `pricing.budget_action` | `warn` / `ask` | over a budget: `warn` — `⛔ over budget: …` in the line only; `ask` — `usage` exits 2 and the gate's first decision is whether to go on |

Phase attribution: a row belongs to the phase of the next commit whose subject starts with a phase; the phase being
closed has no such commit yet, so its rows are the open tail. The line counts up to the last turn that ended.
Measured cost (the Admin Usage & Cost API) and Claude Code's own OpenTelemetry estimate are not read yet
(`docs/IMPROVEMENTS.md` T5, T6).

## observability — QA traces and metrics

`scripts/run/run-events.py otel {journal} --phase P{N}` turns the run's event file into OpenTelemetry traces (run → phase
→ turns, sub-agents, gates with the human's answer, check-script runs, guard refusals, compactions, commits) and
gauges (tokens and API-equivalent cost by phase, phase duration, gates, sub-agents by role, check runs and failures,
guard blocks) and sends them as OTLP/HTTP JSON. Metadata only: gate questions and answers cut to 120 characters and
redacted, no prompt text, tool input or output. Claude Code's own telemetry is a separate switch (its environment
variables — `references/setup.md` §"Observability"); spans carry `session.id` to link the two.

| Key | Values | Meaning |
|---|---|---|
| `observability.enabled` | `no` / `yes` | `yes` — the method exports at every gate and, with `--final`, at the Phase 6 closure |
| `observability.endpoint` | {http://localhost:4318} | OTLP/HTTP base URL; `/v1/traces` and `/v1/metrics` are appended |
| `observability.headers_env` | {env var} / empty | the environment variable that holds `k=v,k2=v2` headers (a hosted backend's token); the headers never go into the config |
| `observability.service_name` | {quality-runner} | `service.name` of the exported data |
| `observability.timeout_s` | {5} | per request |

An export never blocks a run: disabled, no event file, or an unreachable backend is a `status` in the JSON with
exit `0`. Spans already sent are remembered on the machine (`~/.quality-runner/otel/`), so a later export sends only
new ones; a run continued on another machine may send the earlier spans again.

## security — untrusted text, quarantine, guards

Overview: [security.md](security.md). Read by `scripts/checks/check-injection.py` and `scripts/guards/security-guard.py`.

| Key | Values | Meaning |
|---|---|---|
| `security.file` | `<root>/context/{feature}.security.md` | the `## Quarantine` decisions and `## Code suspects` table — never the quarantined text |
| `security.cards_dir` | `<root>/cards/{feature}/` | Phase 5 card observation files, scanned before the main agent reads them |
| `security.quarantine_dir` | `~/.quality-runner/quarantine` | where flagged text goes; outside the repository, readable by the human only (the guard refuses every role) |
| `security.injection_allow` | *list of phrases* | text that is normal for this product (its own AI features); a hit near such a phrase is not flagged. Added on the human's word only; hidden characters are never allowed |
| `security.egress_allow` | *list of hosts* (`*.example.com` allowed) | hosts beyond the built-ins (localhost, GitHub, Atlassian, Figma) and the hosts of `envs.list` / `repos.list` |
| `security.command_allow` | *list of regexes* | shell commands the dangerous-command check lets pass (a project's own installer, say) |
| `security.risky_paths` | *glob list* | changed files that run code at build, install or CI time; a PR that changes one is listed as a code suspect |
| `security.role_tools` | *table* role → capabilities | `read`, `search`, `write` / `write:qa` / `write:context` / `write:tests` (the test paths of a test worktree), `shell` / `shell:scripts`, `device`, `mcp-read`, `mcp`, `web`. Defaults: context-collector — read, search, write:context, mcp-read, shell:scripts · code-mapper and static-verifier — read, search, write:qa, shell · rules-skeptic — read, search, write:qa · live-verifier — read, write:qa, shell, device, mcp-read · work-reviewer and test-reviewer — read, search · test-writer — read, search, write:tests, shell (and runs and commits tests only through the package scripts) |

## envs — environments

One `[[envs.list]]` entry per environment.

| field | example | meaning |
|---|---|---|
| `name` | dev / stage / prod | |
| `base_url` | {https://…} | |
| `api_url` | {https://…/api} | |
| `live_allowed` | yes / no | Phase 5 may act here |
| `write_allowed` | yes / no | Phase 5 may change data here |
| `pr_base_url` / `pr_api_url` | {https://pr-{pr}.dev.example.com} | optional: this environment's preview of a pull request; `{pr}` is the PR number. A run started from a pull request uses the default environment's preview URLs when they are set, otherwise its `base_url` / `api_url` — and in both cases checks that the PR's head commit is what runs there |
| `note` | | e.g. "default Phase 5 ground"; prod: `live_allowed = no`, `write_allowed = no` by default — the only exception is an explicit permission block from the human in chat ([5-host-contract.md](5-host-contract.md)) |

| key | value | meaning |
|---|---|---|
| `envs.default` | {dev} | the run's environment when the command names none (`--env NAME` names another; `scripts/run/run-args.py`) |
| `envs.org_scope` | {single / multiple} | whether a second organization/tenant exists for cross-tenant cases; `single` → such cases are `blocked: no second org` |
| `envs.seed` | {command / human / none} | how to create test data (seed); `none` → only through UI/API under a role |
| `envs.cleanup` | {command / human / none} | how to clean up after yourself |

## roles — roles and test accounts

One `[[roles.list]]` entry per application role (`roles.list`; `scripts/run/api-call.py` and `scripts/run/preflight.py` read the `account` variables).

| field | example | meaning |
|---|---|---|
| `role` | {admin} | |
| `can` | {one phrase} | what the role can do |
| `account` | {$ENV_ADMIN_EMAIL / $ENV_ADMIN_PASS} | **names** of variables, never values |

| key | value | meaning |
|---|---|---|
| `roles.secrets_file` | {.env (gitignored)} | where credentials live (one path, or several separated by commas); the agent reads variable **names** and never prints values to chat |
| `roles.app_role_source` | {DB / JWT claim / …} | where the application role lives (matters when the token carries a different, generic role) |
| `roles.clean_accounts` | {list or none} | accounts that are **not** contaminated (hold only their own role) — for permission cases |

## channels — the "hands" of Phase 5

Each channel: **what** performs the action and **how** under a role. `none` — the channel does not exist; cases of that class
are planned as `manual` (Phase 3) and do **not** go to Phase 5.

| key | value | meaning |
|---|---|---|
| `channels.api` | *table* | the API channel: the keys below |
| `channels.api.tool` | {<login command → token> / curl / mcp / none} | REST/GraphQL call under a role |
| `channels.api.auth` | {Bearer / cookie / basic} | how the session is passed (verify by a smoke call, not from a description); for `scripts/run/api-call.py`: `Bearer` or a header name |
| `channels.api.login_path` | {/api/admin/login / none} | `scripts/run/api-call.py`: the login endpoint (POST, relative to the environment's `api_url`). Set → API cards call `api-call.py --role R METHOD PATH`; the script reads the role's credentials, logs in, caches the token outside the repository (`~/.quality-runner/tokens/`) and prints only status and body |
| `channels.api.login_body` | {{"email": "{user}", "password": "{password}"}} | the login request body; `{user}` / `{password}` are the role's two account variables |
| `channels.api.token_path` | {token / data.accessToken} | dot path of the token in the login response |
| `channels.state.tool` | {<read-only query command> / psql / mcp / none} | reading backend state for cross-checks (Phase 5 Step 5) |
| `channels.state.write` | {no / <command with --seed> / human} | whether writing to state past the UI is allowed (scaffolding only, never the subject of a case) |
| `channels.web.tool` | {playwright-mcp / chrome-mcp / chrome-devtools-mcp / builtin-browser / none} | the canonical browser channel ([web-layer.md](web-layer.md) §1). The guards know each listed tool's tool-name prefix (`chrome-mcp` → `mcp__claude-in-chrome__…`, `playwright-mcp` → `mcp__playwright__…`), so `guards.device_tool_prefixes` is not needed for it; `scripts/run/preflight.py` warns on an unknown one |
| `channels.web.tool_prefix` | {claude-in-chrome / none} | only for a tool outside the known list: the prefix its tools carry (`mcp__<prefix>__…`) |
| `channels.web.login` | {session-reuse / ui-login / <storage-state command> / human} | how to get a browser session under a role. `session-reuse` (recommended): each role is signed in once (by the human at preflight, or per `role_switch`) and the executor uses that session — it never reads a credential, which agent permission checks may refuse mid-run. `ui-login`: the executor reads `roles.secrets_file` and types the password |
| `channels.web.viewport` | {1440x900} | base window |
| `channels.web.role_switch` | {in-session / new-session} | whether the role can change mid-session; `new-session` → Phase 5 cards in blocks per role |
| `channels.web.session_check` | {<command / page snippet> / none} | which account the browser session is signed in as; prints only the account id/email. Phase 5 role re-guard; `none` → read the signed-in user on screen, with a journal line |
| `channels.web.inspect` | {snapshot / screenshot / <command>} | how to read a web screen (accessibility tree, screenshot) — source of selectors and evidence |
| `channels.mobile.tool` | {maestro / appium / detox / manual / none} | execution tool on the device; tool-specific advice is in [mobile-maestro.md](mobile-maestro.md) for `maestro` |
| `channels.mobile.platforms` | {android / ios / both} | |
| `channels.mobile.devices` | {list command / IDs} | how to address a device (two devices → addressing is mandatory) |
| `channels.mobile.build_source` | {command / path / human} | where the build comes from and how to check its freshness against the branch |
| `channels.mobile.build_manifest` | {path pattern, e.g. `{root}/mobile/artifacts/{env}-{os}.json` / none} | build manifest with `gitSha` and `builtAt` per environment and OS — read by the Phase 5 preflight freshness check, the `blocked-*` passport and `scripts/checks/check-blocked-freshness.py`; `none` → freshness is checked by asking the human, and passports say `builtAt unknown` |
| `channels.mobile.login` | {ui-flow / session-inject:<command> / human} | how to sign in under a role on the device |
| `channels.mobile.locators` | {registry / none} | registry of stable selectors (testID), if kept |
| `channels.mobile.inspect` | {<tree/screenshot command>} | how to read the screen (accessibility tree, screenshot) |
| `channels.mobile.device_up` | {<command> / human / none} | bring the device stand (emulator/simulator) up or down, headless and idempotent; `human` → ask the human; `none` → the stand is assumed up before the run |
| `channels.mobile.session_check` | {<command> / none} | who the **app** on the device is signed in as (the session on the device ≠ a minted token); `none` → re-guard the role by reading the active session on screen, with a journal line |
| `channels.mobile.flows_dir` | {folder or none} | where saved flows of the mobile tool live (for re-runs and parity); `none` → flows inline, not saved |
| `channels.test_data_prefix` | {`QA-LIVE-` / own prefix} | prefix of the marker on everything Phase 5 creates: `<prefix>{YYYYMMDD}-` in names and emails, found again by the cleanup. Set it when the project's cleanup already searches for another marker |
| `channels.permissions` | {<show/snapshot/set/diff/restore command> / <same as state.write> / none} | role-permission scaffolding: show → snapshot → change through the same channel the product uses → diff → mandatory restore; `none` → permission cases only on `roles.clean_accounts`, otherwise `blocked-env` |
| `channels.email` | {sandbox / human / none} | inbox for cases with emails |
| `channels.payments` | {test-mode / none} | payment sandbox |
| `channels.webhooks` | {tool / none} | external webhooks and integrations |

## qa — the QA workspace (skill artifacts)

All run state lives in the user's project under these paths, never in the skill or plugin folder.

| key | value (default) | meaning |
|---|---|---|
| `qa.root` | `qa-work` | root of QA artifacts |
| `qa.modules` | {path to a list or an inline list} | product modules (kebab-case) — folder names for notes and test cases, and `Module` tags |
| `qa.feature_notes` | `{root}/feature-notes/{module}/{feature}.md` | feature note; mobile — `{root}/feature-notes/mobile/{module}/{feature}.md` |
| `qa.test_cases` | `{root}/test-cases/{module}/{type}-vX.Y.md` | test-case files; mobile — `{root}/test-cases/mobile/{module}/…` |
| `qa.test_plans` | `{root}/test-plans/{module}/{feature}.md` | one-page test plan of a feature (Phase 3 writes, Phase 6 updates) |
| `qa.coverage_matrix` | `{root}/test-cases/{module}/coverage-matrix.md` | cross-run module rollup; `none` → no module matrix |
| `qa.runs` | `{root}/quality-runner/runs/` | run journals (`{YYYY-MM-DD}-{module}-{platform}.md`) and their `.events.jsonl` |
| `qa.tags` | `{root}/test-cases/_TAGS.md` | tag dictionary (a copy of the template with the project's modules) |
| `qa.templates` | `{root}/templates/` or the skill's `assets/templates/` | where the templates live (note, test case, matrix, bug, journal) |
| `qa.security_backlog` | `{root}/security-backlog.md` | registry of findings unreachable through user flows (backend/authz) that `qa.no_ui_findings` routes away from the run's bugs; every entry a run adds is listed in its Phase 6 report |
| `qa.no_ui_findings` | `bug-with-oracle` | how a **no-UI finding** is counted — one the role reaches only by a direct request under its own credentials (curl, DevTools, the API). Values, exact spelling: `bug-with-oracle` — a bug of the feature (`new-bug`) when the ticket, the documentation or the permission matrix states the refusal / limit the server breaks (the oracle quote with source goes under Expected), else the security backlog · `ui-only-bug-in-security` — only UI-reachable findings are bugs, every no-UI finding goes to the security backlog · `always-bug` — every no-UI authorization breach is a bug, even without an oracle; the draft marks the expectation "from code, to confirm" · `ask` — Phase 6 shows each such finding at its gate and the human decides. Routing for one finding: `scripts/cases/route-no-ui.py --oracle yes\|no`; an unknown value is a config error (exit 3). See "No-UI findings" below |
| `qa.improvements` | `{root}/quality-runner/improvements.md` | queue of edits to the skill itself |
| `qa.knowledge` | `{root}/knowledge/` | project knowledge saved from the human's Phase 2 answers: `invariants.md` (domain rules) and `permissions.md` (role × action), checked by `scripts/checks/check-knowledge.py`. Written only by the run, after the human's OK; the team's own documents in `truth.invariants` / `truth.permissions_matrix` stay read-only sources |
| `qa.cheatsheets` | `{root}/cheatsheets/` or `none` (default) | optional project cheatsheets; the method works without them. If the project keeps them, phases may point the agent to files with these names: `runtime-vs-declared.md` · `state-transition-lifecycle.md` · `legacy-vs-current.md` · `live-verification-grounding.md` · `edge-case-taxonomy.md`. A missing file = `none` for that reference; no phase rule exists only in a cheatsheet |
| `qa.known_bugs` | {path or none} | tracker export as a **file** on disk (input to Phase 3: Input and Step 5, the `blocked-by-bug-{ID}` tag); `none` → only `tracker.search`, and if that is `none`/`human` too, dedup is skipped with a line in the report |
| `qa.executor_agent` | {role name / general} | Phase 5 executor (light model, tools limited to reading and commands); `general` → a general sub-agent with [5-executor-standard.md](5-executor-standard.md) in its brief |
| `qa.mobile_notes_subdir` | `mobile` | script setting: sub-folder of the feature-notes base for mobile notes (`feature-notes/<this>/{module}/{feature}.md`) |
| `qa.mobile_test_cases_subdir` | `mobile` | script setting: the same for mobile test-case files and their module matrices |
| `qa.mobile_artifacts` | `{root}/mobile/artifacts/` | script setting: folder of mobile build manifests and evidence; the fallback for `channels.mobile.build_manifest` |
| `qa.mobile_manifest_pattern` | `{env}-{os}.json` | script setting: manifest file name inside `qa.mobile_artifacts` (used when `channels.mobile.build_manifest` is `none`) |
| `qa.run_events_buffer` | `none` | script setting: machine-local buffer of run events before a session writes its journal; `none` → `~/.quality-runner/run-events` (or `$QA_RUN_EVENTS_DIR`) |
| `qa.mobile_registry` | `{root}/mobile/` or `none` | mobile coverage accounting. Phases refer to files by name: `coverage-matrix.md` · `coverage-balance.md` · `module-classification.md` · `modules-dimension.md` · `parity-experiment.tsv` · `fork-map.md`. A missing file = `none` |

## git — conventions

| key | value | meaning |
|---|---|---|
| `git.main_branch` | {main} | trunk of the QA repository |
| `git.worktree_per_session` | {yes / no} | whether every run lives in its own worktree |
| `git.worktree_setup` | {command or none} | what to run after entering a worktree (bring in ignored sub-repositories, build manifests, …); a non-zero exit stops a mobile run |
| `git.sync` | {command / plain} | sync wrapper; `plain` → ordinary `git add/commit/push` over an explicit list of paths |
| `git.commit_prefix` | {rule or none} | commit format; gate commits always start with `P{N}:` ([markers.md](markers.md)) |
| `git.product_branch_pattern` | {regex or none} | branch naming in the product repositories (Phase 1 Step 1.5) |
| `git.product_flow` | {feature → stage → release} | the path of code to an environment (which branch is on which environment) |

## gates — where a run stops for the human

| key | value | meaning |
|---|---|---|
| `gates.mode` | {single-approval / every-phase} | `every-phase` stops after every phase. `single-approval` (default) asks once after Define, then before a Phase 5 plan that writes, at the Phase 6 closing, and whenever something needs the human (SKILL.md "Single approval"); the web app starts each next phase by itself. The command's `--gates` wins over this key, and the run journal's `gates:` holds for later sessions |

## automation — where generated tests go

Optional: the defaults need no setup. `scripts/automation/automation-target.py` prints the resolved values; `--repo`
and `--lang` override them for one run. When more than one repository or test folder fits, it lists them and the human
chooses.

| key | default | meaning |
|---|---|---|
| `automation.repo` | `product` | `product`, a name from `repos.list`, or a path to another repository. `product` = the product repository that already has Playwright tests; if none has, the `frontend` or `monorepo` row; with no such row, the `backend` row |
| `automation.folder` | `auto` | a folder inside that repository. `auto` = the existing Playwright folder, else a new `e2e/` with its own dependencies |
| `automation.language` | `auto` | `typescript`, `python` or `auto`: `playwright.config.*` means TypeScript, `pytest-playwright` in the Python dependencies means Python; with neither, TypeScript |
| `automation.repeat` | `3` | times a new test must pass in a row |
| `automation.pause_seconds` | `0` | seconds between two test runs in `check-tests.py`, for an app with a request limit; above `0` each repeat is a run of its own |
| `automation.max_attempts` | `5` | failed attempts per test file before the run stops and asks |
| `automation.branch_pattern` | `qa/{feature}-tests` | the branch the tests are written on |
| `automation.extra_rules` | `[]` | optional rules of `check-test-rules.py` to turn on: `fixtures-import`, `page-assert` (both assume the layout of a new `e2e/`) |
| `automation.rules_off` | `[]` | rules of `check-test-rules.py` to turn off, by name (`--list` prints them, and `unrecorded-locator`, which the commit and run checks add); the human's decision |
| `automation.map` | `<root>/automation/{feature}.md` | the plan and case-to-test map of a feature; `check-automation-map.py` checks it |
| `automation.locators` | `<root>/locators/{feature}/{screen}.md` | the locators explored in the live app, one file per screen; scanned before the main agent reads them; `check-locators.py` checks them |

## guards — mechanisms (optional; all may be `none`)

Package scripts in `scripts/` do not need a key: they ship with the skill. These keys name **project** mechanisms.

| key | value | meaning |
|---|---|---|
| `guards.stop_gate` | {hook command / none} | a stop hook that keeps the session working mid Phase 5; the package one is `scripts/guards/live-stop-gate.py`; `none` → Phase 5 Step 4 discipline is held by prose and the journal records it as a risk |
| `guards.decision_list_check` | {command / none} | deterministic check of the Phase 2 decision list (package: `scripts/checks/check-decision-list.py`) |
| `guards.coverage_matrix_gen` | {command / none} | generator of the coverage matrix from journals; `none` → the matrix is kept by hand in Phase 6 |
| `guards.doctor` | {command(s) / none} | artifact integrity check before a commit; several commands separated by `;`; `none` → the human checks at the gate |
| `guards.docs_drift` | {command / none} | deterministic check of documentation drift against the module note (Phase 1 Step 0.5); `none` → drift is judged by reading dates/history of source of truth #1 |
| `guards.parity_run` | {command / none} | parity-run wrapper: one scenario on both platforms; `none` → "same scenario, same order" is done by hand |
| `guards.env_lock` | {command / none} | occupancy of an environment or device across parallel sessions; `none` → Phase 5 preflight starts with the next signal |
| `guards.env_overview` | {command / none} | environment overview: what the session can do by itself on this machine and what needs the human once; `none` → the list of `cfg.channels.*`, read once at start |
| `guards.locator_lookup` | {command / none} | lookup of a composite selector by name (mobile) |
| `guards.geometry_check` | {command / none} | measuring element geometry from a screenshot or tree |
| `guards.context_meter` | {command / none} | prints the session's current and peak context, for Phase 5 batch boundaries; `{session}` is filled in. Claude Code: `python3 ${CLAUDE_PLUGIN_ROOT}/adapters/claude-code/transcript.py context {session}` (exit 2 = over `guards.context_budget`); `none` → the agent environment's own context indicator |
| `guards.context_budget` | {150000} | tokens of main-session context. Phase 5 closes a card batch when the context passes it (every call re-reads the whole context, so a long session costs most), and the gate's `Tokens:` line warns when a phase's peak went over it; `0` = off |
| `guards.gesture_check` | {command / none} | static check of gesture steps in saved mobile flows (swipe/scroll targets and directions); `none` → reviewed by reading |

### Script settings in `guards` (read by `scripts/`)

Settings of the package's own gates. Defaults suit a project that follows the method's layout; set them only to name the
project's tools, paths or adoption dates. Dates are `YYYY-MM-DD`; `none` = check everything.

| key | default | meaning |
|---|---|---|
| `guards.executor_actor` | `live-verifier` | the role name allowed to drive devices and browsers in the Phase 5 window (`live-executor-guard.py`) |
| `guards.skeptic_actor` | `rules-skeptic` | the role name `skeptic-guard.py` isolates in Phase 2 |
| `guards.skeptic_zones_web` | `[]` *list* | path prefixes of the code under test for web notes, closed to the skeptic when the note cites a file in them |
| `guards.skeptic_zones_mobile` | `[]` *list* | the same for mobile notes |
| `guards.skeptic_open_prefixes` | `[]` *list* | prefixes inside the zones that stay open (the legacy oracle, shared UI) |
| `guards.skeptic_open_substrings` | `[]` *list* | path fragments that stay open (e.g. initial migrations) |
| `guards.skeptic_component_dir_patterns` | `[]` *list* | regexes of code folders closed ENTIRELY when a cited file lies in them |
| `guards.skeptic_mcp_allow` | `[]` *list* | regexes of read-only tool names (e.g. a tracker's read tools) the skeptic may call; default — none |
| `guards.skeptic_allow_tools` | `["ToolSearch", "TodoWrite", "SubagentHandback", "StructuredOutput"]` *list* | service tools of kind "other" the skeptic may call |
| `guards.skeptic_state_dir` | `none` | where `skeptic-guard.py arm` keeps its state; `none` → `~/.quality-runner/skeptic` |
| `guards.stop_gate_zones` | `[]` *array of tables* | more runs the stop gate keeps alive besides Phase 5 (`live-stop-gate.py`). One `[[guards.stop_gate_zones]]` table per zone: `dir` (journals folder), `glob` (default `*.md`), `prefix` (marker prefix: `<!-- REG-PLAN session=<id> units=N -->`, `REG-UNIT n=N`, `REG-CLOSED`, `REG-ABORTED reason="…"`), `live` (regexes of a line that shows the run is live, e.g. a table row `^\|\s*\**CELL-\d+`; a `PLAN` marker counts too), `unit` (noun in the reminder, default `unit`), `rule` (where the project states the rule). Same counter and three reminders as Phase 5; `[]` → only Phase 5 |
| `guards.stop_gate_state_dir` | `none` | reminder counter of `live-stop-gate.py`; `none` → `~/.quality-runner/stop-gate` |
| `guards.device_commands` | `[]` *list* | shell command words that drive a device (e.g. `adb`, `maestro`) — only the executor may run them in the Phase 5 window |
| `guards.device_tool_prefixes` | `[]` *list* | tool-name prefixes of device and browser channels (added to `channels.*.tool`) |
| `guards.device_command_patterns` | `[]` *list* | extra regexes for project device wrappers (the `cfg.channels.mobile.*` commands) |
| `guards.executor_blind_paths` | `[]` *list* | extra path regexes the executor must never read; the test-case files, notes and journals are always blind |
| `guards.channel_command_patterns` | `{}` *table* | `run-events.py`: channel name → regex (or list) of shell commands that count as that channel. Built in, no setting needed: `rest` = `curl`, an inline HTTP sender in a script (python `http.client` / `urllib.request` / `requests` / `httpx`, node `fetch` / `axios`, `wget`, HTTPie) and the program + script of `channels.api.tool` when it is a wrapper command |
| `guards.channel_tool_prefixes` | `{}` *table* | `run-events.py`: channel name → tool-name prefix (or list) |
| `guards.ratchet_since` | `none` | test-case files created before this date are not held to the coverage-map and tag checks (`check-coverage-map.py`, `check-tc-tags.py`) |
| `guards.decision_list_since` | `none` | notes created before this date skip the decision-list presence check (`check-decision-list.py`) |
| `guards.decision_list_content_since` | `none` | notes created before this date skip the content check of 🔴 items (legacy line, disposition, query) |
| `guards.decision_list_non_oracle_paths` | `[]` *list* | path fragments whose citations are not an independent oracle (e.g. a migrated copy of legacy code) |
| `guards.blocked_passport_since` | `none` | runs before this date are exempt from the `blocked-*` passport check (`check-blocked-freshness.py`) |
| `guards.matrix_debt_modules` | `[]` *list* | modules whose missing module matrix is known debt: shown, not failed (`check-module-matrix.py`) |
| `guards.big_file_chars` | `40000` | Claude Code adapter (`output-hygiene.py`): a whole-file read of a note or test-case file larger than this many characters is refused — read it by section (`note-section.py`, `tc.py`) |
| `guards.output_cap_tool_patterns` | `[]` *list* | Claude Code adapter (`output-hygiene.py`): regexes searched in the tool name (`re.search`) — matching tools have their output capped; the full output goes to `<qa.root>/.tool-output/` and the agent gets a short head; default — no tool |
| `guards.output_cap_chars` | `6000` | Claude Code adapter: the size above which the output of a tool matching `output_cap_tool_patterns` is cut |
| `guards.frame_tools` | `[]` *list* | Claude Code adapter (`output-hygiene.py`): regexes that must match the WHOLE tool name (`re.fullmatch`) of a tool returning a screenshot or UI dump; default — none, the frame budget is off |
| `guards.frames_per_card` | `2` | Claude Code adapter: at most this many `frame_tools` calls per Phase 5 card for the main session (the counter resets at a `P5-CARD` / `P5-DISPATCHER` marker) |
| `guards.frames_per_agent` | `2` | Claude Code adapter: at most this many `frame_tools` calls per sub-agent run |
| `guards.require_agent_model` | `no` | Claude Code adapter (`agent-model-guard.py`): `yes` → a sub-agent spawn without an explicit model, or with a model other than its role's in `models.roles`, is refused; `no` → the model used is only recorded in the run events |

**Contract check** — every key the scripts read is documented here (run from the skill folder; prints nothing when complete):

```bash
python3 - <<'PY'
import re, glob, sys
sys.path.insert(0, "scripts/lib"); import _config
keys = {f"{s}.{k}" for s, t in _config.DEFAULTS.items() for k in t}
for f in glob.glob("scripts/*/*.py"):
    keys |= set(re.findall(r'"((?:project|repos|truth|tracker|tms|envs|roles|channels|qa|git|guards)\.[a-z_.]+)"', open(f).read()))
doc = open("references/config.md").read()
print("\n".join(sorted(k for k in keys if f"`{k}`" not in doc)))
PY
```

## Filled-in provenance

The template ends with a `[meta]` table: `filled` (date), `by` (human + agent) and `sources` — for every key whether its value
is `auto` (found in the folder), `asked` (the human's answer) or `default` (the skill's default). `asked` values are verified by
the human. `auto` values are confirmed by the human at the setup gate (the agent showed the finding, the human said OK). A key
without a source mark is not filled.

## No-UI findings — `qa.no_ui_findings`

| Value | oracle states the limit | no oracle | risk of the choice |
|---|---|---|---|
| `bug-with-oracle` (default) | `new-bug`, oracle quote under Expected | security backlog | a hole no source documents waits in the backlog until someone reads it |
| `ui-only-bug-in-security` | security backlog | security backlog | a refusal the product promises but the server does not enforce is not filed unless someone triages the backlog |
| `always-bug` | `new-bug`, oracle quote | `new-bug`, Expected "from code, to confirm" (`level: code-only`) | tickets may carry expectations taken from the code alone |
| `ask` | the human decides at the Phase 6 gate | the human decides at the Phase 6 gate | one more decision per finding at the gate |

Whatever the value: Phases 2–3 never drop a no-UI finding — a candidate bug (`new-bug` or `ask`) gets a rule on the
decision list and a request-level case with a control; a backlog-bound one gets an entry in `qa.security_backlog` with
the channel and the threat model. The Phase 6 report always carries the line `Security backlog: N` with the entries
this run added, and the human may move any of them to the bugs at the gate. Phase 6 labels: `🔑 no UI · oracle` (a
bug with an oracle), `🔑 no UI · code` (an `always-bug` finding without an oracle), `⛔ no UI` (backlog).

## Degradation — what the skill does when a capability is missing

| key = `none` / `human` | consequence |
|---|---|
| `channels.api.tool = none` | "under a role through the API" cases are planned `manual`; Phase 5 does not take them |
| `channels.state.tool = none` | Phase 5 state cross-checks only through the UI and API responses; a "state in the DB" verdict → `REQUIRES CLARIFICATION` |
| `channels.state.write = no` | seeding past the UI is forbidden; case preconditions are created through UI/API under a role or `envs.seed` |
| `channels.web.tool = none` | web Phase 5 = a `manual` list for the human; Phases 1–4 and 6 work |
| `channels.web.role_switch = new-session` | Phase 5 cards are grouped in blocks per role; a role change = a new session |
| `channels.mobile.tool = none` | the mobile layer only in analysis and planning; mobile Phase 5 = `manual` |
| `channels.mobile.tool = manual` | the human executes Phase 5 from the agent's cards; the agent writes the journal from their words, marked `executed by: human` |
| `channels.email / payments / webhooks = none` | the corresponding cases are `blocked: no channel` with an explicit reason |
| `truth.permissions_matrix = none` | permission cases are still mapped (Phase 1), written (Phase 3) and run (Phase 5); only their expected result changes: it is read from the code (oracle level `code-only`, since testing the code against itself would agree with its bugs), so each permission rule goes to the Phase 2 decision list as `REQUIRES CLARIFICATION`; a rule the human answers there has its expected result, an unanswered one keeps `REQUIRES CLARIFICATION` in its Phase 3 cases. No permission is invented. A short matrix the human dictates at setup saves these questions on every run |
| `truth.api_spec = none` | the Phase 2 oracle only from code + documentation in `truth.sources`; level `code-only` is more frequent |
| `truth.data_layer = none` | the "data-layer permissions" axis is absent; no no-UI findings of that class reach the bugs or the security backlog |
| `repos.list[].history = snapshot` | Phase 1 Step 1.5 time grounding is unavailable; "on purpose or debt" → `REQUIRES CLARIFICATION`; `task-commits-check.py` does not search that repository and says so |
| `repos.list[].history = shallow` | Phase 1 Step 1.5 dates code only back to the cut (the note names the cut date); a claim about code last changed before the cut is downgraded as for `snapshot`; `task-commits-check.py` prints the cut and warns that "0 commits" or "outside the slice" near it may be wrong |
| `repos.local_run = no` | Phase 1 is static analysis; the live system is only `envs.default` |
| `context.jira.read` resolves to `human` | Step 0 asks the human to paste the ticket, its comments and its links; the items say `Source: human paste` |
| `context.github.read = none` | no pull requests are read; the Connections row says `not-configured` and the gate shows it |
| `tracker.read = human` | the agent asks the human to paste the ticket text; the source in the note is "from the human's words/paste" |
| `tracker.search = none` | Phase 6 dedup is skipped; the report says "duplicates not checked" |
| `tracker.create = human` | Phase 6 hands the draft to chat; the human creates the ticket |
| `tms.handoff = none` | test cases live only in the markdown files; Phase 3 does not export |
| `tms.results = none` | Phase 6 does not export results; the TMS run, if any, is updated by the human from the report |
| `envs.org_scope = single` | cross-tenant cases are `blocked: no second org` |
| `envs.seed = none` | preconditions only through UI/API under a role; long preconditions → `deferred` with a reason |
| `guards.stop_gate = none` | Phase 5 "cards back to back" discipline is held by prose; the journal gets `stop-gate: none`; Phase 6 counts stops at a card boundary as skill gaps |
| `guards.coverage_matrix_gen = none` | the coverage matrix is updated by hand in Phase 6 from the template |
| `guards.decision_list_check = none` | the human checks the Phase 2 decision list at the gate without a deterministic hint |
| `guards.doctor = none` | artifact integrity is not checked automatically before a commit |
| `git.worktree_per_session = no` | the run lives in the current folder; the dispatcher's workspace step is skipped |
| `git.sync = plain` | commits with plain git over an explicit list of paths; `git add -A` is forbidden |
| `qa.cheatsheets / qa.mobile_registry = none` | references to project cheatsheets and registries are skipped; the method in the phases is self-contained |
| `qa.coverage_matrix = none` | Phase 6 skips the module coverage-matrix update and says so in the report |
