"""Every config key the scripts read is documented in references/config.md (the same check as config.md's
"Contract check" snippet), and the template and `_config.DEFAULTS` agree on `repos.local_run`."""
import glob
import re
import sys
import tomllib
import unittest

from helpers import LIB, SCRIPTS

SKILL = SCRIPTS.parent
SECTIONS = "project|repos|truth|tracker|tms|context|reports|models|envs|roles|channels|qa|git|guards"


class ConfigContract(unittest.TestCase):
    def test_every_key_the_scripts_read_is_documented(self):
        sys.path.insert(0, str(LIB))
        import _config
        keys = {f"{s}.{k}" for s, t in _config.DEFAULTS.items() for k in t}
        for f in glob.glob(str(SCRIPTS / "*" / "*.py")):
            text = open(f, encoding="utf-8").read()
            keys |= set(re.findall(r'"((?:' + SECTIONS + r')\.[a-z_.]+)"', text))
        doc = (SKILL / "references" / "config.md").read_text(encoding="utf-8")
        keys = {k for k in keys if not k.endswith(".py")}         # a script's own name (models.py) is not a key
        self.assertEqual(sorted(k for k in keys if f"`{k}`" not in doc), [])

    def test_local_run_default_matches_template(self):
        sys.path.insert(0, str(LIB))
        import _config
        t = tomllib.loads((SKILL / "assets" / "quality-runner.toml.template").read_text(encoding="utf-8"))
        self.assertEqual(t["repos"]["local_run"], _config.DEFAULTS["repos"]["local_run"])


if __name__ == "__main__":
    unittest.main()
