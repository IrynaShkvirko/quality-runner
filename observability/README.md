# Observability

Two layers, one local backend.

| Layer | Sends | What it shows |
|---|---|---|
| Claude Code's own telemetry | Claude Code, live (env variables) | the agent: API calls, tools, tokens and its own cost estimate per model, traces of interactions (beta) |
| QA traces and metrics | `scripts/run/run-events.py otel`, at every gate and at closure | the run: phases, gates and the human's answers, sub-agent roles, check-script results, guard refusals, tokens and API-equivalent cost per phase |
| Eval scores | `python3 -m pytest evals`, when the session ends, with telemetry on ([evals/README.md](../evals/README.md)) | each eval metric's mean, pass rate and pass^k per suite and task; failing cases with their reasons; the commit of each run |

Both send OTLP to `http://localhost:4318`. A QA span carries `session.id`, which leads to the Claude Code spans of the
same session. Metadata only: no prompt text, tool input or output leaves the machine.

## 1. Start the backend

```sh
docker compose -f observability/docker-compose.yml up -d
```

Grafana: <http://localhost:3000> (admin / admin). Port 3000 already in use (a local web app, another Grafana)?
Start it on another one — `GRAFANA_PORT=3001 docker compose -f observability/docker-compose.yml up -d` — and open
<http://localhost:3001>. `OTLP_HTTP_PORT` / `OTLP_GRPC_PORT` move the collector the same way; a different HTTP port
must then also go into `[observability] endpoint` and `OTEL_EXPORTER_OTLP_ENDPOINT`. The **quality-runner** dashboard is the home page. The image is
`grafana/otel-lgtm` — Collector, Prometheus, Tempo, Loki and Grafana in one container, meant for development; data
stays in the `lgtm-data` volume (metrics kept 90 days).

## 2. Turn on Claude Code's telemetry

Add to `.claude/settings.local.json` of the project (personal, not committed) — setup prints this block with your
project name:

```json
{
  "env": {
    "CLAUDE_CODE_ENABLE_TELEMETRY": "1",
    "OTEL_METRICS_EXPORTER": "otlp",
    "OTEL_LOGS_EXPORTER": "otlp",
    "OTEL_TRACES_EXPORTER": "otlp",
    "CLAUDE_CODE_ENHANCED_TELEMETRY_BETA": "1",
    "OTEL_EXPORTER_OTLP_PROTOCOL": "http/protobuf",
    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4318",
    "OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE": "cumulative",
    "OTEL_RESOURCE_ATTRIBUTES": "qr.project=my-project"
  }
}
```

Leave `OTEL_LOG_USER_PROMPTS`, `OTEL_LOG_ASSISTANT_RESPONSES`, `OTEL_LOG_TOOL_DETAILS`, `OTEL_LOG_TOOL_CONTENT` and
`OTEL_LOG_RAW_API_BODIES` unset: content stays out. Traces are a beta of Claude Code; drop the two trace lines to keep
metrics and events only. Restart Claude Code after the change.

`cumulative` matters: Claude Code sends metrics as deltas by default, and the Prometheus in this stack drops delta
counters without an error - the Claude Code panels then stay empty while traces and events arrive. Metrics are sent
every 60 s, so the first numbers appear about a minute after the first request.

**Check it arrived:** in Grafana → Explore → Prometheus, run `{__name__=~"claude_code_.*"}`. Nothing after a few
minutes of use → the settings were not picked up (restart Claude Code from a new terminal) or the temporality line
is missing.

## 3. Turn on the QA export

In `quality-runner.toml`:

```toml
[observability]
enabled = "yes"
endpoint = "http://localhost:4318"
```

The method then runs `python3 scripts/run/run-events.py otel {journal} --phase P{N}` at every gate (`--final` at the
Phase 6 closure). An unreachable backend never stops a run: the command prints one line and the next export sends
the same spans. `--dry-run` prints the OTLP JSON without sending.

## 4. Eval scores

Run the evals with telemetry on, and the **quality-runner evals** dashboard (`grafana/evals.json`, loaded by the
compose file like the run dashboard) shows the scores over time, the latest scores and pass^k, the failing cases
from Loki, and each run as an annotation with its commit:

```sh
QR_EVAL_TELEMETRY=1 python3 -m pytest evals
```

The evals send as their own service, `quality-runner-evals`, so they never mix into the run dashboard.

## Switching to hosted Grafana

Nothing changes in the code or the dashboards: only where the data goes.

1. **Point the senders at the hosted OTLP endpoint**, with its token in an environment variable, never in a file:
   - eval scores: `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTEL_EXPORTER_OTLP_HEADERS` (`Authorization=Basic%20…`), in
     your shell or as repository secrets in CI;
   - run telemetry: `[observability] endpoint` in `quality-runner.toml`, with `headers_env` naming the variable that
     holds the headers;
   - Claude Code's own telemetry: the same two `OTEL_EXPORTER_OTLP_*` variables in its settings block.
2. **Import the dashboards** (`grafana/quality-runner.json`, `grafana/evals.json`) once. They choose their data
   sources through the `prom`, `loki` and `tempo` variables, so pick the hosted instance's sources at the top of the
   dashboard.

History stays where it was recorded: the local stack's data does not move to the hosted one, and backends refuse old
samples sent later. The per-run reports in `evals/results/` (and the CI artifacts) remain the full record of eval
scores.

## Notes

- A hosted backend (Grafana Cloud, Honeycomb, …): point both endpoints at it and put its headers in an environment
  variable named by `observability.headers_env` (`k=v,k2=v2`); never in the config.
- Metric names in Prometheus: `qr_tokens`, `qr_cost_api_equivalent`, `qr_phase_duration`, `qr_gates`, `qr_agents`,
  `qr_checks`, `qr_check_failures`, `qr_guard_blocks`, `qr_compactions`, `qr_tool_calls`, `qr_tool_duration`,
  `qr_tool_duration_max`, `qr_tool_choice` — gauges with the run's current totals, labels `qr_run`, `qr_phase`,
  `qr_role`, `qr_script`, `qr_gate`, `gen_ai_request_model`, `qr_token_type`; tools: `qr_actor` (`main` or the
  sub-agent role), `qr_tool`, `qr_mcp_server`, `qr_program` (shell calls), `qr_outcome` (`ok` / `failed` /
  `denied`), and for the choice `qr_job` (`browser`, `api`) and `qr_expected` (`yes` / `no` / `unset`).
- **Tools row.** Counted from the session transcripts at every turn end and sub-agent end, so it costs no extra hook
  call: tool names, the program of a shell call, outcome and time - never arguments, paths or output. The same numbers
  without Grafana: `python3 scripts/run/run-events.py tools {journal} [--phase P5]`. The Loki panel next to it reads
  Claude Code's own `tool_result` events (all sessions on the machine, no phases); it needs `OTEL_LOGS_EXPORTER=otlp`.
- Claude Code's metric names (`claude_code_cost_usage_USD_total`, `claude_code_token_usage_tokens_total`) come from
  its OpenTelemetry export; if a Claude Code release renames them, edit the two panels of the Claude Code row.
