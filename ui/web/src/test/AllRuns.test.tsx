import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AllRuns } from '../AllRuns';
import type { Launch, Run, Usage } from '../api';

const run: Run = { id: '2026-01-02-promo-web', name: 'KEY-4 · Promo codes', modified: '2026-01-02T10:00:00Z', has_events: true, date: '2026-01-02', status: 'closed', platform: 'web', env: 'local', build: '', modules: [], phases: [], sessions: 3, branch: 'feat/promo' };
const launch: Launch = { id: 's1', key: 'k1', command: '/quality-runner:quality-runner KEY-5 web', state: 'failed', message: '', resume: '' };
const usage: Usage = { columns: [], priced: false, runs: [{ id: run.id, status: 'closed', note: '', phases: [], usage: { counts: [], unsplit: '', total: '1.2M', cost: '' } }] };

afterEach(cleanup);

describe('AllRuns', () => {
  it('lists every run, filters, searches and opens one', async () => {
    const open = vi.fn();
    const started = vi.fn();
    render(<AllRuns runs={[run]} launches={[launch]} readUsage={async () => usage} onOpen={open} onLaunch={started} />);

    expect(await screen.findByText('1.2M')).toBeTruthy();
    const closed = screen.getByRole('row', { name: /KEY-4/ });
    expect(closed.textContent).toContain('Closed');
    expect(closed.textContent).toContain('feat/promo');
    expect(screen.queryByRole('columnheader', { name: 'Cost' })).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Waiting for you' }));
    expect(screen.queryByText('Promo codes')).toBeNull();
    expect(screen.getByRole('row', { name: /KEY-5/ }).textContent).toContain('Failed');
    fireEvent.click(screen.getByRole('button', { name: 'KEY-5 web' }));
    expect(started).toHaveBeenCalledWith('k1');

    fireEvent.click(screen.getByRole('button', { name: 'All' }));
    fireEvent.change(screen.getByRole('textbox', { name: 'Search by title or ID' }), { target: { value: 'key-4' } });
    fireEvent.click(screen.getByRole('button', { name: 'Promo codes' }));
    expect(open).toHaveBeenCalledWith(run.id);
    expect(screen.queryByText('KEY-5 web')).toBeNull();
  });
});
