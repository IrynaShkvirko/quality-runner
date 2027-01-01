"""Every config key the scripts read is documented in references/config.md (the same check as config.md's
"Contract check" snippet), and the template and `_config.DEFAULTS` agree on `repos.local_run`."""
import re
import tomllib

import _config
from helpers import SCRIPTS

SKILL = SCRIPTS.parent
SECTIONS = "project|repos|truth|tracker|tms|context|reports|models|envs|roles|channels|qa|git|guards|automation"


def keys_the_scripts_read() -> set[str]:
    keys = {f"{section}.{key}" for section, table in _config.DEFAULTS.items() for key in table}
    for path in sorted(SCRIPTS.glob("*/*.py")):
        keys |= set(re.findall(r'"((?:' + SECTIONS + r')\.[a-z_.]+)"', path.read_text(encoding="utf-8")))
    return {key for key in keys if not key.endswith(".py")}         # a script's own name (models.py) is not a key


def test_every_key_the_scripts_read_is_documented():
    doc = (SKILL / "references" / "config.md").read_text(encoding="utf-8")

    assert sorted(key for key in keys_the_scripts_read() if f"`{key}`" not in doc) == []


def test_local_run_default_matches_template():
    template = tomllib.loads((SKILL / "assets" / "quality-runner.toml.template").read_text(encoding="utf-8"))

    assert template["repos"]["local_run"] == _config.DEFAULTS["repos"]["local_run"]
