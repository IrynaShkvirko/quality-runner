import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Connection } from '../api';
import { Connections } from '../Connections';

afterEach(cleanup);

const entry = (status: Connection['status'], summary: string): Connection => ({
  id: 'github',
  name: 'GitHub',
  status,
  summary,
  details: [['Account', 'octo']],
  checked: '2026-12-26T10:00:00+00:00',
});

describe('Connections', () => {
  it('shows each state and checks one again', async () => {
    const read = vi.fn(async (id?: string) => [id ? entry('ok', 'Signed in') : entry('failed', 'Not signed in.')]);
    render(<Connections read={read} />);

    expect(await screen.findByText('✕ Error')).toBeTruthy();
    expect(screen.getByText('GitHub needs attention.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Check again GitHub' }));

    expect(await screen.findByText('✓ Connected')).toBeTruthy();
    expect(read).toHaveBeenLastCalledWith('github');
    expect(screen.getByText('octo')).toBeTruthy();
    expect(screen.getByText('Everything that is set up works.')).toBeTruthy();
  });

  it('lists what needs you first, and keeps the order when a check is repeated', async () => {
    const all = [['a', 'not_configured'], ['b', 'ok'], ['c', 'warning'], ['d', 'failed']] as const;
    const read = async (id?: string) =>
      id ? [{ ...entry('ok', ''), id, name: id }] : all.map(([name, status]) => ({ ...entry(status, ''), id: name, name }));
    render(<Connections read={read} />);
    const names = () => screen.getAllByRole('heading', { level: 2 }).map((name) => name.textContent);

    expect(await screen.findByText('d and c need attention.')).toBeTruthy();
    expect(names()).toEqual(['d', 'c', 'b', 'a']);
    fireEvent.click(screen.getByRole('button', { name: 'Check again d' }));
    expect(await screen.findByText('c needs attention.')).toBeTruthy();
    expect(names()).toEqual(['d', 'c', 'b', 'a']);
  });
});
