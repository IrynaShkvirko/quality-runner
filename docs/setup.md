# Install, set up, update

[← README](../README.md)

## Quick start in detail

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
([`references/conductor.md`](../skills/quality-runner/references/conductor.md)).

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
- What the hooks read and write, and what may use the network (only the opt-in telemetry export and publish targets): [SECURITY.md](../SECURITY.md). Hook details:
  [`adapters/claude-code/README.md`](../adapters/claude-code/README.md).
- claude.ai and the Skills API are not supported: they reject `disable-model-invocation`.

## Set up on your own project

1. **Start the agent in the folder that holds your product repositories** (or their clones) and run the command. With
   no `quality-runner.toml` found, the skill first runs **setup**
   ([`references/setup.md`](../skills/quality-runner/references/setup.md)): it scans the folder read-only, shows what it
   found, asks only about what is missing (five blocks at most, each question with a proposed answer you can accept with
   `ok`), and writes the config, the templates and the QA folders after your OK. No secrets go into the config — only
   the names of the files and variables that hold them. If the folder is not a git repository, setup offers to
   `git init` it with the product repositories gitignored (the method commits its artifacts at every gate).
2. **Connect your sources** (optional, recommended) — [`references/setup.md`](../skills/quality-runner/references/setup.md)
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
   [`references/mobile-layer.md`](../skills/quality-runner/references/mobile-layer.md).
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

**The config at a glance** — every key: [`references/config.md`](../skills/quality-runner/references/config.md); the
template: [`assets/quality-runner.toml.template`](../skills/quality-runner/assets/quality-runner.toml.template).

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

## Update and uninstall

**Coming from `qa-feature-flow`?** Follow the migration steps in [CHANGELOG.md](../CHANGELOG.md) ("Migration from qa-feature-flow"): reinstall the plugin, rename `feature-flow.toml` and the `QA_FEATURE_FLOW_*` variables.

**Claude Code plugin.** Update: `claude plugin marketplace update quality-runner`, then
`claude plugin update quality-runner@quality-runner`, and restart Claude Code. Remove:
`claude plugin uninstall quality-runner@quality-runner` and `claude plugin marketplace remove quality-runner` (the
`/plugin` menu in a session does the same). With `--plugin-dir`, update the clone (`git -C ~/quality-runner pull`)
or delete it. A copied skill (`.claude/skills/quality-runner/`) is updated or removed by replacing or deleting that
folder.

**What stays in your project** (it is yours; nothing is deleted on uninstall):

- `quality-runner.toml` and the QA folders it names: feature notes, test cases, run journals, bug drafts, the copied
  templates (`qa.templates`) and the tag dictionary.
- `<run>.events.jsonl` beside each run journal (committed; see [SECURITY.md](../SECURITY.md) for what it holds) and
  `<qa.root>/.tool-output/` if output capping is on.
- Machine-local state in `~/.quality-runner/` (event buffers, gate counters, skeptic packets, telemetry export state)
  — safe to delete when no run is in progress — and the quarantine `~/.quality-runner/quarantine/` (text a run kept
  out of the agent's context; delete it once nobody needs to review it).

After an update, the templates already copied into your workspace stay as they were. Compare them with
`skills/quality-runner/assets/templates/` and copy over what you want; `/quality-runner:quality-runner setup check`
compares your config with the current contract. [CHANGELOG.md](../CHANGELOG.md) lists what changed.
