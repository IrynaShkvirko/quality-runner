import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { DocumentSections } from '../DocumentSections';
import { sectionsOf, tidy } from '../documents';

afterEach(cleanup);

const CASES = `# Orders — regression

<!-- written by a script -->

## Coverage map

| Rule | Cases |
|---|---|
| R-1 | TC-1.1 |

---

## Cases

### TC-1.1 Save an order
**Priority:** High
**Role:** Manager
`;

const SECURITY = `# Security — KEY-4

<!-- Written by a script.
     Two lines. -->

## Quarantine

| Id | Source |
|---|---|

## Code suspects

Lines that read like an instruction.

| File | Line |
|---|---|
`;

describe('a run file', () => {
  it('drops comments and times, but leaves code as written', () => {
    const text = '<!-- generated:numbers -->\nat 2026-12-12T16:10Z `<!-- a -->`\n```\n<!-- b --> 2026-12-12T16:10Z\n```';

    expect(tidy(text)).toBe('\nat 2026-12-12 `<!-- a -->`\n```\n<!-- b --> 2026-12-12T16:10Z\n```');
  });

  it('leaves out tables with no rows', () => {
    expect(sectionsOf(SECURITY).sections).toEqual([]);
    expect(sectionsOf(SECURITY.replace('|---|---|\n\n## Code', '|---|---|\n| Q1 | ticket |\n\n## Code')).sections.map((s) => s.title))
      .toEqual(['Quarantine']);
  });

  it('opens the first section, and the others and each test case when asked', () => {
    const page = render(<DocumentSections doc={sectionsOf(CASES)} />).container;

    expect(screen.getByRole('table')).toBeTruthy();
    expect(screen.queryByText('TC-1.1 Save an order')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Cases' }));
    expect(screen.queryByText('Manager')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'TC-1.1 Save an order' }));
    expect(page.querySelector('br')).not.toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Collapse all' }));
    expect(screen.queryByRole('table')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Expand all' }));
    expect(screen.getByText(/Manager/)).toBeTruthy();
  });
});
