# {Feature Name}

> Created: YYYY-MM-DD
> Updated: YYYY-MM-DD
> Status: 🔄 in progress / ⏸ paused / ✅ done
> Run: `{cfg.qa.runs}/{YYYY-MM-DD}-{module}-{platform}.md` · Web note (mobile only): {path}

> **Structure — three kinds of data, each in its own place** (skill `SKILL.md` §"Cross-cutting objects"):
> **state** — §1 (checklist, overwritten; the phase history is in the run journal) · **knowledge** — §2–§5 (`file:line`
> pointers, limits, rules, flows) · **events** — §6 (findings), §7 (log and artifacts).
> **Provenance** ("how it was measured": commands, hashes, build ids, raw output of checks) — here as one line per fact,
> in full — in the run journal, block "Provenance". Run facts for accounting (test cases, bugs, channel, depth, blind
> spots) — in the journal frontmatter: the coverage matrix is generated from there.
> A phase reads only its own sections: `python3 scripts/cases/note-section.py {note} --phase P{N}`; so section numbers and
> the names of carrier subsections (Explore fixations, Actual behavior, System boundaries, Anchors, Decision list,
> Purpose, Rules, Lifecycle, Environment defects, Knowledge limits, Live execution log) are keys — do not rename them,
> and keep them in English whatever `cfg.project.language` is (skill `references/markers.md`). Phase 1 builds the
> sub-structure of the map (Backend / Frontend / …) to fit the feature.

---

## 1. Progress — what was done and where we stopped

### Done
- [ ] P1 — gate passed YYYY-MM-DD: {what the human decided — content, not "OK"}
- [ ] P2 — gate passed YYYY-MM-DD: {decision on the decision list}
- [ ] P3 — gate passed YYYY-MM-DD: {decision on the case set and form}
- [ ] P4 — gate passed YYYY-MM-DD: {what goes to live verification}
- [ ] P5 — card plan YYYY-MM-DD: {permission for actions} · gate P5→P6 YYYY-MM-DD: {decision on findings}
- [ ] P6 — closed YYYY-MM-DD: {dispositions}

### Where we stopped
> One sentence: the phase and the last action.

### Next
- [ ] 

---

## 2. Where it lives in the code

### Explore fixations
> One line per fixation — the result, not the procedure (how it was measured — the journal, block "Provenance").
- Spec: {ticket … · parent / subtasks: N read | reconstructed from code}
- Platform: 
- Source of truth: 
- Scope (ownership): 
- Feature type: {CRUD | process | hub} — {one sign: why}
- Slice: BE `{sha}` ({env target}) · FE `{sha}` ({branch}) · drift {ahead/behind} (drift exists → `### Drift` below)
- Docs: {pages and what each says about the feature | 0 matches}

### Drift
> Only when the slice shows drift (Phase 1 Step 1.5): what the deployed code has that the branch lacks, or the reverse;
> otherwise remove this subsection.

### Backend
- Routes: 
- Services: 
- Schemas / Validators: 
- Migrations: 

### Frontend
- Pages: 
- API client: 
- Hooks: 
- Validation: 

### Actual behavior
> What each significant link does — as in the code, with `file:line`.

### System boundaries
> `{where it came from} · {declared type} · {where it is used}` — exhaustive; empty — "not applicable".

### Interacts with / depends on
> Which other domains and features this feature touches

### Anchors (full list — carrier of completeness, input to Phase 3)
> Finite sets against which Phase 3 measures coverage. List exhaustively; only what exists.
Mechanical checks (Phase 1 Step 3a): {numbers · uncovered and excluded by name · not checked mechanically: …}
- Entry points (routes / data-layer operations / webhooks / schedulers): 
- States + transitions: 
- Fields + constraints (validation schemas / DB constraints): 
- Permission surface (role × action): 
- Integration edges (where it writes / where it reads from): 
- UI affordances (buttons / fields / actions): 

---

## 3. Define (Phase 2 — validated oracle for Phase 3)

> Filled by **Phase 2** by the method in the skill's `phases/2-define.md`.
> Block order: **🔍 decision list → purpose → rules**. Full format — in the method.

### 🔍 Decision list (the human validates judgments, not text)
> 🟢 You can decide (QA) — ✓bug/✓design: … · 🔴 Escalate to client/PM: … (in FULL sentences)

### Purpose (feature purpose)
> What/who/why + the difference · Consumers · Edges (FK → the business fate of the data on delete/merge)

### Rules
> R-{FEATURE}-NN: statement · evidence · oracle (corroborated/candidate/code-only) · consequence
> · risk · ↯oracle≠is (flag) · edges (taxonomy) · questions
> Summary: N rules | M critical | oracle C/D/L | K decisions | F divergence flags

### Lifecycle
> Process features only (States / Transitions / Sneak / Invariants); otherwise — "not applicable".

---

## 4. Relevant test flows

> Not a full test plan — the flows a user really goes through in the product, as far as this feature is concerned

### How it works in essence (process narrative)
> Process features only; CRUD — "not applicable".

### User flows
1. 

### Edge cases to check
- [ ] 

### What not to check in this feature
> So attention is not spread thin

---

## 5. Insights

> What became clear along the way — not obvious from the code or the docs

### Development view
> Architectural decisions, risks, technical debt, odd places in the code

### Business view
> Why the feature is built this way, what it means for the user,
> which business constraints stand behind it

### Testing view
> What is hard to test and why, which tools were needed,
> which kinds of bugs are typical for this feature

### Environment defects
> `{ticket/note} · what exactly is broken · which cases it affects`; empty — write so.

### Knowledge limits
> Unverified · assumptions · weak citation · time position · `docs drift:` (Phase 1 Step 0.5)

---

## 6. Bugs found / questions

### Suspected bugs
> BUG-N: {what breaks for the person} · severity (through the consequence for the person) · technique: {how it was found —
> from the "Technique" column of the coverage map} · citation `file:line` · `REQUIRES DISCOVERY UPDATE` (net-new)
> `technique:` — the measure of techniques' value: after a few runs it shows which one yields bugs and which only volume.
- [ ] 

### Questions to PM / devs (CL)
- [ ] 

---

## 7. Artifacts

- Screenshots: 
- Test cases: 
- Run journal: 
- Logs: 

### Live execution log
> Written by Phase 5 (Step 6): RESULT tables per card + the 🚨 block, cleanup log.
