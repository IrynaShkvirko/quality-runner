import { useState } from 'react';
import type { DocumentEntry, Run } from './api';
import { NoteView } from './NoteView';

const STATUS: Record<string, string> = { 'in-progress': 'In progress', closed: 'Closed' };

const statusLabel = (status: string): string => STATUS[status] ?? (status || 'No status');

interface ShellProps {
  runs: Run[];
  notes: DocumentEntry[];
  error: string;
  busy: boolean;
  onRefresh: () => void;
  readDocument: (path: string) => Promise<string>;
}

export function Shell({ runs, notes, error, busy, onRefresh, readDocument }: ShellProps) {
  const [query, setQuery] = useState('');
  const [selectedId, setSelectedId] = useState('');
  const [notePath, setNotePath] = useState('');
  const [collapsed, setCollapsed] = useState(false);
  const shown = runs.filter((run) => run.id.toLowerCase().includes(query.trim().toLowerCase()));
  const selected = runs.find((run) => run.id === selectedId);
  const note = notes.find((entry) => entry.path === notePath);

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
                      setNotePath('');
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
            {notes.length > 0 ? (
              <>
                <h2 className="section">Feature notes</h2>
                <ul className="runs" aria-label="Feature notes">
                  {notes.map((entry) => (
                    <li key={entry.path}>
                      <button
                        type="button"
                        className="run"
                        aria-current={entry.path === notePath}
                        onClick={() => {
                          setNotePath(entry.path);
                          setSelectedId('');
                        }}
                      >
                        {fileName(entry.path)}
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            ) : null}
            </div>
            {error ? (
              <p role="alert" className="note error">
                {error}
              </p>
            ) : null}
            <button type="button" className="run" disabled={busy} onClick={onRefresh} style={{ marginTop: 'auto' }}>
              {busy ? 'Refreshing…' : 'Refresh runs'}
            </button>
          </>
        )}
      </aside>
      <main className="main" data-view={note ? 'document' : undefined}>
        {note ? (
          <NoteView
            key={`${note.path} ${note.modified}`}
            path={note.path}
            title={fileName(note.path)}
            read={readDocument}
          />
        ) : selected ? (
          <RunFacts run={selected} />
        ) : (
          <Welcome />
        )}
      </main>
    </div>
  );
}

const fileName = (path: string): string => path.slice(path.lastIndexOf('/') + 1).replace(/\.md$/, '');

function Welcome() {
  return (
    <>
      <h1>Your runs, in one place</h1>
      <p className="lead">Select a run or a feature note on the left. To start a run, use the command line.</p>
    </>
  );
}

function RunFacts({ run }: { run: Run }) {
  const facts: [string, string][] = [
    ['Status', statusLabel(run.status)],
    ['Date', run.date],
    ['Modules', run.modules.join(', ')],
    ['Platform', run.platform],
    ['Environment', run.env],
    ['Build', run.build],
    ['Phases', run.phases.join(', ')],
  ];
  return (
    <>
      <h1>{run.id}</h1>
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
