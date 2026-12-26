import { cleanup, fireEvent, waitFor, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';

const run = (id: string, status: string) => ({
  id, status, modified: '', has_events: false, date: '2026-08-06', platform: 'web', env: 'dev', build: '',
  modules: ['orders'], phases: ['P1', 'P2'],
});

const answer = (status: number, body: Record<string, unknown>) =>
  vi.fn(async (target: string) => {
    // A feed that stays open and says nothing.
    if (target === '/api/stream' && status === 200) return new Response(new ReadableStream());
    const value = target.startsWith('/api/documents/content')
      ? { document: { content: target.endsWith('.json') ? '{"cases":[1]}' : '# Promo codes' } }
      : target === '/api/usage'
        ? body.usage
        : target.startsWith('/api/runs/')
        ? { run: { timeline: { waiting: true, phases: [{ id: 'P1', name: 'Explore', state: 'waiting' }] } } }
        : target === '/api/documents'
        ? { documents: body.documents ?? [] }
        : body;
    return new Response(JSON.stringify(value), { status });
  });

const open = (token: string) => {
  render(<App />);
  fireEvent.change(screen.getByLabelText('Token'), { target: { value: token } });
  fireEvent.click(screen.getByRole('button', { name: 'Open' }));
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('App', () => {
  it('stays on the token screen when the token is refused', async () => {
    vi.stubGlobal('fetch', answer(401, {}));
    open('wrong');
    expect((await screen.findByRole('alert')).textContent).toBe('That token was not accepted.');
    expect(screen.queryByLabelText('Sidebar')).toBeNull();
  });

  it('sends the token, lists runs, filters them and shows one', async () => {
    const fetch = answer(200, { runs: [run('2026-08-06-orders-web', 'closed'), run('2026-08-05-payments-web', 'in-progress')] });
    vi.stubGlobal('fetch', fetch);
    open(' secret ');

    await screen.findByText('2026-08-06-orders-web');
    expect(fetch).toHaveBeenCalledWith('/api/runs', { headers: { Authorization: 'Bearer secret' } });

    fireEvent.change(screen.getByLabelText('Search runs'), { target: { value: 'payments' } });
    expect(screen.queryByText('2026-08-06-orders-web')).toBeNull();

    fireEvent.click(screen.getByText('2026-08-05-payments-web'));
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('2026-08-05-payments-web');
    expect(await screen.findByText('Waiting for you · Explore 1/1')).toBeTruthy();
    expect(screen.getByRole('list', { name: 'Phases' }).textContent).toBe('Explorewaiting for you');
  });

  it('opens documents by kind, newest first', async () => {
    const entry = (path: string, kind: string, modified: string) => ({ path, kind, modified });
    const fetch = answer(200, {
      runs: [],
      documents: [
        entry('notes/old.md', 'note', '2026-08-01'),
        entry('notes/promo codes.md', 'note', '2026-08-06'),
        entry('cases/promo.json', 'test_cases', '2026-08-06'),
      ],
    });
    vi.stubGlobal('fetch', fetch);
    open('secret');

    fireEvent.click(await screen.findByRole('button', { name: 'Documents' }));
    expect((await screen.findByRole('heading', { level: 1 })).textContent).toBe('Promo codes');
    expect(fetch).toHaveBeenCalledWith('/api/documents/content?path=notes%2Fpromo%20codes.md', expect.anything());

    fireEvent.keyDown(screen.getByRole('tab', { name: /Feature notes/ }), { key: 'ArrowRight' });
    expect(screen.getByRole('tab', { name: /Test cases/ }).getAttribute('aria-selected')).toBe('true');
    expect((await screen.findByText(/"cases"/)).textContent).toBe('{\n  "cases": [\n    1\n  ]\n}');

    fireEvent.click(screen.getByRole('tab', { name: /Reports/ }));
    expect(screen.getByText('No reports yet.')).toBeTruthy();
  });

  it('shows tokens per run and phase, and opens a run from the table', async () => {
    const row = { counts: ['1.2k', '340', '15k', '2.00M'], unsplit: '', total: '2.02M', cost: '' };
    vi.stubGlobal('fetch', answer(200, {
      runs: [run('2026-08-06-orders-web', 'closed')],
      usage: {
        columns: ['input', 'output', 'cache write', 'cache read'],
        priced: false,
        runs: [{ id: '2026-08-06-orders-web', status: 'closed', note: '', usage: row, phases: [{ phase: 'P1', ...row }] }],
      },
    }));
    open('secret');

    fireEvent.click(await screen.findByRole('button', { name: 'Token usage' }));
    const table = await screen.findByRole('table');
    expect(table.textContent).toContain('P11.2k34015k2.00M2.02M');
    expect(table.textContent).not.toContain('cost');

    fireEvent.click(within(table).getByRole('button', { name: '2026-08-06-orders-web' }));
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('2026-08-06-orders-web');
  });

  it('updates by itself, and asks for the new token after a server restart', async () => {
    let feed!: ReadableStreamDefaultController<Uint8Array>;
    let runs = [run('2026-08-06-orders-web', 'in-progress')];
    let restarted = false;
    vi.stubGlobal('fetch', vi.fn(async (target: string) => {
      if (restarted) return new Response('{}', { status: 401 });
      if (target === '/api/stream') {
        return new Response(new ReadableStream<Uint8Array>({ start: (controller) => void (feed = controller) }));
      }
      return new Response(JSON.stringify(target === '/api/documents' ? { documents: [] } : { runs }));
    }));
    open('secret');
    expect(await screen.findByText('● Live')).toBeTruthy();

    runs = [...runs, run('2026-08-07-promo-web', 'in-progress')];
    feed.enqueue(new TextEncoder().encode('event: change\ndata: {}\n\n'));
    expect(await screen.findByText('2026-08-07-promo-web')).toBeTruthy();

    restarted = true;
    feed.close();
    expect(await screen.findByText('● Reconnecting…')).toBeTruthy();
    expect((await screen.findByRole('alert', {}, { timeout: 3000 })).textContent).toBe(
      'The server restarted. Paste its new token.',
    );
    expect(screen.getByLabelText('Token')).toBeTruthy();
  });

  it('starts a run with the typed arguments, shows a refusal, and stops it', async () => {
    let launch: object | null = null;
    const posted: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (target: string, options?: RequestInit) => {
      if (target === '/api/stream') return new Response(new ReadableStream());
      if (options?.method === 'POST') {
        posted.push(`${target} ${options.body as string}`);
        if (posted.length === 1) return new Response('{"error": "unknown environment"}', { status: 400 });
        const state = target.endsWith('stop') ? 'stopped' : 'running';
        launch = { id: 'a', command: '/quality-runner:quality-runner Promo web', state, message: '', resume: 'claude' };
        return new Response('{}', { status: 202 });
      }
      return new Response(JSON.stringify({ runs: [], documents: [], launch }));
    }));
    open('secret');

    fireEvent.change(await screen.findByLabelText('Run arguments'), { target: { value: 'Promo web' } });
    fireEvent.click(screen.getByRole('button', { name: 'Start' }));
    expect((await screen.findByRole('alert')).textContent).toBe('unknown environment');

    fireEvent.click(screen.getByRole('button', { name: 'Start' }));
    expect(await screen.findByText('Running…')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Stop' }));
    expect(await screen.findByText('Stopped')).toBeTruthy();
    expect(posted).toEqual([
      '/api/launch {"arguments":"Promo web"}',
      '/api/launch {"arguments":"Promo web"}',
      '/api/launch/stop {}',
    ]);
  });

  it('shows the steps as they happen, reading only the started run', async () => {
    let feed!: ReadableStreamDefaultController<Uint8Array>;
    const asked: string[] = [];
    const step = { id: 'a', parent: '', name: 'Agent', detail: 'code-mapper', state: 'running', started: 1, ended: null };
    const child = { ...step, id: 'b', parent: 'a', name: 'Read', detail: 'notes.md', state: 'done', ended: 3 };
    let steps: object[] = [step];
    vi.stubGlobal('fetch', vi.fn(async (target: string) => {
      if (target === '/api/stream') return new Response(new ReadableStream({ start: (c) => void (feed = c) }));
      asked.push(target);
      const launch = { id: 'x', command: 'run', state: 'running', message: '', resume: '', steps, hidden: 0 };
      return new Response(JSON.stringify({ runs: [], documents: [], launch }));
    }));
    open('secret');
    expect(await screen.findByText('1 step')).toBeTruthy();
    await screen.findByText('● Live');

    await new Promise((resolve) => setTimeout(resolve, 20));
    asked.length = 0;
    steps = [step, child];
    feed.enqueue(new TextEncoder().encode('event: change\ndata: {"runs": [], "documents": false, "launch": true}\n\n'));

    expect(await screen.findByText('2 steps')).toBeTruthy();
    expect(screen.getByRole('list', { name: 'Used by code-mapper' }).textContent).toContain('notes.md');
    expect(asked).toEqual(['/api/launch']);
  });

  it('answers the question a run waits on', async () => {
    const question = { question: 'Is the scope right?', options: ['Yes', 'No, change it'] };
    let launch: object = { id: 'a', command: 'run', state: 'finished', message: 'The report', resume: 'claude', question };
    const posted: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (target: string, options?: RequestInit) => {
      if (target === '/api/stream') return new Response(new ReadableStream());
      if (options?.method === 'POST') {
        posted.push(`${target} ${options.body as string}`);
        launch = { ...launch, state: 'running', question: null };
        return new Response('{}', { status: 202 });
      }
      return new Response(JSON.stringify({ runs: [], documents: [], launch }));
    }));
    open('secret');
    expect(await screen.findByText('Waiting for your answer')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'No, change it' }));

    expect(await screen.findByText('Running…')).toBeTruthy();
    expect(screen.queryByRole('article', { name: 'Question' })).toBeNull();
    expect(posted).toEqual(['/api/launch/answer {"id":"a","answer":"No, change it"}']);
  });

  it('starts the next phase of a finished session, or says why it cannot', async () => {
    let launch: object = { id: 'a', command: 'run', state: 'finished', message: 'Done', resume: 'claude' };
    const posted: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (target: string, options?: RequestInit) => {
      if (target === '/api/stream') return new Response(new ReadableStream());
      if (options?.method === 'POST') {
        posted.push(`${target} ${options.body as string}`);
        if (posted.length === 1) return new Response('{"error": "its gate is still open"}', { status: 409 });
        launch = { ...launch, id: 'b', state: 'running' };
        return new Response('{}', { status: 202 });
      }
      return new Response(JSON.stringify({ runs: [], documents: [], launch }));
    }));
    open('secret');

    fireEvent.click(await screen.findByRole('button', { name: 'Start next phase' }));
    expect((await screen.findByRole('alert')).textContent).toBe('its gate is still open');
    fireEvent.click(screen.getByRole('button', { name: 'Start next phase' }));

    expect(await screen.findByText('Running…')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Start next phase' })).toBeNull();
    expect(posted).toEqual(['/api/launch/next {"id":"a"}', '/api/launch/next {"id":"a"}']);
  });

  it('shows what a run wants to do, and sends allow or deny', async () => {
    const asked = (id: string, command: string) => ({ id, tool: 'Bash', input: { command, description: 'Tidy up' } });
    let permissions = [asked('p1', 'rm -rf build\u202e'), asked('p2', 'git push')];
    const posted: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (target: string, options?: RequestInit) => {
      if (target === '/api/stream') return new Response(new ReadableStream());
      if (options?.method === 'POST') {
        posted.push(`${target} ${options.body as string}`);
        permissions = permissions.slice(1);
        return new Response('{}');
      }
      const launch = { id: 'a', command: 'run', state: 'running', message: '', resume: '', permissions };
      return new Response(JSON.stringify({ runs: [], documents: [], launch }));
    }));
    open('secret');
    expect(await screen.findByText('Waiting for your permission')).toBeTruthy();
    expect(screen.getByText('rm -rf build\\u202e')).toBeTruthy();
    expect(screen.getByRole('button', { name: /New run/ }).textContent).toContain('Waiting for you');

    fireEvent.click(screen.getAllByRole('button', { name: 'Allow once' })[0]);
    await waitFor(() => expect(screen.getAllByRole('button', { name: 'Deny' })).toHaveLength(1));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Deny' })).toHaveProperty('disabled', false));
    fireEvent.click(screen.getByRole('button', { name: 'Deny' }));

    expect(await screen.findByText('Running…')).toBeTruthy();
    expect(posted).toEqual([
      '/api/launch/permission {"id":"a","request":"p1","allow":true}',
      '/api/launch/permission {"id":"a","request":"p2","allow":false}',
    ]);
  });

  it('says when there are no runs', async () => {
    vi.stubGlobal('fetch', answer(200, { runs: [] }));
    open('secret');
    expect(await screen.findByText('No runs yet.')).toBeTruthy();
  });
});
