"""The argument list of one headless ``claude`` run: a phase session the UI starts or resumes.

Adapted from jarvis-agent, ``engine/src/infrastructure/claude/run-args.ts`` at commit 741cd75,
Copyright (c) 2026 Ivan Lapa, MIT License (THIRD_PARTY_NOTICES.md).

The prompt is not an argument: the caller writes it to stdin as stream-JSON. There is deliberately no way to ask for
``--dangerously-skip-permissions``: a run gets an allowlist, so the agent cannot approve its own actions.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class RunSpec:
    """One run. Exactly one of ``session_id`` (start a session under this id) and ``resume`` (continue it)."""

    plugin_dir: str
    session_id: str = ""
    resume: str = ""
    model: str = ""
    max_turns: int | None = None
    max_budget_usd: float | None = None
    allowed_tools: tuple[str, ...] = ()
    disallowed_tools: tuple[str, ...] = ()
    mcp_config: str = ""
    permission_prompt_tool: str = ""

    def __post_init__(self) -> None:
        if bool(self.session_id) == bool(self.resume):
            raise ValueError("give exactly one of session_id and resume")
        # The gate and stop guards match on the session id, and a value starting with "-" would be read as a flag.
        uuid.UUID(self.session_id or self.resume)
        if not self.plugin_dir:
            raise ValueError("plugin_dir is required")
        for text in (self.plugin_dir, self.model, self.mcp_config, self.permission_prompt_tool,
                     *self.allowed_tools, *self.disallowed_tools):
            if text.startswith("-"):
                raise ValueError(f"a value must not start with '-': {text!r}")
        for limit in (self.max_turns, self.max_budget_usd):
            if limit is not None and limit <= 0:
                raise ValueError("limits must be positive")


def build_run_args(spec: RunSpec) -> list[str]:
    """The arguments after the ``claude`` executable."""
    args = ["-p", "--output-format", "stream-json", "--verbose", "--input-format", "stream-json"]
    args += ["--resume", spec.resume] if spec.resume else ["--session-id", spec.session_id]
    args += ["--plugin-dir", spec.plugin_dir]
    if spec.mcp_config:
        args += ["--mcp-config", spec.mcp_config]
    for flag, value in (("--model", spec.model),
                        ("--max-turns", spec.max_turns),
                        ("--max-budget-usd", spec.max_budget_usd),
                        ("--permission-prompt-tool", spec.permission_prompt_tool),
                        ("--allowedTools", ",".join(spec.allowed_tools)),
                        ("--disallowedTools", ",".join(spec.disallowed_tools))):
        if value:
            args += [flag, str(value)]
    return args
