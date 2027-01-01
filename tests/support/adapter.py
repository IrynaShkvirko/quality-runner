"""Running the Claude Code adapter's commands (adapters/claude-code/*.py) the way Claude Code runs them."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

from helpers import ADAPTER, run_python

log = logging.getLogger("qr.tests.adapter")
TRANSCRIPT = ADAPTER / "transcript.py"
MODEL_GUARD = ADAPTER / "agent-model-guard.py"
NORMALIZE = ADAPTER / "normalize.py"


def transcript(args: list[str], cwd, env: dict | None = None) -> tuple[int, str, str]:
    return run_python(TRANSCRIPT, args, cwd=cwd, env=env)


def json_lines(text: str) -> list[dict]:
    return [json.loads(line) for line in text.splitlines() if line.strip()]


class ModelGuardHome:
    """agent-model-guard.py with its own HOME (user agents), plugin root (plugin agents) and project (project agents).
    `run(payload)` -> (code, out, err); `denies(payload)` -> True when the guard answered deny."""

    def __init__(self, root: Path, home: Path, plugin: Path):
        self.root, self.home, self.plugin = root, home, plugin

    def run(self, payload: dict | None = None, root: Path | None = None, args=("hook",), env: dict | None = None,
            raw: str | None = None) -> tuple[int, str, str]:
        root = root or self.root
        stdin = raw if raw is not None else json.dumps({"cwd": str(root), **(payload or {})})
        proc_env = dict(os.environ, HOME=str(self.home), CLAUDE_PLUGIN_ROOT=str(self.plugin), CLAUDE_PROJECT_DIR=str(root))
        proc_env.pop("QUALITY_RUNNER_CONFIG", None)
        proc_env.update(env or {})
        completed = subprocess.run([sys.executable, str(MODEL_GUARD), *args], input=stdin, capture_output=True, text=True,
                                   cwd=str(root), env=proc_env)
        log.info("agent-model-guard %s -> exit %s %s", " ".join(args), completed.returncode,
                 "deny" if '"deny"' in completed.stdout else "")
        return completed.returncode, completed.stdout, completed.stderr

    def denies(self, payload: dict, **kwargs) -> bool:
        code, out, err = self.run(payload, **kwargs)
        if code != 0:
            raise RuntimeError(f"agent-model-guard exited {code}: {err}")
        return '"deny"' in out


OUTPUT_HYGIENE = ADAPTER / "output-hygiene.py"


def output_hygiene(mode: str, payload, cwd, env: dict | None = None) -> tuple[int, str, str]:
    """output-hygiene.py <mode> with a hook payload (a dict, or raw text) on stdin."""
    proc_env = dict(os.environ)
    proc_env.pop("QUALITY_RUNNER_CONFIG", None)
    proc_env.update(env or {})
    stdin = payload if isinstance(payload, str) else json.dumps(payload)
    completed = subprocess.run([sys.executable, str(OUTPUT_HYGIENE), mode], input=stdin, capture_output=True, text=True,
                               cwd=str(cwd), env=proc_env)
    log.info("output-hygiene %s -> exit %s", mode, completed.returncode)
    return completed.returncode, completed.stdout, completed.stderr


class HygieneProject:
    """output-hygiene.py in a project with large case and note files (800 lines each), a small case file, a capped
    `tracker` tool pattern and a frame tool `mcp__device__screenshot`."""

    BIG_CASES = "qa-work/test-cases/orders/big.md"
    NOTE = "qa-work/feature-notes/orders/note.md"
    SESSION = "sess-hyg-1"

    def __init__(self, root: Path, state: Path, big: str):
        self.root, self.big = root, big
        self.env = {"QA_HYGIENE_STATE": str(state)}
        self.journal = root / "qa-work/quality-runner/runs/2026-10-26-demo-web.md"

    def payload(self, tool: str, tool_input: dict, agent: str | None = None, session_id: str | None = None,
                agent_id: str | None = None) -> dict:
        payload = {"session_id": session_id or self.SESSION, "cwd": str(self.root), "tool_name": tool, "tool_input": tool_input}
        if agent:
            payload["agent_type"], payload["agent_id"] = agent, agent_id or "a1"
        return payload

    def run(self, mode: str, payload):
        return output_hygiene(mode, payload, self.root, self.env)

    def pre(self, tool: str, tool_input: dict, **who) -> str:
        """'allow' or 'deny' for one tool call."""
        code, out, err = self.run("pre", self.payload(tool, tool_input, **who))
        if code != 0:
            raise RuntimeError(f"output-hygiene pre exited {code}: {err}")
        return "deny" if '"deny"' in out else "allow"

    def deny_reason(self, tool: str, tool_input: dict) -> str:
        return json.loads(self.run("pre", self.payload(tool, tool_input))[1])["hookSpecificOutput"]["permissionDecisionReason"]

    def post(self, tool: str, response):
        """The replaced tool output, or None when the hook leaves it as it is."""
        code, out, err = self.run("post", {"session_id": self.SESSION, "cwd": str(self.root), "tool_name": tool,
                                           "tool_response": response})
        if code != 0:
            raise RuntimeError(f"output-hygiene post exited {code}: {err}")
        return json.loads(out)["hookSpecificOutput"]["updatedToolOutput"] if out.strip() else None


def normalize_cli(args: list[str], payload, cwd, env: dict | None = None) -> tuple[int, str, str]:
    """normalize.py <args> with a hook payload (a dict, or raw text) on stdin, as Claude Code runs it."""
    proc_env = dict(os.environ)
    for key in ("QUALITY_RUNNER_CONFIG", "CLAUDE_PLUGIN_ROOT"):
        proc_env.pop(key, None)
    proc_env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc_env.update(env or {})
    stdin = payload if isinstance(payload, str) else json.dumps(payload)
    completed = subprocess.run([sys.executable, str(NORMALIZE), *args], input=stdin, capture_output=True, text=True,
                               cwd=str(cwd), env=proc_env, timeout=120)
    log.info("normalize.py %s -> exit %s", " ".join(args), completed.returncode)
    return completed.returncode, completed.stdout, completed.stderr


class AdapterProject:
    """A project with an empty runs folder, and private state folders (home, event buffer, stop-gate counters) for the
    adapter round trip. `run(args, payload)` runs normalize.py in the project."""

    SESSION = "sess-1"

    def __init__(self, root: Path, tmp: Path):
        self.root, self.tmp = root, tmp
        self.buffer = tmp / "buf"
        self.env = {"QUALITY_RUNNER_HOME": str(tmp / "home"), "QA_RUN_EVENTS_DIR": str(self.buffer),
                    "QA_STOP_GATE_STATE": str(tmp / "stop")}
        (root / "qa-work/quality-runner/runs").mkdir(parents=True)
        self.journal = root / "qa-work/quality-runner/runs/r.md"

    def put_journal(self, body: str) -> None:
        self.journal.write_text("---\nstatus: in-progress\nphases: [P5]\n---\n" + body, encoding="utf-8")

    def pre(self, tool: str, tool_input: dict, **extra) -> dict:
        return {"hook_event_name": "PreToolUse", "session_id": self.SESSION, "cwd": str(self.root), "tool_name": tool,
                "tool_input": tool_input, **extra}

    def hook(self, event_name: str, **fields) -> dict:
        return {"hook_event_name": event_name, "session_id": self.SESSION, "cwd": str(self.root), **fields}

    def run(self, args: list[str], payload, cwd=None, env: dict | None = None):
        return normalize_cli(args, payload, cwd or self.root, {**self.env, **(env or {})})

    def buffered_rows(self) -> list[dict]:
        return json_lines((self.buffer / f"{self.SESSION}.jsonl").read_text())
