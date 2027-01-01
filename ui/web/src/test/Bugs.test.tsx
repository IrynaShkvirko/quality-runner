import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { bugsOf } from '../bugs';
import { DocumentsView } from '../DocumentsView';

afterEach(cleanup);

const NOTE = `# KEY-4

## 6. Bugs found / questions

### Suspected bugs
> Hypotheses, not verdicts.
- [ ] BUG-1: An order stays after Delete · severity minor (the list lies) · technique: concurrency · \`client/src/List.jsx:10-20\` vs \`Other.jsx:5\` · cases TC-1.1, TC-1.2 · **P5 live-confirmed (CARD-1):** \`GET /api/orders/66b1f0c2a4d5e6f7a8b9c0d1\` → 404, \`/api/orders/all\` is not asked
- [x] BUG-2 → KEY-9: Totals are wrong · severity major · case TC-2.1
  - mechanism (P4): sums drafts (\`total.js:7\`).
  - live (P5): 🔴 confirmed live (CARD-2): 18 instead of 14
- [ ] BUG-3: A name is cut · severity minor · not confirmed live
- [ ]

### Questions to PM / devs (CL)
- [ ] BUG-9 is not a bug

#### 1. 🐞 Bugs

| TC | Essence | Severity (proposed) |
|---|---|---|
| TC-1.1 | BUG-1 · stays | Low |

> **BUG-2 · the total counts drafts**
> **Steps (UI):** 1. Open Orders · 2. Read the total
> **Expected:** 14 — Basis: PM, level: corroborated
> **Actual:** 18
`;
const DRAFTS = `# Drafts

## BUG-1 · [FE] Orders — a deleted order stays

Severity: Low · Module: orders

## Description
The row stays.

## Steps to reproduce
1. Delete an order.

## Root cause
\`List.jsx:12\` never reloads.

**Evidence (attach by hand):**
- CARD-1.png

## Summary comment

Nothing of this belongs to a bug.
`;
const WRITES = `## Duplicate search

| Finding | Query | Results | Opened | Decision |
|---|---|---|---|---|
| BUG-1 | q | 0 | — | new-bug (proposed) |
| BUG-3 | q | 1 | KEY-2 | duplicate of KEY-2 |

## Bugs

| Finding | Title | Ticket |
|---|---|---|
| BUG-2 | [BE] Orders — totals count drafts | KEY-9 |
`;

describe('the bugs of a feature', () => {
  it('are one record each, the most severe first', () => {
    const bugs = bugsOf({ note: NOTE, drafts: DRAFTS, writes: WRITES });

    expect(bugs.map(({ id, title, severity, seen, ticket, decision }) => [id, title, severity, seen, ticket, decision])).toEqual([
      ['BUG-2', '[BE] Orders — totals count drafts', 'major', 'live', 'KEY-9', ''],
      ['BUG-3', 'A name is cut', 'minor', 'found', '', 'duplicate of KEY-2'],
      ['BUG-1', '[FE] Orders — a deleted order stays', 'Low', 'live', '', ''],
    ]);
  });

  it('take each part from the fullest source', () => {
    const [total, , stays] = bugsOf({ note: NOTE, drafts: DRAFTS, writes: WRITES });

    expect(stays).toMatchObject({ files: ['client/src/List.jsx:10-20'], apis: ['GET /api/orders/:id', '/api/orders/all'], cases: ['TC-1.1', 'TC-1.2'] });
    expect(stays.parts.map(([name]) => name)).toEqual(['What happens', 'Steps', 'Cause', 'Evidence']);
    expect(JSON.stringify(stays)).not.toContain('belongs to a bug');
    expect(Object.fromEntries(total.parts)).toMatchObject({ Steps: '1. Open Orders\n2. Read the total', Expected: '14 — Basis: PM', Actual: '18', Cause: 'sums drafts (`total.js:7`).' });
    expect(bugsOf({ note: '# KEY-5\n\n### Suspected bugs\n- [ ] \n' })).toEqual([]);
  });

  it('are cards in a tab of the documents', async () => {
    const entry = (path: string, kind: string) => ({ path, kind, modified: '2027-01-01', features: ['KEY-4'] });
    const files: Record<string, string> = { 'notes/KEY-4.md': NOTE, 'writes/KEY-4.drafts.md': DRAFTS, 'writes/KEY-4.md': WRITES };
    const documents = [entry('notes/KEY-4.md', 'note'), entry('writes/KEY-4.drafts.md', 'writes'), entry('writes/KEY-4.md', 'writes')];
    render(<DocumentsView documents={documents} read={async (path) => files[path]} />);

    fireEvent.click(screen.getByRole('tab', { name: 'Bugs' }));

    expect(await screen.findByText('Filed as KEY-9')).toBeTruthy();
    expect(screen.getByText('Duplicate of KEY-2')).toBeTruthy();
    expect(screen.queryByText('The row stays.')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /a deleted order stays/ }));
    expect(screen.getByText('The row stays.')).toBeTruthy();
    expect(screen.getByText('client/src/List.jsx:10-20')).toBeTruthy();
  });
});
