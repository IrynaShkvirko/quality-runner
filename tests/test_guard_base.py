"""_guard.py: one answer shape for every guard, and the security guard's rules as an ordered chain."""
import json

import _guard
import pytest
from factories import events
from helpers import run_script
from support.guards import RefusesA, RefusesAll, answered


@pytest.mark.parametrize(("verdict", "expected"), [
    (_guard.Verdict.deny("no", rule="r1"), {"code": 2, "status": "violation", "violations": ["no"], "rule": "r1"}),
    (_guard.Verdict.allow(decision="allow"), {"code": 0, "status": "pass", "violations": [], "decision": "allow"}),
    (_guard.Verdict.release("let go"), {"code": 0, "status": "released", "reason": "let go"}),
], ids=["deny", "allow", "release"])
def test_answer_shapes(verdict, expected):
    code, data, _ = answered(verdict)

    assert {"code": code, **{key: data[key] for key in expected if key != "code"}} == expected


def test_a_refusal_is_also_said_on_stderr():
    assert "no" in answered(_guard.Verdict.deny("no", rule="r1"))[2]


@pytest.mark.parametrize(("code", "message"), [(2, "x"), (0, None)])
def test_verdict_from_an_exit_code(code, message):
    verdict = _guard.Verdict.from_code(code, message) if message else _guard.Verdict.from_code(code)

    assert answered(verdict)[0] == code


def test_first_refusal_decides_and_order_is_kept():
    chain = _guard.RuleChain([RefusesA(), RefusesAll()])
    seen_for_a, seen_for_x = [], []
    verdict_a = chain.decide(seen_for_a, "a")
    verdict_x = chain.decide(seen_for_x, "x")

    assert (verdict_a.refused, verdict_a.extra["rule"], seen_for_a) == (True, "a", ["a"])      # B never ran
    assert verdict_x.extra["rule"] == "b"
    assert seen_for_x == ["a", "b"]
    assert chain.describe() == [{"rule": "a", "summary": "Refuses `a`."}, {"rule": "b", "summary": "Refuses everything."}]


def test_duplicate_names_are_refused():
    with pytest.raises(ValueError):
        _guard.RuleChain([RefusesA(), RefusesA()])


def test_security_guard_lists_its_rules_in_order(root):
    code, out, _ = run_script("security-guard.py", ["rules"], cwd=root)

    assert code == 0
    assert [rule["rule"] for rule in json.loads(out)["rules"]] == \
        ["quarantine", "credentials", "worktree", "writer", "tools", "unscanned", "egress", "command"]


def test_a_refusal_names_its_rule(root):
    event = events.tool_before(root, "WebFetch", "web", {"url": "https://evil.example/"}, session_id="s")
    code, out, _ = run_script("security-guard.py", ["hook"], stdin=event, cwd=root)

    assert code == 2
    assert json.loads(out)["rule"] == "egress"
