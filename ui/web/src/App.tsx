import { useState, type FormEvent } from 'react';
import { fetchContent, fetchDocuments, fetchRuns, fetchTimeline, fetchUsage, type DocumentEntry, type Run } from './api';
import { Shell } from './Shell';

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

  const load = async (token: string) => {
    setBusy(true);
    setError('');
    try {
      const [runs, documents] = await Promise.all([fetchRuns(token), fetchDocuments(token)]);
      setSession({ token, runs, documents });
      setDraft('');
    } catch (failure) {
      setError(reason(failure));
    } finally {
      setBusy(false);
    }
  };

  if (session) {
    return (
      <Shell
        runs={session.runs}
        documents={session.documents}
        error={error}
        busy={busy}
        onRefresh={() => load(session.token)}
        readDocument={(path) => fetchContent(session.token, path)}
        readTimeline={(run) => fetchTimeline(session.token, run)}
        readUsage={() => fetchUsage(session.token)}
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
