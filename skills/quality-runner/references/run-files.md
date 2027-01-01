# Run journal entries and gate commits

**Ledger capture — the moment you notice (skill meta-journal).** As soon as the human sent back or corrected a phase
(`origin: human-gate`) OR the dispatcher itself noticed an improvisation or a near-miss (`origin: self-flag`) —
**immediately**, without waiting for the gate and without asking permission, append a **provisional item** (tagged to a
phase or principle) **to this run's file** `{cfg.qa.runs}/{YYYY-MM-DD}-{module}-{platform}.md` (create it at run start
from `assets/templates/_RUN_JOURNAL_TEMPLATE.md`; a continuation session first appends the line
`[P{N}][resume] session={session}`). A cleanly passed phase is accounted for by Phase 6, so it yields no item
(tick-everything = noise). This is about the skill itself (where the method held or chafed); the feature's findings live
in the note. Run facts (sessions, gate commits, sub-agents, channels, gates with answers, compactions) are written by
event hooks (L2) to `{run}.events.jsonl` once the session has written the journal (hence the entry at start); the
journal does not retell them — read them with `python3 scripts/run/run-events.py show {journal}` (run journal template
§"Events file"). Without hooks there is no events file, and the journal says so instead of inventing the facts.

**Run files are committed at every gate.** A gate is already the point where state is agreed with the human, so a commit
there is cheap; a single commit at the end means hours of work hang uncommitted exactly as long as they are easiest to
lose — and in a shared checkout a neighboring session may take them (in a worktree one session writes at a time — under a
conductor too —, so the risk is lower, but the benefit is the same: the run history grows together with the run, rather
than appearing after the fact).

**Form matters.** At the first gate the run file is not yet versioned, and a commit "of all changes" without a list of
paths **will not take it** (new files are untracked, not tracked changes) and will also pick up everything else lying in
the tree. So: commit through `cfg.git.sync` (`plain` → `git add <paths> && git commit`) with the subject
`P{N}: {what was done}` (phase at the start of the subject — event tooling splits events by it) and an **explicit list of
the new files** at every gate where a new file appeared (Phase 1 — the journal, its `.events.jsonl` and the note;
Phase 3 — the test-case file); without a list only when there are no new files. Never `git add -A`.

> **The entry is written the moment you notice:** a session turned around to the gate loses the item **by construction**.
> Writing to your own run file goes without asking permission: the order "show the path → wait for OK" applies to notes
> and test cases, not to the journal.
>
> **Unripe items are written too** — marked `⚠️ unverified` + reason (`no evidence` / `cost unknown` / `no address`).
> Form and three safeguards against a dump — the run journal template; **review — Phase 5 Step 7a** (closing pass,
> because Phase 6 has no live channel); **the counter `⚠️ unverified: N` is printed at the P5→P6 gate; the gate passes
> when every item is closed or carried out as a named list with a reason** — Phase 5 Steps 7, 7a.

Consolidation of provisional items + metrics is done by Phase 6 (`phases/6-report.md`, §"Run journal entry") — **only
proven ones**; the unproven reach it as a named list with reasons, not as silence.
