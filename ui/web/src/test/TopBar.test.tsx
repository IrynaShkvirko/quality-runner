import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';

const run = (id: string) => ({
  id, status: 'closed', modified: '', has_events: false, date: '', platform: 'web', env: '', build: '', modules: [], phases: [],
});
const launch = { id: 'a', key: 'a', name: 'KEY-4 · Dashboard', command: 'run', state: 'finished', message: '', resume: '' };
const limits = { five_hour: { utilization: 0.4, resets_at: '', status: '' }, seven_day: null, tokens: '1.27M' };

const press = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }));
const heading = () => screen.getByRole('heading', { level: 1 }).textContent;
/** The words of the bar that are marked as the current page. */
const current = () =>
  within(screen.getByRole('navigation', { name: 'Main' })).getAllByRole('button').filter((word) => word.getAttribute('aria-current') === 'true').map((word) => word.textContent);

beforeEach(async () => {
  vi.stubGlobal('fetch', vi.fn(async (target: string) => {
    if (target === '/api/stream') return new Response(new ReadableStream());
    const body: Record<string, object> = {
      '/api/limits': limits,
      '/api/connections': { connections: [] },
      '/api/capabilities': { skills: [], agents: [], guards: [] },
    };
    return new Response(JSON.stringify(body[target] ?? { runs: [run('first'), run('second')], documents: [], launch, launches: [launch] }));
  }));
  render(<App />);
  fireEvent.change(screen.getByLabelText('Token'), { target: { value: 'secret' } });
  press('Open');
  await screen.findByRole('navigation', { name: 'Main' });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe('TopBar', () => {
  it('opens each page and marks the one that is shown', async () => {
    expect(current()).toEqual(['Runs']);
    for (const page of ['Overview', 'Documents', 'Usage', 'Settings', 'Runs']) {
      press(page);
      expect(current()).toEqual([page]);
      expect(screen.getByLabelText('Search runs')).toBeTruthy();
    }
    press('All runs');
    expect(heading()).toBe('All runs');
    expect(current()).toEqual(['Runs']);
  });

  it('has a tab for each page of the settings', async () => {
    press('Settings');
    expect(heading()).toBe('Connections');
    press('Capabilities');
    expect(heading()).toBe('Capabilities');
    press('Config & limits');
    expect(heading()).toBe('Config & limits');
    expect(current()).toEqual(['Settings']);
  });

  it('goes back to the run that was looked at last', async () => {
    fireEvent.click(await screen.findByText('second'));
    press('Usage');
    press('Runs');
    expect(heading()).toBe('second');

    press(/^(?!Archive).*KEY-4 · Dashboard/);
    press('Usage');
    press('Runs');
    expect(heading()).toBe('KEY-4 · Dashboard');
  });

  it('shows how much of the plan is used, and the rest when opened', async () => {
    const plan = screen.getByTitle('Plan');
    await waitFor(() => expect(plan.textContent).toBe('5h 40%Week —'));
    expect(screen.queryByRole('region', { name: 'Plan' })).toBeNull();

    fireEvent.click(plan);
    expect(screen.getByRole('region', { name: 'Plan' }).textContent).toContain('Quality Runner today 1.27M');
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('region', { name: 'Plan' })).toBeNull();
  });
});
