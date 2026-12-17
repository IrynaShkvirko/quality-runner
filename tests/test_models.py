"""models.py: sub-agent models per role and the recommended model per phase."""
import json
import tempfile
import unittest

from helpers import make_project, run_script

SCRIPT = "models.py"


class Models(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def run_it(self, extra, *args):
        root = make_project(tempfile.mkdtemp(dir=self.tmp.name), extra)
        code, out, err = run_script(SCRIPT, list(args), cwd=root)
        return code, (json.loads(out) if out.strip() else {}), err

    def test_defaults(self):
        code, result, err = self.run_it("", "resolve", "static-verifier")
        self.assertEqual((code, result["model"], result["tier"], result["effort"]), (0, "opus", "strong", None), err)
        self.assertEqual(self.run_it("", "resolve", "live-verifier")[1]["model"], "sonnet")
        self.assertEqual(self.run_it("", "phase", "P2")[1]["model"], "opus")
        self.assertEqual(self.run_it("", "phase", "P3")[1]["model"], None)

    def test_project_overrides_effort_and_unknown_role(self):
        extra = '\n[models]\nstrong = "fable"\n\n[models.roles]\ncode-mapper = "haiku"\n\n[models.effort]\nstatic-verifier = "medium"\n'
        result = self.run_it(extra, "resolve", "static-verifier")[1]
        self.assertEqual((result["model"], result["effort"]), ("fable", "medium"))
        self.assertEqual(self.run_it(extra, "resolve", "code-mapper")[1], {"role": "code-mapper", "model": "haiku", "tier": None, "effort": None})
        self.assertEqual(self.run_it(extra, "resolve", "rules-skeptic")[1]["model"], "fable")   # other roles keep their default
        self.assertEqual(self.run_it("", "resolve", "nobody")[0], 3)
        self.assertEqual(self.run_it("", "phase", "P9")[0], 64)

    def test_list(self):
        code, result, _ = self.run_it("", "list")
        self.assertEqual(code, 0)
        self.assertEqual(sorted(item["role"] for item in result["roles"]),
                         ["code-mapper", "context-collector", "live-verifier", "rules-skeptic", "static-verifier"])


if __name__ == "__main__":
    unittest.main()
