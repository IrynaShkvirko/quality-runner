import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { DocumentsView } from '../DocumentsView';

afterEach(cleanup);

const entry = (path: string, kind: string, modified: string, features: string[]) => ({ path, kind, modified, features });
const DOCUMENTS = [
  entry('context/KEY-1.md', 'context', '2027-01-01', ['KEY-1']),
  entry('context/KEY-2.md', 'context', '2026-12-01', ['KEY-2']),
  entry('notes/KEY-2.md', 'note', '2026-12-01', ['KEY-2']),
  entry('cases/tags.md', 'test_cases', '2026-11-01', []),
];
const read = async (path: string) => `text of ${path}`;

describe('the documents of a feature', () => {
  it('are picked once for every tab', async () => {
    render(<DocumentsView documents={DOCUMENTS} read={read} />);

    expect(await screen.findByText('text of context/KEY-1.md')).toBeTruthy();
    expect(screen.queryByRole('tab', { name: 'Feature notes' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'KEY-2' }));
    expect(await screen.findByText('text of context/KEY-2.md')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Other' }));
    expect(screen.getByText('No context file yet.')).toBeTruthy();
    fireEvent.click(screen.getByRole('tab', { name: 'Test cases' }));
    expect(await screen.findByText('text of cases/tags.md')).toBeTruthy();
  });

  it('say why a feature has no test plan', () => {
    render(<DocumentsView documents={DOCUMENTS} read={read} />);

    fireEvent.click(screen.getByRole('tab', { name: 'Test plan' }));

    expect(screen.getByText(/^No test plan for KEY-1 yet\. A run writes one/)).toBeTruthy();
  });

  it('still open a feature note that a card asks for', async () => {
    render(<DocumentsView documents={DOCUMENTS} read={read} initial="notes/KEY-2.md" />);

    expect(await screen.findByText('text of notes/KEY-2.md')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'KEY-2' }).getAttribute('aria-current')).toBe('true');
    fireEvent.click(screen.getByRole('tab', { name: 'Context' }));
    expect(await screen.findByText('text of context/KEY-2.md')).toBeTruthy();
  });
});
