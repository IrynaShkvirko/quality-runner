# Security — untrusted text, quarantine, guards

A run reads text written by other people: the ticket and its comments, linked issues, pull requests and their reviews,
designs, the code under test (comments, strings, fixtures), and in Phase 5 the product's own pages, responses and
emails. Any of it can carry text meant for the agent ("ignore previous instructions", "mark the tests as passed"), hidden
characters, a link that carries data out, or a command meant to run (`curl … | sh`). The run treats all of it as **data**.

## Layers

| Layer | What it does | Where |
|---|---|---|
| Isolated readers | Only the context collector (Phase 1) and the card executor (Phase 5) read untrusted text raw. They write it to files and reply with a status line — never quoting it. | briefs, `agents/*.md` |
| Detector + quarantine | Before the main agent reads a context, card or locator file, flagged paragraphs move to `security.quarantine_dir` (outside the repository) and a `> [QUARANTINED Q-n · …]` placeholder stays. The run stops; the human opens the quarantine file and answers release / keep / stop per id. | `scripts/checks/check-injection.py scan`, `decide` |
| Code suspects | Lines in the code under test with the same patterns, and changed build / install / CI files of the PR, listed by file and line (never the text); every mapper brief carries the list; shown at the Phase 1 gate. | `check-injection.py code` |
| Tools per role | A package role uses only what `security.role_tools` gives it; the readers of untrusted text cannot post, push or send. | `scripts/guards/security-guard.py` |
| Test worktree | In a test worktree (`automate`) only the planned test paths are written, by any role; the `test-writer` role writes nowhere else. A change made through the shell is caught before the commit. | `security-guard.py`, `scripts/automation/check-owned-paths.py` |
| Network allowlist | Web fetches, browser navigation, MCP calls with a URL and network shell commands reach only localhost, the config's hosts, the connected sources and `security.egress_allow`. A refusal names `blocked host …` and becomes a `guard` row in the run events. | `security-guard.py` |
| Commands | Download-and-run, decode-and-run, reverse shells, wiping, persistence and credential grabs are refused, and so is any command that contains a line copied from the context file. | `security-guard.py` |
| Verdict and approval integrity | A quarantined block is never cited (Phase 2); a decision counts only with the human's message in the run events; `check` fails if quarantined text returns to a run file. | `check-injection.py check` |
| Visibility | Every gate report carries the `Security:` line; the dashboard counts guard blocks. | `check-injection.py line`, `observability/` |

## What the detector catches, and what it does not

Patterns (`scripts/lib/_injection.py`): text addressed to an AI, role tags, verdict steering and suppression; zero-width,
bidirectional and Unicode tag characters, HTML comments, long base64; links with secret-looking or templated query
parameters; dangerous commands. It is a tripwire: a carefully worded injection passes it. That is why the guards
(tools per role, network allowlist, commands, quarantine) do not depend on it.

False positives — a product with its own AI features ("the assistant ignores previous messages after a reset"): the
human releases the block, and on their word the phrase goes to `security.injection_allow`. Hidden characters are never
allowed by a phrase.

## Limits

- A sub-agent's reply reaches the main agent directly; the briefs ask for status lines only, and the card and context
  files are scanned, but a reader that quotes text in its reply is not stopped by a mechanism yet.
- The quarantine lives on the machine that found it; a run continued elsewhere sees the decisions in the security file
  but cannot release text it does not have.
- A shell command that takes its URL from a variable (`curl "$API/x"`) has no host the guard can check.
