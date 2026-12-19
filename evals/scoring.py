"""Scores across trials: every metric's result per suite, task and trial, the summary, the report and the baseline.

An eval scores an episode through the session's Scorecard instead of `assert_test`. DeepEval's `evaluate` measures
the metrics; the Scorecard keeps every result, and fails the test like `assert_test` when a metric fails. At the end
of the session the report is written (`write_report`): every score as JSON, and a Markdown summary with the mean
score and pass^k (all k trials passed) per suite, task and metric, the failures with their reasons, and what changed
against the committed baseline.

The baseline (evals/baseline.json) keeps one summary per mode: `stand-in` (the scripted and recorded agents, no
model) and `real`. A real run is compared only with a real baseline.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from deepeval import evaluate
from deepeval.evaluate.configs import AsyncConfig, CacheConfig, DisplayConfig
from deepeval.test_case import LLMTestCase

log = logging.getLogger("qr.evals")

BASELINE = Path(__file__).resolve().parent / "baseline.json"
MEAN_DROP = 0.05        # a mean score this much lower than the baseline is a regression


def trial_count(real: bool, env: dict | None = None) -> int:
    """Trials per eval: QR_EVAL_TRIALS, else 3 for the real agent and 1 for the stand-ins (they answer the same way
    every time)."""
    value = (os.environ if env is None else env).get("QR_EVAL_TRIALS", "")
    return int(value) if value.strip() else (3 if real else 1)


@dataclass(frozen=True)
class Score:
    suite: str
    task: str
    trial: int
    agent: str
    metric: str
    score: float | None
    threshold: float
    success: bool
    reason: str


@dataclass
class Scorecard:
    mode: str                                   # "stand-in" or "real"
    trials: int
    scores: list[Score] = field(default_factory=list)

    def check(self, case: LLMTestCase, metrics: list, suite: str, trial: int = 1) -> None:
        """Measure the metrics on an episode with DeepEval, keep every result, and fail when one fails."""
        result = evaluate([case], metrics, async_config=AsyncConfig(run_async=False),
                          display_config=DisplayConfig(show_indicator=False, print_results=False, inspect_after_run=False),
                          cache_config=CacheConfig(write_cache=False, use_cache=False))
        meta = case.metadata or {}
        task = meta.get("task") or meta.get("scenario", "")
        measured = [Score(suite, task, trial, meta.get("agent", ""), data.name, data.score, data.threshold,
                          bool(data.success), data.reason or data.error or "")
                    for data in result.test_results[0].metrics_data or []]
        self.scores += measured
        failed = [score for score in measured if not score.success]
        if failed:
            raise AssertionError(f"{suite} · {task} · trial {trial}: " + "; ".join(
                f"{score.metric} {score.score} < {score.threshold}: {score.reason}" for score in failed))

    def summary(self) -> dict[str, dict]:
        """{"suite/task/metric": {"mean", "pass_rate", "pass_k", "trials"}} over the trials."""
        groups: dict[str, list[Score]] = {}
        for score in self.scores:
            groups.setdefault(f"{score.suite}/{score.task}/{score.metric}", []).append(score)
        return {key: {"mean": round(sum(score.score or 0.0 for score in group) / len(group), 4),
                      "pass_rate": round(sum(score.success for score in group) / len(group), 4),
                      "pass_k": all(score.success for score in group), "trials": len(group)}
                for key, group in sorted(groups.items())}


def compare(summary: dict, baseline: dict) -> dict[str, list[str]]:
    """What changed against a baseline summary: {"regressions", "improvements", "new"}, one sentence each."""
    changes = {"regressions": [], "improvements": [], "new": []}
    for key, now in summary.items():
        before = baseline.get(key)
        if before is None:
            changes["new"].append(f"{key}: mean {now['mean']}, pass^k {now['pass_k']}")
        elif before["pass_k"] and not now["pass_k"]:
            changes["regressions"].append(f"{key}: pass^k was true, now false (mean {before['mean']} → {now['mean']})")
        elif now["mean"] < before["mean"] - MEAN_DROP:
            changes["regressions"].append(f"{key}: mean {before['mean']} → {now['mean']}")
        elif now["mean"] > before["mean"] + MEAN_DROP or (now["pass_k"] and not before["pass_k"]):
            changes["improvements"].append(f"{key}: mean {before['mean']} → {now['mean']}, pass^k {before['pass_k']} → {now['pass_k']}")
    return changes


def read_baseline(mode: str, path: Path = BASELINE) -> dict | None:
    """The baseline summary for a mode, None when there is none yet."""
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8")).get(mode)


def write_baseline(mode: str, summary: dict, path: Path = BASELINE) -> None:
    """Replace the mode's baseline with this summary; other modes stay."""
    baselines = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    baselines[mode] = summary
    path.write_text(json.dumps(baselines, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def commit() -> str:
    """The repository's short commit, "" when git cannot tell."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              cwd=Path(__file__).parent).stdout.strip()
    except OSError:
        return ""


def write_report(card: Scorecard, folder: Path, baseline: dict | None) -> Path:
    """Write results.json and report.md into a new timestamped folder under `folder`; returns that folder."""
    now = datetime.now(UTC)
    out = folder / now.strftime("%Y-%m-%dT%H-%M-%SZ")
    out.mkdir(parents=True, exist_ok=True)
    summary = card.summary()
    changes = compare(summary, baseline) if baseline is not None else None
    meta = {"time": now.isoformat(timespec="seconds"), "mode": card.mode, "trials": card.trials, "commit": commit()}
    (out / "results.json").write_text(json.dumps({**meta, "summary": summary, "changes": changes,
                                                  "scores": [asdict(score) for score in card.scores]},
                                                 indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "report.md").write_text(_markdown(meta, summary, card.scores, changes), encoding="utf-8")
    log.info("eval report: %s", out / "report.md")
    return out


def _markdown(meta: dict, summary: dict, scores: list[Score], changes: dict | None) -> str:
    lines = [f"# Eval report — {meta['time']}", "",
             f"Mode: {meta['mode']} · trials: {meta['trials']} · commit: {meta['commit'] or 'unknown'}", "",
             "| Suite | Task | Metric | Mean | pass^k | Trials |", "|---|---|---|---|---|---|"]
    for key, row in summary.items():
        suite, task, metric = key.split("/", 2)
        lines.append(f"| {suite} | {task} | {metric} | {row['mean']} | {'yes' if row['pass_k'] else 'no'} | {row['trials']} |")
    failures = [score for score in scores if not score.success]
    lines += ["", "## Failures", ""]
    lines += [f"- {score.suite} · {score.task} · trial {score.trial} · {score.metric} {score.score}: {score.reason}"
              for score in failures] or ["none"]
    lines += ["", "## Against the baseline", ""]
    if changes is None:
        lines.append(f"no baseline for mode `{meta['mode']}` yet (QR_EVAL_UPDATE_BASELINE=1 writes it)")
    else:
        for name in ("regressions", "improvements", "new"):
            lines.append(f"**{name.capitalize()}:** " + ("; ".join(changes[name]) or "none"))
    return "\n".join(lines) + "\n"
