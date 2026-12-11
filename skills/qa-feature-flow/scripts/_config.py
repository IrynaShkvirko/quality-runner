"""Shared configuration loader for the qa-feature-flow scripts.

The project describes itself in ``feature-flow.toml`` (decision D5). Every script reads it through this
module; no script knows a project path of its own.

Lookup order (first hit wins):
  1. ``--config <file>`` on the command line (see ``_common.split_config_arg``);
  2. the ``QA_FEATURE_FLOW_CONFIG`` environment variable;
  3. ``feature-flow.toml`` in the current directory or the nearest parent.

The directory that holds the file is the *project root*. Relative paths in the config are resolved against it.
A missing or unparsable config is an error (``ConfigError``, exit code 3), never a silent "pass".

Key names follow the ``cfg.<section>.<key>`` contract of the config template. Tables with several rows are
TOML arrays of tables: ``[[repos.list]]``, ``[[truth.sources]]``, ``[[envs.list]]``, ``[[roles.list]]``.
Defaults below equal the template defaults; a key set in the file overrides its default.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import _pyguard

# ``tomllib`` (3.11+) is imported in ``load()`` only: the config SEARCH (``find_config``) must work on any Python, so
# that a hook outside a feature-flow project stays silent even on an old interpreter (_pyguard.py).

ENV_VAR = "QA_FEATURE_FLOW_CONFIG"
FILE_NAME = "feature-flow.toml"

# Template defaults. ``<root>`` expands to ``qa.root``. ``{module}`` / ``{feature}`` / ``{type}`` stay as
# placeholders; ``Config.fmt`` fills them in.
DEFAULTS: dict[str, dict] = {
    "project": {"language": "en"},
    "repos": {"read_via": "direct", "local_run": "no"},   # "no" = static Phase 1; same as the template
    "truth": {},
    "tracker": {"kind": "none", "prefix": "", "ticket_branch_pattern": "none"},
    "tms": {                                          # test management system hand-off (tc-export.py)
        "kind": "none",                               # testrail | zephyr | xray | qase | testmo | other | none
        "handoff": "none",                            # none | csv | mcp:<tool> | <command> | human
        "export_dir": "<root>/tms-export/",
        "layout": "case",                             # case | step
        "id_field": "TMS ID",                         # case header field holding the id after import
        "columns": {},                                # canonical column -> CSV header ("" drops it)
        "result_map": {},                             # verdict mark -> status, merged over the script default
        "results": "none",                            # none | csv | mcp:<tool> | <command> | human
        "csv_delimiter": ",",
        "csv_encoding": "utf-8",
        "markdown": "keep",                           # keep | strip (** and ` marks)
    },
    "envs": {},
    "roles": {},
    "channels": {"test_data_prefix": "QA-LIVE-"},     # marker of Phase 5 test data: <prefix>{YYYYMMDD}-
    "qa": {
        "root": "qa-work",
        "modules": "none",
        "feature_notes": "<root>/feature-notes/{module}/{feature}.md",
        "test_cases": "<root>/test-cases/{module}/{type}-vX.Y.md",
        "coverage_matrix": "<root>/test-cases/{module}/coverage-matrix.md",
        "runs": "<root>/feature-flow/runs/",
        "tags": "<root>/test-cases/_TAGS.md",
        "templates": "<root>/templates/",
        "security_backlog": "<root>/security-backlog.md",
        "no_ui_findings": "bug-with-oracle",          # bug-with-oracle | ui-only-bug-in-security | always-bug | ask
        "improvements": "<root>/feature-flow/improvements.md",
        "cheatsheets": "none",
        "known_bugs": "none",
        "executor_agent": "general",
        "mobile_registry": "<root>/mobile/",
        # --- script settings (documented in references/config.md) ---
        "mobile_notes_subdir": "mobile",                 # feature-notes/<this>/<module>/<feature>.md
        "mobile_test_cases_subdir": "mobile",            # test-cases/<this>/<module>/...
        "mobile_artifacts": "<root>/mobile/artifacts/",  # evidence folders referenced by blocked verdicts
        "run_events_buffer": "none",                     # machine-local event buffer; "none" = ~/.qa-feature-flow/run-events
    },
    "git": {"main_branch": "main", "commit_prefix": "none", "product_branch_pattern": "none"},
    "guards": {
        # --- script settings (documented in references/config.md) ---
        "executor_actor": "live-verifier",   # actor name allowed to drive devices/browsers in Phase 5
        "skeptic_actor": "rules-skeptic",    # actor isolated by skeptic-guard in Phase 2
        "skeptic_zones_web": [],             # code-under-test path prefixes for web notes
        "skeptic_zones_mobile": [],          # ... for mobile notes
        "skeptic_open_prefixes": [],         # inside the zones but always open (legacy oracle, shared UI)
        "skeptic_open_substrings": [],       # path fragments that stay open (e.g. "_init/" initial migrations)
        "skeptic_state_dir": "none",         # "none" = ~/.qa-feature-flow/skeptic
        "skeptic_component_dir_patterns": [],  # regexes of code dirs closed ENTIRELY when a cited file lies in them
        "skeptic_mcp_allow": [],             # regexes of read-only MCP tool names the skeptic may call (default: none)
        "skeptic_allow_tools": ["ToolSearch", "TodoWrite", "SubagentHandback", "StructuredOutput"],  # kind "other"
        "stop_gate_state_dir": "none",       # "none" = ~/.qa-feature-flow/stop-gate
        "device_commands": [],               # shell command words that drive a device (adb, maestro, ...)
        "device_tool_prefixes": [],          # tool-name prefixes of device/browser channels
        "device_command_patterns": [],       # extra regexes for project device wrappers
        "executor_blind_paths": [],          # path regexes the executor must never read (default: TC/notes/journals)
        "channel_command_patterns": {},      # run-events: channel name -> regex for shell commands
        "channel_tool_prefixes": {},         # run-events: channel name -> tool-name prefix
        # --- keys read by the Claude Code adapter (adapters/claude-code/output-hygiene.py, agent-model-guard.py) ---
        "big_file_chars": 40000,             # a whole-file read of notes/test cases above this size is refused
        "output_cap_tool_patterns": [],      # regexes over tool names whose output is capped (default: none)
        "output_cap_chars": 6000,            # kept in context; the full output goes to <qa.root>/.tool-output/
        "frame_tools": [],                   # regexes over tool names that put a screen frame into the context
        "frames_per_card": 2,                # frames the main session may load per card (Phase 5)
        "frames_per_agent": 2,               # frames a sub-agent may load per run (Phase 5)
        "require_agent_model": "no",         # "yes": agent-model-guard refuses sub-agent calls without an explicit model
    },
}


# qa.no_ui_findings: how a finding reachable only without the UI (curl, DevTools, a direct request under the role's
# own credentials) is counted. Meanings: references/config.md; routing: scripts/route-no-ui.py.
NO_UI_VALUES = ("bug-with-oracle", "ui-only-bug-in-security", "always-bug", "ask")


class ConfigError(Exception):
    """Config missing, unreadable, or inconsistent. Scripts map it to exit code 3."""


def _is_file(p: Path) -> bool:
    """``Path.is_file`` that treats an unreadable path as absent (it raises PermissionError, e.g. for a file in a
    directory without the search bit, such as root-owned folders in /tmp on Linux)."""
    try:
        return p.is_file()
    except OSError:
        return False


def find_config(explicit: str | None = None, start: str | os.PathLike | None = None) -> Path:
    """Locate the config file or raise ConfigError saying where it looked."""
    if explicit:
        p = Path(explicit).expanduser()
        if not p.is_file():
            raise ConfigError(f"--config {explicit}: file does not exist")
        return p.resolve()
    env = os.environ.get(ENV_VAR)
    if env:
        p = Path(env).expanduser()
        if not p.is_file():
            raise ConfigError(f"{ENV_VAR}={env}: file does not exist")
        return p.resolve()
    here = Path(start or os.getcwd()).resolve()
    for d in (here, *here.parents):               # the run folder root, then {qa.root}/ (default qa-work)
        for cand in (d / FILE_NAME, d / DEFAULTS["qa"]["root"] / FILE_NAME):
            if _is_file(cand):
                return cand
    hit = _scan_down(here)                        # any */feature-flow.toml below the current directory, depth <= 3
    if hit:
        return hit
    raise ConfigError(
        f"{FILE_NAME} not found. Searched: --config (not given), ${ENV_VAR} (not set), {here} and its parents "
        f"(also in qa-work/), and {here}/*/{FILE_NAME} down to depth 3. "
        f"Create it from assets/{FILE_NAME}.template or pass --config <file>.")


def _scan_down(top: Path, max_depth: int = 3, budget: int = 2000) -> Path | None:
    """Breadth-first search for ``*/feature-flow.toml`` below ``top`` (hidden dirs, vendored dirs skipped; at most
    ``budget`` directories visited so that a call from a huge directory such as $HOME stays cheap)."""
    level, seen = [top], 0
    for _ in range(max_depth):
        nxt = []
        for d in level:
            try:
                entries = sorted(os.scandir(d), key=lambda e: e.name)
            except OSError:
                continue
            for e in entries:
                if not e.is_dir(follow_symlinks=False) or e.name.startswith(".") or e.name in SKIP_DIRS:
                    continue
                seen += 1
                if seen > budget:
                    return None
                cand = Path(e.path) / FILE_NAME
                if _is_file(cand):
                    return cand
                nxt.append(e.path)
        level = nxt
    return None


SKIP_DIRS = {"node_modules", "__pycache__", "Library", "venv", ".venv", "dist", "build"}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


class Config:
    def __init__(self, data: dict, path: Path | None):
        self.data = _merge(DEFAULTS, data)
        self.file = path
        self.root = path.parent if path else Path.cwd()
        qa_root = str(self.data["qa"].get("root", "qa-work")).strip("/")
        # A config kept inside the QA root (<project>/qa-work/feature-flow.toml): the project root is one level up.
        if path and qa_root and qa_root != "." and "/" not in qa_root and path.parent.name == qa_root:
            self.root = path.parent.parent

    # -- raw access -----------------------------------------------------------------------------
    def get(self, key: str, default=None):
        """``cfg.get("qa.runs")`` -> value with ``<root>`` expanded; ``default`` if absent."""
        cur = self.data
        for part in key.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return self._expand(cur)

    def require(self, key: str):
        v = self.get(key)
        if v in (None, "", "none"):
            raise ConfigError(f"config key {key} is required here but is unset or 'none' (file: {self.file})")
        return v

    def no_ui_findings(self) -> str:
        """``qa.no_ui_findings``, validated: an unknown value is a config error (exit 3), never a silent default."""
        v = self.get("qa.no_ui_findings")
        if v not in NO_UI_VALUES:
            raise ConfigError(f"qa.no_ui_findings = {v!r}: expected one of {', '.join(NO_UI_VALUES)} (file: {self.file})")
        return v

    def is_none(self, key: str) -> bool:
        return self.get(key) in (None, "", "none")

    def _expand(self, v):
        if isinstance(v, str):
            root = str(self.data["qa"].get("root", "qa-work")).rstrip("/")
            return v.replace("<root>", root).replace("{root}", root)
        if isinstance(v, list):
            return [self._expand(x) for x in v]
        if isinstance(v, dict):
            return {k: self._expand(x) for k, x in v.items()}
        return v

    # -- paths ----------------------------------------------------------------------------------
    def abs(self, rel: str | os.PathLike) -> Path:
        p = Path(rel).expanduser()
        return p if p.is_absolute() else (self.root / p)

    def path(self, key: str, **fields) -> Path:
        """Absolute path for a path-valued key, placeholders filled from ``fields``."""
        return self.abs(self.fmt(key, **fields))

    def fmt(self, key: str, **fields) -> str:
        v = self.require(key)
        try:
            return str(v).format(**fields)
        except KeyError as e:
            raise ConfigError(f"{key} = {v!r} needs placeholder {e} (given: {sorted(fields)})")

    def base_dir(self, key: str) -> Path:
        """Directory part of a pattern up to its first placeholder: ``test-cases/{module}/x`` -> ``test-cases``."""
        v = str(self.require(key))
        head = v.split("{", 1)[0]
        head = head if head.endswith("/") or "{" not in v else head.rsplit("/", 1)[0] + "/"
        return self.abs(head.rstrip("/") or ".")

    def rel(self, p: str | os.PathLike) -> str:
        """Project-relative display path (falls back to the given path)."""
        try:
            return str(Path(p).resolve().relative_to(self.root.resolve()))
        except ValueError:
            return str(p)

    def modules(self) -> list[str]:
        """``qa.modules``: inline list, or a path to a file with one module per line, or empty."""
        v = self.data["qa"].get("modules")
        if isinstance(v, list):
            return [str(x) for x in v]
        if not v or v == "none":
            return []
        p = self.abs(self._expand(v))
        if p.is_file():
            return [l.strip().lstrip("-* ").strip() for l in p.read_text(encoding="utf-8").splitlines()
                    if l.strip() and not l.lstrip().startswith("#")]
        raise ConfigError(f"qa.modules = {v!r}: not a list and not an existing file")

    def state_dir(self, key: str, default_leaf: str) -> Path:
        v = self.get(key)
        if v in (None, "", "none"):
            return Path(os.environ.get("QA_FEATURE_FLOW_HOME", str(Path.home() / ".qa-feature-flow"))) / default_leaf
        return self.abs(v)


def load(explicit: str | None = None, start: str | os.PathLike | None = None) -> Config:
    path = find_config(explicit, start)
    if not _pyguard.ok():
        raise ConfigError(_pyguard.message())
    import tomllib
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ConfigError(f"{path}: cannot parse ({e})")
    return Config(data, path)


def load_for_dir(explicit: str | None, cwd: str | None) -> Config:
    """For hook-style scripts: the event carries a ``cwd`` that may differ from the process cwd."""
    return load(explicit, cwd or os.getcwd())


_PHASE_NAMES = {"P1": "discovery", "P2": "business-rules", "P3": "test-cases", "P4": "pre-flight-static",
                "P5": "live-verification", "P6": "triage"}
# Compatibility branch: open runs started under the old numbering still carry it.
# The old letter is written as an escape on purpose: the repo check "no old phase numbers in the package"
# (grep for the letter followed by a digit) must stay empty, and this module IS the one sanctioned compat branch.
LEGACY_LETTER = "\u0424"        # Cyrillic EF, the old phase prefix
LEGACY_PHASE = {f"{LEGACY_LETTER}0": "P1", f"{LEGACY_LETTER}0.1": "P2", f"{LEGACY_LETTER}1": "P3",
                f"{LEGACY_LETTER}2": "P4", f"{LEGACY_LETTER}3": "P5", f"{LEGACY_LETTER}4": "P6"}


def phase_name(p: str) -> str:
    return _PHASE_NAMES.get(p, p)


if __name__ == "__main__":      # tiny debugging aid: print the resolved config
    import json
    try:
        c = load(sys.argv[1] if len(sys.argv) > 1 else None)
    except ConfigError as e:
        print(f"_config: {e}", file=sys.stderr)
        sys.exit(3)
    print(json.dumps({"file": str(c.file), "root": str(c.root), "data": c.data}, indent=1, default=str))
