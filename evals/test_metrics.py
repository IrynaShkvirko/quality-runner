"""The metrics on recorded outputs: each passes a good one and fails each broken one, so a score means something."""
import os

import pytest
from deepeval import assert_test
from deepeval.test_case import LLMTestCase
from helpers import data_text, make_project, replaced, write

from evals.metrics import ContextCheckMetric

GOOD = data_text("check-context/PROJ-12.md")


@pytest.fixture
def context_case(tmp_path):
    """Factory: a project with the check-context sample config whose PROJ-12 context file is `text`, as a test case."""
    def build(text: str) -> LLMTestCase:
        root = make_project(os.path.realpath(tmp_path), data_text("check-context/project.toml"))
        write(root / "qa-work/context/PROJ-12.md", text)
        return LLMTestCase(input="Phase 1 Step 0 for PROJ-12", actual_output=text,
                           metadata={"root": str(root), "feature": "PROJ-12"})
    return build


def test_a_good_context_file_scores_1(context_case):
    metric = ContextCheckMetric()

    assert metric.measure(context_case(GOOD)) == 1.0
    assert metric.is_successful()


@pytest.mark.parametrize(("old", "new", "problem"), [
    ("- **Digest:** sha256:0123456789abcdef\n", "", "CTX-1: no **Digest:**"),
    ("| github | connected | get_me → qa-bot |\n", "", "no row for `github`"),
    ("| PROJ-12 | PROJ-9 | is blocked by | not-accessible: 403 Forbidden |\n", "", "reports 3 link(s) for PROJ-12"),
], ids=["read-item-without-digest", "source-without-a-row", "dropped-link"])
def test_a_broken_context_file_scores_0_with_the_check_as_the_reason(context_case, old, new, problem):
    metric = ContextCheckMetric()

    assert metric.measure(context_case(replaced(GOOD, (old, new)))) == 0.0
    assert not metric.is_successful()
    assert problem in metric.reason


def test_no_context_file_scores_0(context_case, tmp_path):
    case = context_case(GOOD)
    os.remove(os.path.join(case.metadata["root"], "qa-work/context/PROJ-12.md"))

    assert ContextCheckMetric().measure(case) == 0.0


def test_assert_test_fails_on_a_failing_metric(context_case):
    with pytest.raises(AssertionError, match="Context check"):
        assert_test(context_case(replaced(GOOD, ("- **Digest:** sha256:0123456789abcdef\n", ""))), [ContextCheckMetric()])
