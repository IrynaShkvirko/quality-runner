"""Rebuild github.json from a checkout of github/github-mcp-server (see README.md)."""
import json
import subprocess
import sys
from pathlib import Path

SERVED = {"get_me", "search_pull_requests", "pull_request_read", "list_pull_requests"}


def main(checkout: str) -> int:
    root = Path(checkout)
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    date = subprocess.check_output(["git", "log", "-1", "--format=%cs"], cwd=root, text=True).strip()
    tools = []
    for snap in sorted((root / "pkg" / "github" / "__toolsnaps__").glob("*.snap")):
        if snap.name.endswith("_output.snap"):
            continue
        data = json.loads(snap.read_text(encoding="utf-8"))
        entry = {"name": data["name"], "readOnly": bool(data.get("annotations", {}).get("readOnlyHint", False))}
        if data["name"] in SERVED:
            entry["description"] = data.get("description", "")
            entry["inputSchema"] = data["inputSchema"]
        tools.append(entry)
    out = {"server": "github", "source": f"github/github-mcp-server pkg/github/__toolsnaps__ at {sha[:12]} ({date})",
           "readOnly": "the tool's annotations.readOnlyHint",
           "note": "every tool the server defines; input schemas only for the tools the fake server serves",
           "tools": tools}
    target = Path(__file__).resolve().parent / "github.json"
    target.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"{len(tools)} tools -> {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
