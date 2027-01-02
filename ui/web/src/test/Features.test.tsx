import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { DocumentEntry } from '../api';
import { DocumentsView } from '../DocumentsView';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

/** The list folds what is older than a month, so the tests say what day it is. */
const today = () => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2027-01-02T12:00:00Z'));
};

const entry = (path: string, kind: string, modified: string, features: string[]) => ({ path, kind, modified, features });
const DOCUMENTS = [
  entry('context/KEY-1.md', 'context', '2027-01-01', ['KEY-1']),
  entry('context/KEY-2.md', 'context', '2026-12-10', ['KEY-2']),
  entry('notes/KEY-2.md', 'note', '2026-12-10', ['KEY-2']),
  entry('cases/tags.md', 'test_cases', '2026-11-01', []),
];
const read = async (path: string) => `text of ${path}`;

describe('the documents of a feature', () => {
  beforeEach(today);

  it('are picked once for every tab', async () => {
    render(<DocumentsView documents={DOCUMENTS} read={read} />);

    expect(await screen.findByText('text of context/KEY-1.md')).toBeTruthy();
    expect(screen.queryByRole('tab', { name: 'Feature notes' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /^KEY-2/ }));
    expect(await screen.findByText('text of context/KEY-2.md')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Shared files' }));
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
    expect(screen.getByRole('button', { name: /^KEY-2/ }).getAttribute('aria-current')).toBe('true');
    fireEvent.click(screen.getByRole('tab', { name: 'Context' }));
    expect(await screen.findByText('text of context/KEY-2.md')).toBeTruthy();
  });
});

describe('the list of features', () => {
  const LIST: DocumentEntry[] = [
    { ...entry('cases/KEY-1.md', 'test_cases', '2027-01-01T10:00:00Z', ['KEY-1']), cases: ['TC-1.1', 'TC-1.2'], titles: { 'KEY-1': 'Related posts' } },
    { ...entry('notes/KEY-1.md', 'note', '2027-01-01T09:00:00Z', ['KEY-1']), bugs: ['BUG-1'] },
    { ...entry('context/KEY-2.md', 'context', '2026-10-01T00:00:00Z', ['KEY-2']), titles: { 'KEY-2': 'Comments' } },
  ];

  it('names each one with its counts, folds the older ones and finds them by title', () => {
    today();
    render(<DocumentsView documents={LIST} read={read} />);

    expect(screen.getByRole('button', { name: /^KEY-1 · Related posts/ }).textContent).toContain('2 cases · 1 bug · yesterday');
    expect(screen.getByRole('tab', { name: /^Test cases\s*2$/ })).toBeTruthy();
    expect(screen.queryByRole('button', { name: /^KEY-2/ })).toBeNull();
    fireEvent.change(screen.getByRole('textbox', { name: 'Search features' }), { target: { value: 'comm' } });
    expect(screen.queryByRole('button', { name: /^KEY-1/ })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /^KEY-2 · Comments/ }));
    expect(screen.getByRole('heading', { level: 2, name: 'KEY-2 · Comments' })).toBeTruthy();
  });

  it('is one control too, for a narrow window', async () => {
    render(<DocumentsView documents={LIST} read={read} />);

    fireEvent.change(screen.getByRole('combobox', { name: 'Feature' }), { target: { value: 'KEY-2' } });
    fireEvent.click(screen.getByRole('tab', { name: 'Context' }));

    expect(await screen.findByText('text of context/KEY-2.md')).toBeTruthy();
  });
});
