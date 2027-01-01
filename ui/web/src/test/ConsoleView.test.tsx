import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { ConsoleLog, Launch } from '../api';
import { ConsoleView } from '../ConsoleView';

const launch: Launch = { id: 'a', command: 'run', state: 'finished', message: '', resume: '', name: 'KEY-4 · Dashboard' };

const log: ConsoleLog = {
  id: 'a', state: 'finished', dropped: 0, model: 'claude-test', sends: 1, turns: 2, duration_ms: 1500, cost_usd: 0.07,
  input: 8, output: 1639, cache_read: 0, cache_write: 0,
  events: [
    { seq: 0, at: 100, kind: 'message', who: 'claude', text: 'The design is ready.' },
    { seq: 1, at: 101, kind: 'tool', name: 'Read', input: '{"file_path": "notes.md"}', output: 'no such file', state: 'failed', ms: 4 },
    { seq: 2, at: 102, kind: 'system', text: 'init model claude-test' },
  ],
};

const table = () => screen.getByRole('table', { name: 'Events' });
const rows = () => table().querySelectorAll('tbody tr').length;

afterEach(cleanup);

describe('ConsoleView', () => {
  it('shows the session and its events, filtered and searched', async () => {
    const back = vi.fn();
    render(<ConsoleView launch={launch} read={async () => log} onBack={back} onStop={async () => {}} onSend={async () => {}} />);

    expect(await screen.findByText('claude-test')).toBeTruthy();
    expect(screen.getByText('1,639')).toBeTruthy();
    expect(screen.getByText('1 error')).toBeTruthy();
    expect(rows()).toBe(3);
    // The failed call is open and says what it was given; the file's name is on its line too.
    expect(table().querySelector('details')!.open).toBe(true);
    expect(table().querySelector('summary')!.textContent).toBe('Read notes.md');
    expect(screen.getByText('no such file')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Errors' }));
    expect(rows()).toBe(1);
    fireEvent.click(screen.getByRole('button', { name: 'All' }));
    fireEvent.change(screen.getByLabelText('Search events'), { target: { value: 'design' } });
    expect(rows()).toBe(1);
    fireEvent.change(screen.getByLabelText('Search events'), { target: { value: 'nowhere' } });
    expect(screen.getByText('No events match.')).toBeTruthy();
    expect(screen.queryByRole('table')).toBeNull();
    expect((screen.getByRole('button', { name: 'Stop run' }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: /Back to the run/ }));
    expect(back).toHaveBeenCalled();
  });

  it('cuts a long output, and shows all of it when asked', async () => {
    const output = Array.from({ length: 9 }, (_, index) => `line ${index + 1}`).join('\n');
    const long: ConsoleLog = { ...log, events: [{ seq: 0, at: 100, kind: 'tool', name: 'Bash', input: '{\n  "file_path": "notes/promo.md",\n  "content": "a long\n[truncated]', output, state: 'ok', ms: 4 }] };
    render(<ConsoleView launch={launch} read={async () => long} onBack={vi.fn()} onStop={async () => {}} onSend={async () => {}} />);

    const call = (await screen.findByText('Bash')).closest('details')!;
    expect(call.open).toBe(false);
    // The input was cut short by the server; its first text still names the call.
    expect(call.querySelector('summary')!.textContent).toBe('Bash notes/promo.md');
    call.open = true;
    fireEvent.click(screen.getByRole('button', { name: 'Show more' }));
    expect(table().textContent).toContain('line 9');
    fireEvent.click(screen.getByRole('button', { name: 'Show less' }));
    expect(table().textContent).not.toContain('line 7');
  });
});
