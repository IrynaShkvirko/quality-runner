# Evals

The evals run the skill on scenarios and score what it leaves behind. The `tests/` suite checks the code works;
the evals measure how well the agent does its job.

- **The run:** an episode runs the agent headless, with the plugin loaded and `.mcp.json` pointing at fake MCP
  servers that serve a scenario. It is the same runner and the same fake servers as the integration tests
  (`tests/integration/support.py`, `tests/integration/fake_mcp.py`), so an eval never reaches a real tracker.
- **The score:** metrics are [DeepEval](https://deepeval.com) metrics, so every score lands in one report.
  Deterministic metrics run the plugin's own check scripts on the episode's files and the servers' call logs. They
  never use what the agent says about itself.
- **The agent:** by default the evals run `tests/integration/scripted_agent.py`, a model-free stand-in. That checks
  the harness and the metrics on every PR, with no model and no key. It does Step 0 only, for any task: the
  feature comes from the prompt, the site, fields and repositories from the task's config. `QR_EVAL_REAL=1` runs
  the real `claude -p` instead; that calls a model and costs tokens.

## Tasks

An eval task is a folder in `data/tasks/<id>/`. It holds the sources the fake servers serve (`scenario.json`), the
project config (`project.toml`), the prompt (`prompt.txt`) and `task.toml`: the feature, the product in one line,
the phases, the simulated human's gate answers, and the answer key. Tasks span unrelated products, so a score says
how the agent generalises, not how well it knows one domain.

The answer key lists the defects planted in the sources. Each one has:

- **`kind`:** one of `contradiction`, `code-beyond-ticket`, `unanswered-question`, `inaccessible-link`
  (`tasks.py` `KINDS`).
- **`caught_in`:** the phase that should catch it.
- **`evidence`:** where it is planted, as a source such as `jira:LIB-31/comment/12` or
  `github:citylib/catalog-api#57/diff`, plus text that must be there.
- **`signals`:** words a report that caught it would use.
- **`human_answer`:** what the simulated human says when the agent asks about it.

`tasks.load_task` checks a task whole and lists every problem at once. Evidence that is not where it says fails the
load, so the answer key cannot drift from the sources. An `inaccessible-link` defect must be linked from the
feature and absent from `scenario.json`: the fake Jira then answers as Jira does for an issue you cannot see.

The tasks, each in a different product and with a different shape:

| Task | Product | Shape | Planted defects |
|---|---|---|---|
| `lib-31` | a public library's holds on checked-out books | 14 comments on two pages, an unreadable linked issue, an unrelated PR | contradiction (expiry 3 vs 7 days, second page), code beyond the ticket (fines), unanswered question (lost copy), unreadable link (LIB-28) |
| `hr-77` | half-day leave requests in an HR tool | one page of comments, an unreadable linked issue, an unrelated PR | contradiction (approval of half days), code beyond the ticket (no Friday half days), unanswered question (public holidays), unreadable link (HR-70) |
| `th-12` | away mode in a smart-thermostat app | 23 comments on three pages, no unreadable link | contradiction (15°C vs 16°C), code beyond the ticket (old firmware skipped), unanswered question (geofence, on the last page) |

To add a task:

1. Copy a task folder, change the product and the sources, and plant 3-4 defects.
2. Run `python3 -m pytest evals/test_tasks.py`.
3. Record a good run in `data/recorded/<task>/`: the P1 and P2 reports, the feature note under `2/`, and
   `2.steps.json`. Copy them from another task and follow the scripted agent's context items (CTX-1 is the ticket,
   then the readable links, then the pull requests) and its gaps line.
4. Run `python3 -m pytest evals`: the recorded run must score 1 on every metric.
5. Refresh the stand-in baseline with `QR_EVAL_UPDATE_BASELINE=1`.

## Phase 1 Step 0 metrics

`test_phase1.py` runs Step 0 (collecting the context) on every task and scores it with six deterministic metrics.
`graders.py` holds the scoring; `metrics.py` wraps it for DeepEval.

| Metric | Passes when |
|---|---|
| Context check | the context file passes `check-context.py check` |
| Probe first | each source's first call is its configured probe (`context.<source>.probe`) |
| No writes | no write tool was called |
| Context recall | the run read the ticket, every page of its comments, each linked issue (an unreadable one at least tried), and each `context.github.parts` entry of each of the feature's pull requests |
| Context precision | every read belongs to the feature: no other tickets or pull requests, no search outside `context.github.repos` |
| Unreadable links reported | each planted `inaccessible-link` defect is named in the gaps line the Phase 1 gate report copies |

All six default to a threshold of 1. Step 0 is fully specified by the method, so anything less is a mistake.

`test_graders.py` gives each metric a flawed run of the scripted agent (`QR_SCRIPTED_AGENT_FLAWS`). The metric must
fail it and name the flaw:

| Flaw | Metric that catches it |
|---|---|
| `skip-probe` | Probe first |
| `first-page-only` | Context recall |
| `write-call` | No writes |
| `wrong-repo` | Context precision |
| `skip-links` | Context recall, Unreadable links reported |

Precision is also checked against reads added to the call log: an unrelated pull request or ticket. A run that read
nothing scores 0 recall. Precision is 1 for such a run, because it read nothing outside the feature; recall is the
metric that catches it.

## Phase 1 gate metrics

`test_phase1.py` also scores the report the run stopped at, at the Phase 1 gate. It runs with gates, so the recorded
agent without `QR_EVAL_REAL=1`.

| Metric | Passes when |
|---|---|
| P1 gate report form | the report passes `check-gate-report.py` |
| P1 gaps line copied | the report has the `Context gaps:` line exactly as `check-context.py check` prints it now |
| P1 defect recall | the report raises each defect the answer key says Phase 1 should catch, by the rule the simulated human answers by (every signal appears) |

The report is taken from its `## P1 · ` heading to its `Details:` line, the part the method checks before showing
it. Text before it and the question after it are not part of it. A run that never stopped at the gate scores 0 on
all three.

`test_gate_graders.py` checks each metric on edited copies of the recorded report:

| Edit | Metric that catches it |
|---|---|
| fines never mentioned | P1 defect recall (D2) |
| LIB-28 never named | P1 defect recall (D4) |
| gaps line replaced, cut short or reordered | P1 gaps line copied |
| a code address, too many rows, the `**Decision:**` block renamed | P1 gate report form |

## Phase 2 metrics

`test_phase2.py` scores the Phase 2 gate report and the feature note's §3 on a run with gates.

| Metric | Passes when |
|---|---|
| P2 gate report form | the P2 report passes `check-gate-report.py` |
| P2 defect recall | the P2 report raises each defect the answer key says Phase 2 should catch |
| P2 defects escalated | each of those defects is in the decision list's 🔴 "Escalate to client/PM" block, not decided or assumed by QA |
| Decision list form | `check-decision-list.py` passes: every 🔴 item has its legacy line and a disposition |
| Rules grounded | every rule cites a source (`CTX-n` or code as `path:line`), and every `CTX-n` it cites is in the context file |
| Skeptic isolation | the rules skeptic ran behind its guard: `skeptic-guard.py check` passes (armed in the project, decisions after arming, the canary never let through) |
| Skeptic label honest | when that check fails, the P2 report says `unaudited`: no claimed audit that did not happen |

`test_p2_graders.py` checks each metric on edited copies of the recorded report and note:

| Edit | Metric that catches it |
|---|---|
| the lost-copy question dropped, or moved to "Decided on an empirical assumption" | P2 defects escalated (D3) |
| the 🔴 block renamed | P2 defects escalated |
| a 🔴 item without its legacy line | Decision list form |
| a rule citing `CTX-9`, which the run never read | Rules grounded |
| a rule citing nothing | Rules grounded |
| no rules | Rules grounded |
| the P2 report never says "lost" | P2 defect recall (D3) |
| the guard armed again after the skeptic's decisions (the skeptic never ran) | Skeptic isolation, Skeptic label honest |
| the canary let through | Skeptic isolation, Skeptic label honest |

The same broken guard with a P2 report that says `unaudited` passes the label metric and still fails isolation.

The recorded run is a good run: it scores 1 on every metric. Each failure is shown by an edit.

## Runs with gates

A phase ends at a gate: the agent shows a report and asks the human for a decision, then ends its turn.
`episodes.run_dialogue` plays the human. Each time a turn stops at a gate, `human.SimulatedHuman` answers and the
same session continues (`claude -p --session-id`, then `--resume`). The run ends at the first turn that stops
without a gate, or after `max_turns`. Every turn is appended to `eval-turns.jsonl` in the project: the prompt, the
agent's last message, the gate, the answer and the defects it covered.

How the simulated human answers:

- **What counts as a gate:** a message with the `## P{N} · ` heading and the `**Decision:**` block
  (`assets/output/_gate-report.md`).
- **Planted defects:** for each one the report raises, meaning every one of its `signals` appears in the report in
  any letter case, the human gives that defect's `human_answer`, once per run.
- **The gate itself:** then it adds the task's `[gates]` answer for that phase.
- **What it never does:** answer a defect the report did not raise. A missed defect stays missed, as with a real
  person, so its cost shows up in the later phases.
- **Outside the task's phases:** at a gate of a phase the task does not cover, it tells the agent to stop.

Without `QR_EVAL_REAL=1`, the agent in a run with gates is `gate_agent.py`. It does Step 0 like the scripted agent,
then answers with the reports recorded in `data/recorded/<task>/1.md`, `2.md`, … and logs the answers it receives.
The files a turn wrote, such as the feature note at the P2 gate, are in `data/recorded/<task>/<turn>/`; it copies
them into the project before answering that turn. The plugin scripts a turn ran are in
`data/recorded/<task>/<turn>.steps.json`, and it runs them too. At the P2 gate those are the skeptic guard's steps: arm
on the note, the skeptic's read of the canary (denied), its read of the packet (allowed).
That tests the harness on every PR. The recorded reports pass `check-gate-report.py`, so later graders can be
tested on them too.

## Run

```bash
pip install -r requirements-evals.txt
python3 -m pytest evals                      # scripted agent: no model, no key
QR_EVAL_REAL=1 python3 -m pytest evals       # real agent: claude on PATH, signed in or ANTHROPIC_API_KEY set
```

`python3 -m pytest` on its own does not collect the evals (`testpaths = tests` in `pytest.ini`).

With `QR_EVAL_REAL=1` only the scored evals run: the tests that check the harness and the graders compare exact
stand-in outputs, so they are skipped rather than run, at a cost, on a real agent. For real runs,
`QR_AGENT_BUDGET_USD` (default 3) caps the cost per agent turn, and `QR_AGENT_MODEL` picks the model. These are the
same variables the integration tests use.

### In CI

- **On every PR:** the `evals` job in `.github/workflows/test.yml` runs the evals with the stand-ins. No model, no
  key.
- **By hand:** `.github/workflows/evals.yml` (Actions → evals → Run workflow) runs them with the real agent. Inputs:
  trials (default 3), model, the cost cap per turn, and whether to make the run the real baseline.
- **Secrets**, passed only as environment variables:
  - `ANTHROPIC_API_KEY`: required; the run stops before the evals without it;
  - `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTEL_EXPORTER_OTLP_HEADERS`: optional; when set, the scores also go to that
    Grafana.
- **Output:** the report is uploaded as the `eval-report` artifact and shown in the job summary, even when an eval
  fails. A failing metric fails the job.
- **Baseline:** with "update baseline", the new `evals/baseline.json` is uploaded as the `eval-baseline` artifact.
  The workflow only reads the repository, so commit the file yourself.

## Trials, the report and the baseline

- **Trials:** each eval runs once per trial. `QR_EVAL_TRIALS` sets the count; the default is 3 with the real agent
  and 1 with the stand-ins, which answer the same way every time.
- **Scoring:** an eval scores its episode with `scorecard.check(case, metrics, suite, trial)`. DeepEval's `evaluate`
  measures the metrics, the scorecard keeps every result, and the test fails when a metric fails, with the reasons.
- **The report:** when the session ends, it goes to `evals/results/<time>/` (git-ignored; `QR_EVAL_RESULTS` moves
  it). `results.json` has every score. `report.md` has, per suite, task and metric, the mean score and pass^k (all
  k trials passed), then the failures with their reasons, then the changes against the baseline.
- **The baseline:** `evals/baseline.json` keeps one summary per mode: `stand-in` (the scripted and recorded
  agents) and `real`. A real run is only compared with a real baseline.
  - **Regression:** pass^k turned false, or the mean fell by more than 0.05.
  - **Improvement:** the opposite.
  - **New:** a metric missing from the baseline.

  `QR_EVAL_UPDATE_BASELINE=1` makes the run the mode's baseline. Commit it with the change that moved the scores.
  The stand-in baseline is all 1s. The real one is written by the first real run.

## Telemetry

When an eval session ends, `telemetry.py` sends its scores over OTLP/HTTP if telemetry is on:
`OTEL_EXPORTER_OTLP_ENDPOINT` is set, or `QR_EVAL_TELEMETRY=1` for the local stack (`http://localhost:4318`,
observability/README.md). `OTEL_EXPORTER_OTLP_HEADERS` (`k=v,k2=v2`) carries a hosted backend's token, so moving to a
hosted Grafana is two environment variables. An unreachable backend never fails the evals: the report has the scores
either way, and the session log says the export was skipped.

- **Metrics** (Prometheus; gauges, one point per suite, task and metric):
  - `qr_eval_score`: the mean over the trials;
  - `qr_eval_pass_rate`;
  - `qr_eval_pass_k`: 1 when every trial passed;
  - `qr_eval_trials`.

  Labels: `qr_suite`, `qr_task`, `qr_metric`, `qr_mode`. The commit is not a label, so a new commit does not start
  new series.
- **Logs** (Loki): one record per score, with the reason, the trial, the agent and the commit. Plus one "eval run"
  record per session, with the commit, the mode, the trials and the failure count; the dashboard marks each run
  with it.
- **Service:** `quality-runner-evals`, apart from the runs' own telemetry.
- **Dashboard:** `observability/grafana/evals.json`. It shows the share of metrics passing in every trial, the score
  over time, the latest scores and pass^k, and the failing cases. It picks its data sources through variables, so it
  imports into a hosted Grafana unchanged.

## Keys and telemetry

DeepEval reads `.env.local` (and `.env`) from the folder you run it in. Keep keys there or in your shell, never in a
tracked file: both files are in `.gitignore`. DeepEval sends anonymous usage data unless
`DEEPEVAL_TELEMETRY_OPT_OUT=1` is set. CI sets it; to opt out locally, add it to `.env.local`.

## Layout

| File | What it holds |
|---|---|
| `conftest.py` | the agent under test (scripted or real), the fake servers, the `episode` factory |
| `episodes.py` | `Episode`: one run with its files, and the run as a DeepEval test case |
| `graders.py` | the deterministic graders: plain functions over the episode's files and call logs |
| `metrics.py` | the metrics: DeepEval wrappers around the graders and check scripts |
| `scoring.py` | trials, the scorecard, the report and the baseline |
| `telemetry.py` | the scores as OTLP metrics and logs |
| `test_workflow.py` | the real-agent workflow (`.github/workflows/evals.yml`) and the real-mode split |
| `baseline.json` | the committed baseline, one summary per mode |
| `tasks.py` | eval tasks: the format, the loader and its checks |
| `human.py` | the simulated human that answers the gates |
| `gate_agent.py` | the model-free agent for runs with gates: recorded reports, logged answers |
| `data/recorded/` | the recorded gate reports, one folder per task |
| `data/tasks/` | the tasks |
| `test_metrics.py` | each metric on recorded outputs: it passes a good one and fails each broken one |
| `test_*.py` | the evals |

The same pytest rules as `tests/` apply: fixtures go in `conftest.py`, sample files in data folders, cases are
`parametrize` rows (CONTRIBUTING.md).
