import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { DocumentView } from '../DocumentView';
import { sentence, sentences } from '../sentences';
import { testCasesOf } from '../testCases';

afterEach(cleanup);

const FILE = `# Orders — regression

## Coverage map

| Rule | Cases |
|---|---|
| R-1 | TC-1.1 |

## Cases

### TC-1.1 Save an order
**Priority:** Critical
**Role:** manager

**Steps:**
1. Press "Save".
   - the order is saved

**Notes:** Basis: criterion 1.

**Static verdict:** 🔵 Must be run live
  • Why: never rendered

**Live verdict:** ✅ Works: the order is saved
  • Evidence: qa-work/cards/CARD-1.md

---

### TC-1.2 Delete an order
**Priority:** Low

**Static verdict:** 🔴 Code shows a bug — BUG-3
**Live verdict:** 🔴 BUG-1 confirmed: the order stays
  • Why: nothing reloads the list

### TC-1.3 Read an order
**Priority:** Low

**Static verdict:** ✅ Can be skipped in the manual run

### TC-1.4 Export an order
**Priority:** Medium

**Deferred reason:** no export in this build

### TC-1.5 Print an order
**Priority:** Medium
**Live verdict:** ✅ Works
**Live verdict (iOS):** ⚪ blocked-env

### TC-1.6 Copy an order
**Priority:** Medium

## Questions to PM / dev

- [ ] Who may delete? — TC-1.2
`;

const show = async () => {
  render(<DocumentView path="a.md" kind="test_cases" read={async () => FILE} />);
  await screen.findByRole('button', { name: 'Save an order' });
};

describe('a test-case file', () => {
  it('gives each case the result the run report counts', () => {
    const found = testCasesOf(FILE)!;

    expect(found.cases.map(({ id, result, bugs }) => [id, result, bugs.join()])).toEqual([
      ['TC-1.1', 'passed', ''],
      ['TC-1.2', 'failed', 'BUG-1'],
      ['TC-1.3', 'code', ''],
      ['TC-1.4', 'deferred', ''],
      ['TC-1.5', 'blocked', ''],
      ['TC-1.6', 'none', ''],
    ]);
    expect(found.cases[0].fields.Steps).toContain('the order is saved');
    expect(found.others.map(({ title }) => title)).toEqual(['Coverage map', 'Questions to PM / dev']);
    expect(testCasesOf('# analytics — Coverage matrix\n\n## Summary\n')).toBeNull();
  });

  it('opens a case with its steps and live result', async () => {
    await show();
    expect(screen.queryByText('The order is saved')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Save an order' }));

    expect(screen.getByText('The order is saved')).toBeTruthy();
    expect(screen.getByText('Live result')).toBeTruthy();
    expect(screen.getByText('Works: the order is saved')).toBeTruthy();
    expect(screen.getByText('qa-work/cards/CARD-1.md')).toBeTruthy();
  });

  it('keeps the open case when the file changes', async () => {
    const view = (version: string, text: string) => <DocumentView path="a.md" version={version} kind="test_cases" read={async () => text} />;
    const page = render(view('1', FILE));
    fireEvent.click(await screen.findByRole('button', { name: 'Save an order' }));

    page.rerender(view('2', FILE.replace('Works: the order is saved', 'Works: saved twice')));

    expect(await screen.findByText('Works: saved twice')).toBeTruthy();
  });

  it('filters by result, priority and words', async () => {
    await show();
    const titles = () => within(screen.getAllByRole('table')[0]).getAllByRole('button').map((button) => button.textContent);

    fireEvent.click(screen.getByRole('button', { name: 'Failed 1' }));
    expect(titles()).toEqual(['Delete an order']);
    fireEvent.click(screen.getByRole('button', { name: 'All 6' }));
    fireEvent.change(screen.getByLabelText('Priority'), { target: { value: 'Low' } });
    expect(titles()).toEqual(['Delete an order', 'Read an order']);
    fireEvent.change(screen.getByLabelText('Search test cases'), { target: { value: 'bug-1' } });
    expect(titles()).toEqual(['Delete an order']);
    fireEvent.change(screen.getByLabelText('Search test cases'), { target: { value: 'nothing' } });
    expect(screen.getByText('No test case matches.')).toBeTruthy();
  });
});

describe('sentences', () => {
  it('start with a capital letter, and names from code do not change', () => {
    expect(sentence('three newest same')).toBe('Three newest same');
    expect(sentence('it stays. nothing reloads it, e.g. the list')).toBe('It stays. Nothing reloads it, e.g. the list');
    for (const name of ['useBlog.js keeps it', 'qa-work/cards/A.md', '`post` is gone', 'isPublished is true']) expect(sentence(name)).toBe(name);
    expect(sentences('| TC | Essence |\n|---|---|\n| TC-1 | one match |\n\n- a card\n  and its text')).toBe(
      '| TC | Essence |\n|---|---|\n| TC-1 | One match |\n\n- A card\n  and its text',
    );
  });
});
