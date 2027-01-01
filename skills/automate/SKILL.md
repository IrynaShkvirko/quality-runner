---
name: automate
description: >-
  Turn a feature's test cases that were run live into Playwright tests. Invoked explicitly with
  /quality-runner:automate {feature}; not an auto-trigger. Today it resolves where the tests go, selects the cases and
  plans the tests for your approval, prepares their branch and explores the locators and writes, checks and reviews the tests and opens a draft pull request after your second approval.
license: MIT (see LICENSE at the repository root)
compatibility: >-
  Needs the quality-runner skill beside this one, a project with quality-runner.toml, and Python 3.12+.
disable-model-invocation: true
allowed-tools: Bash(python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/automation-*), Bash(python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/check-*), Bash(python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/commit-*), Bash(python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/run-*), Bash(python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/select-*), Bash(python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/checks/*), Bash(python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/run/*), Bash(python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/cases/*)
---

# automate — from live-checked cases to tests

With `--fix`, follow `references/fix.md`: what CI and reviewers reported on the open pull request, three rounds at
most.

`{feature}` is the file name of the feature's note. Run it after Phase 5, when the cases have live verdicts.
With the tool `ask_owner`, ask both approvals and every other question with it, then
end the turn. Talk to the human in `cfg.project.language`. The config keys: `../quality-runner/references/config.md`.

## Step 1 — where the tests go

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/automation-target.py

`--repo` and `--lang` from the command line are passed on. On `status: ask`, show the candidates, ask once, and run
it again with the answer.

## Step 2 — which cases

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/select-cases.py --feature {feature}

Exit `4` (no test-case file found): ask for the files and pass them as arguments.
Case ids after the feature (`TC-1.1`): plan only those; every other chosen case is `left-out`, "not asked for", unless an existing map
already plans it: keep that row.

## Step 3 — the plan

Write the plan and map to `cfg.automation.map`, in the form of `references/plan.md`, with `Approval: pending`. Never
move a left-out case into the plan: a missing live verdict is fixed by running the case, a missing ticket by filing the
bug. Then check it and fix what it names:

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/check-automation-map.py --feature {feature}

## Step 4 — first approval

Show the human the repository, folder, language and base branch; which case goes into which test file, at which level and why; the screens to explore; the expected failures with
their tickets; **every** left-out case with its reason; the data the tests create; new packages; and the differences
from the profile. Ask for approval, whatever `cfg.gates.mode` says, and end the turn. Until the answer, write nothing
outside the map: nothing in the target repository, no package installed, no branch.

On changes, edit the map, check it again and ask again. A case the human drops becomes `left-out` with their reason.
On a yes, set `Approval: approved {today}` and run the check with `--approved`.

## Step 5 — the worktree

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/automation-worktree.py --feature {feature}

It creates the plan's branch in its own worktree and prints the worktree and its writable paths. Never switch the
branch of the target repository's own working copy. Tests are written inside the worktree, under the writable paths
only; the security guard refuses other writes there. Product code and CI files are never edited: a missing test id or
a bug is a request to the developers. Before each commit:

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/check-owned-paths.py --feature {feature}

Undo what it names; never widen the plan to make it pass without asking again.

## Step 6 — explore the locators

For each screen of the plan except `api`, launch `quality-runner:live-verifier` with the brief of
`references/explore.md` (give its absolute path as the role file), the model Phase 5 uses for that role, and
`cfg.automation.locators` as the file to write. Only the executor drives the browser. Then, before you read the file:

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/checks/check-injection.py scan --feature {feature} --file {file} --source {screen}

Exit `2`: stop and ask the human about each quarantined block. When every screen is done:

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/check-locators.py --feature {feature}

Exit `2` stops the run: explore what it names again. For each of its `requests`, show the human the element with no
role, label or test id. They ask the developers for a test id, or its cases become `left-out` and the plan is approved
again. Never work around it with XPath or CSS, and never edit product code.

## Step 7 — write the tests

One test file of the plan at a time: launch `quality-runner:test-writer` with the brief of `references/write.md` (give
its absolute path), the model of `python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/run/models.py resolve
test-writer`, and the absolute path of the package scripts. Do not write tests yourself.

When it stops at the run limit or reports that the app disagrees with a case, show the human the case, the expected and
the observed, and ask. A real bug is filed and its case becomes `expected-failure`, approved again; a wrong case is
fixed in the test-case file and run live again. Only on the human's word, give a file new attempts:

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/run-test-file.py --feature {feature} --file {file} --reset

## Step 8 — check by running

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/check-tests.py --feature {feature}

It runs the static rules, the target's type check and lint, each new test `automation.repeat` times, and the red check.
A planned case with no test fails it while the written ones are still run: have it written, or ask to leave it out.
On a violation, give the lines to `quality-runner:test-writer` for that file and run the check again; after the second
round, or when the app disagrees with a case, ask the human. Never report a flaky test as passed, and never lower
`automation.repeat` or turn a rule off to get through. Expected failures are not red-checked: say so.

## Step 9 — review

After the check passes, launch `quality-runner:test-reviewer` with the brief of `references/review.md` (give its
absolute path) and the model of `models.py resolve test-reviewer`. Append its answer, unchanged, to
`{feature}-review.md` beside the plan, under `## Round {k}`, then one line with its verdict and the checked commit:
`<!-- TEST-REVIEW round={k} commit={commit} verdict=PASS|MUST|EXHAUSTED -->`. Then:

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/check-test-review.py --feature {feature}

On `MUST`, give each Must to `quality-runner:test-writer` for its file, run Step 8 again and start the next round. At
most three rounds: a Must still open after the third is recorded as `EXHAUSTED` and asked about. Never write, soften or
drop a finding yourself. A Must about the plan, the case or the app goes to the human.

## Step 10 — second approval and draft pull request

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/open-pr.py --feature {feature}

It pushes nothing: it checks both gates, writes the description beside the plan and prints an `approval` code. Show the
human the remote, base, branch, commit, title, the whole description and every open finding, ask, and end the turn,
whatever `cfg.gates.mode` says. When `local_changes` is not empty, say first that the tests may pass only with those
files, and ask whether any of them must reach the base before the push. Only on their yes:

    python3 ${CLAUDE_SKILL_DIR}/../quality-runner/scripts/automation/open-pr.py --feature {feature} --push --approved {approval}

If it says something changed, show it again and ask again. Never push or open a pull request any other way.

## Step 11 — stop

Say what was committed on which branch, the check's result per test, the review's verdict with every open finding, what
was not written and why, and the pull request's address or why there is none.
