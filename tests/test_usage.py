"""_usage.py + run-events.py usage: tokens per phase and run, API-equivalent cost, budget, the gate `Tokens:` line."""
import datetime
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from helpers import LIB, make_project, run_script, write  # noqa: E402

sys.path.insert(0, str(LIB))
import _usage  # noqa: E402

RUNS = "qa-work/quality-runner/runs"
PRICES = """
[pricing]
as_of = "2026-12-01"
source = "https://example.test/pricing"
[pricing.models.sonnet]
input = 3
output = 15
cache_write = 3.75
cache_read = 0.3
[pricing.models."claude-opus-5-5"]
input = 5
output = 25
cache_write = 6.25
cache_read = 0.5
"""


def usage_of(model, i=0, out=0, cache_write=0, cache_read=0):
    return {model: {"in": i, "out": out, "cw": cache_write, "cr": cache_read}}


def rows():
    """P1 commit at 10:00; a turn and an agent before it; an open tail after it (the phase being closed)."""
    return [
        {"ts": "2026-12-11T09:00:00Z", "sid": "s1", "ev": "turn", "usage": usage_of("claude-sonnet-5-5", 1000, 2000, 100_000, 400_000)},
        {"ts": "2026-12-11T09:10:00Z", "sid": "s1", "ev": "agent", "id": "a1", "tokens": 50_000},
        {"ts": "2026-12-11T09:20:00Z", "sid": "s1", "ev": "agent-end", "id": "a1", "usage_sum": 60_000,
         "usage": usage_of("claude-sonnet-5-5", 0, 10_000, 50_000, 0)},
        {"ts": "2026-12-11T09:30:00Z", "sid": "s1", "ev": "agent-end", "id": "a1", "usage_sum": 70_000,
         "usage": usage_of("claude-sonnet-5-5", 0, 20_000, 50_000, 0)},          # resumed: cumulative, the last one counts
        {"ts": "2026-12-11T10:00:00Z", "sid": "s1", "ev": "commit", "sha": "abc", "subject": "P1: gate passed"},
        {"ts": "2026-12-11T11:00:00Z", "sid": "s2", "ev": "turn", "usage": usage_of("claude-opus-5-5-20261101", 0, 1_000_000, 0, 0)},
        {"ts": "2026-12-11T11:05:00Z", "sid": "s2", "ev": "agent-done", "id": "a2", "tokens": 30_000},   # no split
        {"ts": "2026-12-11T11:10:00Z", "sid": "s2", "ev": "end", "usage": usage_of("mystery-model", 500, 0, 0, 0)},
    ]


def phase_of(ts):
    return "P1" if ts <= "2026-12-11T10:00:00Z" else "after P1"


class Cfg:
    def __init__(self, data):
        self.data = data

    def get(self, key, default=None):
        cur = self.data
        for part in key.split(".")[1:]:
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur


SONNET = {"input": 3, "output": 15, "cache_write": 3.75, "cache_read": 0.3}
OPUS = {"input": 5, "output": 25, "cache_write": 6.25, "cache_read": 0.5}


class Arithmetic(unittest.TestCase):
    def test_collect_by_phase_and_last_agent_end(self):
        collected = _usage.collect(rows(), phase_of)
        phase1 = collected["phases"]["P1"]
        self.assertEqual(_usage.by_type(phase1), {"in": 1000, "out": 22_000, "cw": 150_000, "cr": 400_000})
        self.assertEqual(collected["phases"]["after P1"]["unsplit"], 30_000)
        self.assertEqual(_usage.total(collected["run"]), 1000 + 22_000 + 150_000 + 400_000 + 1_000_000 + 30_000 + 500)
        self.assertEqual(set(collected["sessions"]), {"s1", "s2"})

    def test_upto_cuts_rows(self):
        collected = _usage.collect(rows(), phase_of, upto="2026-12-11T09:00:00Z")
        self.assertEqual(_usage.total(collected["run"]), 503_000)

    def test_price_matching_and_cost(self):
        prices = _usage.Prices(Cfg({"models": {"sonnet": SONNET, "claude-opus-5-5": OPUS}}))
        self.assertIs(prices.price_for("claude-opus-5-5-20261101"), prices.table["claude-opus-5-5"])    # prefix
        self.assertIs(prices.price_for("claude-sonnet-5-5"), prices.table["sonnet"])                      # a word of the id
        self.assertIsNone(prices.price_for("mystery-model"))
        acc = _usage.empty()
        _usage.add(acc, usage_of("claude-opus-5-5", 1_000_000, 1_000_000, 1_000_000, 1_000_000))
        self.assertAlmostEqual(prices.cost(acc)[0], 5 + 25 + 6.25 + 0.5)

    def test_config_problems(self):
        prices = _usage.Prices(Cfg({"models": {"x": {"input": "3", "output": 1, "cache_write": 1, "cache_read": 1}},
                               "budget_action": "stop", "as_of": "Dec 1", "budget_warn_at": 2}))
        probs = " | ".join(prices.problems())
        for frag in ("pricing.models.x.input", "budget_action", "as_of", "budget_warn_at"):
            self.assertIn(frag, probs)

    def test_gate_line_cost_lower_bound_and_stale(self):
        collected = _usage.collect(rows(), phase_of)
        prices = _usage.Prices(Cfg({"models": {"sonnet": SONNET, "claude-opus-5-5": OPUS}, "as_of": "2026-06-01",
                               "stale_days": 90}))
        line, status = _usage.gate_line(collected, prices, "P2", today=datetime.date(2026, 12, 11))
        self.assertTrue(line.startswith("Tokens: P2 1.03M (input 500 · output 1.00M"), line)
        self.assertIn("without a split 30k", line)
        self.assertIn("API-equivalent cost: P2 ≥ $25.00", line)
        self.assertIn("no price for mystery-model", line)
        self.assertIn("as of 2026-06-01, 193 days old", line)
        self.assertEqual(status, "ok")

    def test_budget_warn_and_over(self):
        collected = _usage.collect(rows(), phase_of)
        base = {"models": {"sonnet": SONNET, "claude-opus-5-5": OPUS}, "as_of": "2026-12-01"}
        today = datetime.date(2026, 12, 11)
        line, status = _usage.gate_line(collected, _usage.Prices(Cfg({**base, "budget_per_run": 30})), "P2", today)
        self.assertEqual(status, "warn")
        self.assertIn("⚠ budget: run", line)
        line, status = _usage.gate_line(collected, _usage.Prices(Cfg({**base, "budget_per_phase": 10})), "P2", today)
        self.assertEqual(status, "over")
        self.assertIn("⛔ over budget: P2 $25.00 of $10.00 (250%)", line)

    def test_no_prices_and_no_rows(self):
        collected = _usage.collect(rows(), phase_of)
        line, _ = _usage.gate_line(collected, _usage.Prices(Cfg({})), "P1")
        self.assertIn("API-equivalent cost: not configured", line)
        line, _ = _usage.gate_line(_usage.collect([], phase_of), _usage.Prices(Cfg({})), "P1")
        self.assertTrue(line.startswith("Tokens: not recorded"))


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def project(self, extra=""):
        root = make_project(self.tmp.name, extra)
        journal = write(root / RUNS / "2026-12-11-orders-web.md", "# run\n")
        write(root / RUNS / "2026-12-11-orders-web.events.jsonl", "".join(json.dumps(row) + "\n" for row in rows()))
        return root, journal

    def test_gate_line_and_table(self):
        root, journal = self.project(PRICES)
        code, out, err = run_script("run-events.py", ["usage", str(journal), "--phase", "P2"], cwd=root)
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("Tokens: P2 "), out)
        self.assertIn("· run 1.60M", out)
        code, out, err = run_script("run-events.py", ["usage", str(journal)], cwd=root)
        self.assertEqual(code, 0, err)
        self.assertIn("phase P1", out)
        self.assertIn("model mystery-model", out)
        self.assertIn("no price in [pricing.models]", out)
        code, out, _ = run_script("run-events.py", ["show", str(journal)], cwd=root)
        self.assertIn("-- Tokens and API-equivalent cost", out)

    def test_over_budget_with_ask_exits_2(self):
        root, journal = self.project(PRICES.replace('as_of', 'budget_per_run = 5\nbudget_action = "ask"\nas_of'))
        code, out, err = run_script("run-events.py", ["usage", str(journal), "--phase", "P2", "--json"], cwd=root)
        self.assertEqual(code, 2)
        result = json.loads(out)
        self.assertEqual((result["status"], result["ask"]), ("over", True))
        self.assertIn("budget_action", err)

    def test_over_budget_with_warn_exits_0(self):
        root, journal = self.project(PRICES.replace('as_of', 'budget_per_run = 5\nas_of'))
        code, out, _ = run_script("run-events.py", ["usage", str(journal), "--phase", "P2"], cwd=root)
        self.assertEqual(code, 0)
        self.assertIn("⛔ over budget", out)

    def test_bad_pricing_is_config_error(self):
        root, journal = self.project('\n[pricing]\nbudget_action = "maybe"\n')
        self.assertEqual(run_script("run-events.py", ["usage", str(journal), "--phase", "P1"], cwd=root)[0], 3)

    def test_no_event_file_still_prints_a_line(self):
        root = make_project(self.tmp.name)
        journal = write(root / RUNS / "x.md", "# run\n")
        code, out, _ = run_script("run-events.py", ["usage", str(journal), "--phase", "P1"], cwd=root)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("Tokens: not recorded - no event file"))


if __name__ == "__main__":
    unittest.main()
