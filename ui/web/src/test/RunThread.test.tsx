import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Launch, ThreadItem } from '../api';
import { RunThread } from '../RunThread';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const launch = { id: 'x', command: 'run', state: 'finished', message: 'The scope is set.', resume: '' } as Launch;
const items: ThreadItem[] = [
  { seq: 0, kind: 'you', text: 'KEY-4 web', files: ['spec.md'] },
  { seq: 1, kind: 'claude', text: 'Reading the ticket.' },
  { seq: 2, kind: 'work', started: 10, ended: 84, calls: [{ name: 'Read', detail: 'notes.md', state: 'failed' }] },
  { seq: 3, kind: 'phase' },
  { seq: 4, kind: 'claude', text: 'The scope is set.' },
];

// jsdom has no scrolling of its own.
HTMLElement.prototype.scrollIntoView = () => {};

describe('RunThread', () => {
  it('shows the conversation and leaves the last words to the report', async () => {
    render(<RunThread launch={launch} asked="KEY-4 web" read={async () => ({ id: 'x', items })} />);

    expect(await screen.findByText('Reading the ticket.')).toBeTruthy();
    expect(screen.getByText('Attached: spec.md')).toBeTruthy();
    expect(screen.getByText('Worked for 1m 14s · 1 step')).toBeTruthy();
    expect(screen.getByText('Next phase')).toBeTruthy();
    expect(screen.queryByText('The scope is set.')).toBeNull();
  });

  it('shows a message the run wrote again only once', async () => {
    const draft =
      'I have not started on TC-1.1 yet. The case has no live verdict, and a test written now would assume the card ' +
      'titles and their order without anyone having seen them. Run Phase 5 first, then start automate for the ticket.';
    const again = `${draft} basis: the automate skill writes tests from cases that were run live.`;
    const twice: ThreadItem[] = [
      { seq: 0, kind: 'you', text: 'automate TC-1.1', files: [] },
      { seq: 1, kind: 'claude', text: draft },
      { seq: 2, kind: 'claude', text: again },
    ];
    const read = async () => ({ id: 'x', items: twice });

    render(<RunThread launch={{ ...launch, message: again }} asked="run" read={read} />);
    expect(await screen.findByText('automate TC-1.1')).toBeTruthy();
    expect(screen.queryByText(/I have not started/)).toBeNull();

    cleanup();
    render(<RunThread launch={{ ...launch, message: 'Done.' }} asked="run" read={read} />);
    expect(await screen.findAllByText(/I have not started/)).toHaveLength(1);
  });

  it('keeps an answered question with what was picked and the rest', async () => {
    const answered: ThreadItem = { seq: 9, kind: 'answered', at: 0, chosen: 'stop', others: ['retry', 'skip'] };
    render(<RunThread launch={launch} asked="run" read={async () => ({ id: 'x', items: [answered] })} />);

    expect(await screen.findByText(/^Answered · \d\d:\d\d$/)).toBeTruthy();
    expect(screen.getByText('stop')).toBeTruthy();
    expect(screen.getByText('Other options (2)')).toBeTruthy();
    expect(screen.getByText('retry')).toBeTruthy();
  });

  it('shows what was asked until there is a conversation to show', () => {
    render(<RunThread launch={{ ...launch, sent: 'Go on' }} asked="KEY-4 web" />);

    expect(screen.getByText('KEY-4 web')).toBeTruthy();
    expect(screen.getByText('Go on')).toBeTruthy();
  });

  it('keeps the card under the message that started the run', async () => {
    render(
      <RunThread launch={launch} asked="KEY-4 web" read={async () => ({ id: 'x', items })}>
        <p>run card</p>
      </RunThread>,
    );

    const later = await screen.findByText('Reading the ticket.');
    const follows = (one: Node, two: Node) => Boolean(one.compareDocumentPosition(two) & Node.DOCUMENT_POSITION_FOLLOWING);
    expect(follows(screen.getByText('Attached: spec.md'), screen.getByText('run card'))).toBe(true);
    expect(follows(screen.getByText('run card'), later)).toBe(true);
  });

  it('brings a new question into view, once', async () => {
    const seen: string[] = [];
    vi.spyOn(HTMLElement.prototype, 'scrollIntoView').mockImplementation(function (this: HTMLElement) {
      seen.push(this.className);
    });
    const thread = (waits: string, state: Launch['state']) => (
      <section className="thread">
        <RunThread launch={{ ...launch, state }} asked="run" read={async () => ({ id: 'x', items })} waits={waits} />
        {waits ? <article className="decision">{waits}</article> : null}
      </section>
    );
    const { rerender } = render(thread('', 'running'));
    await screen.findByText('Reading the ticket.');
    expect(seen).not.toContain('decision');

    rerender(thread('Which?', 'running'));
    expect(seen.filter((name) => name === 'decision')).toHaveLength(1);
    rerender(thread('Which?', 'running'));
    expect(seen.filter((name) => name === 'decision')).toHaveLength(1);
  });
});
