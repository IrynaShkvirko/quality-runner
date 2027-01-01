# Repository layout

[← README](../README.md)

```
.claude-plugin/          plugin.json, marketplace.json (the repository is its own marketplace)
skills/quality-runner/   the Agent Skill
  SKILL.md               dispatcher: config, phase order, gates, cross-cutting objects
  SOUL.md                how a run writes: style and words
  phases/                1-explore … 6-report — the method of each phase
  references/            principles, web/mobile layers, Phase 5 references, roles, conductor, config, setup, markers, security
  assets/                gate-report forms (output/), artifact templates (templates/), the config template
  scripts/               Python ≥ 3.12 stdlib, JSON on stdout, exit 2 = gate violation
    run/                 start a run and talk to the environment: run-args, pr-ref, preflight, api-call, models,
                         run-events (the run's facts, tokens, telemetry), run-report
    guards/              hook guards: security, live-executor, skeptic, gate-wait, live-stop, blocked-claim
    checks/              gate and artifact checks: gate report, context, injection, knowledge, writes, decisions
    cases/               test cases and coverage: tc, tc-export, coverage map, module matrix, tags, verdicts, anchors
    automation/          generated tests: automation-target, select-cases, check-automation-map, automation-worktree, check-locators, check-owned-paths, check-test-rules, run-test-file, commit-test-file, check-tests, check-test-review, open-pr, automation-fix
    lib/                 shared modules (`_config`, `_events`, `_guard`, …), imported only
skills/automate/         the skill that turns live-checked cases into tests (SKILL.md, test-writing references)
agents/                  Claude Code role agents: context-collector, code-mapper, rules-skeptic, static-verifier, live-verifier, work-reviewer, test-writer, test-reviewer
hooks/hooks.json         Claude Code hooks → adapters/claude-code/normalize.py → scripts
adapters/claude-code/    payload normalizer, transcript replay, output hygiene, model guard
adapters/PORTING.md      how an agent builds an adapter for itself
adapters/generic/        L1: the gates by hand, for any agent
ui/                      the local web app: ui_server.py and the React page in ui/web
evals/                   the skill run on scenarios against fake sources and scored
observability/           local Grafana stack (docker compose) and the quality-runner dashboard
docs/                    these documents and how-it-works.html; .vitepress/ builds them into the docs site
package.json             the docs site only (VitePress): npm run docs:dev, docs:build, docs:preview
examples/ci/             a CI workflow that runs the gate checks in a QA repository
tests/                   unit tests of the scripts and adapters
.github/                 CI of this repository (test.yml), issue and pull request templates
USER.example.md          example of your style preferences, copied to ~/.quality-runner/USER.md
SECURITY.md              what the hooks run, read and write; how to report a vulnerability
CONTRIBUTING.md          rules for changes, checks before a change
CHANGELOG.md  LICENSE    release notes; MIT licence
```

## The pieces

- **The method** — an Agent Skill in [`skills/quality-runner/`](../skills/quality-runner/SKILL.md) (open
  [Agent Skills](https://agentskills.io/specification) format): `SKILL.md` is the dispatcher, `phases/` the method of each
  phase, `references/` the rules, `assets/` the report forms and templates.
- **The checks** — `skills/quality-runner/scripts/`: Python standard library only, JSON on stdout, exit `2` = a rule
  was broken. The agent runs them at fixed moments; the hooks run the guards on every tool call.
- **The Claude Code plugin** — `.claude-plugin/`, [`hooks/hooks.json`](../hooks/hooks.json), [`agents/`](../agents/): the
  same skill plus hooks and role agents that run the guards automatically.
- **Your project's config** — everything project-specific (repositories, environments, roles, tracker, tools) lives
  in one file in **your** project, `quality-runner.toml`. The package names no project.

**Roles.** The main session runs a phase and talks to you. Narrow jobs go to sub-agents with their own model and tool
list: `context-collector` (reads the tracker and code host), `code-mapper` (maps one code layer), `rules-skeptic`
(audits the rules without seeing the code under test), `static-verifier` (weighs cases against the code),
`live-verifier` (the Phase 5 executor — the only role that drives the browser or a device, and never sees the expected
result).
