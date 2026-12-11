# Demo: orders-api

A deliberately small service to try qa-feature-flow on, with no accounts, no network and no packages
(Python ≥ 3.11 standard library, SQLite). The feature under test is **renaming an order** (ticket `DEMO-12`).
How to run the skill on it: the [README quick start](../../README.md#quick-start-the-demo-in-10-minutes).

## What is here

| Path | What |
|---|---|
| `orders-api/` | the service: `src/app.py` (HTTP server, token sign-in), `src/routes_orders.py` (list, view), `src/routes_rename.py` (DEMO-12), `src/static/` (the order list page with a Rename button), `migrations/*/up.sql`, `docs/`, `tools/query.py` (read-only SQL) |
| `tickets/DEMO-12.md` | the ticket; the config reads it with `cat tickets/{id}.md` (no tracker) |
| `feature-flow.toml` | the project config for the run folder: everything the demo cannot offer is `none` / `human` |
| `make-history.sh` | builds a run folder: the service as a git repository with four commits, the ticket, the config, `.env` with the demo tokens, and the QA workspace `qa/`. With `--workspace <template-clone>` it puts only the app (`repos/orders-api/`), the ticket and `.env` into a clone of the [workspace template](https://github.com/IrynaShkvirko/qa-feature-flow-workspace), and setup writes the rest ([README](../../README.md#the-demo-in-the-workspace-template)) |

The repository cannot hold a nested `.git`, so the history is created by the script:

```
Orders API: list and view orders
DEMO-12: rename an order (API, rules, unique name per organization)
DEMO-12: Rename button in the order list, managers only
Docs: how to run the service locally
```

## The feature

Rules, as `orders-api/docs/order-rename.md` states them: only a manager renames; the name is trimmed and 1–25
characters; unique inside the organization ignoring case; imported (CRM) orders are read-only; cancelled orders cannot
be renamed; another organization's order answers `404`.

Two organizations and three users are seeded: `demo-manager-north`, `demo-viewer-north`, `demo-manager-south` (bearer
tokens; they exist only in the local database).

**One bug is planted on purpose** — not described here, so the run has something to find. The sample run found it in
Phase 1; see [`../sample-run/`](../sample-run/README.md) only after your own run if you want to compare. The run also
found real defects nobody planted; they are kept, because the sample shows how they were found.

**What the method does with the planted bug (0.5.0 and later)** depends on one setting, `qa.no_ui_findings`: how to
count a finding a role can reach only with a direct request under its own credentials (curl, DevTools). With the
default `bug-with-oracle` (the demo config) it is a bug of the feature with a ticket draft in Phase 6, because the
docs promise the refusal the server breaks (label `🔑 no UI · oracle`). With `ui-only-bug-in-security` it goes to the
security backlog and is listed in the Phase 6 report's `Security backlog:` line, where you can still move it to the
bugs. The sample run was made before the setting existed and shows the second outcome — see its README.

## Channels the demo offers

| Channel | Value | Note |
|---|---|---|
| API under a role | `curl` with `Authorization: Bearer <token>` | `.env` holds the token variables |
| Backend state | `python3 orders-api/tools/query.py "SELECT …"` | read-only |
| Seed / cleanup | stop the server, then `python3 orders-api/src/app.py --reset` | restarts with a fresh database. `--reset-only` recreates the file and exits, but a **running** server keeps its open database and never sees it — so the demo config sets `envs.seed` / `envs.cleanup` to `human` |
| Browser | `none` in the shipped config | most cases go through the page. Add Playwright MCP before you start (`claude mcp add --scope project playwright -- npx @playwright/mcp@latest`, needs Node), then set `channels.web.tool = "mcp__playwright__"` and `guards.device_tool_prefixes = ["mcp__playwright__"]`; without a browser the page cases become a manual list |
| Mobile, email, payments, webhooks, tracker | `none` | |
