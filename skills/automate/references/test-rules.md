# Rules for generated tests

Read this before writing a test from a test-case file, together with the profile of the language
([TypeScript](typescript.md), [Python](python.md)).

## The repository decides the form
Where the target repository already has tests, follow its layout, naming, fixtures, tags, data helpers and lint setup.
The profile applies only where the repository has no habit of its own. Name each difference in the plan.

The rules under "What a test proves" and "Never" hold in every repository.

## What a test proves
- One test proves one case. It carries the feature and the case id (`PROJ-12/TC-1.2`), because case ids repeat between
  features.
- Every expectation of the case is an assertion: each step's and the expected final result's. An expectation that
  cannot be asserted is named in the plan with the reason, not dropped.
- The expected value comes from the case, never from what the app shows now.
- Assert what the human sees and what remains in the data. An HTTP status alone does not prove that something was saved.
- When the app disagrees with the case, report it: the case, the expected, the observed. Do not change the assertion.
- A case with a filed bug is written as it should work and marked as an expected failure with the ticket. Check that it
  fails on the assertion about the bug, not earlier.
- Write only the chosen cases. A new idea goes back to the case file, not into the code.

## Level
A planned case's level follows what it expects:

- `api`: only a server answer or stored data (a refusal, permission, validation). Written as requests.
- `ui`: one feature, with something seen on screen.
- `e2e`: one journey across features.

In doubt, take `ui`: never drop an expectation to lower a level.

## Independence and data
- A test passes alone, in any order and in parallel with the others.
- It creates what it needs through the API or a seed where there is one, through the UI only when the UI is what the
  case is about.
- Where nothing can create what a case needs, it may read existing data: the plan names that data, and the test asserts
  it is there before relying on it.
- Every created entity carries the run's marker (`channels.test_data_prefix`) and a unique suffix.
- A test removes what it created, also after a failure. It never edits or deletes data it did not create.
- A test that changes shared state (a setting, a role, a flag) restores it, and does not run in parallel with others.

## Locators
- A fixed name or test id that no locator file records and no case names is refused at the commit.
- Open the live app and record the role, accessible name, label or test id of each element before writing its locator.
  Never guess from the code, a design or a screenshot.
- The order: role with name, label, placeholder, text, test id. A labelled form field takes its label first.
- An element with none of these is a request to the developers for a test id. Product code is not edited.

## API tests
- The response shape comes from the specification (`truth.api_spec`), then the code; a live answer only when neither
  has it, and the plan says so.
- A schema is strict: an unknown field fails it.
- Expected status codes are never taken from the response you got.

## Never
- A fixed wait. Wait for a condition: an element, a response, a state.
- XPath, or a CSS chain through the layout.
- A URL, address, password, token or key in the code. Read a variable by name; the value stays in the project's
  secrets.
- A weaker assertion, a longer timeout or a retry to turn a red test green.
- A skipped or removed test without the human's decision.
- `only`, a debug probe, a page dump or a commented-out test in a commit.
- A new package the plan did not name.
