import { useEffect, useRef, useState, type FormEvent } from 'react';
import { fetchContent, fetchDocuments, fetchRuns, fetchTimeline, fetchUsage, fetchConnections, fetchSettings, fetchAbilities, fetchOverview, fetchLimits, fetchConsole, fetchPanel, fetchThread, WrongToken, fetchLaunch, startRun, stopRun, answerRun, dropMessage, archiveRun, deleteRun, nextPhase, decidePermission, type DocumentEntry, type Launch, type Run } from './api';
import { Shell } from './Shell';
import { followChanges } from './stream';
import { savedTheme, showTheme } from './theme';

interface Session {
  token: string;
  runs: Run[];
  documents: DocumentEntry[];
}

const reason = (error: unknown): string =>
  error instanceof TypeError ? 'The server cannot be reached.' : (error as Error).message;

/** A message the server starts as a run of its own, which is then the one to show. */
const automates = (text: string): boolean => /^\s*automate\b/i.test(text);

export function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [draft, setDraft] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  // The token screen too: the bar that switches the theme comes after it.
  useEffect(() => showTheme(savedTheme()), []);

  const [live, setLive] = useState(false);
  /** Only the newest load may change the page: a slow older one must not bring back old data. */
  const latest = useRef(0);
  const token = session?.token ?? '';
  const [launch, setLaunch] = useState<Launch | null>(null);
  const [launches, setLaunches] = useState<Launch[]>([]);
  /** The key of the run you chose to look at, '' for the latest. */
  const chosen = useRef('');
  const [gates, setGates] = useState('single-approval');
  const [archived, setArchived] = useState<string[]>([]);
  /** How many sessions the server runs at once. */
  const [parallel, setParallel] = useState(1);
  /** The started run has its own order: its steps are read far more often than the rest. */
  const latestLaunch = useRef(0);

  const readLaunch = async (given: string) => {
    const mine = ++latestLaunch.current;
    const found = await fetchLaunch(given, chosen.current);
    if (mine !== latestLaunch.current) return;
    // Stay on the run that is shown: another one may start by itself from the queue.
    chosen.current ||= found.launch?.key ?? '';
    setLaunch(found.launch);
    setLaunches(found.launches);
    setGates(found.gates);
    setArchived(found.archived);
    setParallel(found.parallel);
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
        launches={launches}
        gates={gates}
        parallel={parallel}
        onSelect={(key) => {
          chosen.current = key;
          void readLaunch(session.token).catch(() => {});
        }}
        onStart={async (args, notes, files) => {
          await startRun(session.token, args, notes, files);
          chosen.current = '';
          await load(session.token, true);
        }}
        onAnswer={async (id, answer, files) => {
          await answerRun(session.token, id, answer, files);
          chosen.current = automates(answer) ? '' : chosen.current;
          await load(session.token, true);
        }}
        archived={archived}
        onArchive={async (id, put) => {
          try {
            await archiveRun(session.token, id, put);
            await load(session.token, true);
          } catch (failure) {
            setError(reason(failure));
          }
        }}
        onRemove={async (id) => {
          await deleteRun(session.token, id);
          if (chosen.current === id) chosen.current = '';
          await load(session.token, true);
        }}
        onDrop={async (id) => {
          await dropMessage(session.token, id);
          await load(session.token, true);
        }}
        onNext={async (id, message, files) => {
          await nextPhase(session.token, id, message, files);
          chosen.current = automates(message ?? '') ? '' : chosen.current;
          await load(session.token, true);
        }}
        onDecide={async (id, request, allow, all) => {
          await decidePermission(session.token, id, request, allow, all);
          await load(session.token, true);
        }}
        onStop={async () => {
          await stopRun(session.token, launch?.id);
          await load(session.token, true);
        }}
        onRefresh={() => load(session.token)}
        readDocument={(path) => fetchContent(session.token, path)}
        readTimeline={(run) => fetchTimeline(session.token, run)}
        readUsage={() => fetchUsage(session.token)}
        readConnections={(id) => fetchConnections(session.token, id)}
        readSettings={() => fetchSettings(session.token)}
        readAbilities={() => fetchAbilities(session.token)}
        readOverview={() => fetchOverview(session.token)}
        readLimits={() => fetchLimits(session.token)}
        readConsole={() => fetchConsole(session.token, launch?.key)}
        readPanel={() => fetchPanel(session.token, launch?.key)}
        readThread={() => fetchThread(session.token, launch?.key)}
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
