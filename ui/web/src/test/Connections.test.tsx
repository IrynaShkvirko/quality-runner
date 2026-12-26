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
    fireEvent.click(screen.getByRole('button', { name: 'Check again GitHub' }));

    expect(await screen.findByText('✓ Connected')).toBeTruthy();
    expect(read).toHaveBeenLastCalledWith('github');
    expect(screen.getByText('octo')).toBeTruthy();
  });
});
