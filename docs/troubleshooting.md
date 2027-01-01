# Troubleshooting

[← README](../README.md)

| Symptom | Cause | What to do |
|---|---|---|
| `git clone` / `plugin marketplace add` answers "repository not found" | the repository is private | ask for access, accept the invitation, `gh auth login` and `gh auth setup-git` |
| "environment `qa` is not in the config" | `--env` names an environment that `[[envs.list]]` does not have | use one of the names listed, or add the environment to the config |
| "--env … differs from this run's environment" | a later phase was started with another `--env` than the run journal records | answer whether the rest of the run moves to the new environment, or start the phase without `--env` |
| "the ticket URL is on …, the project's tracker is …" | the URL points to another tracker site than `tracker.base_url` | use a ticket of your tracker, or fix `tracker.base_url` |
| The command `/quality-runner:quality-runner` is not offered | the plugin is not loaded | start with `claude --plugin-dir …` or install it ([Install](setup.md#install-in-claude-code)); restart Claude Code after installing |
| "quality-runner needs Python 3.12+" (once per session), gates off | `python3` is older than 3.12 | install a newer Python and put it first on `PATH`; restart the session |
| The hooks do nothing | no `quality-runner.toml` found from the session's folder (upward, or three levels down) | start in the run folder, or set `QUALITY_RUNNER_CONFIG` to the config path |
| Permission prompts on every step | `git`, `curl`, `python3` are asked as usual after the first turn | allow them for the run folder (`.claude/settings.local.json`, see the quick start) |
| "Stop hook error occurred" | usually a stop gate sending the turn back on purpose | open it (ctrl+o): an intended block names the gate and what to do, and the agent continues; a real failure shows a Python traceback |
| The skeptic answers `NO PACKET` | it was launched without the packet from `skeptic-guard.py arm` | let the phase text launch it; by hand, pass the packet path `arm` printed. Until then the rules are labelled `unaudited` |
| Phase 1 says a source `failed` or `not-configured` | the MCP server is not connected or its sign-in expired | run `/mcp` and sign in; or answer the agent's offer to paste the ticket — the gap is stated at the gate |
| A Figma link is `skipped: no frame link` | the link points to a whole file | copy a link to a frame or layer (Copy link to selection) |
| The web app says nothing has come from the session for some minutes | a command or tool hangs, or the process is stuck | check the console; press **Stop session**, then **Continue** |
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
| `API-equivalent cost: not configured` | `[pricing.models]` is empty | fill it ([`references/setup.md`](../skills/quality-runner/references/setup.md) §"Token prices") or ignore — tokens are still shown |
| `docker compose … up` fails with "Bind for …:3000 failed: port is already allocated" | another app uses port 3000 | `GRAFANA_PORT=3001 docker compose -f observability/docker-compose.yml up -d`, then open <http://localhost:3001> ([observability/README.md](../observability/README.md)) |
| `observability: export … failed` | the backend is not running | `docker compose -f observability/docker-compose.yml up -d`; nothing is lost, the next export sends the same spans |
| The gate report check fails (over 15 lines / 1500 characters, missing line) | the report breaks the form | the agent compresses and re-checks; the copied `Context`, `Tokens:` and `Security:` lines do not count toward the size |
| A run's events are missing in git | the session never wrote the run journal, or the tail stayed in another worktree | `run-events.py show` warns and names the command: `run-events.py attach <session> {journal.md}` |
| Windows | the hooks call `python3` and the scripts expect `bash` | use WSL |

Hook internals and what each gate reads: [`adapters/claude-code/README.md`](../adapters/claude-code/README.md),
[SECURITY.md](../SECURITY.md). Fixed strings the scripts look for: [`references/markers.md`](../skills/quality-runner/references/markers.md).
