# Generic adapter: running the gates by hand (level L1)

Any agent that can run a shell command can use the package scripts without hooks. The scripts live in
`skills/quality-runner/scripts/`; below `S` stands for that directory. Every script reads `quality-runner.toml`
(`--config FILE`, `$QUALITY_RUNNER_CONFIG`, or searched upward from the current directory) and ends with the same
exit codes:

| Exit | Meaning |
|---|---|
| `0` | pass |
| `2` | gate violation — fix it before going on; the reason is on stderr |
| `3` | `quality-runner.toml` missing or invalid |
| `4` | an input file is missing or unreadable |
| `64` | usage error |

A missing config, journal or input file is an error, never a pass. Without hooks (L1) **you** are the hook: run the
command at the moment the table says, and treat exit `2` as a stop.

`<your-session-id>` below: the id your agent exposes for the session, or, if it exposes none, one id you pick for the
session and keep for every marker and `--session` argument ([markers.md](../../skills/quality-runner/references/markers.md)
"Where `{session}` comes from").

## L1 command lines

| Moment | Command |
|---|---|
| Before spawning the Phase 2 skeptic (isolation) | `python3 S/guards/skeptic-guard.py arm <note> [--rules <draft>] [--platform web\|mobile\|both]`; afterwards `check`. Without sub-agent hooks the skeptic runs as a **separate session** that may read only the packet printed by `arm` and the independent sources; label the audit "skeptic: separate session without a guard" at the gate (weaker: the file list is the only boundary) |
| Before spawning the Phase 5 executor | `python3 S/guards/live-executor-guard.py brief <brief-file> --session <your-session-id>` (exit 2 = the brief carries the forecast) |
| At every Phase 5 card boundary and before ending a turn in Phase 5 | `python3 S/guards/live-stop-gate.py --session <your-session-id>` (exit 2 = the phase is still open: go on with the next card, or write `P5-CLOSED` / `P5-ABORTED`) |
| Before ending a turn that says a channel or tool is unavailable | save the message to a file, then `python3 S/guards/blocked-claim-gate.py --check-last-message <file>` (exit 2 = add an `attempt:` or `basis:` line) |
| Before writing the feature note or test cases after a gate question | write `<!-- GATE-OPEN session=<id> -->` into the run journal when you ask the gate question and `<!-- GATE-CLOSED session=<id> -->` after the human has answered; `python3 S/guards/gate-wait-hook.py` needs an event on stdin, so by hand just obey the markers: no note or test-case writes while the last marker of your session is `GATE-OPEN` |
| Run facts | no hook, no event file. Write the facts into the run journal as prose with a label; `python3 S/run/run-events.py show <journal>` reads an event file when one exists |

Artifact checks (`check-*.py`, `anchors-check.py`, `task-commits-check.py`, `note-section.py`, `tc.py`,
`insert-static-verdicts.py`) are plain commands in every adapter; the phase files name the moment for each.

## Writing the gate markers

Journal markers are HTML comments, written verbatim (full list: `skills/quality-runner/references/markers.md`):

```
<!-- P5-PLAN session=<id> cards=<N> -->
<!-- P5-CARD session=<id> n=<k> -->
<!-- P5-CLOSED session=<id> -->
<!-- GATE-OPEN session=<id> -->
<!-- GATE-CLOSED session=<id> -->
```

## Wiring your own hooks (level L2)

If your agent has hooks, translate its event into the JSON described in
[`docs/event-schema.md`](../../docs/event-schema.md) and pipe it into the script: the script answers with its exit
code (`2` = block, reason on stderr). The Claude Code translation is
[`adapters/claude-code/normalize.py`](../claude-code/normalize.py); copy its `to_event` mapping as a model.

```bash
echo '{"kind":"tool.before","session_id":"s1","cwd":"/work/app","actor":"main",
       "tool":{"name":"shell","kind":"shell","input":{"command":"adb shell input tap 1 2"}}}' \
  | python3 skills/quality-runner/scripts/guards/live-executor-guard.py hook
```
