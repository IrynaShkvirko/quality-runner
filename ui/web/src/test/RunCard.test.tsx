import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Launch } from '../api';
import { RunCard } from '../RunCard';

const step = (id: string, state: 'running' | 'done', detail: string) => ({
  id, parent: '', name: 'Read', detail, state, started: 100, ended: state === 'done' ? 101 : null,
});

const launch: Launch = {
  id: 'a', command: 'run', state: 'finished', message: '', resume: '', name: 'KEY-4 · Dashboard', run: 'r1',
  started: 100, ended: 165, steps: [step('1', 'done', 'notes.md')],
};

const timeline = async () => ({
  waiting: true,
  phases: [
    { id: 'P1', name: 'Explore', state: 'done' as const },
    { id: 'P2', name: 'Define', state: 'waiting' as const },
  ],
});

afterEach(cleanup);

describe('RunCard', () => {
  it('shows the phase, the time, what the run spent and opens the run', async () => {
    const open = vi.fn();
    const row = { counts: [], unsplit: '', total: '1.2M', cost: '$0.40' };
    const usage = async () => ({ columns: [], priced: true, runs: [{ id: 'r1', status: '', note: '', usage: row, phases: [] }] });
    render(<RunCard launch={launch} status="The session ended" waiting readTimeline={timeline} readUsage={usage} onOpen={open} />);

    expect(await screen.findByText('Define 2/2')).toBeTruthy();
    expect(await screen.findByText('tokens 1.2M')).toBeTruthy();
    expect(screen.getByText('cost $0.40')).toBeTruthy();
    expect(screen.getByText('elapsed 1m 5s')).toBeTruthy();
    expect(screen.getByText('KEY-4')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Open run' }));
    expect(open).toHaveBeenCalledWith('r1');
  });

  it('shows the step in progress, and no counts or Open run before there is a journal', () => {
    const running: Launch = { ...launch, state: 'running', run: '', ended: null, steps: [step('1', 'running', 'spec.md')] };
    render(<RunCard launch={running} status="Running…" waiting={false} readTimeline={timeline} />);

    expect(screen.getByTitle('Read spec.md').textContent).toBe('Read spec.md');
    expect(screen.queryByText(/^tokens/)).toBeNull();
    expect(screen.queryByRole('button', { name: 'Open run' })).toBeNull();
  });

  it('counts the earlier steps that the server no longer sends, and says so', () => {
    render(<RunCard launch={{ ...launch, hidden: 12 }} status="The session ended" waiting={false} readTimeline={timeline} />);

    expect(screen.getByText('13 steps')).toBeTruthy();
    expect(screen.getByText('12 earlier steps are not shown.')).toBeTruthy();
  });

  it('shows how long each phase worked, over all its sessions', async () => {
    const session = (phase: string, started: number, ended: number | null, state: 'finished' | 'stopped' = 'finished') => ({
      session: 'a', phase, state, model: '', started, ended, cost_usd: 0, calls: [],
    });
    // Explore was answered and went on in a second session; a session cut off by a restart has no known end.
    const sessions = [session('Explore', 100, 160), session('Explore', 900, 940), session('Define', 1000, null, 'stopped')];
    render(<RunCard launch={{ ...launch, sessions }} status="The session ended" waiting={false} readTimeline={timeline} />);

    expect((await screen.findByText('1m 40s')).closest('li')?.textContent).toContain('Explore');
    expect(screen.getAllByTitle(/^Time worked/)).toHaveLength(1);
  });

  it('counts on while a phase runs', async () => {
    const sessions = [{ session: 'a', phase: 'Define', state: 'running' as const, model: '', started: Date.now() / 1000 - 65, ended: null, cost_usd: 0, calls: [] }];
    render(<RunCard launch={{ ...launch, state: 'running', ended: null, sessions }} status="Running…" waiting={false} readTimeline={timeline} />);

    expect((await screen.findByTitle(/^Time worked/)).textContent).toMatch(/^1m [56]s$/);
  });
});
