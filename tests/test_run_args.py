"""run-args.py: the run command's arguments - ticket URL, platform, environment with its default."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from helpers import make_project, run_script, write  # noqa: E402

SCRIPT = "run-args.py"
CFG = '''
[tracker]
kind = "jira"
prefix = "PROJ"
base_url = "https://acme.atlassian.net"

[envs]
default = "dev"

[[envs.list]]
name = "dev"
base_url = "https://dev.acme.test"
api_url = "https://dev.acme.test/api"
live_allowed = "yes"
write_allowed = "yes"

[[envs.list]]
name = "stage"
base_url = "https://stage.acme.test"
live_allowed = "yes"
write_allowed = "no"

[[envs.list]]
name = "prod"
base_url = "https://acme.test"
live_allowed = "no"
write_allowed = "no"
'''


class RunArgs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make_project(self.tmp.name, CFG)

    def parse(self, args, *extra):
        code, out, err = run_script(SCRIPT, ["parse", *extra, "--", args], cwd=self.root)
        return code, (json.loads(out) if out.strip() else {}), err

    def test_ticket_url_and_default_env(self):
        code, parsed, err = self.parse("https://acme.atlassian.net/browse/PROJ-123")
        self.assertEqual(code, 0, err)
        self.assertEqual(parsed["feature"], {"kind": "ticket", "ticket": "PROJ-123", "url": "https://acme.atlassian.net/browse/PROJ-123"})
        self.assertEqual((parsed["env"]["name"], parsed["env"]["source"], parsed["env"]["base_url"]), ("dev", "default", "https://dev.acme.test"))
        self.assertIn("default environment `dev`", err)
        self.assertEqual(parsed["command"], "https://acme.atlassian.net/browse/PROJ-123 --env dev")

    def test_url_forms_env_forms_and_order(self):
        for args in ("https://acme.atlassian.net/jira/software/projects/PROJ/boards/1?selectedIssue=PROJ-7 web --env stage",
                     "--env=stage https://acme.atlassian.net/browse/PROJ-7 web",
                     "web env=stage https://acme.atlassian.net/issues/PROJ-7"):
            code, parsed, err = self.parse(args)
            self.assertEqual(code, 0, (args, err))
            self.assertEqual((parsed["feature"]["ticket"], parsed["platform"], parsed["env"]["name"], parsed["env"]["source"]),
                             ("PROJ-7", "web", "stage", "argument"), args)
        self.assertIn("write_allowed = no", err)

    def test_ticket_key_pr_and_name_still_work(self):
        self.assertEqual(self.parse("PROJ-12 mobile")[1]["feature"], {"kind": "ticket", "ticket": "PROJ-12"})
        self.assertEqual(self.parse("https://github.com/acme/orders/pull/412")[1]["feature"]["ref"], "acme/orders#412")
        parsed = self.parse("order rename both")[1]
        self.assertEqual((parsed["feature"], parsed["platform"]), ({"kind": "name", "name": "order rename"}, "both"))

    def test_refusals(self):
        code, parsed, err = self.parse("PROJ-1 --env qa")
        self.assertEqual(code, 2)
        self.assertIn("environment `qa` is not in the config (envs.list: dev, stage, prod)", err)
        code, parsed, err = self.parse("https://other.atlassian.net/browse/PROJ-1")
        self.assertEqual(code, 2)
        self.assertIn("other.atlassian.net", err)
        code, parsed, err = self.parse("https://acme.atlassian.net/wiki/spaces/X")
        self.assertEqual(code, 2)
        self.assertIn("neither a ticket URL nor a pull request URL", err)
        code, parsed, err = self.parse("PROJ-1 --env prod")
        self.assertEqual(code, 0)                       # allowed for Phases 1-4; Phase 5 needs PROD-OVERRIDE
        self.assertIn("PROD-OVERRIDE", err)
        self.assertEqual(run_script(SCRIPT, ["parse", "--", "PROJ-1 --colour red"], cwd=self.root)[0], 64)

    def test_later_session_takes_the_journal_env(self):
        journal = write(self.root / "qa-work/quality-runner/runs/r.md", "---\ndate: 2026-12-12\nenv: stage\n---\n# run\n")
        code, parsed, err = self.parse("PROJ-1", "--journal", str(journal))
        self.assertEqual((code, parsed["env"]["name"], parsed["env"]["source"]), (0, "stage", "journal"))
        code, parsed, err = self.parse("PROJ-1 --env dev", "--journal", str(journal))
        self.assertEqual(code, 2)
        self.assertIn("differs from this run's environment `stage`", err)


if __name__ == "__main__":
    unittest.main()
