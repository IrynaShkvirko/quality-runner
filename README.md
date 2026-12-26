# quality-runner

An AI-agent QA workflow that takes **one feature** — a ticket (key or URL), a feature name or a pull request — from
reading the code to a triaged bug report, checked on the environment you name (or your default one). The agent does the research, writes the test cases, checks them against the code and
on a live environment, and drafts the bugs; **you decide at a gate between phases**. Deterministic scripts and hooks
hold the rules that prose alone does not: nothing is skipped, nothing is written to your tracker without your OK, and
text from tickets or pages never steers the agent.

**Who it is for.** A QA engineer (or a developer doing QA) who wants a feature tested thoroughly and traceably, with
the agent doing the legwork and a human owning every decision.

**What you get for a feature:**

- a **context file** — the ticket, its comments, linked issues, pull requests and Figma frames, each with a read
  status, so you know what the agent did and did not read;
- a **feature note** — what the code actually does (a map with `file:line`), the business rules with their sources,
  and a decision list of what only you can settle;
- a **test-case file** with a coverage map, a static verdict per case (what the code already decides) and live
  verdicts with evidence from a real environment;
- **bugs** — drafted, checked for duplicates in your tracker and created only after your OK; a summary comment on the
  ticket, if you want it;
- a shareable **run report** (Markdown + JSON) for people who were not at the gates;
- a **run journal** and a harness-written **event file**: what happened, who decided what, tokens and cost per phase.

## Contents

- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Install in Claude Code](#install-in-claude-code)
- [Set up on your own project](#set-up-on-your-own-project)
- [Using it](#using-it)
- [Safety and security](#safety-and-security)
- [Costs, tokens and budgets](#costs-tokens-and-budgets)
- [Observability](#observability)
- [Troubleshooting](#troubleshooting)
- [Use in other agents](#use-in-other-agents)
- [Enforcement levels L0–L3](#enforcement-levels-l0l3)
- [When a capability is missing](#when-a-capability-is-missing)
- [Platforms](#platforms)
- [Update and uninstall](#update-and-uninstall)
- [Repository layout](#repository-layout)
- [Development](#development)
- [Status](#status)
- [Licence](#licence)

## How it works

Six phases, one human gate after each. One phase runs in one agent session; the next session picks up the state from
the files, so a run can stop and continue any time.

| Phase | What it answers | Output | Your gate decision |
|---|---|---|---|
| 1 Explore | What does the code do now, and where is the boundary of what we test? | context file; feature note: code map, anchors, limits | the scope |
| 2 Define | What *should* it do? A validated oracle, with sources outside the code | rules block + decision list | bug or design, unconfirmed rules, open questions |
| 3 Design | How do we check every rule, human task and anchor? | test-case file with a coverage map | the set of cases and their form |
| 4 Verify | Which cases can the code already decide? | a static verdict per case + the remainder for live checks | what goes live |
| 5 Execute | What happens on a real environment? | live verdicts with evidence | the action plan, then the results |
| 6 Report | What do we report, and how? | bug table, run report, tracker writes, closing | which bugs to file, the summary comment, publishing |

A visual walkthrough — [`docs/how-it-works.html`](docs/how-it-works.html) — covers the same ground with a clickable
diagram.

**The pieces:**

- **The method** — an Agent Skill in [`skills/quality-runner/`](skills/quality-runner/SKILL.md) (open
  [Agent Skills](https://agentskills.io/specification) format): `SKILL.md` is the dispatcher, `phases/` the method of each
  phase, `references/` the rules, `assets/` the report forms and templates.
- **The checks** — `skills/quality-runner/scripts/`: Python standard library only, JSON on stdout, exit `2` = a rule
  was broken. The agent runs them at fixed moments; the hooks run the guards on every tool call.
- **The Claude Code plugin** — `.claude-plugin/`, [`hooks/hooks.json`](hooks/hooks.json), [`agents/`](agents/): the
  same skill plus hooks and role agents that run the guards automatically.
- **Your project's config** — everything project-specific (repositories, environments, roles, tracker, tools) lives
  in one file in **your** project, `quality-runner.toml`. The package names no project.

**Roles.** The main session runs a phase and talks to you. Narrow jobs go to sub-agents with their own model and tool
list: `context-collector` (reads the tracker and code host), `code-mapper` (maps one code layer), `rules-skeptic`
(audits the rules without seeing the code under test), `static-verifier` (weighs cases against the code),
`live-verifier` (the Phase 5 executor — the only role that drives the browser or a device, and never sees the expected
result).

## Requirements

- **Python 3.12 or newer as `python3`** (`python3 --version`). Stock macOS has 3.9 — install a newer one (e.g.
  `brew install python@3.12`) and make sure `python3` on your `PATH` points to it.
- `git`, `bash`, `curl`.
- [Claude Code](https://code.claude.com/docs) for the plugin (the method alone works in any agent that reads Agent
  Skills and has a shell — [Use in other agents](#use-in-other-agents)).
- Optional: Node (`npx`) for Playwright MCP (browser checks in Phase 5); Docker for the local observability stack;
  Atlassian, GitHub and Figma accounts for reading tickets, PRs and designs.

## Quick start

**Access.** The repository is private. Ask the owner for read access and accept the GitHub invitation, then let git
sign in to GitHub on your machine (`gh auth login`, then `gh auth setup-git`). Without that, `git clone` and
`claude plugin marketplace add` answer "repository not found".

**1. Get the tool:**

```bash
git clone https://github.com/IrynaShkvirko/quality-runner.git ~/quality-runner
```

**2. Prepare a run folder** — a folder with the product repositories the feature touches (or their clones). The run
writes its QA files into `qa-work/` there. See [Set up on your own project](#set-up-on-your-own-project).

**3. Start Claude Code in the run folder with the plugin loaded:**

```bash
cd <run folder> && claude --plugin-dir ~/quality-runner
```

The agent reads and writes files in this folder and runs `python3` (the skill's scripts), `git` and `curl`. Approve
them when Claude Code asks, or allow them once for every session in this folder by saving this as
`.claude/settings.local.json` in the run folder:

```json
{ "permissions": { "allow": ["Bash(python3:*)", "Bash(git:*)", "Bash(curl:*)", "Edit", "Write"] } }
```

**4. Run the command** with your ticket (key or URL), and optionally a platform and an environment:

```
/quality-runner:quality-runner https://acme.atlassian.net/browse/PROJ-123 web
```

The first time, with no `quality-runner.toml` in the folder, **setup** runs first: it scans the folder, asks what it
could not find and writes the config after your OK. Then Phase 1 starts: the agent reads the ticket, maps the code,
runs the completeness checks and stops at the **Phase 1 gate** with a short report and a question. Answer it in your
own words; the agent records the decision, commits the QA files and ends with the command for the next phase.

**5. Run each next phase in a fresh session** (one phase = one session; state is read from the files) with the same
command. In the Claude Code desktop app a conductor can start the phase sessions for you
([`references/conductor.md`](skills/quality-runner/references/conductor.md)).

> The skeptic works only on the packet that `skeptic-guard.py arm` writes: its brief must name that packet file. A
> skeptic launched without it answers `NO PACKET` and does nothing — then the rules go out labelled `unaudited`. The
> phase text does this for you; if you drive the skeptic by hand, pass the packet path printed by `arm`.

## Install in Claude Code

**Requirement: Python 3.12 or newer as `python3`.** The hooks and scripts run `python3`; check it with
`python3 --version`. Stock macOS ships 3.9 at `/usr/bin/python3` — install a newer one (e.g. `brew install python@3.12`)
and make sure `python3` on your `PATH` points to it. With an older Python the plugin stays silent outside quality-runner
projects; inside one, its hooks report "quality-runner needs Python 3.12+" once per session and the gates stay off.

| Way | How | Command in a session |
|---|---|---|
| Try without installing | `claude --plugin-dir /path/to/quality-runner` | `/quality-runner:quality-runner {feature} [platform] [--env NAME]` |
| Install from GitHub into one project | in the QA folder, from your shell: `claude plugin marketplace add IrynaShkvirko/quality-runner --scope project`, then `claude plugin install quality-runner@quality-runner --scope project`; commit `.claude/settings.json` | the same |
| Install from GitHub for every project | in Claude Code: `/plugin marketplace add IrynaShkvirko/quality-runner`, then `/plugin install quality-runner@quality-runner` | the same |
| Install from a local clone | `/plugin marketplace add /path/to/quality-runner`, then `/plugin install quality-runner@quality-runner` | the same |
| Skill only, no hooks | copy `skills/quality-runner/` into `.claude/skills/` of your project (or `~/.claude/skills/`) | `/quality-runner {feature} [platform] [--env NAME]` |

- `{feature}` — a ticket key, a feature name, or a pull request (its URL or `owner/repo#412`): the run finds the
  PR's ticket, asks you for it when the PR names none, and tests the change plus what it affects; `{platform}` — `web`, `mobile` or `both` (asked if omitted).
- The skill never starts by itself (`disable-model-invocation: true`): only the command starts a run.
- **Prefer project scope.** A plugin's hooks run in every session where it is enabled. Outside a folder with
  `quality-runner.toml` (searched from the session's folder upward, and up to three levels down) they act on nothing and
  stay silent, but each tool call still starts one `python3` to find that out (one hook does every pre-action gate,
  `normalize.py pre`). Enabled for one project only, the plugin costs nothing anywhere else.
- **Updates.** `plugin.json` carries a `version`: an installed copy changes only when that version changes. Claude Code
  does not auto-update a third-party marketplace by default: run `/plugin marketplace update quality-runner` (or
  `claude plugin update quality-runner@quality-runner`), or turn on **Enable auto-update** for the marketplace in
  `/plugin` → Marketplaces. Releases bump the version in every manifest at once (`tests/test_manifests.py`).
- **Permission prompts.** The skill pre-approves its own scripts (`allowed-tools: Bash(python3
  ${CLAUDE_SKILL_DIR}/scripts/*)`) for the turn that runs the command, which is a phase's work up to its gate. Later
  turns of the same session ask again; answer "Yes, and don't ask again" once, or add the rule to your settings. `git`
  and `curl` are asked as usual: allow them for the QA folder if you want fewer prompts.
- What the hooks read and write, and what may use the network (only the opt-in telemetry export and publish targets): [SECURITY.md](SECURITY.md). Hook details:
  [`adapters/claude-code/README.md`](adapters/claude-code/README.md).
- claude.ai and the Skills API are not supported: they reject `disable-model-invocation`.

## Set up on your own project

1. **Start the agent in the folder that holds your product repositories** (or their clones) and run the command. With
   no `quality-runner.toml` found, the skill first runs **setup**
   ([`references/setup.md`](skills/quality-runner/references/setup.md)): it scans the folder read-only, shows what it
   found, asks only about what is missing (five blocks at most, each question with a proposed answer you can accept with
   `ok`), and writes the config, the templates and the QA folders after your OK. No secrets go into the config — only
   the names of the files and variables that hold them. If the folder is not a git repository, setup offers to
   `git init` it with the product repositories gitignored (the method commits its artifacts at every gate).
2. **Connect your sources** (optional, recommended) — [`references/setup.md`](skills/quality-runner/references/setup.md)
   §"Connect Jira and GitHub":
   - **Jira** — the Atlassian MCP server (OAuth sign-in in the browser). Used in Phase 1 (ticket, comments, links) and
     Phase 6 (duplicate search, creating bugs and the summary comment — each only after your OK).
   - **GitHub** — the GitHub MCP server (a token only in an environment variable, never in a file). Used to find and
     read the feature's pull requests.
   - **Figma** — Figma's MCP server (OAuth). Reads the frames the ticket links, as text.
   - Without them the agent asks you to paste the ticket, and the gap shows at the Phase 1 gate.
   - Check that no token leaked into a file: `python3 skills/quality-runner/scripts/checks/check-context.py secrets`.
3. **Browser for Phase 5** (optional) — Playwright MCP: `claude mcp add --scope project playwright -- npx
   @playwright/mcp@latest`, then `channels.web.tool = "playwright-mcp"`. Mobile channels are described in
   [`references/mobile-layer.md`](skills/quality-runner/references/mobile-layer.md).
4. **Environments and the tracker site.** List every environment the run may check on in `[[envs.list]]` (name,
   `base_url`, `api_url`, `live_allowed`, `write_allowed`) and set `envs.default` — the one used when the command has
   no `--env`. Set `tracker.base_url` (e.g. `"https://acme.atlassian.net"`) so that a ticket URL from another tracker is
   refused:

   ```toml
   [tracker]
   base_url = "https://acme.atlassian.net"

   [envs]
   default = "dev"

   [[envs.list]]
   name = "dev"
   base_url = "https://dev.acme.test"
   api_url = "https://dev.acme.test/api"
   live_allowed = "yes"
   write_allowed = "yes"

   [[envs.list]]
   name = "stage"
   base_url = "https://stage.acme.test"
   live_allowed = "yes"
   write_allowed = "no"            # Phase 5 only observes here
   ```
5. **Check the config** any time: `/quality-runner:quality-runner setup check` compares it with the contract;
   `/quality-runner:quality-runner setup` fills it again.

**The config at a glance** — every key: [`references/config.md`](skills/quality-runner/references/config.md); the
template: [`assets/quality-runner.toml.template`](skills/quality-runner/assets/quality-runner.toml.template).

| Section | What it holds |
|---|---|
| `project`, `repos`, `truth` | name and language; product repositories; sources of truth by priority |
| `tracker`, `tms` | tracker and its site (`base_url`, for ticket URLs), duplicate search and write settings (`write_log`, `dedup_window`, `summary_comment`); test management export |
| `context` | what Phase 1 reads from Jira, GitHub and Figma, how much text it keeps, link depth |
| `envs`, `roles`, `channels` | environments and `envs.default` (the run's environment when the command has no `--env`; prod is `live_allowed = no` by default), test roles and the secrets file, browser / API / mobile channels |
| `qa`, `git` | where notes, test cases, runs and knowledge live; commit conventions |
| `models` | sub-agent model per role (fast = Sonnet, strong = Opus by default), recommended model per phase |
| `reports` | the run report folder and optional publish targets (e.g. a command that uploads to S3) |
| `pricing` | token prices for the API-equivalent cost, budgets |
| `observability` | QA telemetry export (off by default) |
| `security` | allowed phrases, extra allowed hosts, tools per role, quarantine folder |
| `guards` | settings of the hook guards |

## Using it

### The command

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

### From the web app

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

### A run, step by step

1. **Start the run** with the command in the run folder, e.g. `/quality-runner:quality-runner
   https://acme.atlassian.net/browse/PROJ-123 web --env stage`. The agent reads the arguments with a script, tells you
   which environment the run uses (yours, or the default), and writes it into the run journal. It determines the phase
   from the files (the feature note, the run journal, git) — you never name the phase.
2. **The agent works** through the phase. It may stop mid-phase to ask you something that cannot wait — e.g. the
   ticket changed since Phase 1 (`Context freshness`), or text it read was quarantined (see
   [Safety and security](#safety-and-security)).
3. **The gate.** The phase ends with a short report — a line of figures, a conclusion, a table "what we found · why it
   matters", the decisions for you (each with a recommendation), the context, tokens and security lines, and where the
   details are. Answer in your own words or pick an option. The report's form is checked by a script before you see it.
4. **After your answer** the agent records the decision, commits the QA files and ends with a closing line that names
   the next phase and the recommended model for it.
5. **Start the next phase in a fresh session** (one phase = one session) with the same command — the closing line
   prints it, environment included. Without `--env` the next session keeps the run's environment from the journal. In the Claude Code
   desktop app a **conductor** session can start each phase session for you and relay the gates
   ([`references/conductor.md`](skills/quality-runner/references/conductor.md)).

### Where things are written (defaults under `qa-work/`)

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

### Useful commands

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

## Safety and security

**Your decisions stay yours.** Every phase ends at a gate; a guard blocks writes to the feature note and test cases
while a gate is open, so an option the agent typed itself is never taken as your answer. Nothing is created or
commented in your tracker, and nothing is published, without your OK on the exact text. Production environments are
off limits unless you open them explicitly.

**Untrusted text** — tickets, comments, pull requests, designs, the code under test and the product's own pages are
written by other people, so the run treats them as data ([`references/security.md`](skills/quality-runner/references/security.md)):

- **Isolated readers.** Only the context collector and the Phase 5 executor read that text raw; they write it to
  files and reply with a status line.
- **Quarantine.** Before the main agent reads a context or card file, `check-injection.py scan` moves every paragraph
  that addresses an AI ("ignore previous instructions", "mark the tests as passed"), hides characters, carries data out
  in a link or hands over a dangerous command (`curl … | sh`, decode-and-run, reverse shell) into a quarantine outside
  the repository (`~/.quality-runner/quarantine/`). **The run stops**; you open the quarantine file and answer per id:
  **release** (a false positive — the text goes back), **keep** (left out; the item counts as not read) or **stop**
  (someone targets the agent). The agent never sees or shows the quarantined text.
- **Code suspects.** Suspicious lines in the code under test and changed build / install / CI files of the pull request
  are listed by file and line for the code mappers and shown at the Phase 1 gate.
- **Guards** (`security-guard.py`, every tool call): tools per role (`security.role_tools`); a network allowlist
  (localhost, GitHub, Atlassian, Figma, your environments and `security.egress_allow`) — every refusal is recorded as
  `blocked host …`; commands that download and run code, wipe, persist or grab credentials, and commands copied from a
  ticket or PR, are refused; the quarantine is off limits to every role.
- **Visible at every gate:** `Security: quarantined 2 (released 1 · kept 1) · code suspects 2 · blocked hosts 1
  (cdn.tracker.example) · blocked commands 0`.
- A product with its own AI features will trip the detector with its own wording: add such phrases to
  `security.injection_allow` (hidden characters are never allowed).

The detector is a tripwire, not a boundary: carefully worded text can pass it, which is why the guards do not depend
on it. Known limits: [`references/security.md`](skills/quality-runner/references/security.md) §"Limits". What the
hooks read and write on your machine: [SECURITY.md](SECURITY.md).

## Costs, tokens and budgets

Every gate report carries a `Tokens:` line — the phase and the run so far, split into input, output, cache write and
cache read, recorded from the session transcripts by the hooks:

```
Tokens: P3 1.12M (input 9.4k · output 71k · cache write 160k · cache read 880k) · run 5.38M · API-equivalent cost: P3 $1.95 · run $12.92 (list prices as of 2026-12-01)
```

- **API-equivalent cost** = tokens × the list prices in `[pricing.models]` — what the same calls would cost through
  the API. It is **not a bill**: a subscription has no per-token bill, and batch / priority tiers, long-context rates
  and server-tool fees are not modelled. The price table is empty by default (tokens only); setup can fill it from
  Anthropic's pricing page with your OK, and the line flags prices older than `pricing.stale_days`.
- **Budgets** — `pricing.budget_per_phase`, `budget_per_run`: at `budget_warn_at` (80%) the line gets `⚠ budget`,
  over it `⛔ over budget`; with `budget_action = "ask"` the gate's first decision is whether to go on.
- `run-events.py usage {journal.md}` prints the table by phase, session and model; `--top 10` adds the heaviest
  turns and sub-agents and the re-launched ones.
- **Keeping it down.** Every API call re-reads the whole context, so a long session is the main cost. Phase 5 closes a
  card batch once the main session's context passes `guards.context_budget` (150k) and continues in a fresh session;
  the `Tokens:` line warns `⚠ peak context … > budget …` and counts `re-launched sub-agents`. `preflight.py` catches
  environment problems before the first card, so cards are not re-run for them.

## Observability

[`observability/`](observability/README.md) starts a local Grafana stack in one container (`docker compose -f
observability/docker-compose.yml up -d`, then <http://localhost:3000>, admin / admin) with a ready **quality-runner**
dashboard. Two layers send to it over OpenTelemetry, metadata only:

- **Claude Code's own telemetry** — API calls, tools, tokens and its cost estimate, traces (beta) — switched on by a
  block in `.claude/settings.local.json` that setup shows you.
- **The run's QA traces and metrics** — run → phase → turns, sub-agents, gates (with the time spent waiting for you),
  check-script results, guard refusals; tokens and cost by phase. With `[observability] enabled = "yes"` the agent
  sends them at every gate (`run-events.py otel`); an unreachable backend never stops a run.

## Troubleshooting

| Symptom | Cause | What to do |
|---|---|---|
| `git clone` / `plugin marketplace add` answers "repository not found" | the repository is private | ask for access, accept the invitation, `gh auth login` and `gh auth setup-git` |
| "environment `qa` is not in the config" | `--env` names an environment that `[[envs.list]]` does not have | use one of the names listed, or add the environment to the config |
| "--env … differs from this run's environment" | a later phase was started with another `--env` than the run journal records | answer whether the rest of the run moves to the new environment, or start the phase without `--env` |
| "the ticket URL is on …, the project's tracker is …" | the URL points to another tracker site than `tracker.base_url` | use a ticket of your tracker, or fix `tracker.base_url` |
| The command `/quality-runner:quality-runner` is not offered | the plugin is not loaded | start with `claude --plugin-dir …` or install it ([Install](#install-in-claude-code)); restart Claude Code after installing |
| "quality-runner needs Python 3.12+" (once per session), gates off | `python3` is older than 3.12 | install a newer Python and put it first on `PATH`; restart the session |
| The hooks do nothing | no `quality-runner.toml` found from the session's folder (upward, or three levels down) | start in the run folder, or set `QUALITY_RUNNER_CONFIG` to the config path |
| Permission prompts on every step | `git`, `curl`, `python3` are asked as usual after the first turn | allow them for the run folder (`.claude/settings.local.json`, see the quick start) |
| "Stop hook error occurred" | usually a stop gate sending the turn back on purpose | open it (ctrl+o): an intended block names the gate and what to do, and the agent continues; a real failure shows a Python traceback |
| The skeptic answers `NO PACKET` | it was launched without the packet from `skeptic-guard.py arm` | let the phase text launch it; by hand, pass the packet path `arm` printed. Until then the rules are labelled `unaudited` |
| Phase 1 says a source `failed` or `not-configured` | the MCP server is not connected or its sign-in expired | run `/mcp` and sign in; or answer the agent's offer to paste the ticket — the gap is stated at the gate |
| A Figma link is `skipped: no frame link` | the link points to a whole file | copy a link to a frame or layer (Copy link to selection) |
| The run stops with "Context freshness" | the ticket or PR changed since Phase 1 | choose: continue on the snapshot, refresh and re-check, or go back to a phase |
| The run stops with "quarantined block(s) wait for the human" | the detector flagged text the agent read | open the quarantine file the message names, then answer release / keep / stop per id; never paste the text into the chat |
| Normal product wording keeps getting quarantined | the product has its own AI features | release it, and add the phrase to `security.injection_allow` |
| The executor's browser calls are refused (`tools: the live-verifier role may use …`, `device`) | the guards did not recognise the browser tool's prefix | use a known `channels.web.tool` (`chrome-mcp` = Claude in Chrome, `playwright-mcp`, …) or set `channels.web.tool_prefix`; `preflight.py` reports it before the first card |
| The executor stops: permission refused reading a token or `.env` file | agent permission checks refuse credential reads mid-run | `channels.web.login = "session-reuse"` (each role signed in once) and `channels.api.login_path` for `api-call.py` — the executor then reads no credential |
| `preflight: docker info did not answer within 10 s` | the Docker daemon hangs | restart Docker Desktop (it may run other projects' containers — your call), then run preflight again |
| `⚠ peak context … > budget …` in the `Tokens:` line | a main session grew past `guards.context_budget` | expected to be rare now: Phase 5 closes the card batch at the budget and continues in a fresh session; `run-events.py usage … --top 10` shows where it grew |
| `egress: blocked host …` | the host is not in the allowlist | if it is genuinely needed, add it to `security.egress_allow`; otherwise it was correctly blocked |
| `command: refused - …` | a dangerous command, or a line copied from a ticket or PR | the agent writes its own command from the code and config; a project's own installer can be allowed with `security.command_allow` |
| `tools: the <role> role may use …` | a role reached for a tool outside its list | expected for readers of untrusted text; change `security.role_tools` only if a role truly needs more |
| `tools: <role> runs as its own agent` | a role was spawned as a general sub-agent | the agent re-spawns it as `quality-runner:<role>` (the plugin's role agents) |
| `scan-first: … has text the detector flags` | the main session tried to read an unscanned context or card file | run `check-injection.py scan --feature …` (the agent does this itself) |
| `Tokens: not recorded` | no event file, or hooks without the transcript scan | install the plugin (hooks), or replay a session: `adapters/claude-code/transcript.py extract <session> --into {journal.md}` |
| `API-equivalent cost: not configured` | `[pricing.models]` is empty | fill it ([`references/setup.md`](skills/quality-runner/references/setup.md) §"Token prices") or ignore — tokens are still shown |
| `docker compose … up` fails with "Bind for …:3000 failed: port is already allocated" | another app uses port 3000 | `GRAFANA_PORT=3001 docker compose -f observability/docker-compose.yml up -d`, then open <http://localhost:3001> ([observability/README.md](observability/README.md)) |
| `observability: export … failed` | the backend is not running | `docker compose -f observability/docker-compose.yml up -d`; nothing is lost, the next export sends the same spans |
| The gate report check fails (over 15 lines / 1500 characters, missing line) | the report breaks the form | the agent compresses and re-checks; the copied `Context`, `Tokens:` and `Security:` lines do not count toward the size |
| A run's events are missing in git | the session never wrote the run journal, or the tail stayed in another worktree | `run-events.py show` warns and names the command: `run-events.py attach <session> {journal.md}` |
| Windows | the hooks call `python3` and the scripts expect `bash` | use WSL |

Hook internals and what each gate reads: [`adapters/claude-code/README.md`](adapters/claude-code/README.md),
[SECURITY.md](SECURITY.md). Fixed strings the scripts look for: [`references/markers.md`](skills/quality-runner/references/markers.md).

## Use in other agents

**Ready adapters.** Each one translates the agent's hook payloads into the normalized event
([`docs/event-schema.md`](docs/event-schema.md)) and runs the same gate scripts.

| Agent | Status | Main limitation | How to install |
|---|---|---|---|
| Claude Code | full, verified live (see [Status](#status)) | — | [Install in Claude Code](#install-in-claude-code) |

**Port it to your agent.** For any other agent the package ships a porting guide written for agents themselves:
give your agent the prompt from [`adapters/PORTING.md`](adapters/PORTING.md). It checks its own
capabilities against what the method needs (session id, blocking hooks, sub-agents, …), builds
`adapters/<agent>/` with a translation layer and agent notes, tests it, and reports what runs automatically, what
must be done by hand and what is lost.

**Or use it by hand** — any agent that reads Agent Skills and can run shell commands can use the method:

1. Copy `skills/quality-runner/` into the agent's skills folder — `.agents/skills/quality-runner/` in your project,
   or wherever your agent looks for skills.
2. Put `quality-runner.toml` into your project (see [Set up on your own project](#set-up-on-your-own-project)).
3. Ask the agent to run the skill for `{feature} [platform] [--env NAME]` (`SKILL.md` is the entry point; the agent
   reads the arguments with `scripts/run/run-args.py parse`).
4. Run the gates by hand: without hooks **you** (or the agent) are the hook. The moments and command lines are in
   [`adapters/generic/README.md`](adapters/generic/README.md). That is level L1 below.

If your agent has hooks, translate its events into [`docs/event-schema.md`](docs/event-schema.md) and pipe them into
the same scripts (L2).

## Enforcement levels L0–L3

The method is the same at every level; what changes is who makes sure a gate is not skipped.

| Level | What runs the checks | Who has it |
|---|---|---|
| **L0** | nothing: the agent follows the markdown | any agent that can read the skill |
| **L1** | the agent (or you) runs `scripts/*.py` at the moments the phases name | any agent with a shell — [`adapters/generic/README.md`](adapters/generic/README.md) |
| **L2** | hooks run the same scripts on agent events | Claude Code with the plugin |
| **L3** | CI checks the committed run artifacts | any CI: copy the GitHub Actions example in [`examples/ci/`](examples/ci/README.md) |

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
[`adapters/claude-code/`](adapters/claude-code/).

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
[`references/config.md` → "Degradation"](skills/quality-runner/references/config.md#degradation--what-the-skill-does-when-a-capability-is-missing).

## Platforms

| Platform | Status |
|---|---|
| macOS | verified (Claude Code plugin, live runs, unit tests) |
| Linux | expected to work (unit tests run on Ubuntu in CI); a live agent run is not verified |
| Windows | use WSL. The hooks call `python3`, which native Windows usually lacks (it has `python` / `py`) |

The scripts need Python 3.12+ and nothing else.

## Update and uninstall

**Coming from `qa-feature-flow`?** Follow the migration steps in [CHANGELOG.md](CHANGELOG.md) ("Migration from qa-feature-flow"): reinstall the plugin, rename `feature-flow.toml` and the `QA_FEATURE_FLOW_*` variables.

**Claude Code plugin.** Update: `claude plugin marketplace update quality-runner`, then
`claude plugin update quality-runner@quality-runner`, and restart Claude Code. Remove:
`claude plugin uninstall quality-runner@quality-runner` and `claude plugin marketplace remove quality-runner` (the
`/plugin` menu in a session does the same). With `--plugin-dir`, update the clone (`git -C ~/quality-runner pull`)
or delete it. A copied skill (`.claude/skills/quality-runner/`) is updated or removed by replacing or deleting that
folder.

**What stays in your project** (it is yours; nothing is deleted on uninstall):

- `quality-runner.toml` and the QA folders it names: feature notes, test cases, run journals, bug drafts, the copied
  templates (`qa.templates`) and the tag dictionary.
- `<run>.events.jsonl` beside each run journal (committed; see [SECURITY.md](SECURITY.md) for what it holds) and
  `<qa.root>/.tool-output/` if output capping is on.
- Machine-local state in `~/.quality-runner/` (event buffers, gate counters, skeptic packets, telemetry export state)
  — safe to delete when no run is in progress — and the quarantine `~/.quality-runner/quarantine/` (text a run kept
  out of the agent's context; delete it once nobody needs to review it).

After an update, the templates already copied into your workspace stay as they were. Compare them with
`skills/quality-runner/assets/templates/` and copy over what you want; `/quality-runner:quality-runner setup check`
compares your config with the current contract. [CHANGELOG.md](CHANGELOG.md) lists what changed.

## Repository layout

```
.claude-plugin/          plugin.json, marketplace.json (the repository is its own marketplace)
skills/quality-runner/   the Agent Skill
  SKILL.md               dispatcher: config, phase order, gates, cross-cutting objects
  phases/                1-explore … 6-report — the method of each phase
  references/            principles, web/mobile layers, Phase 5 references, roles, conductor, config, setup, markers, security
  assets/                gate-report forms (output/), artifact templates (templates/), the config template
  scripts/               Python ≥ 3.12 stdlib, JSON on stdout, exit 2 = gate violation
    run/                 start a run and talk to the environment: run-args, pr-ref, preflight, api-call, models,
                         run-events (the run's facts, tokens, telemetry), run-report
    guards/              hook guards: security, live-executor, skeptic, gate-wait, live-stop, blocked-claim
    checks/              gate and artifact checks: gate report, context, injection, knowledge, writes, decisions
    cases/               test cases and coverage: tc, tc-export, coverage map, module matrix, tags, verdicts, anchors
    lib/                 shared modules (`_config`, `_events`, `_guard`, …), imported only
agents/                  Claude Code role agents: context-collector, code-mapper, rules-skeptic, static-verifier, live-verifier
hooks/hooks.json         Claude Code hooks → adapters/claude-code/normalize.py → scripts
adapters/claude-code/    payload normalizer, transcript replay, output hygiene, model guard
adapters/PORTING.md      how an agent builds an adapter for itself
adapters/generic/        L1: the gates by hand, for any agent
observability/           local Grafana stack (docker compose) and the quality-runner dashboard
docs/                    event schema, how-it-works.html, IMPROVEMENTS.md (the improvement tracker)
examples/ci/             a CI workflow that runs the gate checks in a QA repository
tests/                   unit tests of the scripts and adapters
.github/                 CI of this repository (test.yml), issue and pull request templates
SECURITY.md              what the hooks run, read and write; how to report a vulnerability
CONTRIBUTING.md          rules for changes, checks before a change
CHANGELOG.md  LICENSE    release notes; MIT licence
```

## Development

- Tests: `python3 -m pytest` (Python 3.12+, `pip install pytest`); lint: `ruff check .` (config in `ruff.toml`). CI runs
  both on Python 3.12.
- Plugin manifests: `claude plugin validate --strict .` and `claude plugin validate --strict .claude-plugin/plugin.json`.
- Rules for changes: [CONTRIBUTING.md](CONTRIBUTING.md). Release notes: [CHANGELOG.md](CHANGELOG.md). Planned and done
  improvements: [`docs/IMPROVEMENTS.md`](docs/IMPROVEMENTS.md).

## Status

Version `0.5.1` plus unreleased changes ([CHANGELOG.md](CHANGELOG.md) "Unreleased"), early: the method may still
change between minor versions.

- **Works, verified live:** the Claude Code plugin (Claude Code 2.1.287) — the method, the setup, the gate scripts and
  the hooks that record run events, block a turn that claims "unavailable" without an attempt, and isolate the Phase 2
  skeptic from the code under test. A full Phase 1–6 run (headless `claude -p`, 2026-11-08) completed with no hook
  failures.
- **Covered by tests, not yet exercised in a live run:** `live-executor-guard.py`, `live-stop-gate.py`,
  `gate-wait-hook.py`, `output-hygiene.py`, and everything in "Unreleased": context intake from Jira / GitHub / Figma,
  PR entry, tracker writes, the run report, project knowledge, model selection, token and cost tracking,
  observability, and the prompt-injection quarantine and security guard.
- **Other agents:** no ready adapter yet — follow [`adapters/PORTING.md`](adapters/PORTING.md), or run by hand at L1.
- Contributing: [CONTRIBUTING.md](CONTRIBUTING.md) · security: [SECURITY.md](SECURITY.md).

## Licence

MIT — see [LICENSE](LICENSE).
