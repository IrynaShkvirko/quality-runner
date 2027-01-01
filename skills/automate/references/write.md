# Writing one test file

The role file of `quality-runner:test-writer`. One launch writes one file of the plan.

## The brief
The feature; the worktree and test folder; the test file; its cases, each with its test-case file; the locator files of
its screens; the plan's differences from the profile and new packages; the environment; where the package scripts are.

## Before writing
1. Read `test-rules.md`, the profile of the language, and the existing tests of the folder.
2. Read each case (`cases/tc.py show FILE TC-N.M`): steps, expected results, live verdict.
3. Take locators from the locator files only. An element named `each …` matches many: scope it within its parent, where one is named, and pick by
   the text the case gives, not by position. An element that is missing there ends your run: report it.
   The exception is what a filed bug keeps from appearing: assert it by the role or text the case names.

Install only when the plan lists new packages or the folder's own dependencies are not installed, inside the worktree.

## Write, run, fix
Write inside the worktree only. Then:

    python3 {scripts}/automation/run-test-file.py --feature {feature} --file {test file}

After changing a file that other tests import, run those too; the commit names any it needs.
Fix your test and run again. The script counts failed runs; when it says `stop`, stop. Never reset it.

A failure is one of two things:
- **The test is wrong** (a locator, data, waiting, cleanup): fix it.
- **The app disagrees with the case:** do not change the expectation, weaken it, or add a wait or a retry to get green.
  Report the case, what it expects and what you observed, and leave that test as the case says.

A case with a filed bug is written as it should work, with `test.fail` (Python: a strict `xfail`) and the ticket, and must fail on the assertion
about the bug.

## Commit

    python3 {scripts}/automation/commit-test-file.py --feature {feature} --file {test file}

Fix what it names; a change needs a new passing run. Never commit or push with git yourself.

## Reply
The file; each case id with `written`, `disagrees` (expected, observed) or `not written` (why); the number of failed
runs; the commit, or why there is none; any data a failed cleanup left behind. Quote no page text beyond what the
mismatch needs.
