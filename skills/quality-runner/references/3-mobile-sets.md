# Phase 3 — reference: mobile sets (second platform and exploration track)

> Reference for [3-design.md](../phases/3-design.md) when `{platform}` = mobile; does not apply on web. Phase 3
> reads it in full after the three coverage axes (Steps 2–4): exploration cases are added for every surface, and the
> second-platform set is counted after the case register with priorities is written (Step 7) and before the gate. The
> Phase 3 gate on mobile accepts the set's number with its derivation and the reverse check (§"Gate: number and reverse
> check"). The rest of the mobile delta — [mobile-layer.md](mobile-layer.md); the execution channel and reaching the
> entry via the channel are planned by Phase 5 ([5-seeding.md](5-seeding.md)).

## Contents
- Second-platform set
- Exploration track
- Gate: number and reverse check

## Second-platform set

**The set is counted, not estimated** — a set assigned by estimate systematically comes out several times smaller than
the rule:

```
second-platform set  =  (all Critical + High)  ∪  (all cases of the 6 platform axes)
```

Axes, rule and rationale — `{cfg.qa.mobile_registry}/coverage-balance.md` Step 7 (native component · permission dialog
· layout · lifecycle · native API · **gestures**). Count after the three coverage axes have produced cases with
priorities: set 1 takes `Priority` from each case's header. `cfg.qa.mobile_registry = none` → the six axes are the ones
listed here.

**Permission cases go into the same slice as the rest.**
One exception: cases specifically on permissions whose fields are unavailable **on every environment** (for example,
two location permissions whose fields were commented out of the query fragment; [mobile-layer.md](mobile-layer.md)
§8). That is `blocked-env`; mark it already at planning.

**The `iOS-delta` / `shared` label in a case is information, not a selection criterion.** It inherits the module's
verdict, and in half of the modules (measured in one real project) that verdict was obtained by an incomplete grep;
selection follows the formula above. The label itself is assigned by a mechanical trigger on the code
([mobile-layer.md](mobile-layer.md) §9).

**The reverse check is what catches under-selection, so it is done in every set.**
The question "does this case have the label?" yields a stingy set: the eye slides down the case list and each time
answers "that's shared anyway". So ask the other way round — from the trait to the case:

> walk the list of every platform trait and for each one answer:
> **"which case touches it?"** — with the answer `TC-X` or `excluded: no case touches it, because <reason>`.

Trait list (minimal, extend per the module note): sticky header with an input field · full-screen modal · long scroll
under the keyboard · value list under the keyboard · native sheet (print / share / file picker) · bottom panel and tab
bar · "back" gesture and swipe-to-dismiss · drag-and-drop · return from background · system permission dialog.

Under-selection always drifts **in one direction**, so the check is one-sided and is done in every set.

## Exploration track

> A separate coverage axis next to the three Phase 3 axes (rules · human tasks · anchors), mandatory for every surface
> of the module. A screen walk yields a class of findings functional cases do not see **by construction** (a raw route
> path instead of a title, a destructive action in the gesture-strip zone, buttons under the tab bar): a verification
> case checks what was already known.

**Case form.** For each surface of the module (screen · empty state · sheet · modal · menu) create a case whose expected
result is **not "X equals Y", but "record the actual state across the list of dimensions and mark deviations"**.

**The dimensions are fixed and the same for all modules** (not tailored to the feature — so modules stay comparable):
- **labels** — whether every visible text is a human name (not a path, not a key, not an id);
- **geometry** — bounds, overlaps, safe area, gesture zones, tap-target size;
- **accessibility** — presence of `testID` and labels on interactive elements;
- **keyboard** — what changes on the screen when it comes up;
- **empty and edge states** — how zero records, very long text, the maximum number of elements look.

**Track rules:**
- An `exploration` case (tag `exploratory`, `cfg.qa.tags`) ends with **data**, not a verdict — so it does not fail.
  Classification (defect / improvement / normal) is done by the human in Phase 6.
- It runs **first** in Phase 5, before the functional cases: it is cheap (~37 min per module, measured on a
  real project) and sets the surface map for the rest.
- Every finding needs a **screenshot** — numbers from the accessibility tree alone do not prove the user sees the
  problem.
- The result — a row in `{cfg.qa.mobile_registry}/parity-experiment.tsv` (arm `B`), at closing (Phase 6).
  `cfg.qa.mobile_registry = none` → the result stays in the run journal (`cfg.qa.runs`), no cross-module accounting.

Instrument: `cfg.guards.geometry_check` over the screen tree from `cfg.channels.mobile.inspect`. It covers only the
"geometry" dimension; labels and accessibility are read from the tree by eye — that is exactly where what the instrument
does not see was found. `cfg.guards.geometry_check = none` → geometry is measured by eye from the screenshot, and every
finding still carries the screenshot. No mobile channel at all (`cfg.channels.mobile.tool = none`) → the whole track is
planned `manual` and does not go to Phase 5.

## Gate: number and reverse check

For mobile the Phase 3 gate has a third component — the second-platform set. It is written into the TC file as the
section `### Second platform` under the coverage map (within `## Coverage map`, so `scripts/cases/check-coverage-map.py`
checks its rows just like the rest of the map):

```
### Second platform
**Number:** `Critical+High = N` · `platform cases outside them = M` · `total N+M of T`

| Platform trait | Cases |
|---|---|
| sticky header with an input field | TC-2.3 |
| drag-and-drop | excluded: no case touches it, because the module's screens have no dragging |
```

- **the number and how it came out** — the `**Number:**` line; at the gate it goes into the numbers line;
- **the reverse check as a list** — each platform trait with `TC-X` or `excluded: no case touches it, because …`.

**The gate gets the number with its derivation shown by the formula above.** "Took the cases labelled `iOS-delta`" —
that is an estimate, not the rule: an estimate always drifts toward under-selection, so the gate does not accept a
number without a derivation.
