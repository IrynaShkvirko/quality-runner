import { useState } from 'react';
import type { Abilities, Connection, DocumentEntry, Launch, Run, Settings, Timeline, Usage } from './api';
import { Capabilities } from './Capabilities';
import { ConfigView } from './ConfigView';
import { Connections } from './Connections';
import { DocumentsView } from './DocumentsView';
import { PhaseTimeline } from './PhaseTimeline';
import { RunsTable } from './RunsTable';
import { StartRun } from './StartRun';

const STATUS: Record<string, string> = { 'in-progress': 'In progress', closed: 'Closed' };

const statusLabel = (status: string): string => STATUS[status] ?? (status || 'No status');

interface ShellProps {
  runs: Run[];
  documents: DocumentEntry[];
  error: string;
  busy: boolean;
  live: boolean;
  launch: Launch | null;
  onStart: (args: string) => Promise<void>;
  onStop: () => Promise<void>;
  onAnswer: (id: string, answer: string) => Promise<void>;
  onNext: (id: string) => Promise<void>;
  onDecide: (id: string, request: string, allow: boolean) => Promise<void>;
  onRefresh: () => void;
  readDocument: (path: string) => Promise<string>;
  readTimeline: (run: string) => Promise<Timeline>;
  readUsage: () => Promise<Usage>;
  readConnections: (id?: string) => Promise<Connection[]>;
  readSettings: () => Promise<Settings>;
  readAbilities: () => Promise<Abilities>;
}

export function Shell({ runs, documents, error, busy, live, launch, onStart, onStop, onAnswer, onNext, onDecide, onRefresh, readDocument, readTimeline, readUsage, readConnections, readSettings, readAbilities }: ShellProps) {
  const [query, setQuery] = useState('');
  const [selectedId, setSelectedId] = useState('');
  const [page, setPage] = useState<'' | 'documents' | 'usage' | 'connections' | 'config' | 'capabilities'>('');
  const [collapsed, setCollapsed] = useState(false);
  const shown = runs.filter((run) => run.id.toLowerCase().includes(query.trim().toLowerCase()));
  const selected = runs.find((run) => run.id === selectedId);

  return (
    <div className="shell">
      <aside className="sidebar" aria-label="Sidebar" data-collapsed={collapsed}>
        <div className="brand">
          <button
            type="button"
            className="icon-button"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!collapsed}
            onClick={() => setCollapsed(!collapsed)}
          >
            <Icon path={collapsed ? 'm6 7 5 5-5 5M13 7l5 5-5 5' : 'm11 7-5 5 5 5M18 7l-5 5 5 5'} />
          </button>
          {collapsed ? null : (
            <>
              <strong>Quality Runner</strong>
              <span className="badge">LOCAL</span>
            </>
          )}
        </div>
        {collapsed ? null : (
          <>
            <label className="search">
              <Icon path="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M4 16v3a1 1 0 0 0 1 1h3M17 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0m-1 3 4 4" />
              <input
                aria-label="Search runs"
                placeholder="Search runs..."
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </label>
            <button
              type="button"
              className="run nav"
              aria-current={page === '' && !selected}
              onClick={() => {
                setPage('');
                setSelectedId('');
              }}
            >
              New run
              {launch?.permissions?.length || (launch?.question && launch.state !== 'running') ? (
                <span className="needs-you">Waiting for you</span>
              ) : null}
            </button>
            <button
              type="button"
              className="run nav"
              aria-current={page === 'documents'}
              onClick={() => {
                setPage('documents');
                setSelectedId('');
              }}
            >
              Documents
            </button>
            <button
              type="button"
              className="run nav"
              aria-current={page === 'usage'}
              onClick={() => {
                setPage('usage');
                setSelectedId('');
              }}
            >
              Token usage
            </button>
            <button
              type="button"
              className="run nav"
              aria-current={page === 'connections'}
              onClick={() => {
                setPage('connections');
                setSelectedId('');
              }}
            >
              Connections
            </button>
            <button
              type="button"
              className="run nav"
              aria-current={page === 'capabilities'}
              onClick={() => {
                setPage('capabilities');
                setSelectedId('');
              }}
            >
              Capabilities
            </button>
            <button
              type="button"
              className="run nav"
              aria-current={page === 'config'}
              onClick={() => {
                setPage('config');
                setSelectedId('');
              }}
            >
              Config &amp; limits
            </button>
            <h2 className="section">Runs</h2>
            <div className="scroll">
            <ul className="runs" aria-label="Runs">
              {shown.map((run) => (
                <li key={run.id}>
                  <button
                    type="button"
                    className="run"
                    aria-current={run.id === selectedId}
                    onClick={() => {
                      setSelectedId(run.id);
                      setPage('');
                    }}
                  >
                    <span>{run.id}</span>
                    <span className="run-status" data-status={run.status}>
                      ● {statusLabel(run.status)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            {shown.length === 0 ? (
              <p className="note">{runs.length === 0 ? 'No runs yet.' : 'No run matches.'}</p>
            ) : null}
            </div>
            {error ? (
              <p role="alert" className="note error">
                {error}
              </p>
            ) : null}
            <p className="live" data-live={live} role="status">
              ● {live ? 'Live' : 'Reconnecting…'}
            </p>
            <button type="button" className="run" disabled={busy} onClick={onRefresh}>
              {busy ? 'Refreshing…' : 'Refresh'}
            </button>
          </>
        )}
      </aside>
      <main className="main" data-view={page ? 'document' : undefined}>
        {page === 'usage' ? (
          <RunsTable
            runs={runs}
            read={readUsage}
            onOpen={(id) => {
              setSelectedId(id);
              setPage('');
            }}
          />
        ) : page === 'capabilities' ? (
          <Capabilities read={readAbilities} />
        ) : page === 'config' ? (
          <ConfigView read={readSettings} />
        ) : page === 'connections' ? (
          <Connections read={readConnections} />
        ) : page === 'documents' ? (
          <DocumentsView documents={documents} read={readDocument} />
        ) : selected ? (
          <RunFacts key={selected.id} run={selected} readTimeline={readTimeline} />
        ) : (
          <StartRun launch={launch} onStart={onStart} onStop={onStop} onAnswer={onAnswer} onNext={onNext} onDecide={onDecide} />
        )}
      </main>
    </div>
  );
}

function RunFacts({ run, readTimeline }: { run: Run; readTimeline: ShellProps['readTimeline'] }) {
  const facts: [string, string][] = [
    ['Status', statusLabel(run.status)],
    ['Date', run.date],
    ['Modules', run.modules.join(', ')],
    ['Platform', run.platform],
    ['Environment', run.env],
    ['Build', run.build],
  ];
  return (
    <>
      <h1>{run.id}</h1>
      <PhaseTimeline run={run} read={readTimeline} />
      <dl className="card facts">
        {facts
          .filter(([, value]) => value)
          .map(([label, value]) => (
            <div key={label} style={{ display: 'contents' }}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
      </dl>
    </>
  );
}

function Icon({ path }: { path: string }) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={path} />
    </svg>
  );
}
