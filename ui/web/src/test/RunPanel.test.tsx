import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Launch, Panel } from '../api';
import { RunPanel } from '../RunPanel';

const launch: Launch = { id: 'a', command: 'run', state: 'finished', message: '', resume: '' };

const panel: Panel = {
  facts: [['Repo', 'owner/shop'], ['Ticket', 'KEY-4']],
  repo_url: 'https://github.com/owner/shop',
  artifacts: [{ path: 'context/KEY-4.md', kind: 'context' }],
  phases: [{ phase: 'P1', total: '1.2M', cost: '$0.40' }],
  limits: [['Budget per run', 'no limit']],
};

afterEach(cleanup);

describe('RunPanel', () => {
  it('shows the sections, opens a document', async () => {
    const open = vi.fn();
    const limits = async () => ({ five_hour: { utilization: 0.45, resets_at: '', status: '' }, seven_day: null, tokens: '0' });
    render(<RunPanel launch={launch} read={async () => panel} documents={0} readTimeline={vi.fn()} readLimits={limits} onOpen={open} />);

    expect(await screen.findByText('1.2M · $0.40')).toBeTruthy();
    expect(await screen.findByText('45% used')).toBeTruthy();
    expect(screen.queryByText('Plan, week')).toBeNull();
    expect(screen.getByRole('link', { name: 'owner/shop' }).getAttribute('href')).toBe(panel.repo_url);
    // Before the run has a journal, every stage is still ahead.
    const stages = screen.getByRole('list', { name: 'Stages' });
    expect(stages.querySelectorAll('[data-state="pending"]')).toHaveLength(6);
    fireEvent.click(screen.getByRole('button', { name: 'Context: KEY-4.md' }));
    expect(open).toHaveBeenCalledWith('context/KEY-4.md');
  });

  it('lists the sessions with what they used and the total', async () => {
    const call = { id: 'c', kind: 'agent' as const, label: 'code-mapper: Map the API', state: 'done' as const, started: 100, ended: 159, tokens: 46200 };
    const row = { session: 'a', phase: 'Explore', state: 'finished' as const, model: 'claude-opus-5-6-20260101', started: 100, ended: 336, cost_usd: 1.5, calls: [call] };
    const sessions = [row, { ...row, phase: 'Define', state: 'stopped' as const, cost_usd: 1.36, calls: [] }];
    render(<RunPanel launch={{ ...launch, sessions }} read={async () => panel} documents={0} readTimeline={vi.fn()} onOpen={vi.fn()} />);

    const list = await screen.findByRole('list', { name: 'Sessions' });
    expect(list.textContent).toContain('Explore · completed · opus-5-6');
    expect(list.textContent).toContain('Define · stopped');
    expect(list.textContent).toContain('3m 56s');
    expect(list.textContent).toContain('59s · 46.2K tok');
    expect(screen.getByText('$2.86')).toBeTruthy();
    // The per-phase token totals make way for the list.
    expect(screen.queryByText('1.2M · $0.40')).toBeNull();
  });
});
