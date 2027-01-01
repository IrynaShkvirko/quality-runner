# Context — {feature}

<!-- Written by Phase 1 Step 0 (phases/1-explore.md, "Step 0 — Gather context"). Fixed strings:
     references/markers.md §"Context file". Check before the Phase 1 gate:
     python3 scripts/checks/check-context.py check --feature {feature}   and   python3 scripts/checks/check-context.py secrets
     Never paste a token, a password or any other secret into this file. Never paste diff hunks or code either: the
     Phase 2 skeptic reads this file and must not see the code under test. -->

> feature: {feature} · fetched: {YYYY-MM-DDTHH:MMZ} · store: {excerpt | full | links} · link depth: {N}

<!-- A run started from a pull request appends to the header line: · entry: pr {owner/repo#n}
     and, when the human confirmed it has no ticket: · ticket: none (human confirmed) -->

## Connections

| Source | Status | Detail |
|---|---|---|
| jira | {connected / failed / not-configured} | {what the probe returned; or the error · fallback: human / none · what it means, e.g. "ticket pasted by the human"} |
| github | {connected / failed / not-configured} | {e.g. not-configured: fallback: none · no pull requests read} |
| figma | {connected / failed / not-configured} | {e.g. whoami → qa@acme.test; or not-configured · fallback: none · no designs read} |

Every source gets a row, configured or not: a source that was not read is stated, never left out.

## Links

Every link of every issue read at a depth below `link depth` — one row each. Item: the `CTX-n` that holds it, or
`skipped: <reason>` / `not-accessible: <error>`.

| From | Link | Relation | Item |
|---|---|---|---|
| {KEY-123} | {KEY-100} | parent | CTX-2 |
| {KEY-123} | {KEY-99} | is blocked by | not-accessible: 403 Forbidden |
| {KEY-123} | {https://…/pull/412} | pull request | CTX-4 |
| {KEY-123} | {https://www.figma.com/design/…?node-id=12-34} | design (in description) | CTX-5 |

## Items

### CTX-1 · ticket · {KEY-123}
- **Source:** {URL}
- **Title:** {the ticket's summary, as the tracker has it}
- **Depth:** 0
- **Updated:** {the source's last-update time} · **Fetched:** {YYYY-MM-DDTHH:MMZ}
- **Status:** {complete / truncated / not-accessible / skipped}
- **Fields:** Description: read · Comments: 12 of 12
- **Digest:** sha256:{16 hex — check-context.py digest over the fields and comments}
- **Links:** {number of links the source reports for this issue}

> {excerpt — or the full text when store = full; no quote when store = links}

### CTX-4 · pr · {owner/repo#412}
- **Source:** {URL}
- **Depth:** 1
- **Updated:** {updated_at · head {sha}} · **Fetched:** {…}
- **Status:** truncated
- **Truncated:** {exactly what was cut, e.g. "files: 38 of 112 read; review comments: 1–50 of 74"}
- **Parts:** description: read · comments: 4 of 4 · reviews: 2 of 2 · review_comments: 50 of 74 · commits: 6 of 6 · files: 38 of 112 · diff: file list only

> {excerpt of the PR description and review discussion — no code}

### CTX-5 · design · {file name — frame name}
- **Source:** {the Figma link with node-id}
- **Depth:** 1
- **Updated:** {the file's last-modified time or version} · **Fetched:** {…}
- **Status:** complete
- **Design:** texts: 14 · states: default, error, disabled · components: 6
- **Digest:** sha256:{16 hex — check-context.py digest over the texts and states}

> {the frame's visible texts (labels, buttons, messages) and its states/variants, as text — no images, no generated code}

## Freshness

Written from Phase 2 on, one row per check (`check-context.py fresh`). Decision: `unchanged`, `continue-snapshot`,
`refresh` or `back-to-P{k}` — the human's choice when something changed.

| Checked | Phase | Result | Decision |
|---|---|---|---|
| {YYYY-MM-DDTHH:MMZ} | P2 | {the Context freshness line} | {unchanged} |
