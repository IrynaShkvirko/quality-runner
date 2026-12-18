"""_usage.py + run-events.py usage: tokens per phase and run, API-equivalent cost, budget, the gate `Tokens:` line."""
import datetime
import json

import _usage
import pytest
from factories.qa_files import RUNS
from factories.usage import OPUS_PRICE, SONNET_PRICE, phase_of, usage_of, usage_rows
from helpers import data_text, replaced, run_script, write
from support.usage import PricingConfig

PRICES = data_text("usage/pricing.toml")
MODELS = {"sonnet": SONNET_PRICE, "claude-opus-5-5": OPUS_PRICE}
TODAY = datetime.date(2026, 12, 11)


def usage(journal, root, *args):
    return run_script("run-events.py", ["usage", str(journal), *args], cwd=root)


# --- arithmetic ----------------------------------------------------------------------------------------------

def test_collect_by_phase_and_last_agent_end():
    collected = _usage.collect(usage_rows(), phase_of)

    assert _usage.by_type(collected["phases"]["P1"]) == {"in": 1000, "out": 22_000, "cw": 150_000, "cr": 400_000}
    assert collected["phases"]["after P1"]["unsplit"] == 30_000
    assert _usage.total(collected["run"]) == 1000 + 22_000 + 150_000 + 400_000 + 1_000_000 + 30_000 + 500
    assert set(collected["sessions"]) == {"s1", "s2"}


def test_upto_cuts_rows():
    assert _usage.total(_usage.collect(usage_rows(), phase_of, upto="2026-12-11T09:00:00Z")["run"]) == 503_000


@pytest.mark.parametrize(("model", "table_key"), [
    ("claude-opus-5-5-20261101", "claude-opus-5-5"),           # by prefix
    ("claude-sonnet-5-5", "sonnet"),                           # by a word of the id
    ("mystery-model", None),
])
def test_price_matching(model, table_key):
    prices = _usage.Prices(PricingConfig({"models": MODELS}))

    assert prices.price_for(model) is (prices.table[table_key] if table_key else None)


def test_cost():
    prices = _usage.Prices(PricingConfig({"models": MODELS}))
    acc = _usage.empty()
    _usage.add(acc, usage_of("claude-opus-5-5", 1_000_000, 1_000_000, 1_000_000, 1_000_000))

    assert prices.cost(acc)[0] == pytest.approx(5 + 25 + 6.25 + 0.5)


@pytest.mark.parametrize("fragment", ["pricing.models.x.input", "budget_action", "as_of", "budget_warn_at"])
def test_config_problems(fragment):
    prices = _usage.Prices(PricingConfig({"models": {"x": {"input": "3", "output": 1, "cache_write": 1, "cache_read": 1}},
                                          "budget_action": "stop", "as_of": "Dec 1", "budget_warn_at": 2}))

    assert fragment in " | ".join(prices.problems())


def test_gate_line_cost_lower_bound_and_stale():
    prices = _usage.Prices(PricingConfig({"models": MODELS, "as_of": "2026-06-01", "stale_days": 90}))
    line, status = _usage.gate_line(_usage.collect(usage_rows(), phase_of), prices, "P2", today=TODAY)

    assert line.startswith("Tokens: P2 1.03M (input 500 · output 1.00M"), line
    for fragment in ("without a split 30k", "API-equivalent cost: P2 ≥ $25.00", "no price for mystery-model",
                     "as of 2026-06-01, 193 days old"):
        assert fragment in line
    assert status == "ok"


@pytest.mark.parametrize(("budget", "status", "fragment"), [
    ({"budget_per_run": 30}, "warn", "⚠ budget: run"),
    ({"budget_per_phase": 10}, "over", "⛔ over budget: P2 $25.00 of $10.00 (250%)"),
], ids=["warn", "over"])
def test_budget_warn_and_over(budget, status, fragment):
    prices = _usage.Prices(PricingConfig({"models": MODELS, "as_of": "2026-12-01", **budget}))
    line, got = _usage.gate_line(_usage.collect(usage_rows(), phase_of), prices, "P2", TODAY)

    assert got == status
    assert fragment in line


def test_no_prices():
    line, _ = _usage.gate_line(_usage.collect(usage_rows(), phase_of), _usage.Prices(PricingConfig({})), "P1")

    assert "API-equivalent cost: not configured" in line


def test_no_rows():
    line, _ = _usage.gate_line(_usage.collect([], phase_of), _usage.Prices(PricingConfig({})), "P1")

    assert line.startswith("Tokens: not recorded")


# --- the command ---------------------------------------------------------------------------------------------

def test_gate_line(usage_project):
    root, journal = usage_project(PRICES)
    code, out, err = usage(journal, root, "--phase", "P2")

    assert code == 0, err
    assert out.startswith("Tokens: P2 "), out
    assert "· run 1.60M" in out


def test_table_and_show(usage_project):
    root, journal = usage_project(PRICES)
    code, out, err = usage(journal, root)
    _, shown, _ = run_script("run-events.py", ["show", str(journal)], cwd=root)

    assert code == 0, err
    for fragment in ("phase P1", "model mystery-model", "no price in [pricing.models]"):
        assert fragment in out
    assert "-- Tokens and API-equivalent cost" in shown


def test_over_budget_with_ask_exits_2(usage_project):
    root, journal = usage_project(replaced(PRICES, ('as_of', 'budget_per_run = 5\nbudget_action = "ask"\nas_of')))
    code, out, err = usage(journal, root, "--phase", "P2", "--json")
    result = json.loads(out)

    assert code == 2
    assert (result["status"], result["ask"]) == ("over", True)
    assert "budget_action" in err


def test_over_budget_with_warn_exits_0(usage_project):
    root, journal = usage_project(replaced(PRICES, ('as_of', 'budget_per_run = 5\nas_of')))
    code, out, _ = usage(journal, root, "--phase", "P2")

    assert code == 0
    assert "⛔ over budget" in out


def test_bad_pricing_is_config_error(usage_project):
    root, journal = usage_project('\n[pricing]\nbudget_action = "maybe"\n')

    assert usage(journal, root, "--phase", "P1")[0] == 3


def test_no_event_file_still_prints_a_line(root):
    journal = write(root / RUNS / "x.md", "# run\n")
    code, out, _ = usage(journal, root, "--phase", "P1")

    assert code == 0
    assert out.startswith("Tokens: not recorded - no event file")
