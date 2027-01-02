# Using quality-runner

[← README](../README.md)

## The command

```
/quality-runner:quality-runner {feature} [platform] [--env NAME] [--gates MODE]     # with the plugin
/quality-runner {feature} [platform] [--env NAME] [--gates MODE]                    # as a plain skill
```

Examples:

```
/quality-runner:quality-runner https://acme.atlassian.net/browse/PROJ-123
/quality-runner:quality-runner https://acme.atlassian.net/browse/PROJ-123 web --env stage
/quality-runner:quality-runner PROJ-123 mobile env=stage
/quality-runner:quality-runner https://github.com/acme/orders/pull/412 web
```

| Argument | Values |
|---|---|
| `{feature}` | a ticket key (`PROJ-123`), a **ticket URL** (`…/browse/PROJ-123`, a board link with `?selectedIssue=PROJ-123`, `…/issues/PROJ-123`), a pull request (its URL or `owner/repo#412`) or a feature name. A ticket URL must be on your tracker (`tracker.base_url`, when set). From a PR the run finds its ticket (in the branch name, title or body); with none it asks you for it, and continues without one only on your word, with a warning at every gate. |
| `[platform]` | `web`, `mobile` or `both`; asked if omitted |
| `[--env NAME]` | the environment to check on, a `name` from `[[envs.list]]` (also `--env=NAME` or `env=NAME`). **Omitted → `envs.default`.** An unknown name is refused with the list of known ones. The environment is written into the run journal and kept for the whole run; a later phase command with a different `--env` stops and asks you. `prod` (`live_allowed = no`) is fine for Phases 1–4; Phase 5 acts there only with an explicit override from you. |
| `[--gates MODE]` | where the run stops for you (also `--gates=MODE` or `gates=MODE`). **Omitted → `gates.mode`**, `single-approval` by default. `every-phase`: you approve after every phase. `single-approval`: you approve once, after Define; it asks again before writing to an environment, at the final report, and whenever something is unclear or a check fails. Because some phases pass unread, an independent reviewer checks the test cases and the live results, up to three rounds. At the end the bugs, the ticket comment and the report are drafted first and approved together; name numbers to take only some. In the web app each next phase starts by itself (the start screen has a box to stop after every phase instead). |
| `setup` / `setup check` | fill the config / check it against the contract |

Arguments may come in any order. The agent reads them with `scripts/run/run-args.py`, not by eye.

The skill never starts by itself: only the command starts a run.

## Your style preferences

Put the detail level and formats you like in `~/.quality-runner/USER.md`, for example "Short answers. Tables for
comparisons." Each session reads up to 2000 characters of it. It does not change gates, guards, templates or the
project's language.

Start from the example: `mkdir -p ~/.quality-runner && cp -n USER.example.md ~/.quality-runner/USER.md`, then edit it.
The rules every run writes by are in [`SOUL.md`](../skills/quality-runner/SOUL.md).

## From the web app

```
npm --prefix ui/web ci && npm --prefix ui/web run build             # once
python3 ui/ui_server.py --project <run folder> [--allow-tool NAME] [--parallel N]  # prints the address and a token
```

The first line of the box takes the same arguments as the command; lines after it (Shift+Enter) are notes for the run.
You can attach up to 5 images, PDF or text files (5 MB each, 10 MB together). They are saved under
`<qa.root>/attachments/<session>/`, which git ignores; delete them when you no longer need them. A text file the
injection check flags is refused.

Above the run card is the run's conversation, over all its phases: your messages, what the agent wrote, and its tool
calls folded into "Worked for …".

You can write while a phase runs. The message waits above the box and goes when the session ends, if the session
committed its work and asks nothing; otherwise it stays there for you to **Send it** or **Remove** it. It takes text
only: attach files when the phase has ended.

The page keeps the last 20 started runs, each with its own conversation, console and panel: **New run** adds one,
and its card in the sidebar brings an earlier one back, where you can write to it or start its next phase. One session
runs at a time. A run, a message or a next phase sent while one is going is **Queued** and starts in the order it came
when that session ends; a run that waits for your answer does not hold the queue, and a phase that starts by itself goes
ahead of it. **Remove from queue** drops what has not started. After a server restart nothing queued starts by itself:
send the run a message. The runs and their conversations are saved in
`~/.quality-runner/web/` (one file per project, secrets masked), so after a server restart the page shows them again.
A session that was running then is stopped: send a message to go on with it.

The page takes the same arguments as the command, or a description such as "test PROJ-12 on local in web, the change
is in <pull request link>": the ticket or pull request, the platform and the environment ("on NAME") are read from it,
and your words go to the run as notes. Without an environment the default one is used. The command line takes
arguments only.

To write tests for a feature whose test cases were run live, type `automate {feature} [TC-1.1 …] [--lang typescript|python]
[--repo name]`. It starts [`/quality-runner:automate`](../skills/automate/SKILL.md), whose two approvals and other
questions arrive as question cards. It has no phases, so no **Start next phase**, and takes no worktree of its own
with `--parallel`: it reads the project folder's test cases and makes the worktree for the tests itself. Run one
`automate` for a feature at a time. Under the run card, **Tests** shows each test file's runs, the last check, the
review rounds and the pull request, as the skill's scripts recorded them for that feature, an earlier run included.
While the server runs, it reads the pull request with `gh pr view` every minute and shows whether it is a draft, open,
merged or closed, its checks and the review decision. It changes nothing there. Below that it lists the last 10 changes,
each once: a failed check, all checks passed, a review, a comment, a merge or a close, with its author and without its
text. When the open pull request has a failed check, a review or a comment, **Fix what it reports** starts
`automate {feature} --fix` as a run of its own: at most three rounds, and the push waits for your approval. `gh` must be signed in; a token in the
environment needs `--pass-env GH_TOKEN`.

The page starts one phase session headless with the plugin, and shows how it
ended. A card shows the current phase, the time each phase worked (without the time it waited for you), the elapsed
time, the latest step, **Open run**, **Stop**, and, once the run has a journal, its tokens and cost. **Console** on the
card lists every message and tool call of the started session, with filters and search. Tokens, passwords and keys are
masked where they can be recognised; a secret that looks like any other word can still show in a tool's result. The list is kept in memory and starts again after a server restart.
A panel beside the run shows the repository and branch, the ticket's facts, stages and documents, the tokens and cost
of each phase, and the budgets; it is shown or hidden from the header, and is not shown in a window narrower than
1100 px. In a window under 760 px the runs list is above the page and starts closed. The header also opens the console
and the run, and its menu copies the terminal command or stops the run.
When a phase stops or ends, the server runs that phase's checks on the run's files itself (context file and secrets,
decision list and knowledge, test cases, verdicts, writes) and shows the result, with **Start next phase** and the name
of that phase under it. While one fails, the next phase does not start: send a message to have it fixed, or fix the
files and press **Check again and start next phase**. This holds in the web app only; a run in the terminal relies on
the session running the checks.
The session may use what your Claude Code settings allow and what you name with `--allow-tool` (repeatable); for
anything else the page shows the call and waits up to 30 minutes for **Allow once**, **Allow all until … ends**
or **Deny**. The second also allows every later request of that phase without showing it first; **Stop** ends the run,
and the next phase asks again. The guards still refuse what they refuse. `--pass-env NAME` hands
the session an environment variable. When the run asks its gate question, a card shows the
report, then the question, and opens the document it is about. **Approve** accepts all recommendations, **Request
changes** takes you to the message box; any other question has its choices and **Send answer**. The session resumes with your words. The box
is there for every started run and takes a message, with files, whenever the session is not running. Each phase has a
session of its own, so once a phase is committed and its checks pass, your message starts the next one and is part of
what it is told; choose **The phase that ended** to ask about the finished one instead. **Start next phase** does the
same without a message. When Execute fills its context (`guards.context_budget`) it stops between cards, and a fresh
session goes on with the rest of the approved plan by itself, up to 5 times in a row. The question is
saved with the run, so it is still there after a restart; to answer in more detail, resume the session in a terminal:
the page shows the command.
Closing the server stops the run.

With `git.worktree_per_session = "yes"` a run writes its files in a worktree of its own. The page reads those under
`.claude/worktrees/` too: where a file differs from the project folder's, the one written later is shown.

**Parallel runs.** `--parallel N` (up to 4, default 1) lets that many sessions go at once, one per run. It needs
`git.worktree_per_session = "yes"`, a committed config file and a project folder that is the top of its git repository.
Each new run then gets `.claude/worktrees/qa-run-{id}` on a new branch `qa-run/{id}`, made from the current commit:

- Uncommitted changes and ignored files, such as a secrets file or `.claude/settings.local.json`, are not in it. When
  `git.worktree_setup` is set, the run is told to run it first.
- What a run commits stays on its branch. Merge it yourself; the server never removes a worktree or a branch.
- Add `.claude/worktrees/` to `.gitignore` so that the project folder does not list them.
- Runs that test the same environment can change each other's test data.
- Two runs of the same module and platform on the same day write journals of the same name: the list shows one.

The sidebar lists runs as cards: repository, time of the last activity, title, branch and state. **Waiting for you**
holds a gate, a permission or a question, a failed or stopped session and a finished phase; **Working** holds runs that
wrote something in the last 30 minutes; **Unfinished** holds older open runs; **Settled**, which you can close, holds
closed and provisional ones.

**Archive**, on a card or in the run's `⋯` menu, only takes a run out of the list and out of **All runs**; the
**Archived** filter shows it again. **Delete run**, in the menu, removes its conversation, run journal and attached
files for good, after asking. Its test cases, bugs, reports, branches and tickets stay. A run that is going, or a
journal written in the last 30 minutes by a run started elsewhere, is not deleted.

**Documents** lists the features on the left, with their titles and numbers of cases and bugs. Search by key or title;
features not changed for 30 days are under **Older**, and files of no one feature under **Shared files**. In a narrow
window the list is one dropdown.

The bar at the top opens the pages below. **Runs** goes back to the run you looked at last, **All runs** above the
cards lists every run in one table, and **Settings** holds Connections, Capabilities and Config & limits. **Live**
beside the name refreshes the page when you click it. The 5-hour and weekly numbers at the right show your plan's use as
the last run of this server reported it, and a dash until one has (or when you use an API key); click them for the bars
and today's tokens.

**Overview** shows the runs that wait for you first, then those that work and the unfinished ones, in the same groups as
the cards, with today's tokens (UTC) and the latest events of all runs: gates, phase commits, guard blocks, failed checks
and sub-agent launches.

**Capabilities** lists the plugin's skills, sub-agents and guard scripts, read from its own files.

**Config & limits** shows `quality-runner.toml` as it is now, with its defaults and the limits in force. It is
read-only, and a value that looks like a secret is masked.

**Connections** asks `claude` and `gh` who is signed in and which MCP servers answer (Jira, Figma, Playwright), with the
run folder and environment a run would get. Claude Code checks a project's servers only in a folder you have trusted.

## A run, step by step

1. **Start the run** with the command in the run folder, e.g. `/quality-runner:quality-runner
   https://acme.atlassian.net/browse/PROJ-123 web --env stage`. The agent reads the arguments with a script, tells you
   which environment the run uses (yours, or the default), and writes it into the run journal. It determines the phase
   from the files (the feature note, the run journal, git) — you never name the phase.
2. **The agent works** through the phase. It may stop mid-phase to ask you something that cannot wait — e.g. the
   ticket changed since Phase 1 (`Context freshness`), or text it read was quarantined (see
   [Safety and security](safety.md)).
3. **The gate.** The phase ends with a short report — a line of figures, a conclusion, a table "what we found · why it
   matters", the decisions for you (each with a recommendation), the context, tokens and security lines, and where the
   details are. Answer in your own words or pick an option. The report's form is checked by a script before you see it.
4. **After your answer** the agent records the decision, commits the QA files and ends with a short message: the result,
   the findings, anything that differs from what you approved, what it needs from you and what comes next.
5. **Start the next phase in a fresh session** (one phase = one session) with the same command — that message
   prints it, environment included (in the web app, press **Start next phase**). Without `--env` the next session keeps the run's environment from the journal. In the Claude Code
   desktop app a **conductor** session can start each phase session for you and relay the gates
   ([`references/conductor.md`](../skills/quality-runner/references/conductor.md)).

## Where things are written (defaults under `qa-work/`)

| What | Where |
|---|---|
| Context file and its security file | `context/{feature}.md`, `context/{feature}.security.md` |
| Feature note | `feature-notes/{module}/{feature}.md` |
| Test cases + coverage matrix | `test-cases/{module}/…` |
| Run journal + event file | `quality-runner/runs/{run}.md`, `{run}.events.jsonl` (written by the hooks only) |
| Phase 5 card observations | `cards/{feature}/CARD-n.md` |
| Tracker writes log | `writes/{feature}.md` |
| Project knowledge | `knowledge/invariants.md`, `knowledge/permissions.md` |
| Run report | `reports/{project}/{module}/{feature}/{run}.md` + `.json` |

**Project knowledge.** Domain rules and permissions you decide at a Phase 2 gate are saved, after one OK, to
`knowledge/`; later runs cite them instead of asking you again. Entries are never rewritten — a change supersedes, a
removal retires — and a contradiction comes back to you on the decision list.

**Run report.** Phase 6 closes with one page per run for people who were not at the gates, plus a JSON copy of the
same facts. Every number comes from the artifacts (`scripts/run/run-report.py`); the agent writes only the summary and the
risks. Publish targets (`[[reports.publish]]`) copy it to a central place after your OK.

## Useful commands

| Command (from `skills/quality-runner/scripts/`) | What it does |
|---|---|
| `run/run-args.py parse -- "{arguments}"` | how the run reads a command line: feature, platform, environment (with its URLs and limits) |
| `run/run-events.py show {journal.md}` | the facts of a run: sessions, phases, sub-agents, gates and answers, checks, guard blocks, tokens |
| `run/run-events.py tools {journal.md} [--phase P5]` | tool calls by phase, actor and tool (calls, failed, denied, time; shell calls by program) and whether the browser and API jobs used the expected tool |
| `run/run-events.py usage {journal.md} [--phase P3] [--top 10]` | tokens and API-equivalent cost (the gate's `Tokens:` line with `--phase`); `--top` lists the heaviest turns and sub-agents, re-launched sub-agents and phases whose context went over the budget |
| `run/preflight.py --env {name}` | Phase 5 machine checks before any card: the environment answers, secrets variables present, browser tool recognised, login method, Docker |
| `run/api-call.py --role {role} --env {name} GET /api/…` | an API request under a role; the script logs in itself, so no credential passes through the agent |
| `../../../adapters/claude-code/transcript.py context {session}` | the session's current and peak context (exit 2 over `guards.context_budget`) |
| `checks/check-injection.py line --feature {KEY} --journal {journal.md}` | the gate's `Security:` line |
| `checks/check-context.py check --feature {KEY}` | is the context file complete; prints `Context gaps:` |
| `checks/check-gate-report.py --file {report.md}` | check a gate report's form |
| `run/run-report.py build …` / `check …` / `publish …` | the shareable run report |
| `run/run-events.py attach {session} {journal.md}` | bind a session's events to a run by hand |
| `run/run-reminder.py --session {session}` | what the session is told after a context compaction: its run, last committed phase, an open gate |
