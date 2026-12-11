# Porting qa-feature-flow to your agent

**Who reads this:** an AI coding agent (or a person) that sets the package up in an agent environment that has no
ready adapter, or whose adapter does not fit its version. Ready adapters: [`claude-code/`](claude-code/) (full,
verified live), [`codex/`](codex/README.md) and [`cursor/`](cursor/README.md) (ready, not live-tested yet); each
README says what it covers. [`generic/`](generic/) is the by-hand fallback that works everywhere.

**Two worked examples** of a port, both written by following this file:
- [`codex/`](codex/README.md) — an agent whose hooks **block** like Claude Code's (exit 2, a `deny` decision on
  `PreToolUse`, a `Stop` block that becomes a new prompt): the translation is almost one to one; the open question is
  whether tool hooks carry the sub-agent's identity.
- [`cursor/`](cursor/README.md) — an agent whose stop hook can only **re-prompt** (`followup_message`, up to
  `loop_limit`) and whose tool hooks have **no actor field**: the stop gates become follow-ups, several gates are
  merged into one hook answer, and the sub-agent rules drop to L1 (a separate session per role).

**Why this file exists:** the package cannot be tuned to every agent. The method (`skills/qa-feature-flow/`) and the
gate scripts are agent-neutral; what differs between agents is how they load a skill, which hooks they have, what a
hook sees and how it can stop the model. This file tells the porting agent what the method needs, where the weak spots
are, and how to build a translation layer for its own environment — without changing the method.

**Prompt to give your agent** (from the folder that holds your product repositories and this package):

> Read `<path to qa-feature-flow>/adapters/PORTING.md` and port the package to yourself: check your own capabilities
> from your official documentation, build `adapters/<your-agent>/`, test it, and report what works automatically,
> what must be done by hand, and what is lost. Do not change `skills/qa-feature-flow/`.

## 1. What the method needs from the agent environment

Each row is a capability the method leans on, what breaks without it, and the fallback. The **weak spots** — where
a port most often loses enforcement silently — are marked ⚠️.

| # | Capability | Used for | Without it |
|---|---|---|---|
| C1 | Load a skill folder and start it **only on an explicit command** (no auto-trigger) | the whole method (`SKILL.md` is the entry point; files are read by relative path) | put the skill where the agent reads instructions and start it with a plain request naming `SKILL.md`; say in the agent's rules that it never starts by itself |
| C2 | Run shell commands with Python ≥ 3.11 | every gate and check script | the method degrades to L0 (prose only); not recommended |
| C3 ⚠️ | The agent knows **its own session id**, and hooks receive **the same** id | journal markers `session=<id>` (gates, Phase 5 plan and cards); hooks match markers against the hook's id | a guessed id silently disables the stop gate and the gate wait. Fallback: print the id into the context at session start (Claude Code: `normalize.py session-id`); if the agent exposes no id, pick one per session and pass it by hand everywhere (`skills/qa-feature-flow/references/markers.md`) |
| C4 ⚠️ | A **pre-tool hook that can block** a call and give the model a reason | `gate-wait-hook.py` (no writes to notes/test cases while a gate question is open), `live-executor-guard.py` (only the executor drives devices/browsers), `skeptic-guard.py hook` (the skeptic cannot read the code under test) | L1: the agent runs the checks itself at the moments in [`generic/README.md`](generic/README.md); nothing stops a skipped check — the gate report must say "by hand" |
| C5 ⚠️ | A **turn-end (stop) hook that can refuse the stop** and send a reason back to the model | `live-stop-gate.py` (Phase 5 cards go back to back), `blocked-claim-gate.py` (no "impossible" without an attempt) | L1 by hand; a stop hook that can only *observe* is not enough — treat it as L1 |
| C6 | Hooks on prompts, tool results/failures, sub-agent start/end, compaction, session end | `run-events.py` writes the run's fact file (who did what, when; which gate was answered) | facts written by the agent into the journal as labelled prose; `gate-wait-hook.py` falls back to the GATE-OPEN/CLOSED markers |
| C7 ⚠️ | **Sub-agents** with their own context, their own tool limits, a chosen model, and an **identity visible to hooks** (role name) | Phase 2 skeptic isolation, Phase 5 card executor, Phase 1/4 readers | a role runs as a separate session that gets only the files its brief lists; isolation is then a file list, not a mechanism — the gate report says so (`SKILL.md` "Sub-agents per phase"). Without a per-sub-agent model the tier table in `SKILL.md` cannot be followed: say so in the journal |
| C8 | A structured question to the human (options/buttons) | gates | a plain question in chat with numbered options; still write GATE-OPEN/CLOSED markers |
| C9 | Start another session, hear when it ends, message it | the conductor mode (`references/conductor.md`) | the session runs the phase itself (conductor fallback; built into `SKILL.md` step 5) |
| C10 | Cap large tool output / refuse whole-file reads of huge files | context economy (Claude Code: `output-hygiene.py`) | the agent reads notes and test cases by section with `note-section.py` and `tc.py` (already the method's rule) |
| C11 | Hooks configured **per project** (in the repository), not only per user | the same folder works for everyone who opens it | per-user install steps in the adapter README; hooks stay silent outside a folder with `feature-flow.toml` either way |

## 2. Procedure for the porting agent

1. **Inventory from documentation, not memory.** For each of C1–C11 find your agent's current official documentation
   and record: supported / partly / no, with the URL. A fact you cannot source is "unverified" and is treated as "no".
   Note your agent's version.
2. **Decide the level per gate.** Fill the table in §4: L2 (a hook runs it and can block), L1 (by hand, with the
   command and the moment), or "not possible" (and what is lost).
3. **Write the translation layer** `adapters/<agent>/normalize.py`:
   - read the agent's native hook payload, produce one normalized event ([`docs/event-schema.md`](../docs/event-schema.md)),
     pipe it into the gate script, translate the exit code back into the agent's blocking format
     (`0` allow · `2` block with the reason from stderr · `3`/`4`/`64`/`1` a loud error, never a silent pass);
   - stay silent (exit 0, no output) when no `feature-flow.toml` is reachable from the session's folder;
   - survive a `python3` older than 3.11 (stock macOS has 3.9): `import _pyguard` and call `_pyguard.defer()` before
     importing `_common`, keep everything imported before that parseable on Python 3.8+, do the project check first
     (silent outside a project on any Python), then `if not _pyguard.ok():` report `_pyguard.message()` loudly — once
     per session if you can — instead of running a gate (Claude Code: `_claude.old_python_answer`);
   - map sub-agent identity to `actor` = the role name (`guards.executor_actor`, `guards.skeptic_actor` in the config);
   - map tool names to `tool.kind` (`read`, `write`, `edit`, `shell`, `search`, `spawn`, `ask_human`, `web`, `mcp`,
     `other`) and the input keys the schema lists — gates match on `kind`, not on your tool names;
   - give the agent its session id at session start (C3), or document the by-hand fallback.
   Use [`claude-code/normalize.py`](claude-code/normalize.py) as the model (and [`codex/normalize.py`](codex/normalize.py)
   or [`cursor/normalize.py`](cursor/normalize.py), whichever agent is closer to yours); stdlib Python only.
4. **Write the install config** your agent reads (hooks file, skill location), project-level when the agent supports
   it, with paths that work after `git clone` of the package.
5. **Write `adapters/<agent>/AGENT-NOTES.md`** — the agent-specific reading of the method, loaded by your agent next to
   `SKILL.md` (as a rule, an `AGENTS.md` section, or whatever your agent reads). It maps the method's host words to
   yours: what "sub-agent", "structured question", "the skill's command", "the plugin's hooks" mean in your
   environment; which moments the agent must run a check **itself** because no hook does (copy them from
   [`generic/README.md`](generic/README.md) for every gate that is L1 in §4); and any limit of your environment the
   method must respect (context size, no sub-agent model choice, no project hooks). **Do not edit
   `skills/qa-feature-flow/`**: it is shared by every agent; agent-specific wording lives only in your adapter folder.
6. **Test without the agent:** `tests/adapters/test_<agent>.py` with payload fixtures shaped exactly as your
   documentation shows (cite the URL in the fixture), covering: each event mapping; a blocking round trip through a
   real gate script; silence without `feature-flow.toml`; the session id. Run `python3 -m unittest discover -s tests`.
7. **Test live, each check with a negative control** (if the agent is installed and signed in), in a scratch folder
   with a minimal `feature-flow.toml`:
   - session id: the agent reports the id the hook saw; in a folder without the config it reports none;
   - gate wait: with `<!-- GATE-OPEN session=<id> -->` last in a run journal, a write to a test-case file is refused
     with the gate's reason; after `GATE-CLOSED` it goes through;
   - stop gate: with `<!-- P5-PLAN session=<id> cards=2 -->` and one `P5-CARD`, ending the turn is refused with the
     reason; after `P5-CLOSED` it ends.
   A hook that fires but cannot block counts as L1.
8. **Report** with the §4 table, the list of facts with URLs (unverified ones marked), and the capabilities lost
   compared with Claude Code. Propose the adapter as a pull request; do not change the method or the gate scripts to
   make a test pass.

## 3. Rules for the port

- Never turn a violation into a warning to make the agent "work"; a gate you cannot enforce is L1 and is reported.
- Never treat a missing script, journal or config as a pass (exit `3`/`4` are errors).
- Never put secrets into hook configs; the config names files and variables only.
- Keep the gate scripts and the normalized schema unchanged. If the schema truly lacks a field your agent needs,
  propose the schema change separately, with the reason.

## 4. Support table (copy into `adapters/<agent>/README.md`)

| Gate / function | Script | Level here (L2 / L1 / none) | How (hook event or by-hand moment) | Source URL |
|---|---|---|---|---|
| Session id in context | `normalize.py session-id` (or by hand) | | | |
| Gate wait (no note/test-case writes during a gate) | `gate-wait-hook.py` | | | |
| Executor-only devices/browsers (Phase 5) | `live-executor-guard.py` | | | |
| Skeptic isolation (Phase 2) | `skeptic-guard.py` | | | |
| Phase 5 stop gate | `live-stop-gate.py` | | | |
| No "impossible" without an attempt | `blocked-claim-gate.py` | | | |
| Run facts file | `run-events.py` | | | |
| Output caps / big-file reads | adapter-specific | | | |
| Sub-agent model choice | adapter-specific | | | |
| Artifact checks (`check-*.py`, `tc.py`, …) | plain commands | L1 everywhere (the phases name the moment) | | |
