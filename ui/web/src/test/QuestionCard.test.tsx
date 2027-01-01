import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Panel } from '../api';
import { QuestionCard } from '../QuestionCard';

const gate = { question: 'Accept all recommendations?', options: ['Accept all recommendations', 'Change some (say which)'] };
const panel: Panel = { facts: [], phases: [], limits: [], artifacts: [{ path: 'notes/promo.md', kind: 'note' }] };
const timeline = async () => ({ waiting: true, phases: [{ id: 'P2', name: 'Define', state: 'waiting' as const }] });

afterEach(cleanup);

describe('QuestionCard', () => {
  it('approves a gate, asks for changes, and opens what the decision is about', async () => {
    const answer = vi.fn();
    const changes = vi.fn();
    const open = vi.fn();
    render(
      <QuestionCard question={gate} disabled={false} onAnswer={answer} ticket="KEY-4" asked={Date.now() / 1000} run="r1"
        readTimeline={timeline} readPanel={async () => panel} onOpenDocument={open} onRequestChanges={changes} />,
    );

    fireEvent.click(await screen.findByRole('button', { name: 'Open the feature note' }));
    expect(open).toHaveBeenCalledWith('notes/promo.md');
    expect(screen.getByText('· Define')).toBeTruthy();
    expect(screen.getByText('· asked just now')).toBeTruthy();
    expect(screen.getByRole('heading').textContent).toBe('Accept all recommendations?');
    expect(screen.getByText('· KEY-4')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Request changes' }));
    expect(changes).toHaveBeenCalled();
    expect(answer).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
    expect(answer).toHaveBeenCalledWith('Accept all recommendations');
  });

  it('does not ask again what the report already asks', () => {
    render(
      <QuestionCard question={gate} stated disabled={false} onAnswer={() => {}}>
        <p>Decision: Accept all recommendations?</p>
      </QuestionCard>,
    );

    expect(screen.getAllByText(/Accept all recommendations\?/)).toHaveLength(1);
    expect(screen.getByRole('button', { name: 'Approve' })).toBeTruthy();
  });

  it('keeps the choices of any other question', () => {
    const answer = vi.fn();
    render(<QuestionCard question={{ question: 'Who reviews?', options: ['One', 'Two'] }} disabled={false} onAnswer={answer} />);

    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull();
    const send = screen.getByRole('button', { name: 'Send answer' }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    expect(screen.getByText('Choose an answer, or write your own below.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Two' }));
    expect(screen.queryByText(/^Choose an answer/)).toBeNull();
    fireEvent.click(send);
    expect(answer).toHaveBeenCalledWith('Two');
  });
});
