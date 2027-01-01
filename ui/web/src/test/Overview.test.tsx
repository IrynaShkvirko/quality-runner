import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Launch, Run, Summary } from '../api';
import { Overview } from '../Overview';

afterEach(cleanup);

const summary: Summary = {
  active: [{ id: 'orders-web', phase: 'P1 Explore', waiting: true, modified: '2026-12-26T10:00:00+00:00' }],
  finished: 2,
  tokens: '1.5k',
  cost: '',
  events: [
    { run: 'orders-web', ts: '2026-12-26T10:01:00Z', type: 'gate', text: 'Scope right?' },
    { run: 'orders-web', ts: '2026-12-26T10:00:00Z', type: 'agent', text: 'Launched code-mapper' },
  ],
};

describe('Overview', () => {
  it('counts what waits, opens a run and filters the events', async () => {
    const onOpen = vi.fn();
    render(<Overview runs={[]} launches={[]} read={async () => summary} onOpen={onOpen} onShowRun={() => {}} />);

    const figures = await screen.findByRole('list', { name: 'Key figures' });
    expect(figures.textContent).toContain('Waiting for you1');
    fireEvent.click(screen.getByRole('button', { name: /orders-web/ }));
    expect(onOpen).toHaveBeenCalledWith('orders-web');
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'gate' } });
    expect(screen.queryByText(/Launched code-mapper/)).toBeNull();
    expect(screen.getByText(/Scope right\?/)).toBeTruthy();
  });

  it('puts each run in its group, waiting ones first, and counts them the same way', async () => {
    const journal = (id: string, more: Partial<Run>): Run => ({
      id, status: 'in-progress', modified: '2026-01-01T10:00:00Z', has_events: false, date: '', platform: '', env: '', build: '', modules: [], phases: [], ...more,
    });
    const started = (key: string, more: Partial<Launch>): Launch => ({ id: key, key, command: `run ${key}`, state: 'finished', message: '', resume: '', ...more });
    const show = vi.fn();
    render(
      <Overview
        runs={[journal('orders-web', { waiting: true }), journal('old', { stage: 'Verify 4/6' }), journal('gone', { status: 'closed' })]}
        launches={[started('failed', { state: 'failed' }), started('going', { state: 'running' }), started('tests', { automate: true })]}
        parallel={2} read={async () => summary} onOpen={() => {}} onShowRun={show}
      />,
    );
    await screen.findByRole('list', { name: 'Key figures' });

    const names = (group: string) => within(screen.getByRole('region', { name: group })).getAllByRole('button').map((run) => run.textContent);
    expect(names('Waiting for you').sort()).toEqual(['orders-web', 'run failed']);
    expect(names('Working')).toEqual(['run going']);
    expect(names('Unfinished')).toEqual(['old']);
    // A closed run of another session is counted, but listed only under All runs.
    expect(names('Finished, started from this page')).toEqual(['run tests']);
    const figures = screen.getByRole('list', { name: 'Key figures' }).textContent;
    for (const figure of ['Waiting for you2', 'Web runs now1 of 2', 'Open runs1', 'Finished runs2', 'Tokens today (UTC)1.5k']) expect(figures).toContain(figure);
    expect(screen.getByRole('row', { name: /orders-web/ }).textContent).toContain('P1 Explore');

    fireEvent.click(screen.getByRole('button', { name: 'run going' }));
    expect(show).toHaveBeenCalledWith('going');
  });
});
