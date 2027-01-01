"""run-args.py: the run command's arguments - ticket URL, platform, environment with its default."""
import pytest
from factories.qa_files import RUNS, front_matter
from helpers import run_json, run_script, write

SCRIPT = "run-args.py"
TICKET_URL = "https://acme.atlassian.net/browse/PROJ-123"


def parse(root, args: str, *extra):
    return run_json(SCRIPT, ["parse", *extra, "--", args], cwd=root)


def test_ticket_url_and_default_env(envs_project):
    code, parsed, err = parse(envs_project, TICKET_URL)

    assert code == 0, err
    assert parsed["feature"] == {"kind": "ticket", "ticket": "PROJ-123", "url": TICKET_URL}
    assert (parsed["env"]["name"], parsed["env"]["source"], parsed["env"]["base_url"]) == ("dev", "default", "https://dev.acme.test")
    assert "default environment `dev`" in err
    assert parsed["command"] == f"{TICKET_URL} --env dev"


@pytest.mark.parametrize("args", [
    "https://acme.atlassian.net/jira/software/projects/PROJ/boards/1?selectedIssue=PROJ-7 web --env stage",
    "--env=stage https://acme.atlassian.net/browse/PROJ-7 web",
    "web env=stage https://acme.atlassian.net/issues/PROJ-7",
], ids=["board-url-env-last", "env-equals-first", "bare-env-word"])
def test_url_forms_env_forms_and_order(envs_project, args):
    code, parsed, err = parse(envs_project, args)

    assert code == 0, err
    assert (parsed["feature"]["ticket"], parsed["platform"], parsed["env"]["name"], parsed["env"]["source"]) == \
        ("PROJ-7", "web", "stage", "argument")
    assert "write_allowed = no" in err


@pytest.mark.parametrize(("args", "expected"), [
    ("PROJ-12 mobile", {"feature": {"kind": "ticket", "ticket": "PROJ-12"}}),
    ("order rename both", {"feature": {"kind": "name", "name": "order rename"}, "platform": "both"}),
], ids=["ticket-key", "name"])
def test_ticket_key_and_name_still_work(envs_project, args, expected):
    parsed = parse(envs_project, args)[1]

    assert {key: parsed[key] for key in expected} == expected


def test_pr_url_still_works(envs_project):
    assert parse(envs_project, "https://github.com/acme/orders/pull/412")[1]["feature"]["ref"] == "acme/orders#412"


@pytest.mark.parametrize(("args", "message"), [
    ("PROJ-1 --env qa", "environment `qa` is not in the config (envs.list: dev, stage, prod)"),
    ("https://other.atlassian.net/browse/PROJ-1", "other.atlassian.net"),
    ("https://acme.atlassian.net/wiki/spaces/X", "neither a ticket URL nor a pull request URL"),
    (f"{TICKET_URL} web stage", "`stage` is an environment: write it as --env stage"),
    ("PROJ-1 env Prod", "`prod` is an environment: write it as --env prod"),
    (f"{TICKET_URL} web local", "unexpected `local` beside the URL: to choose an environment write --env NAME "
                                "(this project has: dev, stage, prod)"),
], ids=["unknown-env", "other-tracker-host", "not-a-ticket-url", "env-without-flag", "key-and-env", "unknown-word"])
def test_refusals(envs_project, args, message):
    code, _, err = parse(envs_project, args)

    assert code == 2
    assert message in err
    assert ("neither a ticket URL" in err) == ("neither a ticket URL" in message)    # the URL is not blamed for it


def test_prod_is_allowed_with_a_warning(envs_project):
    code, _, err = parse(envs_project, "PROJ-1 --env prod")

    assert code == 0                            # allowed for Phases 1-4; Phase 5 needs PROD-OVERRIDE
    assert "PROD-OVERRIDE" in err


def test_unknown_option_is_a_usage_error(envs_project):
    assert run_script(SCRIPT, ["parse", "--", "PROJ-1 --colour red"], cwd=envs_project)[0] == 64


def test_later_session_takes_the_journal_env(envs_project):
    journal = write(envs_project / RUNS / "r.md", front_matter(date="2026-12-12", env="stage") + "# run\n")
    code, parsed, _ = parse(envs_project, "PROJ-1", "--journal", str(journal))
    mismatch_code, _, err = parse(envs_project, "PROJ-1 --env dev", "--journal", str(journal))

    assert (code, parsed["env"]["name"], parsed["env"]["source"]) == (0, "stage", "journal")
    assert mismatch_code == 2
    assert "differs from this run's environment `stage`" in err


def test_a_run_asks_once_by_default(envs_project):
    code, parsed, err = parse(envs_project, "PROJ-1")

    assert code == 0, err
    assert parsed["gates"] == {"mode": "single-approval", "source": "config"} and "--gates" not in parsed["command"]


@pytest.mark.parametrize("args", ["PROJ-1 --gates every-phase", "gates=every-phase PROJ-1"])
def test_a_run_stops_after_every_phase(envs_project, args):
    code, parsed, err = parse(envs_project, args)

    assert code == 0, err
    assert parsed["gates"]["mode"] == "every-phase" and parsed["feature"]["ticket"] == "PROJ-1"
    assert ("--gates every-phase" in parsed["command"]) is ("gates" in args)


def test_single_approval_is_kept_for_later_sessions(envs_project, tmp_path):
    code, parsed, err = parse(envs_project, "PROJ-1 --gates=single-approval")

    assert code == 0, err
    assert parsed["gates"] == {"mode": "single-approval", "source": "argument"}
    assert parsed["command"].endswith("--gates single-approval")

    journal = write(tmp_path / "run.md", front_matter(env="dev", gates="single-approval"))
    later = parse(envs_project, "PROJ-1", "--journal", str(journal))[1]
    assert later["gates"] == {"mode": "single-approval", "source": "journal"}


def test_the_gates_do_not_change_during_a_run(envs_project, tmp_path):
    journal = write(tmp_path / "run.md", front_matter(env="dev"))    # no `gates:`: it stopped after every phase

    code, _, err = parse(envs_project, "PROJ-1 --gates single-approval", "--journal", str(journal))

    assert code == 2 and "the gates are chosen when a run starts" in err


def test_an_unknown_gates_mode_is_refused(envs_project):
    code, _, err = parse(envs_project, "PROJ-1 --gates never")

    assert code == 2
    assert "unknown gates mode `never` (known: every-phase, single-approval)" in err
