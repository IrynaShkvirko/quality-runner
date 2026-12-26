<h1 align="center">quality-runner</h1>

<p align="center">
  <b>An AI-agent QA workflow that takes one feature from reading the code to a triaged bug report.</b><br>
  The agent does the research, writes and checks the test cases and drafts the bugs.<br>
  You decide at a gate between phases.
</p>

<p align="center">
  <img alt="Runs on: Claude Code" src="https://img.shields.io/badge/runs%20on-Claude%20Code-d97757">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-3776ab">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#how-a-run-flows">How a run flows</a> ·
  <a href="#the-web-app">Web app</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="#status">Status</a>
</p>

![The Quality Runner web app: a run waits for permission to run a command, with Allow once and Deny](docs/images/web-app.png)

<sub>The web app with demo data: a run stops to ask before it uses a tool your settings do not allow.</sub>

## Why quality-runner

An agent can write test cases quickly. The hard part is trusting them: did it read the whole ticket, did it check the
rules against something other than the code, did it actually try the feature, and who decided what counts as a bug?

quality-runner splits the work into six phases and keeps you at the gate after each one.

- **You own every decision.** Nothing is written to your tracker without your OK on the exact text.
- **Checks outside the prompt.** Deterministic scripts and hooks hold the rules that prose alone does not.
- **Traceable.** Each rule has a source, each live verdict has evidence, and each run has a journal.
- **Untrusted text stays untrusted.** Text from tickets or pages never steers the agent.
- **Project-agnostic.** Everything about your project lives in one file, `quality-runner.toml`.

It is for a QA engineer, or a developer doing QA, who wants a feature tested thoroughly, with the agent doing the legwork.

## What you can ask it

| You write | quality-runner does | You get |
|---|---|---|
| `/quality-runner:quality-runner PROJ-123 web` | tests the ticket on your default environment | test cases, live verdicts and bug drafts |
| `/quality-runner:quality-runner https://github.com/acme/orders/pull/412 web` | tests the pull request's change and what it affects | the same, for that change |
| `/quality-runner:quality-runner PROJ-123 mobile env=stage` | runs the checks on the mobile app on `stage` | verdicts from that environment |
| `/quality-runner:quality-runner setup` | scans your project and writes the config after your OK | `quality-runner.toml` |

A ticket key, ticket URL, pull request or feature name all work. See every argument in [Usage](docs/usage.md).

## What you get

- **Context file:** the ticket, comments, linked issues, pull requests and Figma frames, each with a read status.
- **Feature note:** what the code does, with `file:line`, the business rules with sources, and what only you can settle.
- **Test cases:** a coverage map, a static verdict per case and live verdicts with evidence.
- **Bugs:** drafted, checked for duplicates and created only after your OK.
- **Run report:** Markdown and JSON for people who were not at the gates.
- **Run journal and event file:** what happened, who decided what, tokens and cost per phase.

## How a run flows

One phase runs in one agent session. The next session picks up the state from the files, so you can stop and continue
at any time.

| Phase | What it answers | Output | Your gate decision |
|---|---|---|---|
| 1 Explore | What does the code do now, and where is the boundary of what we test? | context file; feature note: code map, anchors, limits | the scope |
| 2 Define | What *should* it do? A validated oracle, with sources outside the code | rules block + decision list | bug or design, unconfirmed rules, open questions |
| 3 Design | How do we check every rule, human task and anchor? | test-case file with a coverage map | the set of cases and their form |
| 4 Verify | Which cases can the code already decide? | a static verdict per case + the remainder for live checks | what goes live |
| 5 Execute | What happens on a real environment? | live verdicts with evidence | the action plan, then the results |
| 6 Report | What do we report, and how? | bug table, run report, tracker writes, closing | which bugs to file, the summary comment, publishing |

A visual walkthrough, [`docs/how-it-works.html`](docs/how-it-works.html), covers the same ground with a diagram.

## The web app

Start runs and follow them in the browser instead of the terminal. It runs on your machine only.

```sh
npm --prefix ui/web ci && npm --prefix ui/web run build   # once
python3 ui/ui_server.py --project <run folder>            # prints the address and a token
```

- Start a run with the same arguments as the command, and watch its steps.
- Answer the gate question on the page, then start the next phase.
- Allow or deny a tool call, seeing its whole input first.
- Browse past runs, documents and token usage.

Details: [Usage → From the web app](docs/usage.md#from-the-web-app).

## How it works

| Part | What it is | Where |
|---|---|---|
| Method | an [Agent Skill](https://agentskills.io/specification): dispatcher, six phases, rules and templates | [`skills/quality-runner/`](skills/quality-runner/SKILL.md) |
| Checks | Python standard library scripts; exit `2` means a rule was broken | `skills/quality-runner/scripts/` |
| Plugin | hooks that run the guards, and role agents with their own model and tools | [`hooks/`](hooks/hooks.json), [`agents/`](agents/) |
| Web app | local server and React page | `ui/` |
| Your config | repositories, environments, roles, tracker and tools | `quality-runner.toml` in your project |

The full tree: [Repository layout](docs/repository-layout.md).

## Safe by design

- **Gates hold.** Writes to the feature note and test cases are blocked while a gate is open.
- **Quarantine.** Text that tries to give the agent orders is set aside, and the run stops for you to judge it.
- **Guards on every tool call.** Tools per role, a network allowlist and refusal of dangerous commands.
- **Production is off limits** unless you open it explicitly.

The hooks enforce these in the Claude Code plugin. The detector is a tripwire, not a boundary. Full detail:
[Safety and security](docs/safety.md) and [SECURITY.md](SECURITY.md).

## Quick start

### Requirements

| Tool | What it's for |
|---|---|
| Python 3.12 or newer as `python3` | the scripts and hooks (stock macOS ships 3.9) |
| `git`, `bash`, `curl` | the run itself |
| [Claude Code](https://code.claude.com/docs) | the plugin |
| Node (optional) | the web app and browser checks with Playwright |
| Docker (optional) | the local observability stack |

### Install and run

The repository is private: ask the owner for access, then run `gh auth login` and `gh auth setup-git`.

```sh
git clone https://github.com/IrynaShkvirko/quality-runner.git ~/quality-runner
cd <run folder>                       # holds the product repositories the feature touches
claude --plugin-dir ~/quality-runner
```

Then, in the session:

```
/quality-runner:quality-runner https://acme.atlassian.net/browse/PROJ-123 web
```

The first run sets up `quality-runner.toml`, then Phase 1 reads the ticket, maps the code and stops at its gate with a
question. Answer in your own words. Run the same command in a fresh session for each next phase.

To install the plugin instead, or to approve its tools once, see [Setup](docs/setup.md#quick-start-in-detail).

## FAQ

<details>
<summary><b>Will it file bugs or comment on tickets by itself?</b></summary>

No. It drafts them and writes only after your OK on the exact text.
</details>

<details>
<summary><b>Does it work without Jira, GitHub or Figma?</b></summary>

Yes. The agent asks you to paste the ticket, and the gap is stated at the gate. See
[missing capabilities](docs/other-agents.md#when-a-capability-is-missing).
</details>

<details>
<summary><b>Does it work with agents other than Claude Code?</b></summary>

The method can be used by any agent that reads Agent Skills and has a shell, with the gates run by hand. Only Claude
Code has a ready adapter. See [Other agents](docs/other-agents.md).
</details>

<details>
<summary><b>What does a run cost?</b></summary>

Every gate report shows the tokens used and, if you fill in prices, an API-equivalent cost. That figure is not a bill.
See [Costs](docs/costs-and-observability.md).
</details>

## Documentation

| I want to… | Read |
|---|---|
| Use the command, the web app and the run files | [Usage](docs/usage.md) |
| Install, configure, update or remove it | [Setup](docs/setup.md) |
| Understand the guards and the quarantine | [Safety and security](docs/safety.md) |
| Track tokens, budgets and telemetry | [Costs and observability](docs/costs-and-observability.md) |
| Fix a problem | [Troubleshooting](docs/troubleshooting.md) |
| Use another agent or platform | [Other agents and platforms](docs/other-agents.md) |
| Find my way around the code | [Repository layout](docs/repository-layout.md) |
| See what changed | [CHANGELOG.md](CHANGELOG.md) |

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
- **Web app:** covered by tests and checked end to end with a stub model; not yet run with a real model.
- **Other agents:** no ready adapter yet — follow [`adapters/PORTING.md`](adapters/PORTING.md), or run by hand at L1.

## Contributing

Run `python3 -m pytest` and `ruff check .` before a pull request. Rules for changes: [CONTRIBUTING.md](CONTRIBUTING.md).
Found a security problem? Follow [SECURITY.md](SECURITY.md).

## Licence

MIT, see [LICENSE](LICENSE). Parts of the web app are adapted from jarvis-agent, Copyright (c) 2026 Ivan Lapa, MIT.
