"""A run described in words becomes the command's arguments, on the page only."""
import pytest

import _config
import _describe

LINK = "https://github.com/acme/blogs/pull/7"


@pytest.fixture
def cfg(tmp_path):
    (tmp_path / "quality-runner.toml").write_text(
        '[tracker]\nprefix = "KEY"\n[envs]\ndefault = "dev"\n'
        '[[envs.list]]\nname = "dev"\n[[envs.list]]\nname = "local"\n[[envs.list]]\nname = "prod"\n', encoding="utf-8")
    return _config.load(str(tmp_path / "quality-runner.toml"))


@pytest.mark.parametrize("line", [
    "KEY-4", "KEY-4 web", "KEY-4 web --env local", "Promo codes web", "KEY-4 web --env local --gates every-phase",
    f"{LINK} web",
])
def test_a_command_is_passed_on_as_it_is(cfg, line):
    assert _describe.command(cfg, line) == (line, "")


@pytest.mark.parametrize("line, arguments", [
    ("test KEY-4 on local in web", "KEY-4 web --env local"),
    (f"test KEY-4 on local in web, implementation is in {LINK}", "KEY-4 web --env local"),
    ("please verify KEY-4 in the local environment", "KEY-4 --env local"),
    (f"check {LINK} on local", f"{LINK} --env local"),
    ("KEY-4 web local", "KEY-4 web --env local"),
    ("test KEY-4 on web and mobile", "KEY-4 both"),
    ("test KEY-4 on local, not on prod", "KEY-4 --env local"),
    ("test KEY-4, the dev who wrote it is away so look closely", "KEY-4"),
    ("check the promo codes on local web", "'promo codes' web --env local"),
    ("test KEY-4 on local --gates every-phase", "KEY-4 --env local --gates every-phase"),
])
def test_a_description_gives_the_arguments(cfg, line, arguments):
    assert _describe.command(cfg, line)[0] == arguments


def test_the_words_are_kept_without_the_page_s_flags(cfg):
    assert _describe.command(cfg, "test KEY-4 on local --gates every-phase")[1] == "test KEY-4 on local"


def test_a_ticket_on_a_later_line_is_found(cfg):
    assert _describe.command(cfg, "test this on local", f"KEY-4, see {LINK}")[0] == "KEY-4 --env local"


@pytest.mark.parametrize("line, why", [
    ("test jira ticket on local in web implementation is in pr", "which ticket"),
    ("test KEY-4 on local and on prod", "two environments"),
    ("test KEY-4 and KEY-5 on local", "several tickets"),
])
def test_what_cannot_be_told_is_asked(cfg, line, why):
    with pytest.raises(_describe.Unclear, match=why):
        _describe.command(cfg, line)
