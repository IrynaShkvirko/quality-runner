import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { DocumentView } from '../DocumentView';
import { planOf } from '../testPlan';

const PLAN = `# Test plan — KEY-1 · Rename an order

> A note for the writer.

## In scope
- a manager renames an order

## What we check
| Rule | Risk |
|---|---|
| the new name stays after a reload | High |
| a name of 26 characters is refused | Low |

## Open questions
- None
`;

describe('test plan', () => {
  it('reads the rows and the rules', () => {
    const plan = planOf(PLAN)!;

    expect(plan.title).toBe('Test plan — KEY-1 · Rename an order');
    expect(plan.rows.map((row) => row.title)).toEqual(['In scope', 'What we check', 'Open questions']);
    expect(plan.rows[1]!.rules).toEqual([
      { rule: 'the new name stays after a reload', risk: 'High' },
      { rule: 'a name of 26 characters is refused', risk: 'Low' },
    ]);
  });

  it('leaves a file in another form as it is', () => {
    expect(planOf('# Notes\n\n## Something\ntext')).toBeNull();
  });

  it('shows the plan with sentences and risks', async () => {
    render(<DocumentView path="qa-work/test-plans/orders/rename.md" kind="plan" read={async () => PLAN} />);

    expect(await screen.findByText('A manager renames an order')).toBeDefined();
    expect(screen.getByText('The new name stays after a reload')).toBeDefined();
    expect(screen.getByText('High').getAttribute('data-severity')).toBe('high');
  });
});
