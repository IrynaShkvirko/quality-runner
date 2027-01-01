/* What the page's own controls do, whichever part of the page holds them: each is found by its name in the whole app. */
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Launch } from '../api';
import { App } from '../App';

const launch: Launch = { id: 'a', command: 'run', state: 'finished', message: '', resume: '' };

/** Opens the app on `shown` and returns what it asked the server for, reads and posts apart. */
function open(shown: Launch | null = null) {
  const read: string[] = [];
  const posted: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (target: string, options?: RequestInit) => {
    if (target === '/api/stream') return new Response(new ReadableStream());
    if (options?.method === 'POST') {
      posted.push(`${target} ${options.body as string}`);
      return new Response('{}', { status: 202 });
    }
    read.push(target);
    return new Response(JSON.stringify({ runs: [], documents: [], launch: shown }));
  }));
  render(<App />);
  fireEvent.change(screen.getByLabelText('Token'), { target: { value: 'secret' } });
  fireEvent.click(screen.getByRole('button', { name: 'Open' }));
  return { read, posted };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  delete document.documentElement.dataset.theme;
});

describe('the controls around the page', () => {
  it('collapses the runs list and brings it back', async () => {
    open();
    fireEvent.click(await screen.findByRole('button', { name: 'Collapse sidebar' }));
    expect(screen.queryByLabelText('Search runs')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Expand sidebar' }));
    expect(screen.getByLabelText('Search runs')).toBeTruthy();
  });

  it('starts with the runs list closed in a narrow window', async () => {
    vi.stubGlobal('matchMedia', () => ({ matches: true }));
    open();
    fireEvent.click(await screen.findByRole('button', { name: 'Expand sidebar' }));
    expect(screen.getByLabelText('Search runs')).toBeTruthy();
  });

  it('switches the theme and keeps it for the next visit', async () => {
    open();
    fireEvent.click(await screen.findByRole('button', { name: 'Light theme' }));
    expect(document.documentElement.dataset.theme).toBe('light');

    cleanup();
    delete document.documentElement.dataset.theme;
    render(<App />);
    // Already on the token screen, before the bar with the switch is there.
    expect(document.documentElement.dataset.theme).toBe('light');
    cleanup();
    open();
    expect(await screen.findByRole('button', { name: 'Dark theme' })).toBeTruthy();
    expect(document.documentElement.dataset.theme).toBe('light');
  });

  it('reads the runs again when Live is pressed', async () => {
    const { read } = open();
    const live = await screen.findByRole('button', { name: /Live/ });
    // The feed's first answer reads everything once more by itself.
    await waitFor(() => expect(read.filter((target) => target === '/api/runs')).toHaveLength(2));

    fireEvent.click(live);
    await waitFor(() => expect(read.filter((target) => target === '/api/runs')).toHaveLength(3));
  });
});

describe('the controls of a started run', () => {
  it('takes a queued run out of the queue', async () => {
    const { posted } = open({ ...launch, state: 'queued' });
    fireEvent.click(await screen.findByRole('button', { name: 'Remove from queue' }));
    await waitFor(() => expect(posted).toEqual(['/api/launch/stop {"id":"a"}']));
  });

  it('holds the next phase while a check fails, and checks again when asked', async () => {
    const { posted } = open({ ...launch, can_next: false, checks: [{ name: 'writes', ok: false, detail: 'no source' }] });
    fireEvent.click(await screen.findByRole('button', { name: 'Check again and start next phase' }));
    await waitFor(() => expect(posted).toEqual(['/api/launch/next {"id":"a"}']));
    expect(screen.queryByRole('button', { name: 'Start next phase' })).toBeNull();
  });

  it('says that every action is allowed, only while the phase runs', async () => {
    const said = 'All actions are allowed until this phase ends.';
    open({ ...launch, state: 'running', allow_all: true });
    expect(await screen.findByText(said)).toBeTruthy();

    cleanup();
    open({ ...launch, allow_all: true });
    expect(await screen.findByText('The session ended', { selector: '.launch-state' })).toBeTruthy();
    expect(screen.queryByText(said)).toBeNull();
  });

  it('sends a message to the next phase, or to the one that ended', async () => {
    const { posted } = open({ ...launch, can_next: true, hands_over: true });
    const write = async (text: string) => {
      fireEvent.change(await screen.findByLabelText('Message'), { target: { value: text } });
      fireEvent.click(screen.getByRole('button', { name: 'Send' }));
    };
    await write('Skip the slow cases');
    await waitFor(() => expect(posted).toEqual(['/api/launch/next {"id":"a","message":"Skip the slow cases"}']));
    await waitFor(() => expect((screen.getByLabelText('Message') as HTMLTextAreaElement).value).toBe(''));

    fireEvent.click(screen.getByLabelText('The phase that ended'));
    await write('Why did TC-3 fail?');
    await waitFor(() => expect(posted[1]).toBe('/api/launch/answer {"id":"a","answer":"Why did TC-3 fail?"}'));
  });

  it('asks where a message goes only when the phase is over', async () => {
    open({ ...launch, can_next: true, hands_over: false });
    expect(await screen.findByLabelText('Message')).toBeTruthy();
    expect(screen.queryByText('Send to')).toBeNull();
  });

  it('says that a fresh session goes on with the plan', async () => {
    open({ ...launch, state: 'running', batches: 1 });
    expect(await screen.findByText(/a fresh one goes on with the rest of the plan/)).toBeTruthy();
  });

  it('says which phase closed before this one started by itself', async () => {
    open({ ...launch, state: 'running', started_after: 'Explore' });
    expect(await screen.findByText(/^Explore closed and its checks passed, so the next phase started by itself/)).toBeTruthy();
  });
});
