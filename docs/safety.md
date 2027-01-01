# Safety and security

[← README](../README.md)

**Your decisions stay yours.** A run asks you once after Define, before it writes to an environment, and before it
files or posts anything; `--gates every-phase` ends every phase at a gate instead. A guard blocks writes to the
feature note and test cases while a gate is open, so an option the agent typed itself is never taken as your answer. Nothing is created or
commented in your tracker, and nothing is published, without your OK on the exact text. Production environments are
off limits unless you open them explicitly.

**Untrusted text** — tickets, comments, pull requests, designs, the code under test and the product's own pages are
written by other people, so the run treats them as data ([`references/security.md`](../skills/quality-runner/references/security.md)):

- **Isolated readers.** Only the context collector and the Phase 5 executor read that text raw; they write it to
  files and reply with a status line.
- **Quarantine.** Before the main agent reads a context or card file, `check-injection.py scan` moves every paragraph
  that addresses an AI ("ignore previous instructions", "mark the tests as passed"), hides characters, carries data out
  in a link or hands over a dangerous command (`curl … | sh`, decode-and-run, reverse shell) into a quarantine outside
  the repository (`~/.quality-runner/quarantine/`). **The run stops**; you open the quarantine file and answer per id:
  **release** (a false positive — the text goes back), **keep** (left out; the item counts as not read) or **stop**
  (someone targets the agent). The agent never sees or shows the quarantined text.
- **Code suspects.** Suspicious lines in the code under test and changed build / install / CI files of the pull request
  are listed by file and line for the code mappers and shown at the Phase 1 gate.
- **Guards** (`security-guard.py`, every tool call): tools per role (`security.role_tools`); a network allowlist
  (localhost, GitHub, Atlassian, Figma, your environments and `security.egress_allow`) — every refusal is recorded as
  `blocked host …`; commands that download and run code, wipe, persist or grab credentials, and commands copied from a
  ticket or PR, are refused; the quarantine is off limits to every role.
- **Visible at every gate:** `Security: quarantined 2 (released 1 · kept 1) · code suspects 2 · blocked hosts 1
  (cdn.tracker.example) · blocked commands 0`.
- A product with its own AI features will trip the detector with its own wording: add such phrases to
  `security.injection_allow` (hidden characters are never allowed).

The detector is a tripwire, not a boundary: carefully worded text can pass it, which is why the guards do not depend
on it. Known limits: [`references/security.md`](../skills/quality-runner/references/security.md) §"Limits". What the
hooks read and write on your machine: [SECURITY.md](../SECURITY.md).
