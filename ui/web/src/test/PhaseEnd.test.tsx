import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Launch, Phase } from '../api';
import { PhaseEnd } from '../PhaseEnd';

const launch: Launch = { id: 'a', command: 'run', state: 'finished', message: '', resume: '', run: 'r1', can_next: true };
const NAMES = ['Explore', 'Define', 'Design', 'Verify', 'Execute', 'Report'];
const timeline = (...states: Phase['state'][]) => async () => ({
  waiting: false, phases: NAMES.map((name, index) => ({ id: `P${index + 1}`, name, state: states[index] ?? ('pending' as const) })),
});
const show = (more: Partial<Launch>, ...states: Phase['state'][]) =>
  render(<PhaseEnd launch={{ ...launch, ...more }} disabled={false} readTimeline={timeline(...states)} onNext={vi.fn()} />);

afterEach(cleanup);

describe('PhaseEnd', () => {
  it('says which phase comes next, past the ones that are not in the run', async () => {
    const { container } = show({ checks: [{ name: 'writes', ok: true, detail: '' }] }, 'done', 'done', 'skipped');
    expect(await screen.findByText('Verify')).toBeTruthy();
    expect(container.textContent).toBe('1 of 1 checks passedStart next phaseNext: Verify checks the test cases against the code.');
  });

  it('names Execute again between its batches', async () => {
    show({}, 'done', 'done', 'done', 'done', 'running');
    expect(await screen.findByText('Execute')).toBeTruthy();
  });

  it('offers nothing to a run that has to be answered or that failed', () => {
    for (const more of [{ can_next: false }, { state: 'failed' as const }, { question: { question: 'Which?', options: [] } }]) {
      const { container, unmount } = show(more);
      expect(container.textContent).toBe('');
      unmount();
    }
  });
});
