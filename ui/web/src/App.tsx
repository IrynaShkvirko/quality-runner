import { useEffect, useRef, useState, type FormEvent } from 'react';
import { fetchContent, fetchDocuments, fetchRuns, fetchTimeline, fetchUsage, fetchConnections, fetchSettings, fetchAbilities, WrongToken, fetchLaunch, startRun, stopRun, answerRun, nextPhase, decidePermission, type DocumentEntry, type Launch, type Run } from './api';
import { Shell } from './Shell';
import { followChanges } from './stream';

interface Session {
  token: string;
  runs: Run[];
  documents: DocumentEntry[];
}

const reason = (error: unknown): string =>
  error instanceof TypeError ? 'The server cannot be reached.' : (error as Error).message;

export function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [draft, setDraft] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const [live, setLive] = useState(false);
  /** Only the newest load may change the page: a slow older one must not bring back old data. */
  const latest = useRef(0);
  const token = session?.token ?? '';
  const [launch, setLaunch] = useState<Launch | null>(null);
  /** The started run has its own order: its steps are read far more often than the rest. */
  const latestLaunch = useRef(0);

  const readLaunch = async (given: string) => {
    const mine = ++latestLaunch.current;
    const found = await fetchLaunch(given);
    if (mine === latestLaunch.current) setLaunch(found);
  };

  const expire = () => {
    latest.current += 1;
    setSession(null);
    setLive(false);
    setError('The server restarted. Paste its new token.');
  };

  /** `quiet`: asked for by the live feed, so the Refresh button does not change. */
  const load = async (given: string, quiet = false) => {
    const mine = ++latest.current;
    if (!quiet) setBusy(true);
    setError('');
    try {
      const [runs, documents] = await Promise.all([fetchRuns(given), fetchDocuments(given), readLaunch(given)]);
      if (mine !== latest.current) return;
      setSession({ token: given, runs, documents });
      setDraft('');
    } catch (failure) {
      if (mine !== latest.current) return;
      if (token && failure instanceof WrongToken) expire();
      else setError(reason(failure));
    } finally {
      if (!quiet) setBusy(false);
    }
  };

  useEffect(() => {
    if (!token) return;
    return followChanges(token, {
      onLive: () => {
        setLive(true);
        void load(token, true);
      },
      onChange: () => void load(token, true),
      // A failure here is left to the feed, which notices a lost server or a new token itself.
      onLaunch: () => void readLaunch(token).catch(() => {}),
      onLost: () => setLive(false),
      onRefused: expire,
    });
    // `load` and `expire` are new on every render; the feed only changes with the token.
  }, [token]);

  if (session) {
    return (
      <Shell
        runs={session.runs}
        documents={session.documents}
        error={error}
        busy={busy}
        live={live}
        launch={launch}
        onStart={async (args) => {
          await startRun(session.token, args);
          await load(session.token, true);
        }}
        onAnswer={async (id, answer) => {
          await answerRun(session.token, id, answer);
          await load(session.token, true);
        }}
        onNext={async (id) => {
          await nextPhase(session.token, id);
          await load(session.token, true);
        }}
        onDecide={async (id, request, allow) => {
          await decidePermission(session.token, id, request, allow);
          await load(session.token, true);
        }}
        onStop={async () => {
          await stopRun(session.token);
          await load(session.token, true);
        }}
        onRefresh={() => load(session.token)}
        readDocument={(path) => fetchContent(session.token, path)}
        readTimeline={(run) => fetchTimeline(session.token, run)}
        readUsage={() => fetchUsage(session.token)}
        readConnections={(id) => fetchConnections(session.token, id)}
        readSettings={() => fetchSettings(session.token)}
        readAbilities={() => fetchAbilities(session.token)}
      />
    );
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void load(draft.trim());
  };

  return (
    <main className="main" style={{ minHeight: '100vh' }}>
      <h1>Quality Runner</h1>
      <p className="lead">Paste the token the server printed in your terminal.</p>
      <form className="card token-form" onSubmit={submit}>
        <input
          type="password"
          aria-label="Token"
          placeholder="Token"
          autoComplete="off"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
        <button className="primary" disabled={busy || !draft.trim()}>
          Open
        </button>
      </form>
      {error ? (
        <p role="alert" className="note error">
          {error}
        </p>
      ) : null}
    </main>
  );
}
