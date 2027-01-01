"""Shared configuration loader for the quality-runner scripts.

The project describes itself in ``quality-runner.toml`` (decision D5). Every script reads it through this
module; no script knows a project path of its own.

Lookup order (first hit wins):
  1. ``--config <file>`` on the command line (see ``_common.split_config_arg``);
  2. the ``QUALITY_RUNNER_CONFIG`` environment variable;
  3. ``quality-runner.toml`` in the current directory or the nearest parent.

The directory that holds the file is the *project root*. Relative paths in the config are resolved against it.
A missing or unparsable config is an error (``ConfigError``, exit code 3), never a silent "pass".

Key names follow the ``cfg.<section>.<key>`` contract of the config template. Tables with several rows are
TOML arrays of tables: ``[[repos.list]]``, ``[[truth.sources]]``, ``[[envs.list]]``, ``[[roles.list]]``.
Defaults below equal the template defaults; a key set in the file overrides its default.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import _pyguard

# ``tomllib`` (3.11+) is imported in ``load()`` only: the config SEARCH (``find_config``) must work on any Python, so
# that a hook outside a quality-runner project stays silent even on an old interpreter (_pyguard.py).

ENV_VAR = "QUALITY_RUNNER_CONFIG"
FILE_NAME = "quality-runner.toml"
# COMPAT: the name before the rename from qa-feature-flow. Still found (after FILE_NAME) so existing projects keep
# their gates on; rename the file to FILE_NAME. Drop this once no project uses the old name.
LEGACY_FILE_NAME = "feature-flow.toml"
FILE_NAMES = (FILE_NAME, LEGACY_FILE_NAME)

# Template defaults. ``<root>`` expands to ``qa.root``. ``{module}`` / ``{feature}`` / ``{type}`` stay as
# placeholders; ``Config.fmt`` fills them in.
DEFAULTS: dict[str, dict] = {
    "gates": {"mode": "single-approval"},    # where a run stops for the human: run-args.py
    "project": {"language": "en"},
    "repos": {"read_via": "direct", "local_run": "no"},   # "no" = static Phase 1; same as the template
    "truth": {},
    "tracker": {
        "kind": "none", "prefix": "", "ticket_branch_pattern": "none",
        "base_url": "none",                           # e.g. https://acme.atlassian.net - a ticket URL on another host is refused
        # --- Phase 6 writes (check-writes.py) ---
        "project": "none",                            # Jira project key for search and create; none = tracker.prefix
        "issue_type": "Bug",
        "dedup_window": "-180d",                      # JQL relative date for the duplicate search; none = all time
        "dedup_statuses": "all",                      # all | open
        "dedup_max_results": 10,                      # results per query
        "dedup_open": 3,                              # candidates read in full per finding
        "link_type": "relates to",                    # link from a new bug to the feature ticket; none = no link
        "priority_map": {},                           # severity -> tracker priority name; {} = priority not set
        "bug_fields": [],                             # extra fields on a new bug: rows name, id, value
        "summary_comment": "yes",                     # yes = offer the run summary as a comment on the ticket (after OK)
        "write_log": "<root>/writes/{feature}.md",
    },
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
    "context": {                                      # Phase 1 Step 0: the context file (check-context.py)
        "file": "<root>/context/{feature}.md",
        "store": "excerpt",                           # excerpt | full | links
        "excerpt_chars": 1500,                        # per item, when store = excerpt
        "link_depth": 1,                              # 0 = the ticket only; 1 = its links read, theirs only listed
        "max_items": 60,
        "secret_env": [],                             # names of env vars that hold tokens (values never printed)
        "jira": {
            "read": "tracker",                        # tracker (= tracker.read) | mcp:<server> | <command> | human | none
            "probe": "atlassianUserInfo",             # a harmless "who am I" call
            "fields": [                               # setting this list replaces the default rows
                {"name": "Description", "id": "description", "kind": "text", "use": "rules"},
                {"name": "Comments", "id": "comment", "kind": "list", "use": "rules"},
            ],
        },
        "github": {
            "read": "none",                           # mcp:<server> | <command> | human | none
            "probe": "get_me",
            "repos": [],                              # owner/repo to search for the ticket's PRs
            "parts": ["description", "comments", "reviews", "review_comments", "commits", "files", "diff"],
        },
        "figma": {
            "read": "none",                           # mcp:<server> | human | none
            "probe": "whoami",
            "max_frames": 10,                         # design links read per run (Figma rate limits are per plan)
        },
    },
    "reports": {                                      # Phase 6 closure: the shareable run report (run-report.py)
        "dir": "<root>/reports/",
        "key": "{project}/{module}/{feature}/{run}",  # also the object key in a central store
        "publish": [],                                # [[reports.publish]] rows: name, kind = command, command
    },
    "models": {                                       # sub-agent models per role (models.py, agent-model-guard.py)
        "fast": "sonnet",                             # the tiers the package's measurements were made with
        "strong": "opus",
        "roles": {                                    # role -> fast | strong | inherit | a model alias or id
            "context-collector": "fast",
            "code-mapper": "fast",
            "rules-skeptic": "strong",
            "static-verifier": "strong",
            "live-verifier": "fast",
            "work-reviewer": "strong",
            "test-writer": "strong",
            "test-reviewer": "strong",
        },
        "effort": {},                                 # role -> low | medium | high | …; {} = the session's effort
        "phases": {"P2": "strong", "P6": "strong"},   # recommended main-session model per phase
    },
    "security": {                                     # prompt injection and egress (check-injection.py, security-guard.py)
        "file": "<root>/context/{feature}.security.md",   # quarantine decisions and code suspects (no quarantined text)
        "cards_dir": "<root>/cards/{feature}/",       # Phase 5 executor observation files, scanned before reading
        "injection_allow": [],                        # phrases that are NOT an injection in this project (case-blind)
        "quarantine_dir": "~/.quality-runner/quarantine",   # outside the repository; no role may read it
        "egress_allow": [],                           # extra hosts (`*.example.com` allowed); config hosts are added
        "command_allow": [],                          # regexes of shell commands the dangerous-command check lets pass
        "risky_paths": [                              # changed files that run code at build/install/CI time
            "package.json", "Makefile", "Dockerfile", "docker-compose*.yml", ".github/workflows/*", "*.sh",
            "setup.py", "pyproject.toml", "conftest.py", "*.gradle", "pom.xml", ".npmrc", ".husky/*",
            ".pre-commit-config.yaml", "requirements*.txt", "Gemfile", "Rakefile", "*.ps1", "*.bat",
        ],
        "role_tools": {                               # sub-agent role -> what it may use (security-guard.py)
            "context-collector": ["read", "search", "write:context", "mcp-read", "shell:scripts"],
            "code-mapper": ["read", "search", "write:qa", "shell"],
            "rules-skeptic": ["read", "search", "write:qa"],
            "static-verifier": ["read", "search", "write:qa", "shell"],
            "live-verifier": ["read", "write:qa", "shell", "device", "mcp-read"],
            "work-reviewer": ["read", "search"],
            "test-writer": ["read", "search", "write:tests", "shell"],
            "test-reviewer": ["read", "search"],
        },
    },
    "observability": {                                # QA traces and metrics over OTLP (run-events.py otel, _otel.py)
        "enabled": "no",                              # yes: export at every gate and at closure
        "endpoint": "http://localhost:4318",          # OTLP/HTTP base URL (the local Grafana stack: observability/)
        "headers_env": "",                            # env var with `k=v,k2=v2` headers for a hosted backend
        "service_name": "quality-runner",
        "timeout_s": 5,
    },
    "pricing": {                                      # tokens -> API-equivalent cost (_usage.py, run-events.py usage)
        "currency": "USD",
        "as_of": "",                                  # date the prices were copied (YYYY-MM-DD)
        "source": "",                                 # where they were copied from (a URL)
        "stale_days": 90,                             # the gate line flags prices older than this
        "models": {},                                 # model -> {input, output, cache_write, cache_read} per 1M tokens
        "budget_per_phase": 0,                        # API-equivalent cost; 0 = no budget
        "budget_per_run": 0,
        "budget_warn_at": 0.8,                        # share of a budget that turns the gate line into a warning
        "budget_action": "warn",                      # warn | ask (over budget: the gate asks whether to go on)
    },
    "automation": {                                   # generated tests (_automation.py, automation-target.py)
        "repo": "product",                            # product | a name from repos.list | a path
        "folder": "auto",                             # auto | a folder inside that repository
        "language": "auto",                           # auto | typescript | python
        "repeat": 3,                                  # times a new test must pass in a row
        "pause_seconds": 0,                           # between test runs, for an app that limits requests
        "max_attempts": 5,                            # failed attempts per test file before the run stops and asks
        "branch_pattern": "qa/{feature}-tests",
        "map": "<root>/automation/{feature}.md",      # plan and case-to-test map (check-automation-map.py)
        "extra_rules": [],                            # optional rules of check-test-rules.py to turn on
        "rules_off": [],                              # rules of check-test-rules.py to turn off
        "locators": "<root>/locators/{feature}/{screen}.md",   # explored locators per screen (check-locators.py)
    },
    "envs": {},
    "roles": {},
    "channels": {"test_data_prefix": "QA-LIVE-",      # marker of Phase 5 test data: <prefix>{YYYYMMDD}-
                 "api": {"login_path": "none",         # api-call.py: POST target of the login (relative to api_url)
                         "login_body": '{"email": "{user}", "password": "{password}"}',
                         "token_path": "token"}},      # dot path of the token in the login response
    "qa": {
        "root": "qa-work",
        "modules": "none",
        "feature_notes": "<root>/feature-notes/{module}/{feature}.md",
        "test_cases": "<root>/test-cases/{module}/{type}-vX.Y.md",
        "test_plans": "<root>/test-plans/{module}/{feature}.md",
        "coverage_matrix": "<root>/test-cases/{module}/coverage-matrix.md",
        "runs": "<root>/quality-runner/runs/",
        "tags": "<root>/test-cases/_TAGS.md",
        "templates": "<root>/templates/",
        "security_backlog": "<root>/security-backlog.md",
        "no_ui_findings": "bug-with-oracle",          # bug-with-oracle | ui-only-bug-in-security | always-bug | ask
        "improvements": "<root>/quality-runner/improvements.md",
        "knowledge": "<root>/knowledge/",               # invariants.md + permissions.md saved from Phase 2 answers
        "cheatsheets": "none",
        "known_bugs": "none",
        "executor_agent": "general",
        "mobile_registry": "<root>/mobile/",
        # --- script settings (documented in references/config.md) ---
        "mobile_notes_subdir": "mobile",                 # feature-notes/<this>/<module>/<feature>.md
        "mobile_test_cases_subdir": "mobile",            # test-cases/<this>/<module>/...
        "mobile_artifacts": "<root>/mobile/artifacts/",  # evidence folders referenced by blocked verdicts
        "run_events_buffer": "none",                     # machine-local event buffer; "none" = ~/.quality-runner/run-events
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
        "skeptic_state_dir": "none",         # "none" = ~/.quality-runner/skeptic
        "skeptic_component_dir_patterns": [],  # regexes of code dirs closed ENTIRELY when a cited file lies in them
        "skeptic_mcp_allow": [],             # regexes of read-only MCP tool names the skeptic may call (default: none)
        "skeptic_allow_tools": ["ToolSearch", "TodoWrite", "SubagentHandback", "StructuredOutput"],  # kind "other"
        "stop_gate_state_dir": "none",       # "none" = ~/.quality-runner/stop-gate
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
        "require_agent_model": "no",
        "context_budget": 150000,            # main-session context (tokens) above which a Phase 5 batch closes and the gate line warns         # "yes": agent-model-guard refuses sub-agent calls without an explicit model
    },
}


# Browser / device channel tools -> the MCP tool-name prefix their tools carry (`mcp__<prefix>__…`). A value not listed
# here falls back to the part before the first `-` (`foo-mcp` -> `foo`); `channels.<web|mobile>.tool_prefix` overrides.
CHANNEL_TOOL_PREFIXES = {
    "playwright-mcp": "playwright", "playwright": "playwright",
    "chrome-mcp": "claude-in-chrome", "claude-in-chrome": "claude-in-chrome",
    "chrome-devtools-mcp": "chrome-devtools", "chrome-devtools": "chrome-devtools",
    "builtin-browser": "Claude_Browser", "claude-browser": "Claude_Browser",
    "maestro-mcp": "maestro", "mobile-mcp": "mobile-mcp", "appium-mcp": "appium",
}
NON_TOOL_VALUES = {"none", "human", "manual", "ui-login", "ui-flow", "curl", "mcp", ""}


def channel_tool_prefixes(cfg: "Config") -> list[str]:
    """Tool-name prefixes of the browser and device channels: `guards.device_tool_prefixes` plus, per channel, its
    `tool_prefix` when set, else the known prefix of `tool`, else `tool` up to the first `-`."""
    out = [str(prefix) for prefix in (cfg.get("guards.device_tool_prefixes") or [])]
    for channel in ("web", "mobile"):
        explicit = cfg.value(f"channels.{channel}.tool_prefix")
        tool = str(cfg.get(f"channels.{channel}.tool") or "").strip().lower()
        if explicit:
            out.append(explicit)
        elif tool and tool not in NON_TOOL_VALUES:
            out.append(CHANNEL_TOOL_PREFIXES.get(tool, tool.split("-")[0]))
    seen = []
    for prefix in out:
        if prefix and prefix not in seen:
            seen.append(prefix)
    return seen


# qa.no_ui_findings: how a finding reachable only without the UI (curl, DevTools, a direct request under the role's
# own credentials) is counted. Meanings: references/config.md; routing: scripts/cases/route-no-ui.py.
NO_UI_VALUES = ("bug-with-oracle", "ui-only-bug-in-security", "always-bug", "ask")


class ConfigError(Exception):
    """Config missing, unreadable, or inconsistent. Scripts map it to exit code 3."""


def _is_file(path: Path) -> bool:
    """``Path.is_file`` that treats an unreadable path as absent (it raises PermissionError, e.g. for a file in a
    directory without the search bit, such as root-owned folders in /tmp on Linux)."""
    try:
        return path.is_file()
    except OSError:
        return False


def find_config(explicit: str | None = None, start: str | os.PathLike | None = None) -> Path:
    """Locate the config file or raise ConfigError saying where it looked."""
    if explicit:
        candidate = Path(explicit).expanduser()
        if not candidate.is_file():
            raise ConfigError(f"--config {explicit}: file does not exist")
        return candidate.resolve()
    env = os.environ.get(ENV_VAR)
    if env:
        candidate = Path(env).expanduser()
        if not candidate.is_file():
            raise ConfigError(f"{ENV_VAR}={env}: file does not exist")
        return candidate.resolve()
    here = Path(start or os.getcwd()).resolve()
    for folder in (here, *here.parents):               # the run folder root, then {qa.root}/ (default qa-work)
        for name in FILE_NAMES:
            for cand in (folder / name, folder / DEFAULTS["qa"]["root"] / name):
                if _is_file(cand):
                    return cand
    hit = _scan_down(here)                        # any */quality-runner.toml below the current directory, depth <= 3
    if hit:
        return hit
    raise ConfigError(
        f"{FILE_NAME} not found. Searched: --config (not given), ${ENV_VAR} (not set), {here} and its parents "
        f"(also in qa-work/), and {here}/*/{FILE_NAME} down to depth 3. "
        f"Create it from assets/{FILE_NAME}.template or pass --config <file>.")


def _scan_down(top: Path, max_depth: int = 3, budget: int = 2000) -> Path | None:
    """Breadth-first search for ``*/quality-runner.toml`` below ``top`` (hidden dirs, vendored dirs skipped; at most
    ``budget`` directories visited so that a call from a huge directory such as $HOME stays cheap)."""
    level, seen = [top], 0
    for _ in range(max_depth):
        nxt = []
        for folder in level:
            try:
                entries = sorted(os.scandir(folder), key=lambda entry: entry.name)
            except OSError:
                continue
            for entry in entries:
                if not entry.is_dir(follow_symlinks=False) or entry.name.startswith(".") or entry.name in SKIP_DIRS:
                    continue
                seen += 1
                if seen > budget:
                    return None
                for name in FILE_NAMES:
                    cand = Path(entry.path) / name
                    if _is_file(cand):
                        return cand
                nxt.append(entry.path)
        level = nxt
    return None


SKIP_DIRS = {"node_modules", "__pycache__", "Library", "venv", ".venv", "dist", "build"}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for key, value in over.items():
        out[key] = _merge(out[key], value) if isinstance(value, dict) and isinstance(out.get(key), dict) else value
    return out


class Config:
    def __init__(self, data: dict, path: Path | None):
        self.data = _merge(DEFAULTS, data)
        self.file = path
        self.root = path.parent if path else Path.cwd()
        qa_root = str(self.data["qa"].get("root", "qa-work")).strip("/")
        # A config kept inside the QA root (<project>/qa-work/quality-runner.toml): the project root is one level up.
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
        value = self.get(key)
        if value in (None, "", "none"):
            raise ConfigError(f"config key {key} is required here but is unset or 'none' (file: {self.file})")
        return value

    def no_ui_findings(self) -> str:
        """``qa.no_ui_findings``, validated: an unknown value is a config error (exit 3), never a silent default."""
        value = self.get("qa.no_ui_findings")
        if value not in NO_UI_VALUES:
            raise ConfigError(f"qa.no_ui_findings = {value!r}: expected one of {', '.join(NO_UI_VALUES)} (file: {self.file})")
        return value

    def is_none(self, key: str) -> bool:
        return self.get(key) in (None, "", "none")

    # -- typed accessors: "is it set?" and the shapes several scripts need, defined once -----------------
    UNSET = ("", "none")

    def value(self, key: str, default=None, unset: tuple[str, ...] = ()):
        """The key's value, or `default` when it is unset: missing, empty, `none` (any case), a template placeholder
        `{…}`, or one of `unset` (e.g. ("human",) where a person stands in). Strings come back stripped."""
        raw = self.get(key)
        if raw is None:
            return default
        if isinstance(raw, str):
            text = raw.strip()
            if text.lower() in self.UNSET or text.lower() in unset or (text.startswith("{") and text.endswith("}")):
                return default
            return text
        return raw

    def is_set(self, key: str, unset: tuple[str, ...] = ()) -> bool:
        return self.value(key, unset=unset) is not None

    def date_floor(self, key: str) -> str:
        """A YYYY-MM-DD threshold (`guards.ratchet_since`, …); unset -> 0000-00-00, i.e. applies to everything."""
        return str(self.value(key) or "0000-00-00")

    def env(self, name: str) -> dict | None:
        import _envs
        return _envs.env_row(self, name)

    def env_names(self) -> list[str]:
        import _envs
        return _envs.env_names(self)

    def default_env(self) -> str:
        import _envs
        return _envs.default_env(self)

    def channel_prefixes(self) -> list[str]:
        return channel_tool_prefixes(self)

    def _expand(self, value):
        if isinstance(value, str):
            root = str(self.data["qa"].get("root", "qa-work")).rstrip("/")
            return value.replace("<root>", root).replace("{root}", root)
        if isinstance(value, list):
            return [self._expand(item) for item in value]
        if isinstance(value, dict):
            return {key: self._expand(item) for key, item in value.items()}
        return value

    # -- paths ----------------------------------------------------------------------------------
    def abs(self, rel: str | os.PathLike) -> Path:
        path = Path(rel).expanduser()
        return path if path.is_absolute() else (self.root / path)

    def path(self, key: str, **fields) -> Path:
        """Absolute path for a path-valued key, placeholders filled from ``fields``."""
        return self.abs(self.fmt(key, **fields))

    def fmt(self, key: str, **fields) -> str:
        template = self.require(key)
        try:
            return str(template).format(**fields)
        except KeyError as error:
            raise ConfigError(f"{key} = {template!r} needs placeholder {error} (given: {sorted(fields)})") from error

    def base_dir(self, key: str) -> Path:
        """Directory part of a pattern up to its first placeholder: ``test-cases/{module}/x`` -> ``test-cases``."""
        folder = str(self.require(key))
        head = folder.split("{", 1)[0]
        head = head if head.endswith("/") or "{" not in folder else head.rsplit("/", 1)[0] + "/"
        return self.abs(head.rstrip("/") or ".")

    def rel(self, path: str | os.PathLike) -> str:
        """Project-relative display path (falls back to the given path)."""
        try:
            return str(Path(path).resolve().relative_to(self.root.resolve()))
        except ValueError:
            return str(path)

    def modules(self) -> list[str]:
        """``qa.modules``: inline list, or a path to a file with one module per line, or empty."""
        setting = self.data["qa"].get("modules")
        if isinstance(setting, list):
            return [str(module) for module in setting]
        if not setting or setting == "none":
            return []
        list_file = self.abs(self._expand(setting))
        if list_file.is_file():
            return [line.strip().lstrip("-* ").strip() for line in list_file.read_text(encoding="utf-8").splitlines()
                    if line.strip() and not line.lstrip().startswith("#")]
        raise ConfigError(f"qa.modules = {setting!r}: not a list and not an existing file")

    def state_dir(self, key: str, default_leaf: str) -> Path:
        folder = self.get(key)
        if folder in (None, "", "none"):
            import _paths
            return _paths.state(default_leaf)
        return self.abs(folder)


def load(explicit: str | None = None, start: str | os.PathLike | None = None) -> Config:
    path = find_config(explicit, start)
    if not _pyguard.ok():
        raise ConfigError(_pyguard.message())
    import tomllib
    try:
        with open(path, "rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"{path}: cannot parse ({error})") from error
    return Config(data, path)


def load_for_dir(explicit: str | None, cwd: str | None) -> Config:
    """For hook-style scripts: the event carries a ``cwd`` that may differ from the process cwd."""
    return load(explicit, cwd or os.getcwd())


_PHASE_NAMES = {"P1": "discovery", "P2": "business-rules", "P3": "test-cases", "P4": "pre-flight-static",
                "P5": "live-verification", "P6": "triage"}


def phase_name(phase: str) -> str:
    return _PHASE_NAMES.get(phase, phase)


if __name__ == "__main__":      # tiny debugging aid: print the resolved config
    import json
    try:
        config = load(sys.argv[1] if len(sys.argv) > 1 else None)
    except ConfigError as error:
        print(f"_config: {error}", file=sys.stderr)
        sys.exit(3)
    print(json.dumps({"file": str(config.file), "root": str(config.root), "data": config.data}, indent=1, default=str))
