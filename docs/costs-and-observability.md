# Costs and observability

[← README](../README.md)

## Costs, tokens and budgets

Every gate report carries a `Tokens:` line — the phase and the run so far, split into input, output, cache write and
cache read, recorded from the session transcripts by the hooks:

```
Tokens: P3 1.12M (input 9.4k · output 71k · cache write 160k · cache read 880k) · run 5.38M · API-equivalent cost: P3 $1.95 · run $12.92 (list prices as of 2026-12-01)
```

- **API-equivalent cost** = tokens × the list prices in `[pricing.models]` — what the same calls would cost through
  the API. It is **not a bill**: a subscription has no per-token bill, and batch / priority tiers, long-context rates
  and server-tool fees are not modelled. The price table is empty by default (tokens only); setup can fill it from
  Anthropic's pricing page with your OK, and the line flags prices older than `pricing.stale_days`.
- **Budgets** — `pricing.budget_per_phase`, `budget_per_run`: at `budget_warn_at` (80%) the line gets `⚠ budget`,
  over it `⛔ over budget`; with `budget_action = "ask"` the gate's first decision is whether to go on.
- `run-events.py usage {journal.md}` prints the table by phase, session and model; `--top 10` adds the heaviest
  turns and sub-agents and the re-launched ones.
- **Keeping it down.** Every API call re-reads the whole context, so a long session is the main cost. Phase 5 closes a
  card batch once the main session's context passes `guards.context_budget` (150k) and continues in a fresh session;
  the `Tokens:` line warns `⚠ peak context … > budget …` and counts `re-launched sub-agents`. `preflight.py` catches
  environment problems before the first card, so cards are not re-run for them.

## Observability

[`observability/`](../observability/README.md) starts a local Grafana stack in one container (`docker compose -f
observability/docker-compose.yml up -d`, then <http://localhost:3000>, admin / admin) with a ready **quality-runner**
dashboard. Two layers send to it over OpenTelemetry, metadata only:

- **Claude Code's own telemetry** — API calls, tools, tokens and its cost estimate, traces (beta) — switched on by a
  block in `.claude/settings.local.json` that setup shows you.
- **The run's QA traces and metrics** — run → phase → turns, sub-agents, gates (with the time spent waiting for you),
  check-script results, guard refusals; tokens and cost by phase. With `[observability] enabled = "yes"` the agent
  sends them at every gate (`run-events.py otel`); an unreachable backend never stops a run.
