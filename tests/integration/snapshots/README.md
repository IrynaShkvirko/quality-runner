# MCP tool snapshots

The tool catalogs of the real servers the package connects to. The fake servers serve these names and input
schemas, and `test_mcp_contract.py` checks the guard, the config and the method text against them.

| File | Server | Source | `readOnly` from |
|---|---|---|---|
| `github.json` | GitHub MCP server (local and remote `api.githubcopilot.com/mcp`) | `pkg/github/__toolsnaps__/*.snap` in [github/github-mcp-server](https://github.com/github/github-mcp-server) - every tool | `annotations.readOnlyHint` |
| `atlassian.json` | Atlassian Rovo MCP server (`mcp.atlassian.com/v2/mcp`) | the tools a connected client lists (the server reaches the rest through `discover` + `execute*`) | the tool's documented action; `execute*` by the server's risk tiers |

Input schemas are kept only for the tools the fake servers implement; the rest are name + `readOnly`.

## Refreshing

GitHub:

```bash
git clone --depth 1 https://github.com/github/github-mcp-server /tmp/github-mcp-server
python3 tests/integration/snapshots/refresh_github.py /tmp/github-mcp-server
```

Atlassian: sign in to the server from Claude Code (`/mcp`), list its tools, and update `atlassian.json` by hand -
names, read-only, and the input schemas of the tools the fake serves. Write the date in `source`.

Then run `python3 -m unittest discover -s tests -p "test_mcp_contract.py"`: a failure names the tool the package
no longer agrees with.
