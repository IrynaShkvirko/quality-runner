# `/quality-runner` runs — how to keep the journal

> **Layout: one file = one run**, `{cfg.qa.runs}/{YYYY-MM-DD}-{module}-{platform}.md`.
> A shared file allows a defect that a file per run excludes by construction: **one run's Phase 6 consolidation lands
> inside the section of another run**, because it is appended to the end of the file after the next run has already
> started its section.

> **This is a journal about the SKILL ITSELF, not about the feature and not about bugs.** Here — where the pipeline
> (Phases 1–6) held, where it failed or had to improvise, what was unclear in the method. About the feature itself (code
> map, flows, findings) — in the feature note; about test cases and verdicts — in the test-case file. **Do not mix** —
> otherwise all three become unreadable. Boundary with the note: the result of a measurement (`slice … · drift 0/0`) is
> in the note, and how it was measured (commands, raw output) — here, block "Provenance".
>
> ⛔ **One more boundary: here — WHAT HAPPENED, not what to change.** The journal records observations of the run. The
> **edit to the method itself lives in `cfg.qa.improvements`** — with a target (file + step) and a status. A line
> "candidate edit …" in the journal **does not count** as a filed edit: such edits tend never to reach the phase files.
> Order: observation → here · edit → into the `cfg.qa.improvements` queue (+ a link
> from here). A ripe edit (the class recurred) blocks the run's closure — the gate is in `phases/6-report.md`.
>
> The name `runs` (not `live-runs`): a quality-runner run is 80% static (Phases 1–4 are desk work, only Phase 5 is
> live). One file covers the WHOLE run, Phase 1 → Phase 6, not only the live part.

Fixed strings in this file (frontmatter keys, markers, item labels) stay in English whatever `cfg.project.language` is:
scripts read them (skill `references/markers.md`).

## How to keep it — accumulate AT THE MOMENT → prove in Phase 5 → consolidate in Phase 6

- **One FILE = one run** `/quality-runner {feature} {platform}`. Inside the file — append-only; nothing is mixed between
  runs, so parallel sessions do not fight over one file.
- **Accumulates AT THE MOMENT you notice** — not at the gate and not at the end. The gates stay (P1→P2, P3→P4, P4→P5,
  Phase 5 pre-execution, P5→P6), but they now **review** what was written, rather than being the condition for it to
  appear. So a mistake is recorded at the moment — it does not wait for Phase 6, it is not lost in a compaction, "in the
  head" or when the session turns around. Nobody asks permission for this entry (section below).
- **Phase 5 PROVES** everything written without evidence (`⚠️ unverified`) — with a closing pass at the end of the phase,
  while the environment and the scaffolding are still the same (`phases/5-execute.md`, Step 7a).
- **Phase 6 CONSOLIDATES:** folds the provisional items into the final entry + metrics + outcome + the line "phases without
  remarks" (completeness: which phases passed cleanly). Phase 6 does not start from zero — it picks up what accumulated.
- **The dispatcher (main agent) fills it**, not the card executor — the executor by design returns only raw observations
  without judgment; meta-reflection is the job of whoever judges.
- **Log DELTAS, not a full report on every phase.** A cleanly passed phase does NOT yield a per-gate item (tick-everything
  = noise in which the signal drowns) — Phase 6 accounts for it with one line "no remarks". Write only *holds* (the method
  worked where it could have leaked) and *friction* (blocker / friction / nit). The full per-phase report is already in the
  feature note — do not duplicate it.
- **Lightweight.** If an entry is heavy, it gets dropped, and the journal dies; that is the meta-discipline itself.

## When to append (triggers + the `origin` tag)

An LLM is the weakest judge of its own mistakes (confirmation bias). So catch BOTH sources and tag who caught it —
otherwise "improvements" are built on guesses rather than on confirmed failures:

| Trigger | `origin` | Strength | What it means |
|---|---|---|---|
| The human sent back or corrected a phase at the gate | `human-gate` | strong | an externally validated hole in the method — the most valuable |
| The dispatcher itself noticed it improvised / was unsure / nearly made a mistake | `self-flag` | weaker | a near-miss; check it more critically (self-bias) |

"By itself" here = an instruction the dispatcher follows **at the moment it noticed** (not at the gate — see the next
section), and it is **not a hook**: a hook cannot judge "an inaccuracy", that is semantics, not an event. The detector is
semantic → it lives in the body of the skill.

## ⛔ An item is written AT THE MOMENT, and nobody asks permission for it

**Rule.** Noticed — append at once, without waiting for the gate and without asking for OK. Permission to write **here**
is not needed: this is the run's own file, appending to the end, in the session's own folder. The order "show the path →
wait for OK" applies to feature notes and test cases; it does not extend to this journal.

**Why not at the gates.** Earlier the entry was tied to the phase gate ("after OK at the gate — append"). Then a session
turned around **before** the gate lost the item **by construction**, not through carelessness. The loss cannot be proven
with a number — a lost lesson leaves no trace; the visible tip is entries that had to be caught **twice**, because the
first one went nowhere.

**A mark instead of a gate at the entrance.** Everything is written, including what is unripe. If something is missing,
next to it stands `⚠️ unverified` and **one word for what exactly**:

| Reason | What it means | What cures it |
|---|---|---|
| `no evidence` | an impression is given, not a verbatim quote (`file:line`, output, dump) | go and reread / take the evidence |
| `cost unknown` | I cannot say what it cost or would cost | most often it is a `nit` — one line, not a paragraph |
| `no address` | I do not know which file and step would change | stays an observation; does not go to the edit queue |

The reason is named not for beauty: **three reasons are cured by three different actions**.

**Three safeguards so the mark does not become a dump.** A soft category ("incomplete") collects many entries and hides
the few real ones in itself — overstatement shouts and gets caught, understatement is silent and gets taken for success.
Therefore:
1. **The unconfirmed feeds nothing further** — it does not become a ticket, does not go to `cfg.qa.improvements`, is not
   cited by another phase as a fact. The same rule as for the `candidate` oracle level. This is exactly what makes the
   immediate entry safe: it cannot spoil anything by construction.
2. **The counter `⚠️ unverified: N` blocks the P5→P6 gate** — next to `❌ not executed: N`, printed always, even when zero
   (`phases/5-execute.md`, Step 7).
3. **Only new work removes the mark, not time.** As with the oracle: only a new quote raises it. "It has been lying there
   a long time" is no ground.

**Reviewed by Phase 5, not Phase 6** (Step 7a, the closing pass): Phase 6 has no live channel, the environment may have
been rebuilt by then, and the scaffolding would have to be raised again.

## Phase 5 markers (machine-read, invisible when rendered)

The journal carries HTML comments. They are not for the human — by them the stop gate (`scripts/guards/live-stop-gate.py`)
knows **how many cards are left**. The gate turns on by the header state (`status: in-progress` plus `P5` in `phases:` or
a report on a card) AND by a marker of this session — without a marker the phase is invisible to the gate; the journal is
read from the session's working folder, not from the main checkout. `session_id` — from the session-start information the
agent environment provides (the plugin's session-start hook prints it).

```
<!-- P5-PLAN session=<id> cards=<N> -->        Step 3, right after the human's OK (a next-batch session — the remainder)
<!-- P5-CARD session=<id> n=<N> -->            Step 4, before the report on a card
<!-- P5-CLOSED session=<id> -->                Step 7, after the OK at the P5→P6 gate
<!-- P5-ABORTED session=<id> reason="…" -->    a deliberate stop or a batch boundary (Phase 5 Step 4), reason mandatory
```

Plus, when the main agent itself drives the device (a card with the human, or debugging unstable behavior):
`<!-- P5-DISPATCHER session=<id> n=<N> reason="human: …" -->` or `reason="flaky: …"` — valid until the next `P5-CARD`
(`scripts/guards/live-executor-guard.py`).

Open = there is a PLAN and neither CLOSED nor ABORTED (the stop gate looks only after the last PLAN of its own session:
ABORTED "batch boundary" does not close the phase — the next batch sets its own PLAN). Fewer cards than the plan → the
session will not end. No PLAN → no gate (fail-open: stop a session only when you know for sure what you are stopping).

**Why a mechanism, not a rule.** A ban on stopping at a card boundary, written as prose, does not hold: a session can
stop without asking permission by writing a report and ending its turn — the report itself becomes the form of
stopping.

## Events file — the facts are written by the harness

The journal is the dispatcher's working memory: what it noticed, what it understood. **It does not keep run facts:** a journal can
omit launches of the card executor or name the dispatcher as the executor of cards that sub-agents ran, and a conclusion
drawn from it is then false.

The facts are written by event hooks (enforcement level L2: the plugin runs `scripts/run/run-events.py` on agent events) into
`{run}.events.jsonl` next to the journal — JSONL, one event per line, metadata only. Without hooks (L0/L1) there is no
events file: the journal then says "no events file" rather than reconstructing facts from memory.

| What | Event | Where from |
|---|---|---|
| Sessions of the run (machine, branch, start/end) | `session` · `end` | session start · session end |
| Phase boundaries | `commit` (commit at a gate, subject `P{N} …`) · `marker` (`P5-PLAN` / `CARD n` / `CLOSED`) | git within the call window · journal write |
| Sub-agents (role, model, description, tokens, calls) | `agent` · `agent-start` · `agent-end` · `agent-done` | after a sub-agent call · sub-agent start/stop · notification |
| Channels, separately in the main agent and in sub-agents | `tools` in `turn` / `end` (main) · `agent-end` (sub-agent; one resumed by a message — sum of segments) | after every tool call, failed ones too (browser, mobile tool, REST, state reads, tracker…); calls blocked by a pre-action guard were not executed and are not counted |
| Gates and the human's answer | `gate` (the gate question) · `turn` with a question · `prompt` (`human` / `click`; a parent session's brief — `session-msg`, a sub-agent report — `agent-msg`) | after a tool call · stop · user prompt (text without the app's system reminders) |
| Compaction and context peak | `compact` · `ctx` in `turn` | the transcript, read on compaction / stop / session end |

- **When it appears.** As soon as the session has WRITTEN the journal (an edit, or a write from the shell), its whole
  buffer (a per-session buffer on this machine) moves into the events file, then every event. So the journal is created at
  the start of the run, and a continuation session first appends `[P{N}][resume] session={id}`. A session that only read
  the journal does not touch the file; one that moved to another journal writes to the new one only from the moment of the
  move. It is committed together with the journal: at the first gate — in the list of new files, after that — as tracked.
  A phase in another worktree: on binding to the journal and before every commit the hook pulls in, from this machine's
  buffers, events of sessions of the same run from other worktrees (the commit of the previous phase's gate and everything
  after it); they go into the commit only if the events file is in the commit's path list.
- **The model does not write or edit it** — the hook blocks edits, redirections and writing utilities (`tee`, `cp`, `mv`,
  `rm`, `sed -i`) and scripts that open it for writing (exit code 2); it lets only `run-events.py` through. A session of
  this machine that worked on the run in the same folder but did not write the journal is named by `show` itself — bind
  it: `python3 scripts/run/run-events.py attach {session} {journal}`.
- **Read:** `python3 scripts/run/run-events.py show {journal}` (`--json` — for metrics): sessions, phases by commits,
  sub-agents per phase, channels main/sub-agents, gates with answers, compactions, and warnings about sessions the journal
  names but which have no events.
- **The journal refers, it does not retell.** "Who executed the cards", "how many sub-agents", "how many compactions" —
  from `show`, not from memory. Runs from before the events file existed: on the Claude Code plugin (L2) the adapter command
  `adapters/claude-code/transcript.py extract {session} --into {journal}` appends the same events reconstructed from the
  transcript (`src: transcript`) while it is alive (the
  agent environment keeps transcripts for a limited time and only on that machine); other agents have no transcript
  replay — the journal is written from `python3 scripts/run/run-events.py show` alone; none — a dash. Only this journal's
  segment is taken. For a session the file already has from the hook, the reconstructed events replace for the reader
  those the hook wrote BEFORE the moment of the replay (failed calls, every message, the tail); a commit the replay did not
  find, `session`/`end` and everything written after the replay stay from the hook — this is how a file written before a
  fix of the mechanism is repaired. A grep over `cfg.qa.runs` for journals — with `--include='*.md'`: the events files
  contain commit subjects and descriptions.
- **Limits.** The tail of events after the last commit stays uncommitted until the next commit of the run (in the same
  folder or, on this machine, in another one — the pull-in); the tail of the run's last session and sessions from another
  machine — only the adapter's `transcript.py extract --into` where the transcript is (Claude Code plugin). Channels are
  flushed to the file at the end of a turn: mid-turn `show` does not have them yet. The usage sum of a sub-agent at its stop may miss the last request (≈1%); the environment's token
  count is in `agent` / `agent-done`.

## Where it flows (why we collect it)

1. **Accumulated gaps → edits to the phase methods** — `phases/{N}-*.md`, `references/*.md`, `cfg.qa.improvements`.
2. **New runtime traps → the project's cheatsheet, if it keeps one** — `{cfg.qa.cheatsheets}/runtime-vs-declared.md`
   (`none` → note §5), including `refuted-static` findings of Phase 5 — the same class of lessons.
3. **Tricky features → the golden set of features** — reusable cold-run targets that reproducibly hit the method's weak
   spots.
4. **Counting → skill metrics:** `bug-precision` (confirmed / all candidates), `false-static-rate` (Phase 4 static verdicts
   overturned by Phase 5), `phase-friction-cluster` (where friction is most frequent).

## Disciplines (without them the journal is useless)

1. **Tag every item to a phase or principle** — `[P1]`, `[P4]`, `[anchor-coverage]`, `[declared≠runtime]`,
   `[parity-lens]`. Makes aggregation possible (grep by tags → "which phase has the most friction?").
2. **Catch near-misses, not only failures.** Most valuable: "Phase 4 almost gave a static-pass, but declared≠runtime turned
   it into needs-runtime → Phase 5 confirmed the bug" (the guard worked) and "no anchor or principle covered X" (a new
   hole). A plain "all ok" is the least useful.
3. **Separate a skill gap from a feature finding.** "The feature has bug X" → the feature note (about the feature). "The
   method did not say how to check this / the phase missed a class" → here (about the skill).
4. **Severity-to-skill:** `blocker` (the phase method is missing or wrong — it would give a wrong output) / `friction`
   (inconvenient, had to read more code, but managed) / `nit` (cosmetics). To see what is worth a method edit.
5. **Mobile delta as a separate tag.** A mobile run also checks `references/mobile-layer.md`: whether the parity lens
   caught an iOS↔Android divergence, whether the mobile execution mode held 1-run/0-inspect, whether web-note reuse saved
   effort without losing coverage. This is a separate class of lessons from the web method — do not merge them.

## Tag dictionary (for aggregation)

**Phases:** `[P1]` · `[P2]` · `[P3]` · `[P4]` · `[P5]` · `[P6]`
**Method principles:** `[anchor-coverage]` (completeness of the 6 anchors) · `[oracle↔is]` (diff) · `[declared≠runtime]` ·
`[reality-filter]` · `[blindness-protocol]` (blind Phase 5 card) · `[precondition-guard]` (Phase 5 entry fact) ·
`[trace-table]` · `[per-element]` · `[completeness-enum]` · `[no-duplication]` · `[gate]` ·
`[blocked-env]` · `[blocked-precondition]` · `[blocked-infra]`
**Mobile delta:** `[parity-lens]` (iOS↔Android) · `[native-anchor]` (7th anchor) · `[mobile-exec]` (execution mode) ·
`[web-note-reuse]` · `[offline]` · `[gesture]`
**Triage/output:** `[severity-human]` · `[evidence-pack]` · `[human-gate]` · `[dedup-tms]`

## Frontmatter — what the machine reads

The header exists **so the coverage matrix can be GENERATED rather than written by hand**. Fill only what really
happened: **no fact — no field.** An empty field is more honest than an invented one, because handwritten claims
without a run make the matrix untrue.

```yaml
---
date: 2026-08-06
feature: PROJ-123
modules: [orders, payments]
platform: mobile
os: [android]
env: stage
gates: every-phase
build: 20260814-141225
slice_frontend: origin/mobile/stage@a1b2c3d
slice_backend: e4f5g6h
phases: [P1, P2, P3, P4, P5, P6]
status: closed
subdomain: order-rename
channel: C0
depth: owned-deep
basis: legacy
basis_independent: 17/25
test_cases: {payments: 42}
bugs: [PROJ-597, PROJ-598]
gaps: ["permissions (dev)", "iOS"]
oracles: [INV-payments-01]
---
```

What each key means (the parser reads `^([a-z_]+):\s*(.+)$`, so keys are FLAT and carry no comment in the line: it does
not see nested lines at all, and a comment in a key's line lands in the value):

| Key | Required | Values / meaning |
|---|---|---|
| `date` | yes | `YYYY-MM-DD` |
| `modules` | yes | tags from the tag dictionary (`cfg.qa.tags`) |
| `platform` | | `web` \| `mobile` \| `both` |
| `os` | mobile only | `android` \| `ios` \| `both`. WITHOUT it a run on one OS overwrites, in the matrix, a row made on the other |
| `env` | | the run's environment — the command's `--env`, else `cfg.envs.default` (`scripts/run/run-args.py parse`); written at run start, read by every later phase session |
| `gates` | | where the run stops for the human — `every-phase` (`scripts/run/run-args.py parse`); written at run start, read by every later phase session |
| `build` | | optional: `builtAt` from the build manifest (`cfg.channels.mobile.build_source`) — what exactly was run |
| `slice_frontend` · `slice_backend` | | optional: the slices the run worked on; journals from before these fields existed simply lack them, and that does not make them invalid |
| `phases` | | `[P1, …, P6]` — the phases this run went through |
| `status` | | `closed` \| `provisional` \| `in-progress` |
| `subdomain` | | only if the run is narrower than the module |
| `channel` | mobile only | the evidence channel (C0…C3), see `{cfg.qa.mobile_registry}/coverage-balance.md` |
| `depth` | | `owned-deep` \| `touched-shallow` |
| `basis` | | `legacy` \| `spec` \| `impl-docs` \| `impl-code` \| `no-legacy` — see below |
| `basis_independent` | | how many rules rest on a source INDEPENDENT of the implementation under test. Without it one field averages away exactly what it was introduced for |
| `test_cases` | | `{module: N}` — the canonical form, see below |
| `bugs` | | filed tickets |
| `gaps` | | blind spots — what is NOT covered |
| `oracles` | | invariants the run relied on (`cfg.truth.invariants`) |

⚠️ **`test_cases` — the form matters.** Canonical: **`{module: N}`**, one key per module of the run
(`{orders: 26, payments: 29}`). This is what the generator matches against the dimension row, and only it works for
multi-module runs.

The form `{file: <path>, count: N}` **is read too** (as a fallback for a single-platform run). Write the canonical form:
a form the generator does not match leaves the run's cases out of the matrix **silently** — without an error, only a
dash, which reads as "the run did not record".

⚠️ **`basis` — the test basis. The most important field of the header.**

When a product is being moved from a legacy system to a new implementation, the right basis for cases by the migration
standard is **the behavior of the existing system**, not the code of the new one. In the literature this is
**characterization testing** (golden master, Michael Feathers, *Working Effectively with Legacy Code*), for a port
specifically — **parity testing**. The logic is simple: the legacy worked in production, users rely on exactly it, and **a
change of behavior during the port is a separate risk**, unrelated to the port itself.

| Value | When to set it | Independent of the implementation? |
|---|---|---|
| `legacy` | expectations from the previous system (legacy code per `cfg.truth.legacy_marker`, legacy maps) | ✅ yes — the right basis for a migration |
| `spec` | an external norm: a law, a standard, a written PM requirement | ✅ yes — the strongest basis, if it exists |
| `impl-docs` | **documentation of the same implementation** that is under test | ❌ **no** — just as circular as the code |
| `impl-code` | expectations derived from the new implementation | ❌ no — `structure-based` over the NEW system |
| `no-legacy` | **the feature is new, no previous system existed** | — the question of a cross-check does not arise |

⚠️ **`no-legacy` is a CEILING, not a debt.** `impl-code` means "a better basis existed, we did not take it" — that is
fixable. `no-legacy` means "there is **no** better basis": there is nothing to cross-check against, and no future work will
change that. Showing them the same way invents a debt where there cannot be one.

The cost of the confusion: a new feature marked `impl-code` stands in the cross-check queue as a debt and may be picked
first — and a run is spent on a module where the method cannot work by construction.

⚠️ **`spec` is not a synonym for "well grounded", and that is exactly why `basis_independent` is needed.** A module can
be marked `basis: spec` quite honestly — the rules rest on a regulation, and the legacy is silent on the subject — while,
say, **8 rules of 25 rest on the API documentation of the same implementation**. The `spec` label is then true, while a third
of the rules stay circular.

One field per run **averages the distribution**: 17 independent and 8 not give the same label as 25 independent. So
`basis` says **where from, mostly**, and `basis_independent` — **how many rules rest on a source independent of the code
under test**. The second without the first reads as a quality score; the first without the second hides circularity.

> **The basis is a property of a RULE, not of a run.** The header field is a summary. The distribution by rules lives in
> the feature note, at the oracle levels (`corroborated` / `candidate` / `code-only`).

⚠️ **Why `impl-code` is a flag, not a neutral mark.** A case written from the new code characterizes what the new code
**does**, not what is **required**. It passes even when the new code lost the legacy behavior — because it was derived
from the new code. A rule derived from the code can be refuted **with an exact quote** from the legacy saying the
opposite — the case from the code would have been green and wrong.

Not sure — **leave it empty**. The field is not there to look filled.

⚠️ **`bugs` is filled BY HAND, and it cannot be otherwise.** There may be **no machine-readable source** of a run's bug
list in the repository: a run's body may know one ticket while there are really five, and notes may lack the
section "Bugs — confirmed findings". The only complete source is the tracker. So this column is a handwritten claim —
like `owned-deep`, which can make the matrix untrue. Fill it in Phase 6 from the tracker
(`cfg.tracker.search`), and **do not guess**: better empty.

⚠️ **Do NOT restore `os` retroactively.** The temptation is there: mentions of iOS/Android in the run text are counted by
grep in a second. But it is a false oracle — a run made on iOS may contain several Android mentions, and pure Android runs
mention iOS in the "what we did not cover" section. So the OS is set only where it is **stated in the heading**
(`mobile(iOS)`), the rest — `?`. A dash here is not a loss: it shows for the first time how much coverage has no address.

⚠️ **Historical entries** (from before this header existed) have only `date`/`modules`/`platform`/`env`/`phases`/`status` —
the rest simply was not in the text. That is not a loss: the generator will show a dash, and the blind spots will become
visible for the first time. Do not fill them in retroactively with guesses.

## Template of the entry body

```markdown
## Run `{module} × {platform} × {env}` — {YYYY-MM-DD}
- Code version: BE `{sha}` / FE `{sha}`   (no deployed sha → deploy-proof: no)
- Run scope: phases {P1–P6 | which exactly} · role(s) {admin|user|...} · env {dev|—}
- Method summary: {the skill worked cleanly | gave valid bugs with N missed classes | blocked at P?}

**Provenance** (written by Phase 1, appended by phases that re-measure) — how the facts the note carries in one line were
obtained:
- [P1] {command} → {key output line}   ← slice and drift (`cfg.repos.deployed_ref`), docs grep, ticket search (query +
  count), completeness checks (`scripts/cases/anchors-check.py`, `scripts/checks/task-commits-check.py`) with full output

> ✅/⚠️ items are appended **at the moment**, as noticed (provisional) — not at gates and without asking permission;
> Phase 6 keeps them + adds the line "phases without remarks", metrics, outcome. Every item carries the `origin` tag
> (human-gate | self-flag). The unripe is written too — with `⚠️ unverified` + a reason.

**✅ What the skill got right** (holds — where the method could have leaked but did not)
- [P? / principle] (`origin`) — what worked as intended (with the near-miss, if there was one)

**⚠️ Skill gaps / friction** (about the METHOD, not about a feature bug)
- [P? / principle] {blocker|friction|nit} (`origin`) — what was unclear / missing / nearly went wrong
  → candidate edit: {a proposal for phases/references/cfg.qa.improvements or "—"}
- [P? / principle] {blocker|friction|nit} (`origin`) `⚠️ unverified` ({no evidence | cost unknown | no address}) —
  the same, but there is no evidence yet. Written **just as fully**: the mark is no reason to write shorter, it only
  says what is missing.
  → closes: {what exactly will prove this item — screen / file / request} (for the Phase 5 Step 7a map)

**Method edits from this run:** (⛔ mandatory at closure — every item with a disposition)
- {edit id in cfg.qa.improvements} — {one line, about what}
- not filing: {about what} — {reason}
- —   ← if there were no proposals at all

**Phases without remarks (completeness):** {P1, P4…} — passed cleanly, gave no per-gate item.

**📱 Mobile delta** (only if platform = mobile/both; otherwise remove the block)
- [parity-lens|native-anchor|mobile-exec|web-note-reuse] — what the mobile lens gave / where the friction was

**Raw evidence:** → feature note {path} §6/§7 + test-case file {path} (not duplicated)
**Golden-feature candidate:** {yes/no} — why
**Run metrics:** bug-precision {N confirmed / M candidates} · false-static {K Phase 4 verdicts overturned by Phase 5}
**Outcome (later):** {— / bugs filed / method fixed when}
```
