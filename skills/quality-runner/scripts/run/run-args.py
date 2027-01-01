#!/usr/bin/env python3
"""The arguments of the run command: what to test, on which platform, on which environment.

WHY. `/quality-runner {feature} [platform] [--env NAME] [--gates MODE]` is read the same way every time - by this script, not by the
model's reading of the line. A ticket URL becomes its key, an unknown environment is refused with the list of known
ones, and a later phase session that names a different environment than the run journal is stopped before it acts.

  run-args.py parse "ARGUMENTS" [--journal JOURNAL.md]
      ARGUMENTS: the text after the command, in any order -
        what     a ticket key (PROJ-123), a ticket URL (https://<site>/browse/PROJ-123, …?selectedIssue=PROJ-123,
                 …/issues/PROJ-123), a pull request (URL or owner/repo#n) or a feature / module name;
        platform web | mobile | both (optional; Phase 1 asks when missing);
        env      --env NAME, --env=NAME or env=NAME (optional; default `envs.default`).
        gates    --gates MODE, --gates=MODE or gates=MODE: where the run stops for the human (optional; default
                 `gates.mode`). `every-phase` - after every phase. `single-approval` - one approval after Define, then
                 only for writes, the final report and whatever needs the human (SKILL.md "Single approval").
      JSON: `feature` (pr-ref.py parse of the key or reference, plus `url` for a ticket URL), `platform`, `env`
      (`name`, `source` = argument | default | journal, `base_url`, `api_url`, `live_allowed`, `write_allowed`),
      `gates` (`mode` = the one the run uses, `source` = argument | config | journal),
      `command` (the arguments normalised, for the closing lines), `notes`.
      With --journal (a later phase session): the run's environment is the journal's `env:`; an --env that differs is
      a violation - the human decides whether the rest of the run moves. The journal's `gates:` holds the same way.
Exit codes: 0 parsed · 2 refused (unknown environment or gates mode, ticket URL of another tracker, env differs from the run's,
several references) · 3 config · 64 usage · 1 internal error.
"""
from __future__ import annotations

import re
import shlex
from urllib.parse import parse_qs, urlparse

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config
import _envs
import _journal
import _prref

GATE = "run-args"
PLATFORMS = ("web", "mobile", "both")
ENV_FLAG = re.compile(r"^(?:--env=|env=)(.+)$")
GATES_FLAG = re.compile(r"^(?:--gates=|gates=)(.+)$")
GATES = ("every-phase", "single-approval")
BEFORE = "every-phase"   # how a run whose journal has no `gates:` was started


def ticket_from_url(cfg, url: str, key_pattern) -> tuple[str | None, str | None]:
    """(ticket key, problem) for a tracker URL; (None, None) when it is not a ticket URL."""
    parsed = urlparse(url)
    keys = []
    for param in ("selectedIssue", "issueKey", "issue"):
        keys += parse_qs(parsed.query).get(param, [])
    match = re.search(r"/(?:browse|issues?|tickets?)/([^/?#]+)", parsed.path)
    if match:
        keys.append(match.group(1))
    keys = [param for param in keys if key_pattern.fullmatch(param)]
    if not keys:
        return None, None
    base = cfg.value("tracker.base_url")
    if base:
        want = (urlparse(base).hostname or "").lower()
        if want and (parsed.hostname or "").lower() != want:
            return keys[0], (f"the ticket URL is on {parsed.hostname}, the project's tracker is {want} "
                             f"(tracker.base_url) - a run reads only its own tracker")
    return keys[0], None


def stray_words(cfg, refs: list[str]) -> tuple[list[str], str | None]:
    """(references, problem) when words stand beside a URL, a pull request or a ticket key: most often an environment
    written without --env. A feature name of several words has no reference in it and stays as it is."""
    key_pattern = _prref.key_regex(cfg)
    found = [ref for ref in refs if re.match(r"^(?:https?://|[\w.-]+/[\w.-]+#\d+$)", ref) or key_pattern.fullmatch(ref)]
    words = [ref for ref in refs if ref not in found]
    if len(found) != 1 or not words:
        return refs, None
    names = _envs.env_names(cfg)
    env = next((name for word in words for name in names if word.lower() == name.lower()), None)
    if env:
        return found, f"`{env}` is an environment: write it as --env {env}"
    if not found[0].startswith("http"):
        return refs, None    # "PROJ-1 checkout" may be a feature name
    known = f" (this project has: {', '.join(names)})" if names else ""
    return found, f"unexpected `{' '.join(words)}` beside the URL: to choose an environment write --env NAME{known}"


def gates_mode(cfg, asked: str | None, journal: str | None) -> tuple[dict, list[str]]:
    """(the run's gates, problems): the argument, else what the run journal records, else `gates.mode`."""
    recorded = (_journal.header_field_of(journal, "gates") or BEFORE) if journal else None
    if asked:
        mode, source = asked, "argument"
    elif journal:
        mode, source = recorded, "journal"
    else:
        mode, source = str(cfg.get("gates.mode")), "config"
    gates = {"mode": mode, "source": source}
    if mode not in GATES:
        return gates, [f"unknown gates mode `{mode}` (known: {', '.join(GATES)})"]
    if journal and mode != recorded:
        return gates, [f"--gates {mode} differs from this run's `{recorded}` (run journal) - the gates are chosen when a "
                       "run starts"]
    return gates, []


def parse(cfg, raw: str, journal: str | None):
    try:
        toks = shlex.split(raw)
    except ValueError:
        toks = raw.split()
    probs, notes, refs, platform, env_arg, gates_arg = [], [], [], None, None, None
    i = 0
    while i < len(toks):
        token = toks[i]
        match = ENV_FLAG.match(token)
        if token == "--env":
            if i + 1 >= len(toks):
                raise _common.UsageError("--env needs a name")
            env_arg, i = toks[i + 1], i + 2
            continue
        if token == "--gates":
            if i + 1 >= len(toks):
                raise _common.UsageError(f"--gates needs a mode ({', '.join(GATES)})")
            gates_arg, i = toks[i + 1], i + 2
            continue
        if match:
            env_arg = match.group(1)
        elif found := GATES_FLAG.match(token):
            gates_arg = found.group(1)
        elif token.lower() in PLATFORMS:
            platform = token.lower()
        elif token.startswith("--"):
            raise _common.UsageError(f"unknown option {token} (known: --env NAME, --gates MODE)")
        else:
            refs.append(token)
        i += 1
    if not refs:
        raise _common.UsageError("no feature: give a ticket key, a ticket URL, a pull request or a feature name")
    refs, stray = stray_words(cfg, refs)
    if stray:
        probs.append(stray)
    if len(refs) > 1 and all(re.match(r"^(?:https?://|[\w.-]+/[\w.-]+#\d+$)", ref) or _prref.key_regex(cfg).fullmatch(ref)
                             for ref in refs):
        probs.append(f"several references given ({', '.join(refs)}) - one run tests one feature")
    key_pattern = _prref.key_regex(cfg)
    ref = refs[0] if len(refs) == 1 or probs else " ".join(refs)       # a multi-word feature name stays whole
    feature = None
    if re.match(r"^https?://", ref) and not _prref.PR_URL.match(ref):
        key, prob = ticket_from_url(cfg, ref, key_pattern)
        if key:
            feature = {"kind": "ticket", "ticket": key, "url": ref}
            if prob:
                probs.append(prob)
        else:
            probs.append(f"{ref}: neither a ticket URL nor a pull request URL (expected …/browse/KEY or …/pull/N)")
    if feature is None:
        feature = _prref.parse(cfg, ref)

    names = _envs.env_names(cfg)
    default = _envs.default_env(cfg)
    jenv = _journal.header_field_of(journal, "env") if journal else None
    if env_arg:
        name, source = env_arg, "argument"
    elif jenv:
        name, source = jenv, "journal"
    else:
        name, source = default, "default"
    if jenv and env_arg and env_arg != jenv:
        probs.append(f"--env {env_arg} differs from this run's environment `{jenv}` (run journal) - ask the human: move "
                     f"the rest of the run to {env_arg}, or continue on {jenv}")
    env = {"name": name or None, "source": source}
    if name and names and name not in names:
        probs.append(f"environment `{name}` is not in the config (envs.list: {', '.join(names)})")
    elif name:
        row = _envs.env_row(cfg, name) or {}
        env.update({field: row.get(field) for field in ("base_url", "api_url", "pr_base_url", "pr_api_url") if row.get(field)})
        env["live_allowed"] = str(row.get("live_allowed", "yes" if row else "unknown"))
        env["write_allowed"] = str(row.get("write_allowed", "yes" if row else "unknown"))
        if env["live_allowed"] == "no":
            notes.append(f"`{name}` has live_allowed = no: Phases 1-4 run as usual; Phase 5 acts there only with a "
                         "PROD-OVERRIDE block from the human (references/5-host-contract.md)")
        elif env["write_allowed"] == "no":
            notes.append(f"`{name}` has write_allowed = no: Phase 5 only observes there, no data is changed")
    else:
        notes.append("no environment: envs.default is not set and none was given - Phase 5 will ask")
    if source == "default" and name:
        notes.append(f"no --env given: the default environment `{name}` (envs.default)")
    gates, gates_probs = gates_mode(cfg, gates_arg, journal)
    probs += gates_probs
    what = feature.get("url") or {"pr": feature.get("ref"), "ticket": feature.get("ticket")}.get(feature["kind"]) \
        or feature.get("name")
    command = " ".join(part for part in (shlex.quote(str(what)) if " " in str(what) else str(what), platform or "",
                                   f"--env {name}" if name else "", f"--gates {gates['mode']}" if gates_arg else "") if part)
    return {"feature": feature, "platform": platform, "env": env, "gates": gates, "command": command, "notes": notes}, probs


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("run-args.py", __doc__, 'run-args.py parse "ARGUMENTS" [--journal JOURNAL.md]')
    parser.add_argument("mode", choices=["parse"])
    parser.add_argument("arguments", help="the text after the command, quoted as one argument")
    parser.add_argument("--journal", help="a later phase session: the run journal, whose env: is the run's environment")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    parsed, probs = parse(cfg, args.arguments, args.journal)
    for note in parsed["notes"]:
        _common.info(note)
    return _common.verdict(GATE, probs, **parsed)


if __name__ == "__main__":
    _common.run(main)
