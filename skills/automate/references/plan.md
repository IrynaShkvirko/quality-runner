# The plan and case-to-test map

One file per feature at `cfg.automation.map`, in the QA folder, never in the product repository. The human approves it
before anything is written; it then stays as the record of which case became which test.

## Before writing it

1. Read `test-rules.md` and the profile of the target's language (`typescript.md` or `python.md`).
2. Read the existing tests of the target folder. The repository's own conventions win over the profile.
3. Read each chosen case (`../quality-runner/scripts/cases/tc.py show FILE TC-N.M`).

## Form

The headings, header lines, column names and status words are fixed. The rest is written in `cfg.project.language`.

```markdown
# Automation — PROJ-12

- Repository: web
- Folder: e2e
- Language: typescript
- Base: feat/orders
- Branch: qa/PROJ-12-tests
- Approval: pending

## Cases

| Case | Test file | Status | Data created | Reason | Level | Why this level |
|---|---|---|---|---|---|---|
| PROJ-12/TC-1.1 | e2e/tests/orders/create.ui.spec.ts | automate | one order | | ui | the new row is shown |
| PROJ-12/TC-1.3 | e2e/tests/orders/create.ui.spec.ts | expected-failure | one order | PROJ-51 | ui | the error is on screen |
| PROJ-12/TC-1.6 | — | left-out | — | partly confirmed | — | |

## Screens

| Screen | Address | Elements | Cases |
|---|---|---|---|
| orders | /orders | New order button; Title field; order row | PROJ-12/TC-1.1, PROJ-12/TC-1.3 |

## Differences from the profile

- none

## New packages

- none
```

- **Repository**, **Folder**, **Language:** what `automation-target.py` printed. **Repository** is its `repo`.
- **Base:** the branch that has the code the cases were run on; the target prints the current one as `base`. Leave
  the line out to start from the main branch.
- **Cases:** one row for every case that `select-cases.py` lists, in all three groups.
  - `automate`: a chosen case. `expected-failure`: the reason names its ticket. `left-out`: the reason says why.
  - **Test file:** a path from the repository root, inside the test folder. Cases of one screen or endpoint share one.
  - **Data created:** what the test leaves behind if its cleanup fails; `nothing` for a test that only reads.
- **Level**, **Why this level:** see "Level" in `test-rules.md`; `—` when left out.
- **Screens:** one row per screen the tests open, with every element they act on or assert, separated by `;`. The
  name is lowercase with hyphens; the address is a path of the app. API cases go in one row: `api | — | — | …`.
  List one element that shows the screen has loaded, for the test to wait for. Every planned case is in a row, and only planned cases. Do not list what appears only once a filed bug is fixed.
  A name stands for one element (not `tables`); what repeats, such as the rows of a table, is named `each …`.
- **Differences from the profile:** each convention of the repository that the tests will follow instead.
- **New packages:** each package to install, with why; all of them when the test folder is new.
