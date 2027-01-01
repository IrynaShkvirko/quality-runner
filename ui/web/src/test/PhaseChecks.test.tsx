import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { PhaseChecks } from '../PhaseChecks';

afterEach(cleanup);

describe('PhaseChecks', () => {
  it('names what failed and why, and says nothing before there is a check', () => {
    const { container, rerender } = render(<PhaseChecks checks={[]} />);
    expect(container.textContent).toBe('');

    rerender(<PhaseChecks checks={[{ name: 'check-context secrets', ok: true, detail: '' }]} />);
    expect(screen.getByRole('heading').textContent).toBe('1 of 1 checks passed');

    rerender(<PhaseChecks checks={[{ name: 'check-writes', ok: false, detail: 'no writes file' }]} />);
    expect(screen.getByRole('heading').textContent).toBe('1 of 1 checks failed');
    expect(screen.getByText('no writes file')).toBeTruthy();
  });
});
