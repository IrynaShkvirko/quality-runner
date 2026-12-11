# Changelog

All notable changes to this package are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the package uses [Semantic Versioning](https://semver.org/)
(before 1.0, a minor version may change the method or the config contract).

## [Unreleased]

### Changed
- The repository moved to `irash_labs/qa-feature-flow` and is private; access is granted per person. Manifests,
  README, adapter guides, the issue-template link and the CI example use the new address (the old one redirects).
  The CI example checks the package out with a `QA_FEATURE_FLOW_TOKEN` secret. The README says how to get access
  (owner invitation, then `gh auth login` and `gh auth setup-git`).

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
  ticket into `tickets/` and the tokens into `.env` of a workspace-template clone, and leaves `feature-flow.toml` and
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
  matcher, searches for `feature-flow.toml` once and runs the applicable gates in parallel; any denial becomes one deny
  with every reason. Outside a feature-flow project a tool call now starts one `python3` for the pre-action gates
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
- Codex and Cursor install docs: a shallow clone kept out of your project's git, and `QA_FEATURE_FLOW_ROOT` instead of
  editing every hook path.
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
- Adapters for OpenAI Codex ([`adapters/codex/`](adapters/codex/README.md)) and Cursor
  ([`adapters/cursor/`](adapters/cursor/README.md)), written from the agents' official docs and tested with documented
  payload shapes, but **not live-tested**. Codex hooks block like Claude Code's; whether its tool hooks carry the
  sub-agent's identity is unverified. Cursor's stop gates re-prompt instead of blocking, and its tool hooks carry no
  sub-agent field. Each README has a support table, the facts with their sources, the unverified list and a live-test
  checklist.
- A porting guide for any other agent: [`adapters/PORTING.md`](adapters/PORTING.md) — what the method needs from an
  agent (capabilities C1–C11), the procedure an agent follows to build its own adapter, live checks with negative
  controls and a support-table template.
- Plugin manifests for Codex (`.codex-plugin/plugin.json`) and Cursor (`.cursor-plugin/plugin.json`), each pointing
  to its own hook set, so an installed plugin does not load the Claude Code hooks.
- `skills/qa-feature-flow/agents/openai.yaml`: Codex never starts the skill by itself.
- `tests/test_manifests.py`: the version fields agree; each agent's manifest points at its own hooks.

### Changed
- Both new adapters apply the Python guard like the Claude Code one.
- README "Use in other agents" lists the ready adapters and their main limitation; `references/markers.md` says how
  each adapter gives the agent its session id.

## [0.2.2] — 2026-11-08

### Fixed
- Python older than 3.11: hooks no longer fail with a traceback on every tool call. Outside a feature-flow project
  they stay silent on any Python; inside one they report "qa-feature-flow needs Python 3.11+, found X.Y" once per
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
  [`IrynaShkvirko/qa-feature-flow-workspace`](https://github.com/IrynaShkvirko/qa-feature-flow-workspace).

## [0.2.0] — 2026-11-08

Initial public release.

### Added
- The method as an Agent Skill ([`skills/qa-feature-flow/`](skills/qa-feature-flow/SKILL.md)): six phases (Explore, Define, Design, Verify static, Execute, Report) with a human gate between phases; web
  and mobile layers, Phase 5 references, roles, conductor mode, the config contract, setup, gate-report forms and six
  artifact templates. Everything project-specific is a key in `feature-flow.toml`.
- Setup for a new project: a read-only scan, at most five blocks of questions with proposed answers, then the config,
  templates and QA folders after the human's OK; `setup check` compares an existing config with the contract.
- 19 gate and check scripts (Python ≥ 3.11, standard library only): `--help`, JSON on stdout, exit `0` pass ·
  `2` violation · `3` config · `4` input · `64` usage. Among them `anchors-check.py` (SQL and Alembic migrations,
  Python and JS routers), `task-commits-check.py` (with shallow-clone limits) and `tc-export.py` (test cases and live
  results as CSV for a test management system).
- The Claude Code plugin: hooks on ten events that run the gates (`hooks/hooks.json`), the payload normalizer,
  transcript replay, output hygiene, a sub-agent model guard, and the two role wrappers (rules skeptic, live
  verifier). Hooks stay silent in folders without `feature-flow.toml`.
- The agent-neutral event schema ([`docs/event-schema.md`](docs/event-schema.md)) and the L1 guide for agents
  without hooks ([`adapters/generic/README.md`](adapters/generic/README.md)).
- A demo orders service with one feature to test and a planted bug ([`examples/demo-app/`](examples/demo-app/README.md)),
  and Phases 1–4 of a real run on it ([`examples/sample-run/`](examples/sample-run/README.md)).
- Unit tests for every script and adapter.
- MIT licence.

[Unreleased]: https://github.com/irash_labs/qa-feature-flow/compare/v0.5.1...HEAD
[0.5.1]: https://github.com/irash_labs/qa-feature-flow/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/irash_labs/qa-feature-flow/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/irash_labs/qa-feature-flow/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/irash_labs/qa-feature-flow/compare/v0.2.2...v0.3.0
[0.2.2]: https://github.com/irash_labs/qa-feature-flow/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/irash_labs/qa-feature-flow/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/irash_labs/qa-feature-flow/releases/tag/v0.2.0
