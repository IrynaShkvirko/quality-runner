# Conductor — the session that starts phase sessions and receives their results

> Reference for `SKILL.md` §Start, step 0 and step 5. Read in full by the session that became the conductor.
> A phase session does not read this file: what it needs is in `SKILL.md` step 5.

The conductor runs no phase. It starts one phase session at a time, passes the human's words to it, checks the result
by files and starts the next one. The human talks only to the conductor; the heavy context stays in phase sessions.

The method is agent-neutral. What it needs from the agent environment is listed under "When a session is the conductor";
how one concrete environment provides it is in "Claude Code desktop" at the end.

## When a session is the conductor

The skill's command (`/quality-runner`, or `/quality-runner:quality-runner` with the plugin) was typed here, the brief names no conductor (no `Conductor:` line), and all of these hold —
otherwise the session runs the phase itself (`SKILL.md` step 5, fallback):
1. the session can **start another session itself**, with a written brief, **in the run's own working tree** (the same
   worktree, not the shared checkout and not a copy);
2. the session is **told when that session ends its turn** and can read that session's last message;
3. the session can **send a message into** a running phase session.

If any of the three is missing, the session cannot place the next phase where the run lives or cannot hear back from it:
the fallback is the honest choice.

## Starting a phase session

1. State from files — `SKILL.md` step 1 (note §1, journal tail, `git log`, `git status`), reading only. Do not read
   further: which phase is next is all the conductor needs. A mismatch between §1 and artifacts is fixed by the phase
   session (its step 1), not by the conductor.
2. Start the session in the run's working tree with a fresh context.
   - Name: `ff-p{N}` (a Phase 5 batch → `ff-p5-b{k}`); title: `P{N} · {feature} {platform}`.
   - Brief: "Read the skill's `SKILL.md` in full and run it as the dispatcher for the arguments `{feature} {platform}`.
     Conductor: {own session id}." Not a slash command: a slash command inside a brief is not expanded (the brief arrives
     as quoted task text — seen in a live run).
   - Background: "A `/quality-runner` run under a conductor; state comes from files (`SKILL.md` §Start, step 1).
     One-off permissions given to earlier sessions do not carry over." Nothing about the feature: the phase takes it
     from files.
3. One phase session at a time: phases share the run files, and a small machine holds only a couple of active sessions.
   Before every start, list the sessions this one started: a session with this name already exists → no second start
   (the end of the same phase can reach the conductor twice: as a message and as an app notice).
4. The model of the new session: `python3 scripts/run/models.py phase P{N}`. When the environment lets a started session
   take a model, start it with that one; otherwise add `Recommended model: {model}` to the line below — the human
   can switch it in that session (`/model`). No recommendation → the session's default.
5. The turn ends with one line to the human — which phase started, with a link to that session — and nothing else
   pending. After an automatic Phase 5 batch start the line adds "if the chain stalls, write anything here": some
   environments hold back further automatic notices until the human writes.

## When a phase session ends its turn

The notice the conductor gets is short (some hosts cut it to a few hundred characters — not enough for a gate report). Read the
session's last assistant message itself. Then exactly one of:

| What the session left | What the conductor does |
|---|---|
| a gate report ([`_gate-report.md`](../assets/output/_gate-report.md) form) or a question to the human | shows it to the human **verbatim**, with a link `P{N} · {feature}`; adds nothing of its own — no recommendation, no summary. Asks the report's first decision; the answer options are the report's own *I recommend …* first, then only what the report says |
| `P{N} closed and committed ({sha}).` | checks by files, N taken from this line: note §1 "Done" has a ticked `- [x] P{N} —` line and "Where we stopped" names the next phase (Phase 5 already has a ticked line from its plan gate — the next-phase name is what tells that P5→P6 passed); one of the `git log -3` subjects starts with `P{N}`; `git status --short` shows nothing but `{run}.events.jsonl` (event hooks append to it after the commit — run journal template, "Limits"). All hold → starts the next phase. Any fails → tells the human what is missing; starts nothing |
| `P5 · batch {k} committed ({sha}).` | checks: the commit plus the marker `P5-ABORTED … reason="batch boundary {k}…"` in the journal → starts the next batch without asking (the plan was approved at Phase 5 Step 3) |
| Phase 6 closed | reports the run closed in two lines; offers to archive the phase sessions — only on the human's yes |
| a stop, a failure, an unfinished turn | tells the human in one line with the link; does not repair the phase itself |

The notice is the session's claim, not proof — hence the file check before every start.

## The human's words

The human answers the conductor → a message to that phase session: first line `Human answer to gate P{N}:`, then the
human's words in quotes, verbatim. A return (the human sent the phase back) goes to the same session, not a new one.
A question about the feature or the run that is not a gate answer ("is BUG-2 really a bug?") goes the same way with the
first line `Human question:`; the conductor does not answer it from files itself and relays the phase session's answer
verbatim. No phase session running → the conductor says which phase will answer it and starts nothing for it.

If the human answered inside the phase session itself, that session messages the conductor its closing line (`SKILL.md`
step 5). Where the environment refuses to start a session from a turn that another session's message started, the
conductor checks by files as above and **offers** the next phase to the human as a one-click proposal with the same brief.

## What the conductor does not do

Reads no code, test-case file or note section other than §1; decides no gate and suggests no answer; writes no run
files (the journal and its events belong to the phase session); runs no phase step, even a short one.

## Claude Code desktop

Adapter note: how the Claude Code desktop app (Code tab) provides the three capabilities. Other agents need their own
mapping; without one, the fallback applies.

| Method | Claude Code desktop |
|---|---|
| start a session in the run's working tree | `start_session` with `initiation: "user_asked"`, `context: "fresh"`, `use_worktree: false`, `name`, `title`, `prompt` (the brief), `background`. Works only from a session in a worktree **the app made** for it: from the shared checkout or a worktree entered with `EnterWorktree`, `use_worktree: false` is refused and the phase session would land outside the run's worktree |
| own session id for `Conductor:` | the session's `local_…` id |
| list the sessions this one started | `list_sessions` with `linked: true` |
| read the phase session's last message | `list_events` with `limit: 10` |
| send a message into a phase session | `SendMessage` to its `local_…` id |
| the phase session tells the conductor it closed | `SendMessage` to the conductor with the closing line — otherwise the app does not wake the conductor |
| end the turn with the gate question | `wrap_up`: `ask` — the first decision, buttons — its answers (the gate-wait guard sees a gate only by them); with nothing pending — `wrap_up` with the recap only |
| link to a session | `[P{N} · {feature}](#local_…)` |
| a turn started by another session's message | the app refuses `start_session` from it → `start_session` with `initiation: "own_initiative"` and the same brief (a card for the human) |
| automatic notices pause | after a run of automatic notices the app holds the next ones until the human writes in the conductor |
