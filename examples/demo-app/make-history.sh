#!/usr/bin/env bash
# Create a run folder for the qa-feature-flow demo:
#   <target>/orders-api/   the demo app as a git repository with 4 commits (2 of them for ticket DEMO-12)
#   <target>/tickets/      the ticket text (tracker.read = "cat tickets/{id}.md")
#   <target>/qa/           the QA workspace: templates and the tag dictionary, as setup would create them
#   <target>/feature-flow.toml, <target>/.env (local demo tokens), and a git repository for the QA files
#
# Usage: examples/demo-app/make-history.sh <target-folder>     (the folder must not exist or be empty)
#
# Workspace mode — put the demo into a clone of the workspace template
# (github.com/IrynaShkvirko/qa-feature-flow-workspace) and leave the configuration to the setup interview:
#   examples/demo-app/make-history.sh --workspace <template-clone>
#   <clone>/repos/orders-api/   the demo app as a git repository (repos/ is gitignored by the template)
#   <clone>/tickets/            the ticket text (answer the setup question about the tracker: cat tickets/{id}.md)
#   <clone>/.env                local demo tokens (.env is gitignored by the template)
#   No feature-flow.toml and no qa/ folder: `/qa-feature-flow:qa-feature-flow setup` writes them.
#
# Needs: bash, git, python3 >= 3.11. No network, no accounts.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL="$(cd "$HERE/../../skills/qa-feature-flow" && pwd)"
USAGE="usage: make-history.sh <target-folder> | make-history.sh --workspace <template-clone>"
MODE=run
if [ "${1:-}" = "--workspace" ]; then
  MODE=workspace
  shift
fi
TARGET="${1:?$USAGE}"

if [ "$MODE" = workspace ]; then
  if [ ! -f "$TARGET/AGENTS.md" ] || [ ! -d "$TARGET/repos" ]; then
    echo "make-history: $TARGET is not a clone of the workspace template (no AGENTS.md or repos/)" >&2
    exit 2
  fi
  for taken in repos/orders-api tickets/DEMO-12.md .env feature-flow.toml; do
    if [ -e "$TARGET/$taken" ]; then
      echo "make-history: $TARGET/$taken already exists — use a fresh clone of the template" >&2
      exit 2
    fi
  done
  TARGET="$(cd "$TARGET" && pwd)"
  APP="$TARGET/repos/orders-api"
else
  if [ -e "$TARGET" ] && [ -n "$(ls -A "$TARGET")" ]; then
    echo "make-history: $TARGET exists and is not empty — choose a new folder" >&2
    exit 2
  fi
  mkdir -p "$TARGET"
  TARGET="$(cd "$TARGET" && pwd)"
  APP="$TARGET/orders-api"
fi
mkdir -p "$APP"

export GIT_AUTHOR_NAME="Demo Dev" GIT_AUTHOR_EMAIL="dev@orders.test"
export GIT_COMMITTER_NAME="Demo Dev" GIT_COMMITTER_EMAIL="dev@orders.test"

commit() {  # commit <date> <message> <files...>
  local date="$1" msg="$2"; shift 2
  for f in "$@"; do
    mkdir -p "$APP/$(dirname "$f")"
    cp "$HERE/orders-api/$f" "$APP/$f"
  done
  git -C "$APP" add "$@"
  GIT_AUTHOR_DATE="$date" GIT_COMMITTER_DATE="$date" git -C "$APP" commit -q -m "$msg"
}

git -C "$APP" init -q -b main
printf '.data/\n__pycache__/\n' > "$APP/.gitignore"
git -C "$APP" add .gitignore

commit "2026-10-01T10:00:00" "Orders API: list and view orders" \
  src/app.py src/router.py src/db.py src/routes_orders.py migrations/001_init/up.sql docs/api.md tools/query.py
commit "2026-10-14T15:20:00" "DEMO-12: rename an order (API, rules, unique name per organization)" \
  src/routes_rename.py migrations/002_order_rename/up.sql docs/order-rename.md
commit "2026-10-15T11:05:00" "DEMO-12: Rename button in the order list, managers only" \
  src/static/index.html src/static/app.js
commit "2026-10-16T09:30:00" "Docs: how to run the service locally" \
  README.md

# The run folder around the repository.
mkdir -p "$TARGET/tickets"
cp "$HERE/tickets/"*.md "$TARGET/tickets/"
cat > "$TARGET/.env" <<'ENV'
# Local demo tokens (the seeded users of orders-api). Not secrets: they exist only in the local database.
DEMO_MANAGER_NORTH_TOKEN=demo-manager-north
DEMO_VIEWER_NORTH_TOKEN=demo-viewer-north
DEMO_MANAGER_SOUTH_TOKEN=demo-manager-south
ENV

if [ "$MODE" = workspace ]; then
  echo "demo placed in the workspace: $TARGET"
  echo "  app:     repos/orders-api (git history with DEMO-12)   ticket: tickets/DEMO-12.md   tokens: .env"
  echo "  start the app:  (cd $TARGET/repos/orders-api && python3 src/app.py --reset)"
  echo "  then, in $TARGET, start Claude Code and type:  /qa-feature-flow:qa-feature-flow setup"
  echo "  setup answers for the demo: tracker read = cat tickets/{id}.md (no tracker); API = http://127.0.0.1:8765"
  echo "  with a bearer token from .env; state = python3 repos/orders-api/tools/query.py; no browser, mobile, email."
  echo "  Commit tickets/ yourself if you want the ticket in the workspace history (setup does not add it)."
  exit 0
fi

cp "$HERE/feature-flow.toml" "$TARGET/feature-flow.toml"
sed -i.bak "s#<skill>#$SKILL#" "$TARGET/feature-flow.toml" && rm "$TARGET/feature-flow.toml.bak"

# The QA workspace, as `/qa-feature-flow setup` would create it (templates copied, Module tags filled in).
mkdir -p "$TARGET/qa/templates" "$TARGET/qa/feature-notes/orders" "$TARGET/qa/test-cases/orders" "$TARGET/qa/feature-flow/runs"
cp "$SKILL/assets/templates/"*.md "$TARGET/qa/templates/"
python3 - "$SKILL/assets/templates/_TAGS.md" "$TARGET/qa/test-cases/_TAGS.md" <<'PY'
import re, sys
src, dst = sys.argv[1:3]
text = open(src, encoding="utf-8").read()
text = re.sub(r"- `\{module-a\}`[^\n]*\n- `\{module-b\}`[^\n]*\n",
              "- `orders` — orders of a service shop: list, view, rename\n", text)
text = text.replace("- `super-admin`\n- `admin`\n- `user`\n", "- `manager`\n- `viewer`\n")
open(dst, "w", encoding="utf-8").write(text)
PY
printf '# Security backlog\n\n' > "$TARGET/qa/security-backlog.md"
printf '# Improvements queue of the qa-feature-flow skill\n\n' > "$TARGET/qa/feature-flow/improvements.md"

# The run folder itself is a git repository too: the run commits its QA files at every gate.
printf 'orders-api/\n.env\n' > "$TARGET/.gitignore"
git -C "$TARGET" init -q -b main
git -C "$TARGET" add .gitignore feature-flow.toml tickets qa
git -C "$TARGET" commit -q -m "QA workspace for the orders demo"

echo "demo run folder ready: $TARGET"
echo "  start the app:  (cd $TARGET/orders-api && python3 src/app.py --reset)"
echo "  then, in $TARGET:  claude --plugin-dir <this repository>   and type:  /qa-feature-flow:qa-feature-flow DEMO-12 web"
