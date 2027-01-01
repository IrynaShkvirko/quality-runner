# Contributing to quality-runner

Thank you for helping. This file holds the rules for changes to the package itself; users of the package need only
[README.md](README.md).

## Rules
- Everything in this repo is in **English**: docs, method text, code, comments, commit messages, issues and PRs,
  including the patterns the scripts match.
- Phases are numbered **1–6** (`Phase N`, short `PN`).
- No project specifics in the package: no product names, ticket ids, internal tools or hostnames. Anything
  project-shaped is a config key ([`references/config.md`](skills/quality-runner/references/config.md)).
- No production history in the method text: a measurement may justify a rule ("in one real project, …"), but the
  method does not tell how it was built. Templates in `assets/templates/` are copied into the user's workspace and
  carry instructions only.
- Skill format: [Agent Skills spec](https://agentskills.io/specification) (frontmatter fields `name`, `description`,
  `license`, `compatibility`, `metadata`, `allowed-tools`, plus `disable-model-invocation`); `SKILL.md` ≤ 500 lines;
  relative paths from the skill root; references one level deep from `SKILL.md`.
- Size: `tests/data/skill-size/limits.json` caps, per skill, the words of `SKILL.md` and of each file in `phases/` and
  `references/`; `tests/test_skill_size.py` fails on a file over its limit, without one, or more than 200 words under
  it (lower the limit, so the cut stays). Raising a limit is allowed: it shows in the diff, and the PR says why. The
  line cap for `SKILL.md` there is its size today; the target is 500.
- Scripts: Python ≥ 3.12, stdlib only; `--help`; JSON on stdout, diagnostics on stderr; distinct exit codes
  (`0` pass · `2` gate violation · `3` config · `4` input · `64` usage). Never treat a missing script or file as "pass".
- No network calls from hooks. Scripts call the network only where the user opted in or the config names the host:
  `run-events.py otel` (`[observability]`), `run-report.py publish` (a configured command), `preflight.py` and
  `api-call.py` (the hosts of `envs.list`). Every HTTP call goes through `_http.request` / `send_json` (a test fails
  on any other `urlopen`).
- A back end with more than one possible implementation is a class behind one interface: a publish target kind is a
  `_publish.Publisher` subclass registered in `_publish.KINDS`; the telemetry transport is `_otel.OtlpHttpExporter`
  (another transport is a class with the same `endpoint` and `send`). Add the class, its docs and a test; the
  calling script does not change.
- Timestamps come from `_common.utc_now()`, path and key names from `_common.slug()`.
- Script layout: commands in `scripts/run/` (start a run, the environment, run facts and report), `scripts/guards/`
  (hook guards), `scripts/checks/` (gate and artifact checks), `scripts/cases/` (test cases and coverage),
  `scripts/automation/` (generated tests); shared modules in `scripts/lib/`. A command starts with the one `sys.path.insert(… os.pardir, "lib")` line before its
  first `import _common`; command names are unique across the folders (the adapter finds a hook script by name).
  Nothing lives directly in `scripts/` (a test fails on a file there).
- Shared logic lives in one `_module.py` per concept, never copied into a script: the event file and the phase rule
  (`_events`), environments, roles and secrets (`_envs`), machine-local places (`_paths`), Markdown sections and
  tables (`_md`), PR references and ticket keys (`_prref`), run-journal headers and markers (`_journal`), config
  (`_config`), CLI plumbing (`_common`). A hyphenated script is a thin CLI; if another script needs its logic, move
  the logic into a `_module.py` instead of loading the script with `importlib`.
- Guards answer through `_guard.py`: a new guard implements `decide(cfg, event) -> Verdict` and calls
  `_guard.run_hook(cfg_arg, GATE, (event kinds,), decide)`; it never prints its own JSON. A new check in
  `security-guard.py` is a `_guard.Rule` subclass (a `name`, a one-line docstring, `check(guard, event) -> message |
  None`) added to `CHAIN` in the order it should run, with a test; `security-guard.py rules` lists the chain.
- Names say what they hold: no one- or two-letter variables, parameters, attributes, functions or import aliases
  (`parser` / `args`, not `p` / `a`; `for key, value in …`, not `k, v`; `import _journal`, not `as J`). Allowed short
  names: `_`, `ok`, `i` (a plain loop index), `id`, `ts`, `ctx`, `cfg`. `tests/test_naming.py` enforces it; JSON
  fields keep the names the data uses.
- Read config through the `_config.Config` accessors (`value`, `is_set`, `date_floor`, `env`, `channel_prefixes`),
  never `cfg.get(...)` plus your own `"none"` / placeholder test: the accessors define what "unset" means once.
  Plain dicts that cross module boundaries get a `TypedDict` (`_usage.Usage`, `_events.EventRow`); the JSON stays as it is.
- State written by the skill (journals, notes, test cases) lives in the user's project, never in the plugin dir.
- An integration test (`tests/integration/`) ships with at least one mutant in `mutants.json`: an edit that breaks
  exactly what the test guards (or a flaw for the scripted agent), and the text of the failure it must produce.
  `test_mutants_manifest.py` fails on a test without one; `check_mutants.py` runs them. A test that has never been
  seen failing for the right reason is not done.
- All tests are pytest-style. A test file holds only the test steps and the asserts:
  - fixtures live in fixture modules: `tests/fixtures/` (one module per area, registered in `tests/conftest.py`) for the
    unit tests, `tests/integration/conftest.py` for projects, fake servers, MCP clients, the guard and agent runs;
  - payloads (hook payloads, events, journal rows, transcripts, run files; JSON-RPC messages, scenarios and `.mcp.json`
    entries for the integration tests) come from factories: `tests/factories/`, `tests/integration/factories.py`;
  - step helpers that do not assert (runners, small servers, git repos) live in `tests/support/` and
    `tests/integration/support.py`;
  - configs, notes, journals and prompts the tests use are files in `tests/data/` and `tests/integration/data/`, not
    multi-line strings in the test;
  - cases of one check are `@pytest.mark.parametrize` rows, not a loop or a subTest;
  - no test file edits `sys.path`: the import roots are set in `pytest.ini`;
  - harness code logs through `logging` (`qr.*` loggers); pytest shows the log of a failing test.
- A server's tool names and schemas come from its snapshot (`tests/integration/snapshots/`, refreshed as its
  README says); never type a tool name into a test or the method text without checking it against the snapshot.
- A new config key is documented in `references/config.md` and the template in the same change
  (`tests/test_config_contract.py` checks the contract).

## Checks before a change
Run these from the repository root; all must pass. CI runs the tests, ruff, the mutation check and the evals (scripted agent) on Python 3.12.

```bash
python3 -m pytest        # install once: pip install pytest; config in pytest.ini
```

```bash
python3 tests/integration/check_mutants.py      # each integration test fails on the mutant that breaks what it guards
```

```bash
python3 -m pytest evals        # install once: pip install -r requirements-evals.txt; evals/README.md
```

```bash
ruff check .        # install once: pipx install ruff (or pip install ruff); config in ruff.toml
```

```bash
claude plugin validate --strict .
```

```bash
claude plugin validate --strict .claude-plugin/plugin.json
```

The first `validate` checks the marketplace manifest only; the second checks the plugin itself (manifest, hooks,
agents, skills). CI ([`.github/workflows/test.yml`](.github/workflows/test.yml)) runs the lint, the unit tests, the mutation check and the evals with the scripted agent on Python 3.12,
the lowest version the package supports, including the manifest consistency test (`tests/test_manifests.py`) and the config contract test. It does not run
`claude plugin validate`: that needs the Claude Code CLI, so run both commands locally before you open a PR.
The real-agent tests (`tests/integration/test_agent_context.py`, the `real` cases) call a model; they run in
[`.github/workflows/integration.yml`](.github/workflows/integration.yml) (by hand only, with the
`ANTHROPIC_API_KEY` secret) or locally: `QR_AGENT_TESTS=1 python3 -m pytest tests/integration/test_agent_context.py -k real`.

The version lives in three places that must agree: `.claude-plugin/plugin.json`,
`metadata.version` in `skills/quality-runner/SKILL.md`, and the "Status" section of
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
