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
    await waitFor(() => expect(screen.getByRole('list', { name: 'Phases' }).textContent).toBe('Explore · gate waiting for you'));
  });

  it('opens the documents of a feature, newest first', async () => {
    const entry = (path: string, kind: string, modified: string) => ({ path, kind, modified, features: ['promo'] });
    const fetch = answer(200, {
      runs: [],
      documents: [
        entry('context/old.md', 'context', '2026-08-01'),
        entry('context/promo codes.md', 'context', '2026-08-06'),
        entry('cases/promo.json', 'test_cases', '2026-08-06'),
      ],
    });
    vi.stubGlobal('fetch', fetch);
    open('secret');

    fireEvent.click(await screen.findByRole('button', { name: 'Documents' }));
    expect((await screen.findByRole('heading', { level: 1 })).textContent).toBe('Promo codes');
    expect(fetch).toHaveBeenCalledWith('/api/documents/content?path=context%2Fpromo%20codes.md', expect.anything());

    fireEvent.keyDown(screen.getByRole('tab', { name: 'Context' }), { key: 'ArrowRight' });
    fireEvent.keyDown(screen.getByRole('tab', { name: 'Test plan' }), { key: 'ArrowRight' });
    expect(screen.getByRole('tab', { name: 'Test cases' }).getAttribute('aria-selected')).toBe('true');
    expect((await screen.findByText(/"cases"/)).textContent).toBe('{\n  "cases": [\n    1\n  ]\n}');

    fireEvent.click(screen.getByRole('tab', { name: 'Reports' }));
    expect(screen.getByText('No report for promo yet.')).toBeTruthy();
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

    fireEvent.click(await screen.findByRole('button', { name: 'Usage' }));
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

    expect((screen.getByRole('radio', { name: /Once, after Define/ }) as HTMLInputElement).checked).toBe(true);
    fireEvent.click(screen.getByRole('radio', { name: /After every phase/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Start' }));
    expect(await screen.findByText('Running…')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Stop' }));
    expect(await screen.findByText('Stopped', { selector: '.launch-state' })).toBeTruthy();
    expect(posted).toEqual([
      '/api/launch {"arguments":"Promo web"}',
      '/api/launch {"arguments":"Promo web --gates every-phase"}',
      '/api/launch/stop {"id":"a"}',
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
    // The thread is read by an effect, which may run after the steps are already on the page.
    await waitFor(() => expect(asked).toEqual(['/api/launch', '/api/launch/thread']));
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
    expect(posted).toEqual([]);
    fireEvent.click(screen.getByRole('button', { name: 'Send answer' }));

    expect(await screen.findByText('Running…')).toBeTruthy();
    expect(screen.queryByRole('article', { name: 'Question' })).toBeNull();
    expect(posted).toEqual(['/api/launch/answer {"id":"a","answer":"No, change it"}']);
  });

  it('shows a finished automate run as ended, with no next phase', async () => {
    const launch = {
      id: 'a', command: '/quality-runner:automate checkout', state: 'finished', message: 'The pull request is open',
      resume: 'claude', automate: true, can_next: false, question: null,
      progress: {
        files: [{ name: 'e2e/a.spec.ts', failed: 0, passed: true }, { name: 'e2e/b.spec.ts', failed: 2, passed: false }],
        max_attempts: 5,
        check: { passed: true, commit: 'a864f05', tests: 5, repeat: 3 },
        review: [{ round: 1, verdict: 'MUST', musts: 1, shoulds: 0 }, { round: 2, verdict: 'PASS', musts: 0, shoulds: 5 }],
        pull_request: 'https://example.com/pr/1',
        pull: {
          state: 'open', draft: true, review: 'changes requested', passed: 3, pending: 1, failed: ['lint'], stale: false,
          changes: [{ at: '2026-12-31T11:00:00+00:00', text: 'review by olha: changes requested' }],
        },
      },
    };
    vi.stubGlobal('fetch', answer(200, { runs: [], documents: [], launch }));
    open('secret');

    expect(await screen.findByText('The session ended', { selector: '.launch-state' })).toBeTruthy();
    expect(screen.getByRole('article', { name: 'Run status' }).getAttribute('data-state')).toBe('finished');
    expect(screen.queryByRole('button', { name: 'Start next phase' })).toBeNull();
    expect(screen.getByText('Carry on in your terminal')).toBeTruthy();
    expect(screen.queryByText('Needs answer')).toBeNull();
    // It has no phases, so none are shown as not started.
    expect(screen.queryByRole('list', { name: 'Phases' })).toBeNull();
    expect(screen.getAllByText('automate checkout').length).toBeGreaterThan(0);
    const tests = screen.getByRole('region', { name: 'Tests' }).textContent;
    expect(tests).toContain('e2e/a.spec.ts — passed');
    expect(tests).toContain('e2e/b.spec.ts — 2 of 5 failed runs used');
    expect(tests).toContain('Check of a864f05: passed, 5 tests, each 3 times');
    expect(tests).toContain('Review round 2: PASS · 0 Must, 5 Should');
    expect(screen.getByRole('link', { name: 'https://example.com/pr/1' })).toBeTruthy();
    expect(tests).toContain('draft · 1 failed: lint · 1 still running · 3 passed · changes requested');
    expect(screen.getByRole('list', { name: 'Changes on the pull request' }).textContent)
      .toContain('review by olha: changes requested');
  });

  it('offers a fix round for what the pull request reports, and starts it', async () => {
    const pull = { state: 'open', review: 'changes requested', failed: [], changes: [], stale: false };
    const launch = {
      id: 'a', command: '/quality-runner:automate checkout --lang python', state: 'finished', message: '', resume: '',
      automate: true, can_next: false, question: null,
      progress: {
        files: [], max_attempts: 5, check: null, review: [], pull_request: 'https://example.com/pr/1', pull,
      },
    };
    const posted: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (target: string, options?: RequestInit) => {
      if (target === '/api/stream') return new Response(new ReadableStream());
      if (options?.method === 'POST') {
        posted.push(`${target} ${options.body as string}`);
        return new Response('{}', { status: 202 });
      }
      return new Response(JSON.stringify({ runs: [], documents: [], launch }));
    }));
    open('secret');

    fireEvent.click(await screen.findByRole('button', { name: 'Fix what it reports' }));

    await waitFor(() => expect(posted).toEqual(['/api/launch {"arguments":"automate checkout --fix"}']));
  });

  it('keeps a message written while the session runs, and lets you remove it', async () => {
    let launch: object = { id: 'a', command: 'run', state: 'running', message: '', resume: '' };
    const posted: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (target: string, options?: RequestInit) => {
      if (target === '/api/stream') return new Response(new ReadableStream());
      if (options?.method === 'POST') {
        posted.push(`${target} ${options.body as string}`);
        launch = { ...launch, later: target === '/api/launch/answer' ? 'Skip card two' : undefined };
        return new Response('{}', { status: 202 });
      }
      return new Response(JSON.stringify({ runs: [], documents: [], launch }));
    }));
    open('secret');

    const box = await screen.findByRole('textbox', { name: 'Message' });
    fireEvent.change(box, { target: { value: 'Skip card two' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));

    expect(await screen.findByText('Sends when this phase ends')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Remove' }));
    await waitFor(() => expect(screen.queryByText('Sends when this phase ends')).toBeNull());
    expect(posted).toEqual(['/api/launch/answer {"id":"a","answer":"Skip card two"}', '/api/launch/drop {"id":"a"}']);
  });

  it('offers to continue a failed session, and to stop one that went quiet', async () => {
    let launch: object = { id: 'a', command: 'run', state: 'failed', message: 'claude exited', resume: '', can_continue: true };
    const posted: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (target: string, options?: RequestInit) => {
      if (target === '/api/stream') return new Response(new ReadableStream());
      if (options?.method === 'POST') {
        posted.push(`${target} ${options.body as string}`);
        launch = { ...launch, state: 'running', can_continue: false, heard: Date.now() / 1000 - 600 };
        return new Response('{}', { status: 202 });
      }
      return new Response(JSON.stringify({ runs: [], documents: [], launch }));
    }));
    open('secret');

    fireEvent.click(await screen.findByRole('button', { name: 'Continue' }));

    expect(await screen.findByRole('button', { name: 'Stop session' })).toBeTruthy();
    expect(screen.getByText(/for 10 minutes/)).toBeTruthy();
    expect(posted).toEqual(['/api/launch/answer {"id":"a","answer":"Continue from where you stopped."}']);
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
    expect(screen.getByRole('button', { name: /Current run.*Needs permission/ })).toBeTruthy();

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

  it('shows a closed run as closed and a failed one as failed, neither as waiting for you', async () => {
    const launch = { id: 'a', command: 'run', state: 'finished', message: 'Done', resume: 'claude', can_next: false, run: 'r1' };
    const card = () => screen.getByRole('article', { name: 'Run status' });
    vi.stubGlobal('fetch', answer(200, { runs: [run('r1', 'closed')], launch }));
    open('secret');
    expect(await screen.findByText('Closed', { selector: '.launch-state' })).toBeTruthy();
    expect(card().getAttribute('data-state')).toBe('finished');
    expect(screen.getByText('Carry on in your terminal')).toBeTruthy();

    cleanup();
    vi.stubGlobal('fetch', answer(200, { runs: [], launch: { ...launch, state: 'failed', run: '' } }));
    open('secret');
    expect(await screen.findByText('The run failed', { selector: '.launch-state' })).toBeTruthy();
    expect(card().getAttribute('data-state')).toBe('failed');
  });

  it('says when there are no runs', async () => {
    vi.stubGlobal('fetch', answer(200, { runs: [] }));
    open('secret');
    expect(await screen.findByText('No runs yet.')).toBeTruthy();
  });
});
