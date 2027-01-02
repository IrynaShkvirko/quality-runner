import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Launch, Run } from '../api';
import { launchStatus, runStatus } from '../runStatus';
import { formatRelative } from '../RunRow';
import { Sidebar } from '../Sidebar';

const now = new Date('2026-12-29T12:00:00Z');
const run: Run = {
  id: '2026-12-29-blogs-web', status: 'in-progress', modified: '2026-12-29T11:59:00Z', has_events: true, date: '2026-12-29',
  platform: 'web', env: 'dev', build: '', modules: [], phases: [], stage: 'Verify 4/6',
};
const launch: Launch = { id: 'a', command: 'run', state: 'finished', message: '', resume: '' };

afterEach(cleanup);

describe('the state of a run', () => {
  it('is what its journal says for a run of another session', () => {
    expect(runStatus(run, now)).toEqual({ group: 'working', label: 'Verifying 4/6', tone: 'live' });
    expect(runStatus({ ...run, active: '2026-12-29T09:00:00Z' }, now)).toEqual({ group: 'unfinished', label: 'Paused at Verify 4/6', tone: 'idle' });
    expect(runStatus({ ...run, waiting: true }, now).label).toBe('Needs decision');
    expect(runStatus({ ...run, status: 'closed' }, now)).toEqual({ group: 'settled', label: 'Closed', tone: 'ok' });
    expect(runStatus({ ...run, status: 'provisional' }, now).label).toBe('Provisional');
  });

  it('is what its session says for the started run', () => {
    const state = (more: Partial<Launch>, own?: Run) => launchStatus({ ...launch, ...more }, own).label;
    expect(state({ state: 'running' }, run)).toBe('Verifying 4/6');
    expect(state({ state: 'running' })).toBe('Working');
    expect(state({ state: 'running', permissions: [{ id: '1', tool: 'Bash', input: {} }] })).toBe('Needs permission');
    expect(state({ question: { question: 'Which?', options: [] } })).toBe('Needs answer');
    expect(state({ question: { question: 'Approve?', options: ['Accept all recommendations', 'Change'] } })).toBe('Needs decision');
    expect(state({ can_next: false })).toBe('Needs answer');
    expect(state({ checks: [{ name: 'writes', ok: false, detail: '' }] })).toBe('Checks failed');
    expect(state({ state: 'failed' })).toBe('Failed');
    expect(state({ state: 'stopped' })).toBe('Stopped');
    expect(state({ state: 'rate_limited' })).toBe('Rate limited');
    expect(state({}, { ...run, status: 'closed' })).toBe('Closed');
    expect(state({ can_next: true })).toBe('Ready for next phase');
  });

  it('says how long ago in words', () => {
    expect(formatRelative(new Date('2026-12-29T11:59:40Z'), now)).toBe('just now');
    expect(formatRelative(new Date('2026-12-28T23:00:00Z'), now)).toBe('13 hours ago');
  });
});

describe('the run list', () => {
  it('shows each run as a card under its group, and closes Settled', () => {
    const runs = [
      { ...run, name: 'SCRUM-12 · Blogs filtering', repo: 'acme/blogs', branch: 'qa/scrum-12', waiting: true },
      { ...run, id: '2026-12-12-analytics-web', status: 'closed' },
    ];
    render(<Sidebar runs={runs} launches={[]} shownKey="" onLaunch={() => {}} page="run" selectedId="" onPage={() => {}} onRun={() => {}} />);

    const card = screen.getByRole('button', { name: /SCRUM-12/ });
    for (const part of ['acme/blogs', 'qa/scrum-12', 'Needs decision']) expect(card.textContent).toContain(part);
    expect(screen.getByRole('region', { name: 'Waiting for you' }).textContent).toContain('1');

    fireEvent.click(screen.getByRole('button', { name: /Settled/ }));
    expect(screen.queryByText('2026-12-12-analytics-web')).toBeNull();
    fireEvent.change(screen.getByLabelText('Search runs'), { target: { value: 'analytics' } });
    expect(screen.getByText('2026-12-12-analytics-web')).toBeTruthy();
  });
});

describe('several started runs', () => {
  it('gives each its own card and opens the one you pick', () => {
    const picked: string[] = [];
    const launches: Launch[] = [
      { ...launch, id: 'b', key: 'b', name: 'PROJ-2 · Filters', state: 'running' },
      { ...launch, id: 'a', key: 'a', name: 'PROJ-1 · Promo codes' },
    ];
    render(<Sidebar runs={[]} launches={launches} shownKey="b" onLaunch={(key) => picked.push(key)} page="run" selectedId="" onPage={() => {}} onRun={() => {}} />);

    expect(screen.getByRole('button', { name: /PROJ-2/ }).textContent).toContain('Working');
    fireEvent.click(screen.getByRole('button', { name: /PROJ-1/ }));
    expect(picked).toEqual(['a']);
  });
});

describe('a queued run', () => {
  it('says it is queued', () => {
    expect(launchStatus({ ...launch, state: 'queued' })).toEqual({ group: 'working', label: 'Queued', tone: 'idle' });
  });
});

describe('archived runs', () => {
  it('leave the list, and show under the Archived filter', () => {
    const put = vi.fn();
    const runs = [{ id: 'old-run', status: 'closed', date: '', modules: [], phases: [], platform: '', env: '', build: '', modified: '2026-01-01T00:00:00Z', has_events: false, name: 'KEY-1 · Old' }];
    render(<Sidebar runs={runs} launches={[]} shownKey="" onLaunch={() => {}} page="run" selectedId="" onPage={() => {}} onRun={() => {}} archived={['old-run']} onArchive={put} />);
    expect(screen.queryByText('KEY-1 · Old')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Filter runs' }));
    fireEvent.click(screen.getByRole('button', { name: 'Archived' }));
    fireEvent.click(screen.getByRole('button', { name: 'Unarchive KEY-1 · Old' }));

    expect(put).toHaveBeenCalledWith('old-run', false);
  });
});
