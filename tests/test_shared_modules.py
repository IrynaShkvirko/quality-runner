"""Shared modules: _md, _paths, _envs, _events, _prref - one definition of each concept the scripts share."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from helpers import LIB, make_project, script, write  # noqa: E402

sys.path.insert(0, str(LIB))
import _config  # noqa: E402
import _envs  # noqa: E402
import _events  # noqa: E402
import _journal  # noqa: E402
import _md  # noqa: E402
import _otel  # noqa: E402
import _paths  # noqa: E402
import _prref  # noqa: E402
import _usage  # noqa: E402


class Markdown(unittest.TestCase):
    TEXT = "# T\n\n## Bugs\n\n| A | B |\n|---|:-:|\n| 1 | x |\n| 2 | y |\n\n## Other\n\ntext\n"

    def test_sections_and_rows(self):
        self.assertEqual(set(_md.sections(self.TEXT)), {"Bugs", "Other"})
        self.assertEqual(_md.table_rows(_md.section(self.TEXT, "Bugs")), [["1", "x"], ["2", "y"]])
        self.assertEqual(_md.section(self.TEXT, "Missing"), "")
        self.assertEqual(_md.table_rows(""), [])


class Paths(unittest.TestCase):
    def test_home_override_and_mentions(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.environ.get("QUALITY_RUNNER_HOME")
            os.environ["QUALITY_RUNNER_HOME"] = d
            try:
                self.assertEqual(_paths.tokens(), Path(d) / "tokens")
                self.assertTrue(_paths.mentions(f"cat {d}/tokens/x.json", _paths.tokens()))
                self.assertFalse(_paths.mentions("cat notes.md", _paths.tokens()))
            finally:
                if old is None:
                    os.environ.pop("QUALITY_RUNNER_HOME")
                else:
                    os.environ["QUALITY_RUNNER_HOME"] = old
        q = Path(os.path.expanduser("~")) / ".quality-runner" / "quarantine"
        self.assertTrue(_paths.mentions("cat ~/.quality-runner/quarantine/a.md", q))
        self.assertTrue(_paths.mentions("cat $HOME/.quality-runner/quarantine/a.md", q))

    def test_quarantine_from_config(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_project(d, f'\n[security]\nquarantine_dir = "{d}/qq"\n')
            self.assertEqual(_paths.quarantine(_config.load(str(root / "quality-runner.toml"))), Path(d) / "qq")


class Envs(unittest.TestCase):
    def test_envs_roles_and_secrets(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_project(d, '\n[envs]\ndefault = "dev"\n[[envs.list]]\nname = "dev"\nbase_url = "https://Dev.Acme.test/x"\n'
                                   '[[roles.list]]\nrole = "admin"\naccount = "$A_USER / $A_PASS"\n'
                                   '[[roles.list]]\nrole = "author"\naccount = "$B_USER / $A_PASS"\n'
                                   '[roles]\nsecrets_file = ".env.qa, none"\n')
            write(root / ".env.qa", "A_USER=a@x\nexport A_PASS='p w'\nEMPTY=\n# C=1\n")
            cfg = _config.load(str(root / "quality-runner.toml"))
            self.assertEqual((_envs.default_env(cfg), _envs.env_names(cfg)), ("dev", ["dev"]))
            self.assertIsNone(_envs.env_row(cfg, "prod"))
            self.assertEqual(_envs.role_vars(cfg, "author"), ["B_USER", "A_PASS"])
            self.assertIsNone(_envs.role_vars(cfg, "ghost"))
            self.assertEqual(_envs.all_role_vars(cfg), ["A_USER", "A_PASS", "B_USER"])
            self.assertEqual([p.name for p in _envs.secrets_files(cfg)], [".env.qa"])
            self.assertEqual(_envs.declared(_envs.secrets_files(cfg)), {"A_USER", "A_PASS"})
            self.assertEqual(_envs.read_secrets(cfg)["A_PASS"], "p w")


class Events(unittest.TestCase):
    ROWS = [
        {"ts": "2026-12-12T09:00:00Z", "sid": "s", "ev": "turn", "usage": {"m": {"in": 1, "out": 1, "cw": 0, "cr": 0}}},
        {"ts": "2026-12-12T10:00:00Z", "sid": "s", "ev": "commit", "sha": "a", "subject": "P1: gate passed"},
        {"ts": "2026-12-12T11:00:00Z", "sid": "s", "ev": "turn", "usage": {"m": {"in": 2, "out": 2, "cw": 0, "cr": 0}}},
    ]

    def test_one_phase_rule_for_every_reader(self):
        lab = _events.phase_labeller(self.ROWS)
        self.assertEqual([lab(r["ts"]) for r in self.ROWS], ["P1", "P1", "after P1"])
        self.assertEqual(_events.phase_commits(self.ROWS), [("2026-12-12T10:00:00Z", "P1")])
        self.assertTrue(_events.is_open("after P1", "P2") and _events.is_open("-", "P1") and not _events.is_open("P1", "P2"))
        S = _events.summarize(self.ROWS)
        self.assertEqual({k: _usage.total(v) for k, v in S["usage"]["phases"].items()}, {"P1": 2, "after P1": 4})
        b = _otel.Builder("r", "p", self.ROWS, S, lab, "P2", _usage.Prices(None))
        self.assertEqual((b.phase("2026-12-12T11:00:00Z"), b.phase_label("after P1"), b.phase_label("P1")), ("P2", "P2", "P1"))

    def test_read_events_dedups_and_applies_a_replay(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.events.jsonl"
            hook = {"ts": "2026-12-12T09:00:00Z", "sid": "s", "ev": "prompt", "kind": "human", "text": "hook"}
            replay = {"ts": "2026-12-12T09:00:00Z", "sid": "s", "ev": "prompt", "kind": "human", "text": "replay",
                      "src": "transcript", "replayed_at": "2026-12-12T12:00:00Z"}
            p.write_text("\n".join(json.dumps(x) for x in (hook, hook, replay)) + "\n")
            self.assertEqual([e["text"] for e in _events.read_events(str(p))], ["replay"])
            self.assertEqual(_events.event_file(str(Path(d) / "r.md")), str(p))


class ConfigAccessors(unittest.TestCase):
    def test_value_is_set_date_floor_and_env(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_project(d, '\n[tracker]\nprefix = "{prefix}"\nbase_url = " https://acme.test "\nkind = "NONE"\n'
                                   'read = "human"\n[guards]\nratchet_since = "2026-12-01"\n'
                                   '[envs]\ndefault = "dev"\n[[envs.list]]\nname = "dev"\n'
                                   '[channels.web]\ntool = "chrome-mcp"\n')
            cfg = _config.load(str(root / "quality-runner.toml"))
            self.assertIsNone(cfg.value("tracker.prefix"))                       # a template placeholder
            self.assertEqual(cfg.value("tracker.base_url"), "https://acme.test")
            self.assertFalse(cfg.is_set("tracker.kind"))                         # none, any case
            self.assertTrue(cfg.is_set("tracker.read"))
            self.assertFalse(cfg.is_set("tracker.read", unset=("human",)))
            self.assertEqual(cfg.value("tracker.missing", "x"), "x")
            self.assertEqual((cfg.date_floor("guards.ratchet_since"), cfg.date_floor("guards.blocked_passport_since")),
                             ("2026-12-01", "0000-00-00"))
            self.assertEqual((cfg.default_env(), cfg.env_names(), cfg.env("dev")["name"]), ("dev", ["dev"], "dev"))
            self.assertEqual(cfg.channel_prefixes(), ["claude-in-chrome"])


class Wording(unittest.TestCase):
    def test_shared_with_the_gate_check(self):
        import importlib.util
        import _wording
        spec = importlib.util.spec_from_file_location("cgr", script("check-gate-report.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertIs(m.FILE_LINE, _wording.FILE_LINE)
        self.assertTrue(_wording.FILE_LINE.search("see src/app.py:12"))
        self.assertEqual(_md.cells("| a | b |"), ["a", "b"])
        self.assertFalse(_md.is_row("|---|:-:|"))


class JournalAndPrRef(unittest.TestCase):
    def test_header_field(self):
        self.assertEqual(_journal.header_field("---\ndate: 2026-12-12\nenv: stage\n---\n", "env"), "stage")
        self.assertIsNone(_journal.header_field("# run\n", "env"))

    def test_prref_is_importable(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = _config.load(str(make_project(d, '\n[tracker]\nprefix = "PROJ"\n') / "quality-runner.toml"))
            self.assertEqual(_prref.parse(cfg, "PROJ-7")["kind"], "ticket")
            self.assertEqual(_prref.tickets(cfg, ["fix PROJ-7 and PROJ-7, PROJ-9"]), ["PROJ-7", "PROJ-9"])


if __name__ == "__main__":
    unittest.main()
