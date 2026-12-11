# Project config — the contract

The project config, `feature-flow.toml`, is the **only** place where the method learns about the project: paths, tools,
environments, roles, tracker, test management system. Phases refer to its keys as `cfg.<section>.<key>` and hold no project specifics themselves.
The first run creates the file ([setup.md](setup.md)); the template is
[`assets/feature-flow.toml.template`](../assets/feature-flow.toml.template). Scripts read the same file.

- `none` is a legitimate value: "this project has no such capability". Every phase has a described degradation for it
  (table at the end of this file).
- `human` means "a person does this action at the agent's request": the agent words the request and waits for the result.
- ⛔ No secrets in the config (passwords, tokens, keys). Only the **name** of the file or variable that holds them.

## Contents
- File location and shape
- project · repos · truth · tracker · tms · envs · roles · channels · qa · git · guards
- Filled-in provenance
- No-UI findings — `qa.no_ui_findings`
- Degradation — what the skill does when a capability is missing

## File location and shape

Search order (the first found wins): `feature-flow.toml` at the root of the folder the skill runs in →
`{qa.root}/feature-flow.toml` for the default `qa.root` → any `*/feature-flow.toml` at depth ≤ 3 → a path the human
passes explicitly (`/qa-feature-flow setup --config <path>`). Details: [setup.md](setup.md) Step 0.

TOML, one table per top-level section: `project`, `repos`, `truth`, `tracker`, `tms`, `envs`, `roles`, `channels`, `qa`, `git`,
`guards`. A dotted key is a nested table: `cfg.channels.web.tool` is `tool` in `[channels.web]`. Row lists (repositories,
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
| `repos.read_via` | {direct / <command>} | how to read code and git: `direct` (plain `git -C`, file reads) or a wrapper when direct access is blocked. A wrapper provides the actions `branches` · `ticket` · `contains` · `log` · `drift` · `show` · `grep` · `where` · `archive`, called as `{read_via} <action> …`; their plain-git equivalents for `direct` are in Phase 1 Step 1.5 |
| `repos.deployed_ref` | {command / endpoint / none} | how to learn which commit or branch is deployed on an environment (e.g. a health endpoint returning the sha); also the input for drift (deployed vs branch) |
| `repos.migrations_dir` | `migrations` | script setting: the migrations folder inside the `backend` repo of `repos.list`; `scripts/anchors-check.py` reads SQL `*/up.sql` or Alembic revisions `*.py` there (e.g. `app/alembic/versions`). Other schema sources (Prisma `schema.prisma`, Django or Rails migrations) give the script no verdict (exit 4), which is the honest answer: anchor completeness is then checked by hand at the Phase 1 gate. A reader for such a format is added when a project on that stack uses the package |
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
| `tracker.read` | {mcp:<tool> / <command> / human} | how to read a ticket's title, description and comments |
| `tracker.search` | {mcp:<tool> / <command> / human / none} | how to search for duplicates before a ticket |
| `tracker.create` | {mcp:<tool> / <command> / human} | how to create a bug; by default the draft goes **to chat**, creation only after the human's OK |
| `tracker.bug_template` | {path} | bug report template (default: a copy of `assets/templates/_BUG_REPORT_TEMPLATE.md` in `qa.templates`) |
| `tracker.bug_language` | {en / uk} | ticket language (may differ from `project.language`) |
| `tracker.assignee_rule` | {rule or none} | default assignee (e.g. "mobile — X, backend/web — Y") |
| `tracker.ticket_branch_pattern` | {regex or none} | how a ticket links to a branch or commit (Phase 1 Step 1.5 "are the task's commits in the tree") |

## tms — test management system

Where test cases live besides the markdown file (TestRail, Zephyr, Xray, Qase, Testmo, …). The markdown test-case file
stays the **source of truth**: the agent writes and checks cases there; the TMS gets a copy. `scripts/tc-export.py`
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

## envs — environments

One `[[envs.list]]` entry per environment.

| field | example | meaning |
|---|---|---|
| `name` | dev / stage / prod | |
| `base_url` | {https://…} | |
| `api_url` | {https://…/api} | |
| `live_allowed` | yes / no | Phase 5 may act here |
| `write_allowed` | yes / no | Phase 5 may change data here |
| `note` | | e.g. "default Phase 5 ground"; prod: `live_allowed = no`, `write_allowed = no` by default — the only exception is an explicit permission block from the human in chat ([5-host-contract.md](5-host-contract.md)) |

| key | value | meaning |
|---|---|---|
| `envs.default` | {dev} | Phase 5 environment when the human named no other |
| `envs.org_scope` | {single / multiple} | whether a second organization/tenant exists for cross-tenant cases; `single` → such cases are `blocked: no second org` |
| `envs.seed` | {command / human / none} | how to create test data (seed); `none` → only through UI/API under a role |
| `envs.cleanup` | {command / human / none} | how to clean up after yourself |

## roles — roles and test accounts

One `[[roles.list]]` entry per application role.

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
| `channels.api.tool` | {<login command → token> / curl / mcp / none} | REST/GraphQL call under a role |
| `channels.api.auth` | {Bearer / cookie / basic} | how the session is passed (verify by a smoke call, not from a description) |
| `channels.state.tool` | {<read-only query command> / psql / mcp / none} | reading backend state for cross-checks (Phase 5 Step 5) |
| `channels.state.write` | {no / <command with --seed> / human} | whether writing to state past the UI is allowed (scaffolding only, never the subject of a case) |
| `channels.web.tool` | {playwright-mcp / chrome-mcp / builtin-browser / none} | the canonical browser channel ([web-layer.md](web-layer.md) §1) |
| `channels.web.login` | {<storage-state command> / ui-login / human} | how to get a browser session under a role |
| `channels.web.viewport` | {1440x900} | base window |
| `channels.web.role_switch` | {in-session / new-session} | whether the role can change mid-session; `new-session` → Phase 5 cards in blocks per role |
| `channels.web.session_check` | {<command / page snippet> / none} | which account the browser session is signed in as; prints only the account id/email. Phase 5 role re-guard; `none` → read the signed-in user on screen, with a journal line |
| `channels.web.inspect` | {snapshot / screenshot / <command>} | how to read a web screen (accessibility tree, screenshot) — source of selectors and evidence |
| `channels.mobile.tool` | {maestro / appium / detox / manual / none} | execution tool on the device; tool-specific advice is in [mobile-maestro.md](mobile-maestro.md) for `maestro` |
| `channels.mobile.platforms` | {android / ios / both} | |
| `channels.mobile.devices` | {list command / IDs} | how to address a device (two devices → addressing is mandatory) |
| `channels.mobile.build_source` | {command / path / human} | where the build comes from and how to check its freshness against the branch |
| `channels.mobile.build_manifest` | {path pattern, e.g. `{root}/mobile/artifacts/{env}-{os}.json` / none} | build manifest with `gitSha` and `builtAt` per environment and OS — read by the Phase 5 preflight freshness check, the `blocked-*` passport and `scripts/check-blocked-freshness.py`; `none` → freshness is checked by asking the human, and passports say `builtAt unknown` |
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
| `qa.coverage_matrix` | `{root}/test-cases/{module}/coverage-matrix.md` | cross-run module rollup; `none` → no module matrix |
| `qa.runs` | `{root}/feature-flow/runs/` | run journals (`{YYYY-MM-DD}-{module}-{platform}.md`) and their `.events.jsonl` |
| `qa.tags` | `{root}/test-cases/_TAGS.md` | tag dictionary (a copy of the template with the project's modules) |
| `qa.templates` | `{root}/templates/` or the skill's `assets/templates/` | where the templates live (note, test case, matrix, bug, journal) |
| `qa.security_backlog` | `{root}/security-backlog.md` | registry of findings unreachable through user flows (backend/authz) that `qa.no_ui_findings` routes away from the run's bugs; every entry a run adds is listed in its Phase 6 report |
| `qa.no_ui_findings` | `bug-with-oracle` | how a **no-UI finding** is counted — one the role reaches only by a direct request under its own credentials (curl, DevTools, the API). Values, exact spelling: `bug-with-oracle` — a bug of the feature (`new-bug`) when the ticket, the documentation or the permission matrix states the refusal / limit the server breaks (the oracle quote with source goes under Expected), else the security backlog · `ui-only-bug-in-security` — only UI-reachable findings are bugs, every no-UI finding goes to the security backlog · `always-bug` — every no-UI authorization breach is a bug, even without an oracle; the draft marks the expectation "from code, to confirm" · `ask` — Phase 6 shows each such finding at its gate and the human decides. Routing for one finding: `scripts/route-no-ui.py --oracle yes\|no`; an unknown value is a config error (exit 3). See "No-UI findings" below |
| `qa.improvements` | `{root}/feature-flow/improvements.md` | queue of edits to the skill itself |
| `qa.cheatsheets` | `{root}/cheatsheets/` or `none` (default) | optional project cheatsheets; the method works without them. If the project keeps them, phases may point the agent to files with these names: `runtime-vs-declared.md` · `state-transition-lifecycle.md` · `legacy-vs-current.md` · `live-verification-grounding.md` · `edge-case-taxonomy.md`. A missing file = `none` for that reference; no phase rule exists only in a cheatsheet |
| `qa.known_bugs` | {path or none} | tracker export as a **file** on disk (input to Phase 3: Input and Step 5, the `blocked-by-bug-{ID}` tag); `none` → only `tracker.search`, and if that is `none`/`human` too, dedup is skipped with a line in the report |
| `qa.executor_agent` | {role name / general} | Phase 5 executor (light model, tools limited to reading and commands); `general` → a general sub-agent with [5-executor-standard.md](5-executor-standard.md) in its brief |
| `qa.mobile_notes_subdir` | `mobile` | script setting: sub-folder of the feature-notes base for mobile notes (`feature-notes/<this>/{module}/{feature}.md`) |
| `qa.mobile_test_cases_subdir` | `mobile` | script setting: the same for mobile test-case files and their module matrices |
| `qa.mobile_artifacts` | `{root}/mobile/artifacts/` | script setting: folder of mobile build manifests and evidence; the fallback for `channels.mobile.build_manifest` |
| `qa.mobile_manifest_pattern` | `{env}-{os}.json` | script setting: manifest file name inside `qa.mobile_artifacts` (used when `channels.mobile.build_manifest` is `none`) |
| `qa.run_events_buffer` | `none` | script setting: machine-local buffer of run events before a session writes its journal; `none` → `~/.qa-feature-flow/run-events` (or `$QA_RUN_EVENTS_DIR`) |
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

## guards — mechanisms (optional; all may be `none`)

Package scripts in `scripts/` do not need a key: they ship with the skill. These keys name **project** mechanisms.

| key | value | meaning |
|---|---|---|
| `guards.stop_gate` | {hook command / none} | a stop hook that keeps the session working mid Phase 5; the package one is `scripts/live-stop-gate.py`; `none` → Phase 5 Step 4 discipline is held by prose and the journal records it as a risk |
| `guards.decision_list_check` | {command / none} | deterministic check of the Phase 2 decision list (package: `scripts/check-decision-list.py`) |
| `guards.coverage_matrix_gen` | {command / none} | generator of the coverage matrix from journals; `none` → the matrix is kept by hand in Phase 6 |
| `guards.doctor` | {command(s) / none} | artifact integrity check before a commit; several commands separated by `;`; `none` → the human checks at the gate |
| `guards.docs_drift` | {command / none} | deterministic check of documentation drift against the module note (Phase 1 Step 0); `none` → drift is judged by reading dates/history of source of truth #1 |
| `guards.parity_run` | {command / none} | parity-run wrapper: one scenario on both platforms; `none` → "same scenario, same order" is done by hand |
| `guards.env_lock` | {command / none} | occupancy of an environment or device across parallel sessions; `none` → Phase 5 preflight starts with the next signal |
| `guards.env_overview` | {command / none} | environment overview: what the session can do by itself on this machine and what needs the human once; `none` → the list of `cfg.channels.*`, read once at start |
| `guards.locator_lookup` | {command / none} | lookup of a composite selector by name (mobile) |
| `guards.geometry_check` | {command / none} | measuring element geometry from a screenshot or tree |
| `guards.context_meter` | {command / none} | prints the session's peak context, for Phase 5 batch boundaries; `none` → the agent environment's own context indicator |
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
| `guards.skeptic_state_dir` | `none` | where `skeptic-guard.py arm` keeps its state; `none` → `~/.qa-feature-flow/skeptic` |
| `guards.stop_gate_zones` | `[]` *array of tables* | more runs the stop gate keeps alive besides Phase 5 (`live-stop-gate.py`). One `[[guards.stop_gate_zones]]` table per zone: `dir` (journals folder), `glob` (default `*.md`), `prefix` (marker prefix: `<!-- REG-PLAN session=<id> units=N -->`, `REG-UNIT n=N`, `REG-CLOSED`, `REG-ABORTED reason="…"`; the old Ukrainian keywords are accepted), `live` (regexes of a line that shows the run is live, e.g. a table row `^\|\s*\**CELL-\d+`; a `PLAN` marker counts too), `unit` (noun in the reminder, default `unit`), `rule` (where the project states the rule). Same counter and three reminders as Phase 5; `[]` → only Phase 5 |
| `guards.stop_gate_state_dir` | `none` | reminder counter of `live-stop-gate.py`; `none` → `~/.qa-feature-flow/stop-gate` |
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
| `guards.require_agent_model` | `no` | Claude Code adapter (`agent-model-guard.py`): `yes` → a sub-agent spawn without an explicit model is refused |

**Contract check** — every key the scripts read is documented here (run from the skill folder; prints nothing when complete):

```bash
python3 - <<'PY'
import re, glob, sys
sys.path.insert(0, "scripts"); import _config
keys = {f"{s}.{k}" for s, t in _config.DEFAULTS.items() for k in t}
for f in glob.glob("scripts/*.py"):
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
