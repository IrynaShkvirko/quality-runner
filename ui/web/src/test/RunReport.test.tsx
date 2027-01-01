import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { byButton, capital, RunReport, unasked } from '../RunReport';

afterEach(cleanup);

const report = (security: string) =>
  [
    '**Conclusion:** renaming works.',
    '',
    'Security backlog: 0',
    'Module matrix: skipped',
    'Context freshness: unchanged',
    'Tokens: P6 1k',
    security,
    '',
    'Details: note §6',
  ].join('\n');

describe('RunReport', () => {
  it('folds the technical lines away and keeps the rest', () => {
    const { container } = render(<RunReport message={report('Security: quarantined 0 · blocked commands 0')} />);

    const details = container.querySelector('details')!;
    expect(details.open).toBe(false);
    expect([...details.querySelectorAll('p')].map((line) => line.textContent)).toEqual([
      'Context freshness: Unchanged',
      'Tokens: P6 1k',
      'Security: Quarantined 0 · blocked commands 0',
    ]);
    expect(screen.getByText('Run details')).toBeTruthy();
    expect(screen.getByText('Module matrix: Skipped').tagName).toBe('P');
    expect(screen.getByText('Details: Note, section 6')).toBeTruthy();
  });

  it('starts the text after a label with a capital letter, unless the word is written its own way', () => {
    expect(capital('**Conclusion:** the filter works.')).toBe('**Conclusion:** The filter works.');
    expect(capital('- **Expected:** only drafts')).toBe('- **Expected:** Only drafts');
    expect(capital('**Decision:** iPhone only?')).toBe('**Decision:** iPhone only?');
  });

  it('says there is something to check inside', () => {
    render(<RunReport message={report('Security: quarantined 2 (kept 2)')} />);
    expect(screen.getByText('Run details · ⚠ check')).toBeTruthy();
  });

  it('shows a message without those lines as it is', () => {
    const { container } = render(<RunReport message="Done." />);
    expect(container.querySelector('details')).toBeNull();
    expect(screen.getByText('Done.')).toBeTruthy();
  });
});

describe('the next step', () => {
  it('points to the button where a session wrote the command to type', () => {
    const typed = '**NEXT:** Next Define: `/quality-runner:quality-runner PROJ-1 --env local` in a fresh session in this worktree (/work/blog). Recommended model: opus.';
    const newer = '**NEXT:** Define: run /quality-runner:quality-runner PROJ-1 in a fresh session in this worktree (/work/blog).';

    for (const line of [typed, newer]) expect(byButton(line)).toBe('**NEXT:** Define. Press **Start next phase** to go on.');
    expect(byButton('**NEXT:** Press **Start next phase**')).toBe('**NEXT:** Press **Start next phase**');
    expect(byButton('P1 closed and committed (abc1234).')).toBe('P1 closed and committed (abc1234).');
  });
});

describe('a report beside its question', () => {
  it('leaves out only the line that asks nothing more than the question', () => {
    const question = 'Accept all recommendations?';
    expect(unasked('**Conclusion:** 12 cases.\n\n**Decision:** accept all recommendations?', question)).toBe('**Conclusion:** 12 cases.');
    const more = '**Decision:** Accept all recommendations? R4 is a bug.';
    expect(unasked(more, question)).toBe(more);
    expect(unasked('a\n\nb', '')).toBe('a\n\nb');
  });
});
