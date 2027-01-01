import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PermissionCard } from '../PermissionCard';

afterEach(cleanup);

describe('PermissionCard', () => {
  it('allows once, allows all or denies', () => {
    const onDecide = vi.fn();
    render(<PermissionCard request={{ id: 'p1', tool: 'Bash', input: { command: 'ls' } }} phase="Execute" disabled={false} onDecide={onDecide} />);

    for (const name of ['Allow once', 'Allow all until Execute ends', 'Deny']) fireEvent.click(screen.getByRole('button', { name }));

    expect(onDecide.mock.calls).toEqual([[true], [true, true], [false]]);
  });

  it('names what asks, and does not name a phase that a run does not have', () => {
    render(<PermissionCard request={{ id: 'p1', tool: 'Bash', input: { command: 'ls', description: 'List' } }} disabled={false} onDecide={vi.fn()} />);

    expect(screen.getByRole('heading').textContent).toBe('Allow this Bash call?');
    for (const part of ['command', 'ls', 'description', 'List']) expect(screen.getByText(part)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Allow all until it stops' })).toBeTruthy();
  });
});
