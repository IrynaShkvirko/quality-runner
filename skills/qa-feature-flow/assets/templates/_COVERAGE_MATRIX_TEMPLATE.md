# {module} — Coverage matrix (module level)

> Created: {date} · Updated by EVERY qa-feature-flow run in this module.
> Purpose: end-to-end, cross-run accounting of coverage by sub-domain — what is covered **deeply**, what is only
> **touched shallowly** (needs its own run), what is not yet covered, where **lifecycle** depth is missing.
> **A persistent artifact of the MODULE** (not per run). Lives apart from the test-case files (those are per run).
> Path: `cfg.qa.coverage_matrix`.
>
> **Who touches it:** Phase 3 **reads** (scope input: what is already owned-deep — do not redo it; where to aim) ·
> Phase 6 **updates** (adds or refines the row of its sub-domain after the live run).
> This is NOT the per-feature coverage map (that one is in the test-case file, Phase 3 Step 4, element anchors → cases).
> This is a rollup over runs.

## Legend

**Case status (in the detailed tables):** ✅ full (unambiguous live) · ⚠️ partial · ❌ not covered · ⏭ deferred (special
infrastructure).

**Sub-domain depth (the key column — against false-✅):**
- **owned-deep** — covered by its OWN run (Phases 1–6 for this sub-domain). Real depth.
- **touched-shallow** — touched in passing in a neighbor's run (1–2 CRUD checks in a bundle). **Do NOT count it as
  "done"** — it needs its own run. `✅` here = "that one check passed", NOT "the domain is covered".
- **not-covered** — not reached yet.
- **deferred** — needs special infrastructure.

**Sub-domain type:** `CRUD` (a reference list / entity — edge taxonomy) · `process` (the sub-domain changes a status field with
>2 states / a multi-step flow — needs a **lifecycle** state-transition track).

**Lifecycle covered?** for `process` sub-domains: ✅ (state-transition track run) · ✗ (no — only a CRUD touch) · n/a
(CRUD sub-domain).

**Findings:** 🐞 bug (link) · 🔒 security backlog · 🚫 not a bug.

## Summary by sub-domain

| Sub-domain | Type | Depth | Lifecycle? | Cases (✅/⚠️/❌/⏭) | Bugs | Owning run (date) |
|---|---|---|---|---|---|---|
| {sub-domain A} | CRUD | owned-deep | n/a | 20 (18/0/0/2) | 3🐞 | {run} ({date}) |
| {sub-domain B — tab/flow} | process | touched-shallow | ✗ | 1 (1/0/0/0) | — | ⚠️ in passing in {run}; needs its own run |
| {sub-domain C} | process | not-covered | ✗ | — | — | (next — /qa-feature-flow {…}) |

> **Rule against false-✅:** a new run of a sub-domain marked `touched-shallow` does **NOT** treat the neighbor's `✅`
> as "covered" — the touched check is replaced or deepened by its own run (especially the lifecycle track for
> `process`). A shallow touch in a bundle ≠ owned-deep.

---

## {sub-domain} — detail (optional, at your discretion)

> Per-case detail of a specific run (mirrors the test-case file; the full per-element accounting is in the test-case
> file itself).

| TC | What it checks | Status | How checked | Finding / what is left |
|----|--------------|:------:|---------------|------------------------|
| 1.1 | … | ✅ | live | … |

**Summary {sub-domain}:** {N} cases · ✅ {n} · ⚠️ {n} · ❌ {n} · ⏭ {n}. Depth: {owned-deep/…}. Lifecycle: {✅/✗/n/a}.
