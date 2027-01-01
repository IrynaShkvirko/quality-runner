"""The static rules on Python tests: each rule has code it passes and code it fails, by line."""
import re

import _pyrules
import _testchecks
import pytest

NAMES = {rule.name for rule in _pyrules.RULES}
TICKET = re.compile(r"\bPROJ-\d+\b")
# rule -> (code it passes, code it fails, the failing lines)
SAMPLES = {
    "fixed-wait": ('expect(page.get_by_text("sleep(1)")).to_be_visible()  # time.sleep(1)\n',
                   "page.wait_for_timeout(100)\ntime.sleep(1)\n", [1, 2]),
    "xpath": ('page.locator("#title")\n', 'page.locator("//div[1]")\npage.wait_for_selector("xpath=//a")\n', [1, 2]),
    "css-chain": ('page.locator("[data-testid=a b]")\n', 'page.locator("div.a > span")\npage.locator("ul li")\n', [1, 2]),
    "hardcoded-url": ('"""See https://real.site/docs."""\npage.goto("/orders")\nA = "https://example.com"\n',
                      'page.goto("http://10.0.0.1/orders")\nA = f"https://real.site/{x}"\n', [1, 2]),
    "secret": ('password = os.environ["PASS"]\nfield.fill(os.environ["PASS"])\ntoken_path = "data.token"\n'
               'ERRORS = {"password": "Password is required"}\nforgot_password = "/forgot-password"\n',
               'password = "hunter2"\ndata = {"password": "hunter2"}\npage.get_by_label("Password").fill("hunter2")\n'
               'login(api_key="abc123")\n', [1, 2, 3, 4]),
    "loose-schema": ('class A(BaseModel):\n    model_config = ConfigDict(extra="forbid")\n\nclass B(A):\n    id: int\n',
                     "class A(BaseModel):\n    id: int\n\nclass B(BaseModel):\n"
                     '    model_config = ConfigDict(extra="allow")\n', [1, 4]),
    "skipped": ('@pytest.mark.parametrize("a", [1])\ndef test_a(a):\n    assert a\n',
                '@pytest.mark.skip\ndef test_a():\n    pytest.skip("later")\n', [1, 3]),
    "debug": ('log.info("print()")\n', 'print("here")\nbreakpoint()\npage.pause()\n', [1, 2, 3]),
    "forced": ("button.click()\n", "button.click(force=True)\n", [1]),
    "expected-failure": (
        '@pytest.mark.xfail(strict=True, raises=AssertionError, reason="PROJ-4: wrong")\ndef test_a():\n    assert 0\n',
        '@pytest.mark.xfail(strict=True, raises=AssertionError, reason="wrong")\ndef test_a():\n    pytest.xfail("x")\n\n'
        '@pytest.mark.xfail(reason="PROJ-4")\ndef test_b():\n    assert 0\n\n@pytest.mark.xfail\ndef test_c():\n    assert 0\n',
        [1, 3, 5, 9]),
    "no-assertion": ('class TestA:\n    def test_a(self):\n        expect(self.page).to_have_title("A")\n',
                     'def test_a(page):\n    page.goto("/")\n', [1]),
    "not-awaited": ('expect(row).to_be_visible()\n', 'expect(row)\nexpect(row).not_to_be_visible\n', [1, 2]),
    "page-assert": ("def open(self):\n    self.page.goto('/')\n", "def open(self):\n    expect(self.page).to_have_url('/')\n",
                    [2]),
}


def lines(rule: str, code: str) -> list[int]:
    path = "e2e/pages/orders_page.py" if rule == "page-assert" else "e2e/tests/test_orders.py"
    return [first for _, first, _, _ in _pyrules.check(code, path, {rule}, TICKET)]


def test_every_rule_has_samples():
    assert set(SAMPLES) == NAMES


@pytest.mark.parametrize("rule", sorted(SAMPLES))
def test_the_passing_sample_passes(rule):
    assert lines(rule, SAMPLES[rule][0]) == []


@pytest.mark.parametrize("rule", sorted(SAMPLES))
def test_the_failing_sample_fails_on_each_line(rule):
    assert lines(rule, SAMPLES[rule][1]) == SAMPLES[rule][2]


def test_a_message_never_repeats_the_secret():
    out = _pyrules.check('password = "hunter2hunter2"\n', "a.py", {"secret"}, TICKET)

    assert out and "hunter2" not in str(out)


def test_a_file_that_does_not_parse_is_a_finding():
    assert _pyrules.check("def (:\n", "a.py", NAMES, TICKET) == [("syntax", 1, 1, "the file does not parse")]


def test_both_languages_share_one_list_of_rule_names():
    names = [rule.name for rule in _testchecks.all_rules()]

    assert len(names) == len(set(names)) and NAMES <= set(names)
