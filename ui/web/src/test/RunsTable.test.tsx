import { cleanup, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Run, Usage } from '../api';
import { RunsTable } from '../RunsTable';

const usage = (unsplit: string): Usage => ({
  columns: ['input'],
  priced: false,
  runs: [
    { id: 'old', status: '', note: '', usage: { counts: ['1k'], unsplit, total: '4k', cost: '' }, phases: [] },
    { id: 'new', status: '', note: '', usage: { counts: ['2k'], unsplit: '', total: '2k', cost: '' }, phases: [] },
  ],
});

const rows = () => [...screen.getByRole('table').querySelectorAll('tr')].map((row) => [...row.children].map((cell) => cell.textContent));

afterEach(cleanup);

describe('RunsTable', () => {
  it('has a column for tokens without a split only when a run has some', async () => {
    const { unmount } = render(<RunsTable runs={[]} read={async () => usage('3k')} onOpen={vi.fn()} />);
    await screen.findByRole('table');
    expect(rows()).toEqual([['Run / phase', 'input', 'without a split', 'total'], ['old', '1k', '3k', '4k'], ['new', '2k', '0', '2k']]);

    unmount();
    render(<RunsTable runs={[]} read={async () => usage('')} onOpen={vi.fn()} />);
    await screen.findByRole('table');
    expect(rows()[0]).toEqual(['Run / phase', 'input', 'total']);
  });

  it('shows the runs as bars, the largest first, once there are two to compare', async () => {
    const spent = (id: string, total: string) => ({ id, status: '', note: '', usage: { counts: ['1'], unsplit: '', total, cost: '' }, phases: [] });
    const all = [spent('small', '950'), spent('big', '2.00M'), spent('middle', '500k')];
    const read = (runs: Usage['runs']) => async () => ({ columns: ['input'], priced: false, runs });
    const named = [{ id: 'big', name: 'KEY-4 · Promo codes' }] as Run[];
    const { unmount } = render(<RunsTable runs={named} read={read(all)} onOpen={vi.fn()} />);

    const bars = within(await screen.findByRole('figure')).getAllByRole('listitem');
    expect(bars.map((bar) => bar.textContent)).toEqual(['KEY-4 · Promo codes2.00M', 'middle500k', 'small950']);
    expect(bars.map((bar) => bar.querySelector<HTMLElement>('.meter span')!.style.width)).toEqual(['100%', '25%', '0.0475%']);

    unmount();
    render(<RunsTable runs={named} read={read(all.slice(0, 1))} onOpen={vi.fn()} />);
    await screen.findByRole('table');
    expect(screen.queryByRole('figure')).toBeNull();
  });
});
