import { useEffect, useState } from 'react';
import type { Launch, Run, Summary } from './api';
import { formatRelative } from './RunRow';
import { runRows, type Group, type Status } from './runStatus';

const TYPES = ['all', 'gate', 'phase', 'guard', 'check', 'agent'] as const;

const when = (stamp: string): string => {
  const date = new Date(stamp);
  return Number.isNaN(date.getTime()) ? stamp : date.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
};

interface Line {
  key: string;
  title: string;
  /** How it was started, for a run of this page. */
  command?: string;
  status: Status;
  phase: string;
  /** ISO 8601. */
  at?: string;
  open: () => void;
}

function Lines({ heading, lines, none }: { heading: string; lines: Line[]; none?: string }) {
  if (!lines.length && !none) return null;
  return (
    <section aria-label={heading}>
      <h2>{heading}</h2>
      {lines.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {['Run', 'State', 'Phase', 'Changed'].map((name) => (
                  <th key={name} scope="col">
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {lines.map((line) => (
                <tr key={line.key}>
                  <td className="overview-run">
                    <button type="button" className="link" onClick={line.open}>
                      {line.title}
                    </button>
                    {line.command ? <code>{line.command}</code> : null}
                  </td>
                  <td>
                    <span className="run-state" data-tone={line.status.tone}>
                      {line.status.label}
                    </span>
                  </td>
                  <td>{line.phase || '—'}</td>
                  <td>{line.at && !Number.isNaN(Date.parse(line.at)) ? formatRelative(new Date(line.at), new Date()) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="hint">{none}</p>
      )}
    </section>
  );
}

interface OverviewProps {
  /** The sidebar's list: a change on disk hands in a new one, and the figures are read again. */
  runs: Run[];
  launches: Launch[];
  parallel?: number;
  read: () => Promise<Summary>;
  onOpen: (run: string) => void;
  onShowRun: (key: string) => void;
}

export function Overview({ runs, launches, parallel = 1, read, onOpen, onShowRun }: OverviewProps) {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState('');
  const [type, setType] = useState<(typeof TYPES)[number]>('all');
  /** The event list as it was when paused. */
  const [held, setHeld] = useState<Summary['events'] | null>(null);

  useEffect(() => {
    let current = true;
    read().then(
      (value) => {
        if (!current) return;
        setSummary(value);
        setError('');
      },
      (failure: Error) => current && setError(failure.message),
    );
    return () => {
      current = false;
    };
    // `read` is a new function on every render of the caller.
  }, [runs]);

  const running = launches.filter((launch) => launch.state === 'running').length;
  const active = summary?.active ?? [];
  const phases = new Map(active.map((run) => [run.id, run.phase]));
  const rows = runRows(runs, launches, new Date());
  const lines = (group: Group): Line[] => [
    ...rows
      .filter((row) => row.status.group === group && (row.launch || group !== 'settled'))
      .map(({ key, title, launch, status, journal, at }) => ({
        key,
        title,
        command: launch?.command,
        status,
        phase: phases.get(journal?.id ?? '') || journal?.stage || '',
        at,
        open: () => (launch ? onShowRun(key) : onOpen(key)),
      })),
    // The figures are read apart from the list, so they can name a run that it does not have yet.
    ...active
      .filter((run) => (run.waiting ? 'waiting' : 'unfinished') === group && !rows.some((row) => row.journal?.id === run.id))
      .map((run) => ({
        key: run.id,
        title: run.id,
        status: { group, label: run.waiting ? 'Needs decision' : 'Open', tone: run.waiting ? 'wait' : 'idle' } as Status,
        phase: run.phase,
        at: run.modified,
        open: () => onOpen(run.id),
      })),
  ];
  const waiting = lines('waiting');
  const events = (held ?? summary?.events ?? []).filter((entry) => type === 'all' || entry.type === type);

  return (
    <div className="overview">
      <h1>Overview</h1>
      {error ? (
        <p role="alert" className="note error">
          {error}
        </p>
      ) : null}
      {summary === null && !error ? <p className="hint">Loading…</p> : null}
      {summary ? (
        <>
          <ul className="tiles" aria-label="Key figures">
            {[
              ['Waiting for you', String(waiting.length)],
              ['Web runs now', `${running} of ${parallel}`],
              ['Open runs', String(active.length)],
              ['Finished runs', String(summary.finished)],
              ['Tokens today (UTC)', summary.cost ? `${summary.tokens} · ${summary.cost}` : summary.tokens],
            ].map(([label, value]) => (
              <li key={label} data-wait={label === 'Waiting for you' && waiting.length > 0}>
                <span>{label}</span>
                <strong>{value}</strong>
              </li>
            ))}
          </ul>

          <Lines heading="Waiting for you" lines={waiting} none="Nothing waits for you." />
          <Lines heading="Working" lines={lines('working')} none="No run is working." />
          <Lines heading="Unfinished" lines={lines('unfinished')} />
          <Lines heading="Finished, started from this page" lines={lines('settled')} />

          <div className="head">
            <h2>Event log</h2>
            <label>
              Type{' '}
              <select value={type} onChange={(event) => setType(event.target.value as typeof type)}>
                {TYPES.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className="secondary"
              aria-pressed={held !== null}
              onClick={() => setHeld(held === null ? summary.events : null)}
            >
              {held === null ? 'Pause' : 'Resume'}
            </button>
          </div>
          {events.length === 0 ? <p className="hint">No events.</p> : null}
          <ul className="log" aria-label="Events">
            {events.map((entry, index) => (
              <li key={`${entry.ts} ${entry.run} ${index}`}>
                <time dateTime={entry.ts}>{when(entry.ts)}</time>
                <span className="kind">{entry.type}</span>
                <span>
                  {entry.text} <span className="hint">{entry.run}</span>
                </span>
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </div>
  );
}
