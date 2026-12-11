# qa-feature-flow

A phase-gated QA workflow for **one feature**, from reading the code to a triaged report. An AI agent does the work;
a human decides at a gate between phases. Deterministic scripts check what prose alone does not hold.

| Phase | What it answers | Output |
|---|---|---|
| 1 Explore | What does the code do now, and where is the boundary of what we test? | feature note: code map, anchors, limits |
| 2 Define | What *should* it do? A validated oracle, with sources outside the code | rules block + decision list for the human |
| 3 Design | How do we check every rule, human task and anchor? | test-case file with a coverage map |
| 4 Verify | Which cases can the code already decide? | a static verdict per case + the remainder for live checks |
| 5 Execute | What happens on a real environment? | live verdicts with evidence |
| 6 Report | What do we report, and how? | bug table, consolidated report, closing |

A visual walkthrough of all six phases — [`docs/how-it-works.html`](docs/how-it-works.html) — covers the same ground
with a clickable diagram instead of prose.

It comes in two forms in one repository:

- **Agent Skill** — [`skills/qa-feature-flow/`](skills/qa-feature-flow/SKILL.md): the method, in the open
  [Agent Skills](https://agentskills.io/specification) format, readable by any agent that supports skills.
- **Claude Code plugin** — `.claude-plugin/`, [`hooks/hooks.json`](hooks/hooks.json), [`agents/`](agents/): the
  same skill plus hooks and sub-agents that run the gate scripts automatically.

Everything project-specific (repositories, environments, roles, tracker, test management system, tools) lives in one file in **your** project,
`feature-flow.toml`. The package itself names no project.

## Contents
- [Quick start: the demo in 10 minutes](#quick-start-the-demo-in-10-minutes)
- [Install in Claude Code](#install-in-claude-code)
- [Use in other agents](#use-in-other-agents)
- [Use on your own project](#use-on-your-own-project)
- [Enforcement levels L0–L3](#enforcement-levels-l0l3)
- [When a capability is missing](#when-a-capability-is-missing)
- [Platforms](#platforms)
- [Update and uninstall](#update-and-uninstall)
- [Repository layout](#repository-layout)
- [Status](#status)
- [Licence](#licence)

## Quick start: the demo in 10 minutes

The demo is a tiny orders service (Python standard library, SQLite) with one feature to test: **renaming an order**
(ticket `DEMO-12`). It has two roles, a few business rules and one bug planted on purpose. You need `git`,
`python3` ≥ 3.11, `curl`, `bash` and [Claude Code](https://code.claude.com/docs); no other accounts, no network, no
packages.

**Cost.** The agent works through your Claude Code plan or API key. In the [sample run](examples/sample-run/README.md)
Phases 1–4 on the demo cost about $17 at API prices on Opus (Phase 1 $2.70 · 2 $3.78 · 3 $4.21 · 4 $6.16).

**Access.** The repository is private. Ask the owner for read access and accept the GitHub invitation, then let git
sign in to GitHub on your machine (`gh auth login`, then `gh auth setup-git`). Without that, `git clone` and
`claude plugin marketplace add` answer "repository not found".

**1. Get the repository and create the demo run folder.**

```bash
git clone https://github.com/irash_labs/qa-feature-flow.git ~/qa-feature-flow
```

```bash
~/qa-feature-flow/examples/demo-app/make-history.sh ~/qa-demo
```

The script creates `~/qa-demo` with: `orders-api/` (the app as a git repository with four commits, two of them for
`DEMO-12`), `tickets/DEMO-12.md`, a filled-in `feature-flow.toml`, `.env` with the demo tokens, and the QA workspace
`qa/` (templates and tag dictionary). Use any new folder instead of `~/qa-demo`.

**2. Start the app** in a second terminal and leave it running:

```bash
cd ~/qa-demo/orders-api && python3 src/app.py --reset
```

Check it: `curl -H "Authorization: Bearer demo-manager-north" http://127.0.0.1:8765/api/orders` lists the five orders of North Garage.

**Browser for Phase 5 (optional, recommended).** Most demo cases go through the order page (the Rename button and the
browser's prompt dialog). Without a browser tool in your agent they become a manual checklist. With Node (`npx`)
installed, add Playwright MCP to the run folder once:

```bash
cd ~/qa-demo && claude mcp add --scope project playwright -- npx @playwright/mcp@latest
```

Claude Code asks you to approve the project server at the next start; then set `channels.web.tool = "mcp__playwright__"`
and `guards.device_tool_prefixes = ["mcp__playwright__"]` in `~/qa-demo/feature-flow.toml`. In your own project the
setup interview offers the same step.

**3. Start Claude Code in the run folder with the plugin loaded:**

```bash
cd ~/qa-demo && claude --plugin-dir ~/qa-feature-flow
```

The agent reads and writes files in this folder and runs `python3` (the skill's scripts), `git` and `curl`. Approve
them when Claude Code asks, or allow them once for every session in this folder by saving this as
`~/qa-demo/.claude/settings.local.json`:

```json
{ "permissions": { "allow": ["Bash(python3:*)", "Bash(git:*)", "Bash(curl:*)", "Edit", "Write"] } }
```

**4. Run Phase 1.** Type:

```
/qa-feature-flow:qa-feature-flow DEMO-12 web
```

The agent reads the ticket, maps the code, runs the completeness checks and stops at the **Phase 1 gate** with a short
report and a question (scope). Answer it in your own words, for example "OK, scope as you recommend". The agent records
your decision, commits the QA files and ends with a line like `P1 closed and committed (…). Next …`.

**5. Run Phase 2** in a **fresh** session (one phase = one session; state is read from files):

```bash
claude --plugin-dir ~/qa-feature-flow
```

```
/qa-feature-flow:qa-feature-flow DEMO-12 web
```

The agent sees that Phase 1 is closed and runs Phase 2: business rules from the ticket and the docs, an independent
skeptic audit, and a **decision list** for you. Answer the gate. Phases 3–6 continue the same way.

**Phase 5 on the demo is partly manual.** The rename goes through the browser's own prompt dialog, and the demo config
has no browser channel (`channels.web.tool = "none"`), so the page cases become a checklist for you; the API cases run
with `curl`. With a browser tool in your agent, set `channels.web.tool` in `~/qa-demo/feature-flow.toml` first.

> The skeptic works only on the packet that `skeptic-guard.py arm` writes: its brief must name that packet file. A
> skeptic launched without it answers `NO PACKET` and does nothing — then the rules go out labelled `unaudited`. The
> phase text does this for you; if you drive the skeptic by hand, pass the packet path printed by `arm`.

What you get in `~/qa-demo/qa/`: the feature note (`feature-notes/orders/…`), the run journal
(`feature-flow/runs/…`) and, from Phase 3 on, the test cases (`test-cases/orders/…`). A finished sample of
Phases 1–4 on this demo is in [`examples/sample-run/`](examples/sample-run/README.md).

> In the Claude Code desktop app the same folder and command work; the app can also run each phase in its own session
> for you ("conductor", [`references/conductor.md`](skills/qa-feature-flow/references/conductor.md)).

### The demo in the workspace template

To try the demo the way you will later run your own project — from the
[workspace template](#use-on-your-own-project), with the setup interview instead of a ready config — put the demo
into a fresh clone of the template:

```bash
git clone https://github.com/IrynaShkvirko/qa-feature-flow-workspace.git ~/qa-demo-ws && git -C ~/qa-demo-ws remote remove origin
```

```bash
~/qa-feature-flow/examples/demo-app/make-history.sh --workspace ~/qa-demo-ws
```

This places the app in `repos/orders-api/` (with its history), the ticket in `tickets/DEMO-12.md` and the demo tokens
in `.env` (gitignored by the template). It writes no `feature-flow.toml` and no `qa-work/` content: start the app
(`cd ~/qa-demo-ws/repos/orders-api && python3 src/app.py --reset`), open `~/qa-demo-ws` in Claude Code and run
`/qa-feature-flow:qa-feature-flow setup`. Setup answers for the demo: the ticket is read with `cat tickets/{id}.md`
(no tracker); the API is `http://127.0.0.1:8765` with a bearer token from `.env`; the state channel is
`python3 repos/orders-api/tools/query.py`; there is no browser, mobile, email or payment channel. Then run the phases
as in steps 4–5 above.

## Install in Claude Code

**Requirement: Python 3.11 or newer as `python3`.** The hooks and scripts run `python3`; check it with
`python3 --version`. Stock macOS ships 3.9 at `/usr/bin/python3` — install a newer one (e.g. `brew install python@3.12`)
and make sure `python3` on your `PATH` points to it. With an older Python the plugin stays silent outside feature-flow
projects; inside one, its hooks report "qa-feature-flow needs Python 3.11+" once per session and the gates stay off.

| Way | How | Command in a session |
|---|---|---|
| Try without installing | `claude --plugin-dir /path/to/qa-feature-flow` | `/qa-feature-flow:qa-feature-flow {feature} {platform}` |
| Use the workspace template (recommended) | [`qa-feature-flow-workspace`](#use-on-your-own-project): its `.claude/settings.json` registers the marketplace and enables the plugin for that folder only | the same |
| Install from GitHub into one project | in the QA folder, from your shell: `claude plugin marketplace add irash_labs/qa-feature-flow --scope project`, then `claude plugin install qa-feature-flow@qa-feature-flow --scope project`; commit `.claude/settings.json` | the same |
| Install from GitHub for every project | in Claude Code: `/plugin marketplace add irash_labs/qa-feature-flow`, then `/plugin install qa-feature-flow@qa-feature-flow` | the same |
| Install from a local clone | `/plugin marketplace add /path/to/qa-feature-flow`, then `/plugin install qa-feature-flow@qa-feature-flow` | the same |
| Skill only, no hooks | copy `skills/qa-feature-flow/` into `.claude/skills/` of your project (or `~/.claude/skills/`) | `/qa-feature-flow {feature} {platform}` |

- `{feature}` — a ticket key or a feature name; `{platform}` — `web`, `mobile` or `both` (asked if omitted).
- The skill never starts by itself (`disable-model-invocation: true`): only the command starts a run.
- **Prefer project scope.** A plugin's hooks run in every session where it is enabled. Outside a folder with
  `feature-flow.toml` (searched from the session's folder upward, and up to three levels down) they act on nothing and
  stay silent, but each tool call still starts one `python3` to find that out (one hook does every pre-action gate,
  `normalize.py pre`). Enabled for one project only, the plugin costs nothing anywhere else.
- **Updates.** `plugin.json` carries a `version`: an installed copy changes only when that version changes. Claude Code
  does not auto-update a third-party marketplace by default: run `/plugin marketplace update qa-feature-flow` (or
  `claude plugin update qa-feature-flow@qa-feature-flow`), or turn on **Enable auto-update** for the marketplace in
  `/plugin` → Marketplaces. Releases bump the version in every manifest at once (`tests/test_manifests.py`).
- **Permission prompts.** The skill pre-approves its own scripts (`allowed-tools: Bash(python3
  ${CLAUDE_SKILL_DIR}/scripts/*)`) for the turn that runs the command, which is a phase's work up to its gate. Later
  turns of the same session ask again; answer "Yes, and don't ask again" once, or add the rule to your settings. `git`
  and `curl` are asked as usual: allow them for the QA folder if you want fewer prompts.
- What the hooks read and write, and that they make no network calls: [SECURITY.md](SECURITY.md). Hook details:
  [`adapters/claude-code/README.md`](adapters/claude-code/README.md).
- claude.ai and the Skills API are not supported: they reject `disable-model-invocation`.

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

1. Copy `skills/qa-feature-flow/` into the agent's skills folder — `.agents/skills/qa-feature-flow/` in your project,
   or wherever your agent looks for skills.
2. Put `feature-flow.toml` into your project (see [Use on your own project](#use-on-your-own-project)).
3. Ask the agent to run the skill for `{feature} {platform}` (`SKILL.md` is the entry point).
4. Run the gates by hand: without hooks **you** (or the agent) are the hook. The moments and command lines are in
   [`adapters/generic/README.md`](adapters/generic/README.md). That is level L1 below.

If your agent has hooks, translate its events into [`docs/event-schema.md`](docs/event-schema.md) and pipe them into
the same scripts (L2).

## Use on your own project

**Recommended: start from the workspace template**
[`IrynaShkvirko/qa-feature-flow-workspace`](https://github.com/IrynaShkvirko/qa-feature-flow-workspace). It is a ready QA
folder: the plugin is enabled in its `.claude/settings.json`, product repositories go into `repos/` (gitignored), QA
artifacts into `qa-work/`, and the folder is already a git repository for them. Create your copy with **Use this
template** (or clone it and remove its `origin`), clone your product repositories into `repos/`, open the folder in
Claude Code, and run `/qa-feature-flow:qa-feature-flow setup`. Its README has the five steps.

**Or use any folder** that holds your product repositories:

1. Start the agent in the folder that holds your product repositories (or their clones).
2. Run the command. With no `feature-flow.toml` found, the skill first runs **setup**
   ([`references/setup.md`](skills/qa-feature-flow/references/setup.md)): it scans the folder read-only, shows what it
   found, asks only about what is missing (five blocks at most, each question with a proposed answer you can accept
   with `ok`), and writes the config, the templates and the QA folders after your OK. No secrets go into the config:
   only names of the files and variables that hold them. The method commits its artifacts at every gate: if the run
   folder is not a git repository, setup offers to `git init` it with the product repositories gitignored.
3. `/qa-feature-flow:qa-feature-flow setup check` compares an existing config with the contract.

Every key and its meaning: [`references/config.md`](skills/qa-feature-flow/references/config.md); the template:
[`assets/feature-flow.toml.template`](skills/qa-feature-flow/assets/feature-flow.toml.template); the demo's filled-in
config: [`examples/demo-app/feature-flow.toml`](examples/demo-app/feature-flow.toml).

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
| Artifact checks (`check-*.py`, `anchors-check.py`, `task-commits-check.py`, `insert-static-verdicts.py`) | plain commands at L1 and L2 | the same | not run |

Output hygiene and a sub-agent model guard are Claude Code specifics; they live in
[`adapters/claude-code/`](adapters/claude-code/).

> **"Stop hook error occurred" is usually not a crash.** When a stop gate (`live-stop-gate.py`,
> `blocked-claim-gate.py`) sends a turn back on purpose, Claude Code shows that label (with "ctrl+o to see"). Open it:
> an intended block names the gate and what to do (e.g. "Phase 5 is NOT FINISHED", "STOP: the turn ends with a claim
> …"), and the agent continues by itself. A real failure prints a Python traceback or "qa-feature-flow needs Python
> 3.11+".

## When a capability is missing

Every config key may be `none` (the project does not have it) or `human` (a person does it when the agent asks). Each
such value has a described consequence: e.g. no API channel → those cases are planned for manual execution; no tracker
search → duplicates are not checked and the report says so; no TMS → test cases live only in markdown files (with a
TMS, `tc-export.py` writes cases and live results as CSV for its import); no permission matrix → every permission case is
`REQUIRES CLARIFICATION`. The full table is in
[`references/config.md` → "Degradation"](skills/qa-feature-flow/references/config.md#degradation--what-the-skill-does-when-a-capability-is-missing).

## Platforms

| Platform | Status |
|---|---|
| macOS | verified (Claude Code plugin, demo, unit tests) |
| Linux | expected to work (unit tests run on Ubuntu in CI); a live agent run is not verified |
| Windows | use WSL. The hooks call `python3`, which native Windows usually lacks (it has `python` / `py`); the demo needs `bash` |

The scripts need Python 3.11+ and nothing else.

## Update and uninstall

**Claude Code plugin.** Update: `claude plugin marketplace update qa-feature-flow`, then
`claude plugin update qa-feature-flow@qa-feature-flow`, and restart Claude Code. Remove:
`claude plugin uninstall qa-feature-flow@qa-feature-flow` and `claude plugin marketplace remove qa-feature-flow` (the
`/plugin` menu in a session does the same). With `--plugin-dir`, update the clone (`git -C ~/qa-feature-flow pull`)
or delete it. A copied skill (`.claude/skills/qa-feature-flow/`) is updated or removed by replacing or deleting that
folder.

**What stays in your project** (it is yours; nothing is deleted on uninstall):

- `feature-flow.toml` and the QA folders it names: feature notes, test cases, run journals, bug drafts, the copied
  templates (`qa.templates`) and the tag dictionary.
- `<run>.events.jsonl` beside each run journal (committed; see [SECURITY.md](SECURITY.md) for what it holds) and
  `<qa.root>/.tool-output/` if output capping is on.
- Machine-local state in `~/.qa-feature-flow/` (event buffers, gate counters, skeptic packets): safe to delete when no
  run is in progress.

After an update, the templates already copied into your workspace stay as they were. Compare them with
`skills/qa-feature-flow/assets/templates/` and copy over what you want; `/qa-feature-flow:qa-feature-flow setup check`
compares your config with the current contract. [CHANGELOG.md](CHANGELOG.md) lists what changed.

## Repository layout

```
.claude-plugin/          plugin.json, marketplace.json (the repository is its own marketplace)
skills/qa-feature-flow/  the Agent Skill
  SKILL.md               dispatcher: config, phase order, gates, cross-cutting objects
  phases/                1-explore … 6-report — the method of each phase
  references/            principles, web/mobile layers, Phase 5 references, roles, conductor, config, setup, markers
  assets/                gate-report forms (output/), artifact templates (templates/), the config template
  scripts/               the gates and checks: Python ≥ 3.11 stdlib, JSON on stdout, exit 2 = gate violation
agents/                  Claude Code wrappers for the two roles (skeptic, card executor)
hooks/hooks.json         Claude Code hooks → adapters/claude-code/normalize.py → scripts
adapters/claude-code/    payload normalizer, transcript replay, output hygiene, model guard
adapters/PORTING.md      how an agent builds an adapter for itself
adapters/generic/        L1: the gates by hand, for any agent
docs/                    event schema, how-it-works.html (visual walkthrough)
examples/demo-app/       the demo service, its config and make-history.sh
examples/sample-run/     Phases 1–4 of a real run on the demo
examples/ci/             a CI workflow that runs the gate checks in a QA repository
tests/                   unit tests of the scripts and adapters
.github/                 CI of this repository (test.yml), issue and pull request templates
SECURITY.md              what the hooks run, read and write; how to report a vulnerability
CONTRIBUTING.md          rules for changes, checks before a change
CHANGELOG.md  LICENSE    release notes; MIT licence
```

Checks before a change (details in [CONTRIBUTING.md](CONTRIBUTING.md)): `python3 -m unittest discover -s tests`,
`claude plugin validate --strict .` and `claude plugin validate --strict .claude-plugin/plugin.json`.

## Status

Version `0.5.1`, early: the method may still change between minor versions ([CHANGELOG.md](CHANGELOG.md)).

- **Works, verified live:** the Claude Code plugin (Claude Code 2.1.287) — the method, the setup, the gate scripts and
  the hooks that record run events, block a turn that claims "unavailable" without an attempt, and isolate the Phase 2
  skeptic from the code under test (the skeptic denials were checked before the pre-action gates were merged into one
  hook; through the merged hook a model's shell write to a `*.events.jsonl` file was denied). Phases 1–4 on the demo: [`examples/sample-run/`](examples/sample-run/README.md). A full Phase 1–6 run on the demo
  from the workspace template (headless `claude -p`, 2026-11-08) completed with no hook failures; 0.5.0 fixes what it
  found.
- **Covered by tests, not exercised in a live run:** `live-executor-guard.py`, `live-stop-gate.py`,
  `gate-wait-hook.py`, `output-hygiene.py`.
- **Other agents:** no ready adapter yet — follow [`adapters/PORTING.md`](adapters/PORTING.md) to build one, or run
  by hand at L1 ([`adapters/generic/README.md`](adapters/generic/README.md)).
- **Platforms:** see [Platforms](#platforms).
- Contributing: [CONTRIBUTING.md](CONTRIBUTING.md) · security: [SECURITY.md](SECURITY.md).

## Licence

MIT — see [LICENSE](LICENSE).
