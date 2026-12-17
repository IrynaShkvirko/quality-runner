"""pr-ref.py: classify the run argument and find ticket keys in PR text."""
import json
import subprocess
import tempfile
import unittest

from helpers import make_project, run_script

SCRIPT = "pr-ref.py"


class PrRef(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def project(self, extra=""):
        return make_project(self.tmp.name, extra)

    def parse(self, root, arg):
        code, out, err = run_script(SCRIPT, ["parse", arg], cwd=root)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_pr_url_short_form_ticket_and_name(self):
        root = self.project('\n[tracker]\nprefix = "PROJ"\n')
        result = self.parse(root, "https://github.com/acme/orders-api/pull/412/files")
        self.assertEqual((result["kind"], result["ref"], result["number"], result["fallback_feature"]),
                         ("pr", "acme/orders-api#412", 412, "orders-api-pr412"))
        self.assertEqual(self.parse(root, "acme/orders-api#7")["ref"], "acme/orders-api#7")
        self.assertEqual(self.parse(root, "PROJ-12"), {"kind": "ticket", "ticket": "PROJ-12"})
        self.assertEqual(self.parse(root, "order-rename")["kind"], "name")

    def test_local_repo_matched_by_git_remote(self):
        root = self.project('\n[[repos.list]]\nname = "api"\npath = "./api"\nrole = "backend"\n'
                            '\n[[repos.list]]\nname = "web"\npath = "./web"\nrole = "frontend"\n')
        for name, url in (("api", "git@github.com:acme/orders-api.git"), ("web", "https://github.com/acme/orders-web")):
            (root / name).mkdir()
            subprocess.run(["git", "-C", str(root / name), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(root / name), "remote", "add", "origin", url], check=True)
        self.assertEqual(self.parse(root, "https://github.com/acme/orders-api/pull/3")["local_repos"], ["api"])
        self.assertEqual(self.parse(root, "acme/other#3")["local_repos"], [])

    def test_ticket_keys_from_branch_title_body(self):
        root = self.project('\n[tracker]\nprefix = "PROJ"\n')
        code, out, err = run_script(SCRIPT, ["ticket", "--text", "feature/PROJ-12-rename", "--text",
                                        "PROJ-12: rename an order (see also PROJ-9, ABC-1)"], cwd=root)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["tickets"], ["PROJ-12", "PROJ-9"])

    def test_branch_pattern_wins_and_none_found_is_an_answer(self):
        root = self.project('\n[tracker]\nprefix = "PROJ"\nticket_branch_pattern = "DEMO-[0-9]+"\n')
        code, out, _ = run_script(SCRIPT, ["ticket", "--text", "DEMO-12 and PROJ-3"], cwd=root)
        self.assertEqual(json.loads(out)["tickets"], ["DEMO-12"])
        code, out, err = run_script(SCRIPT, ["ticket", "--text", "fix typo"], cwd=root)
        self.assertEqual((code, json.loads(out)["tickets"]), (0, []))
        self.assertIn("ask the human", err)

    def test_generic_key_without_tracker_config_and_usage(self):
        root = self.project()
        code, out, _ = run_script(SCRIPT, ["ticket", "--text", "Fixes ORD-77 in the list"], cwd=root)
        self.assertEqual(json.loads(out)["tickets"], ["ORD-77"])
        self.assertEqual(run_script(SCRIPT, ["ticket"], cwd=root)[0], 64)
        self.assertEqual(run_script(SCRIPT, ["parse"], cwd=root)[0], 64)


if __name__ == "__main__":
    unittest.main()
