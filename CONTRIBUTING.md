# Contributing to qa-feature-flow

Thank you for helping. This file holds the rules for changes to the package itself; users of the package need only
[README.md](README.md).

## Rules
- Everything in this repo is in **English**: docs, method text, code, comments, commit messages, issues and PRs.
  The one exception is described under [Ukrainian patterns in the scripts](#ukrainian-patterns-in-the-scripts).
- Phases are numbered **1–6** (`Phase N`, short `PN`). Older numbering survives only in `COMPAT` branches of the
  scripts that read existing run journals ([`docs/event-schema.md`](docs/event-schema.md)).
- No project specifics in the package: no product names, ticket ids, internal tools or hostnames. Anything
  project-shaped is a config key ([`references/config.md`](skills/qa-feature-flow/references/config.md)).
- No production history in the method text: a measurement may justify a rule ("in one real project, …"), but the
  method does not tell how it was built. Templates in `assets/templates/` are copied into the user's workspace and
  carry instructions only.
- Skill format: [Agent Skills spec](https://agentskills.io/specification) (frontmatter fields `name`, `description`,
  `license`, `compatibility`, `metadata`, `allowed-tools`, plus `disable-model-invocation`); `SKILL.md` ≤ 500 lines;
  relative paths from the skill root; references one level deep from `SKILL.md`.
- Scripts: Python ≥ 3.11, stdlib only; `--help`; JSON on stdout, diagnostics on stderr; distinct exit codes
  (`0` pass · `2` gate violation · `3` config · `4` input · `64` usage). Never treat a missing script or file as "pass".
- No network calls from hooks or scripts.
- State written by the skill (journals, notes, test cases) lives in the user's project, never in the plugin dir.
- A new config key is documented in `references/config.md` and the template in the same change
  (`tests/test_config_contract.py` checks the contract).

## Ukrainian patterns in the scripts
The method was first used with run journals written in Ukrainian. Several scripts (for example
`check-coverage-map.py`, `anchors-check.py`, `blocked-claim-gate.py`, `check-gate-report.py`) still accept the
Ukrainian headings, markers and phrases of those journals next to the English ones, so existing journals keep passing
the gates. Such patterns sit next to a `COMPAT` comment (on the line or on the block of tokens it belongs to), and their tests are marked `# COMPAT`.
Do not add new Ukrainian patterns, and do not remove the existing ones without a migration note in the CHANGELOG.
The full mapping of old markers is in [`docs/event-schema.md`](docs/event-schema.md).

## Checks before a change
Run all three from the repository root; all must pass.

```bash
python3 -m unittest discover -s tests
```

```bash
claude plugin validate --strict .
```

```bash
claude plugin validate --strict .claude-plugin/plugin.json
```

The first `validate` checks the marketplace manifest only; the second checks the plugin itself (manifest, hooks,
agents, skills). CI ([`.github/workflows/test.yml`](.github/workflows/test.yml)) runs the unit tests on Python 3.11,
3.12 and 3.13, including the manifest consistency test (`tests/test_manifests.py`) and the config contract test. It does not run
`claude plugin validate`: that needs the Claude Code CLI, so run both commands locally before you open a PR.

The version lives in five places that must agree: `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`,
`.cursor-plugin/plugin.json`, `metadata.version` in `skills/qa-feature-flow/SKILL.md`, and the "Status" section of
`README.md` (`tests/test_manifests.py` checks it).

## Working on the package with Claude Code
This repository has no root `CLAUDE.md` on purpose: a `CLAUDE.md` at the plugin root fails
`claude plugin validate --strict`, and it would land in the user's project when an adapter is installed by cloning.
Put your own agent notes into `CLAUDE.local.md` (gitignored).

## Git
- One branch per change; open a PR to `main` using the PR template.
- Commit messages: imperative English.
- Add a line under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md) for anything a user would notice.

## Reporting a vulnerability
See [SECURITY.md](SECURITY.md); do not open a public issue for it.
