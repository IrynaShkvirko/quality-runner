"""Publish targets for the shareable report (`[[reports.publish]]`) - one class per `kind`.

A target kind is a Publisher subclass registered in KINDS: it validates its table (`check`) and publishes the built
files (`publish`). `command` (run a configured command, no shell) is the only kind today; a new kind (e.g. a native
S3 upload) is a new class plus a KINDS entry, with docs in references/config.md and a test - run-report.py does not
change.

  target(cfg, name) -> Publisher        raises ConfigError for an unknown name or kind
  Publisher.publish(files, fill, dry) -> {"target", "command"?, "url"?, "dry_run"?}
"""
from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path

import _common
import _config

URL = re.compile(r"^(https?|s3)://\S+$")


class Publisher:
    kind = ""

    def __init__(self, name: str, table: dict):
        self.name, self.table = name, table

    def check(self) -> None:
        """Raise ConfigError if the target's table is unusable."""

    def publish(self, files: dict[str, Path], fill: dict[str, str], dry: bool) -> dict:
        raise NotImplementedError


class CommandPublisher(Publisher):
    """`command`: split like a shell line, run without a shell, `{md}` `{json}` `{key}` `{feature}` filled in; the
    last URL it prints (https:// or s3://) is the report's link."""
    kind = "command"

    def argv(self, fill: dict[str, str]) -> list[str]:
        try:
            argv = [x.format(**fill) for x in shlex.split(str(self.table.get("command") or ""))]
        except KeyError as e:
            raise _config.ConfigError(f"reports.publish {self.name!r}: unknown placeholder {e}") from e
        if not argv:
            raise _config.ConfigError(f"reports.publish {self.name!r}: empty command")
        return argv

    def check(self) -> None:
        self.argv({"md": "", "json": "", "key": "", "feature": ""})

    def publish(self, files, fill, dry):
        argv = self.argv(fill)
        if dry:
            return {"target": self.name, "command": argv, "dry_run": True}
        p = subprocess.run(argv, capture_output=True, text=True, timeout=300)
        if p.returncode != 0:
            raise _common.InputError(f"publish {self.name!r} failed (exit {p.returncode}): {p.stderr.strip()[-300:]}")
        urls = [ln.strip() for ln in p.stdout.splitlines() if URL.match(ln.strip())]
        return {"target": self.name, "command": argv[:1], "url": urls[-1] if urls else None}


KINDS: dict[str, type[Publisher]] = {c.kind: c for c in (CommandPublisher,)}


def target(cfg, name: str) -> Publisher:
    tables = [t for t in (cfg.get("reports.publish") or []) if isinstance(t, dict)]
    t = next((x for x in tables if str(x.get("name")) == name), None)
    if t is None:
        raise _config.ConfigError(f"no [[reports.publish]] target named {name!r} (known: "
                                  f"{', '.join(str(x.get('name')) for x in tables) or 'none'})")
    kind = str(t.get("kind") or "command")
    if kind not in KINDS:
        raise _config.ConfigError(f"reports.publish {name!r}: kind {kind!r} is not supported "
                                  f"(known: {', '.join(KINDS)})")
    pub = KINDS[kind](name, t)
    pub.check()
    return pub
