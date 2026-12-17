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
        keys = {f"{section}.{key}" for section, table in _config.DEFAULTS.items() for key in table}
        for path in glob.glob(str(SCRIPTS / "*" / "*.py")):
            text = open(path, encoding="utf-8").read()
            keys |= set(re.findall(r'"((?:' + SECTIONS + r')\.[a-z_.]+)"', text))
        doc = (SKILL / "references" / "config.md").read_text(encoding="utf-8")
        keys = {key for key in keys if not key.endswith(".py")}         # a script's own name (models.py) is not a key
        self.assertEqual(sorted(key for key in keys if f"`{key}`" not in doc), [])

    def test_local_run_default_matches_template(self):
        sys.path.insert(0, str(LIB))
        import _config
        template = tomllib.loads((SKILL / "assets" / "quality-runner.toml.template").read_text(encoding="utf-8"))
        self.assertEqual(template["repos"]["local_run"], _config.DEFAULTS["repos"]["local_run"])


if __name__ == "__main__":
    unittest.main()
