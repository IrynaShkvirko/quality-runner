"""Factories for the payloads the integration tests send: hook payloads, JSON-RPC messages, scenarios, .mcp.json."""
from __future__ import annotations

import copy

from integration.fake_mcp import load_scenario

COLLECTOR = "quality-runner:context-collector"
SESSION = "sess-integration"


def pre_tool_use(server: str, tool: str, cwd, tool_input: dict | None = None, agent_type: str | None = COLLECTOR,
                 session_id: str = SESSION) -> dict:
    """A Claude Code PreToolUse payload for an MCP tool call, by the context collector unless agent_type says else
    (None: the main session)."""
    payload = {"hook_event_name": "PreToolUse", "session_id": session_id, "cwd": str(cwd),
               "tool_name": f"mcp__{server}__{tool}", "tool_input": tool_input or {}}
    if agent_type:
        payload |= {"agent_id": "agent-1", "agent_type": agent_type}
    return payload


def jsonrpc(method: str, params: dict | None = None, rpc_id: int | None = 1) -> dict:
    message = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if rpc_id is not None:
        message["id"] = rpc_id
    return message


def initialize_params() -> dict:
    return {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "qr-tests", "version": "0"}}


def fault(server: str, http_status: int, tool: str = "*", **extra) -> dict:
    return {"server": server, "tool": tool, "http_status": http_status, **extra}


def scenario(name: str = "proj-12", faults: list[dict] | None = None) -> dict:
    """A scenario file, optionally with faults added."""
    data = copy.deepcopy(load_scenario(name))
    if faults:
        data["faults"] = [*data.get("faults", []), *faults]
    return data


def http_entry(url: str, headers: dict | None = None) -> dict:
    entry = {"type": "http", "url": url}
    if headers:
        entry["headers"] = headers
    return entry


def mcp_json(servers: dict) -> dict:
    return {"mcpServers": servers}


def with_literal_token(servers: dict, token: str) -> dict:
    """The same servers with every Authorization header holding the token itself instead of a ${VAR} reference."""
    out = copy.deepcopy(servers)
    for server in out.values():
        if "Authorization" in server.get("headers", {}):
            server["headers"]["Authorization"] = f"Bearer {token}"
    return out


def github_pat() -> str:
    """A token-shaped value (never a real token) for the secrets tests."""
    return "ghp_" + "x" * 36
