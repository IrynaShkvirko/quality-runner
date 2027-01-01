"""Shared modules: _md, _paths, _envs, _events, _prref - one definition of each concept the scripts share."""
import os
from pathlib import Path

import _config
import _envs
import _events
import _journal
import _md
import _otel
import _paths
import _prref
import _usage
import _wording
import pytest
from factories.journal import row, write_rows
from helpers import load_module, script, write

MARKDOWN = "# T\n\n## Bugs\n\n| A | B |\n|---|:-:|\n| 1 | x |\n| 2 | y |\n\n## Other\n\ntext\n"
ENVS_AND_ROLES = ('\n[envs]\ndefault = "dev"\n[[envs.list]]\nname = "dev"\nbase_url = "https://Dev.Acme.test/x"\n'
                  '[[roles.list]]\nrole = "admin"\naccount = "$A_USER / $A_PASS"\n'
                  '[[roles.list]]\nrole = "author"\naccount = "$B_USER / $A_PASS"\n'
                  '[roles]\nsecrets_file = ".env.qa, none"\n')
ACCESSORS = ('\n[tracker]\nprefix = "{prefix}"\nbase_url = " https://acme.test "\nkind = "NONE"\n'
             'read = "human"\n[guards]\nratchet_since = "2026-12-01"\n'
             '[envs]\ndefault = "dev"\n[[envs.list]]\nname = "dev"\n'
             '[channels.web]\ntool = "chrome-mcp"\n')
PHASE_ROWS = [row("turn", "2026-12-12T09:00:00Z", "s", usage={"m": {"in": 1, "out": 1, "cw": 0, "cr": 0}}),
              row("commit", "2026-12-12T10:00:00Z", "s", sha="a", subject="P1: gate passed"),
              row("turn", "2026-12-12T11:00:00Z", "s", usage={"m": {"in": 2, "out": 2, "cw": 0, "cr": 0}})]


# --- _md -----------------------------------------------------------------------------------------------------

def test_sections_and_rows():
    assert set(_md.sections(MARKDOWN)) == {"Bugs", "Other"}
    assert _md.table_rows(_md.section(MARKDOWN, "Bugs")) == [["1", "x"], ["2", "y"]]
    assert _md.section(MARKDOWN, "Missing") == ""
    assert _md.table_rows("") == []


def test_cells_and_separator_rows():
    assert _md.cells("| a | b |") == ["a", "b"]
    assert not _md.is_row("|---|:-:|")


# --- _paths --------------------------------------------------------------------------------------------------

def test_home_override_and_mentions(tmp_path, monkeypatch):
    monkeypatch.setenv("QUALITY_RUNNER_HOME", str(tmp_path))

    assert _paths.tokens() == tmp_path / "tokens"
    assert _paths.mentions(f"cat {tmp_path}/tokens/x.json", _paths.tokens())
    assert not _paths.mentions("cat notes.md", _paths.tokens())


@pytest.mark.parametrize("command", ["cat ~/.quality-runner/quarantine/a.md", "cat $HOME/.quality-runner/quarantine/a.md"])
def test_home_spelled_with_tilde_or_variable_is_a_mention(command):
    assert _paths.mentions(command, Path(os.path.expanduser("~")) / ".quality-runner" / "quarantine")


def test_quarantine_from_config(config_for, tmp_path):
    cfg = config_for(f'\n[security]\nquarantine_dir = "{tmp_path}/qq"\n')

    assert _paths.quarantine(cfg) == tmp_path / "qq"


# --- _envs ---------------------------------------------------------------------------------------------------

def test_envs_roles_and_secrets(project):
    root = project(ENVS_AND_ROLES)
    write(root / ".env.qa", "A_USER=a@x\nexport A_PASS='p w'\nEMPTY=\n# C=1\n")
    cfg = _config.load(str(root / "quality-runner.toml"))

    assert (_envs.default_env(cfg), _envs.env_names(cfg)) == ("dev", ["dev"])
    assert _envs.env_row(cfg, "prod") is None
    assert _envs.role_vars(cfg, "author") == ["B_USER", "A_PASS"]
    assert _envs.role_vars(cfg, "ghost") is None
    assert _envs.all_role_vars(cfg) == ["A_USER", "A_PASS", "B_USER"]
    assert [path.name for path in _envs.secrets_files(cfg)] == [".env.qa"]
    assert _envs.declared(_envs.secrets_files(cfg)) == {"A_USER", "A_PASS"}
    assert _envs.read_secrets(cfg)["A_PASS"] == "p w"


# --- _events -------------------------------------------------------------------------------------------------

def test_one_phase_rule_for_every_reader():
    label = _events.phase_labeller(PHASE_ROWS)
    summary = _events.summarize(PHASE_ROWS)
    builder = _otel.Builder("r", "p", PHASE_ROWS, summary, label, "P2", _usage.Prices(None))

    assert [label(item["ts"]) for item in PHASE_ROWS] == ["P1", "P1", "after P1"]
    assert _events.phase_commits(PHASE_ROWS) == [("2026-12-12T10:00:00Z", "P1")]
    assert {phase: _usage.total(acc) for phase, acc in summary["usage"]["phases"].items()} == {"P1": 2, "after P1": 4}
    assert (builder.phase("2026-12-12T11:00:00Z"), builder.phase_label("after P1"), builder.phase_label("P1")) == ("P2", "P2", "P1")


@pytest.mark.parametrize(("label", "phase", "is_open"), [("after P1", "P2", True), ("-", "P1", True), ("P1", "P2", False)])
def test_is_open(label, phase, is_open):
    assert _events.is_open(label, phase) is is_open


def test_read_events_dedups_and_applies_a_replay(tmp_path):
    hook = row("prompt", "2026-12-12T09:00:00Z", "s", kind="human", text="hook")
    replay = row("prompt", "2026-12-12T09:00:00Z", "s", kind="human", text="replay", src="transcript",
                 replayed_at="2026-12-12T12:00:00Z")
    path = write_rows(tmp_path / "r.events.jsonl", [hook, hook, replay])

    assert [event["text"] for event in _events.read_events(str(path))] == ["replay"]
    assert _events.event_file(str(tmp_path / "r.md")) == str(path)


# --- _config accessors ---------------------------------------------------------------------------------------

def test_value_and_is_set(config_for):
    cfg = config_for(ACCESSORS)

    assert cfg.value("tracker.prefix") is None                          # a template placeholder
    assert cfg.value("tracker.base_url") == "https://acme.test"
    assert not cfg.is_set("tracker.kind")                               # none, any case
    assert cfg.is_set("tracker.read")
    assert not cfg.is_set("tracker.read", unset=("human",))
    assert cfg.value("tracker.missing", "x") == "x"


def test_date_floor_env_and_channels(config_for):
    cfg = config_for(ACCESSORS)

    assert (cfg.date_floor("guards.ratchet_since"), cfg.date_floor("guards.blocked_passport_since")) == ("2026-12-01", "0000-00-00")
    assert (cfg.default_env(), cfg.env_names(), cfg.env("dev")["name"]) == ("dev", ["dev"], "dev")
    assert cfg.channel_prefixes() == ["claude-in-chrome"]


# --- _wording, _journal, _prref ------------------------------------------------------------------------------

def test_wording_is_shared_with_the_gate_check():
    gate_check = load_module(script("check-gate-report.py"), "cgr")

    assert gate_check.FILE_LINE is _wording.FILE_LINE
    assert _wording.FILE_LINE.search("see src/app.py:12")


@pytest.mark.parametrize(("text", "value"), [("---\ndate: 2026-12-12\nenv: stage\n---\n", "stage"), ("# run\n", None)])
def test_header_field(text, value):
    assert _journal.header_field(text, "env") == value


def test_prref_is_importable(config_for):
    cfg = config_for('\n[tracker]\nprefix = "PROJ"\n')

    assert _prref.parse(cfg, "PROJ-7")["kind"] == "ticket"
    assert _prref.tickets(cfg, ["fix PROJ-7 and PROJ-7, PROJ-9"]) == ["PROJ-7", "PROJ-9"]

