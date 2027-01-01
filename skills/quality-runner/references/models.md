# Model tier and effort per action

"Fast" was measured with Claude Sonnet 5.6 (`claude-sonnet-5-6`),
"strong" with Claude Opus 5.6 (`claude-opus-5-6`). Treat the figures below as that run's evidence for the tier choice,
not as properties of later models: when the models behind `cfg.models` change, re-measure before relying on the
numbers.

| Action type | Example | Who · tier · effort | Why |
|---|---|---|---|
| Mechanics — counting, inserting, formatting, cross-checking | inserting Phase 4 verdicts, counters, completeness | script | an inserter agent made 25–48 edits per run; `insert-static-verdicts.py` — 75/75 and 54/54 round trip |
| Searching and reading code | Phase 1 layer mapper, legacy search | read-only role · fast · medium | benchmark, backend layer: fast/medium — 9 of 9 files of the silver map ($1.5); strong/low — 7 of 9 for $0.67, missed both revisions of the DB functions |
| Executing steps and observing | Phase 5 card | card executor · fast · default effort (low not measured) | verdicts 8/8 = dispatcher, main context ×0.62 per card, cost ×1.65 |
| Independent judgment | Phase 4 verdictor; Phase 2 skeptic (effort not measured) | strong · medium | Phase 4 benchmark, 21 cases: medium — 18 matches with silver ($3.2); low — 15 ($1.3) and lost a fail confirmed live |
| Writing an artifact and the report to the human | note, Phase 3 cases, decision list, gates, Phase 6 | main agent | rests on the whole picture of the phase; Phase 3 case writers — 26 sub-agents in 13 runs, the note was reread up to 34 times |
