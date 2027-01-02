/*
 * Every run in one table, with a filter per group of the run list and a search by title or ticket.
 */
import { useEffect, useState } from 'react';
import type { Launch, Run, Usage } from './api';
import { formatRelative } from './RunRow';
import { GROUPS, runRows, type Group, type Row } from './runStatus';

const TICKET = /\b[A-Z][A-Z0-9]+-\d+\b/;

/** `KEY-4 · Promo codes` is the ticket and its title; a run without a ticket has only the title. */
function named({ title, launch }: Row): { id: string; title: string } {
  const [first, ...rest] = title.split(' · ');
  if (rest.length && TICKET.test(first)) return { id: first, title: rest.join(' · ') };
  return { id: TICKET.exec(launch?.command ?? title)?.[0] ?? '', title };
}

interface AllRunsProps {
  runs: Run[];
  launches: Launch[];
  /** The tokens per run; the list is shown without them until they arrive. */
  readUsage: () => Promise<Usage>;
  onOpen: (run: string) => void;
  onLaunch: (key: string) => void;
  archived?: string[];
}

export function AllRuns({ runs, launches, readUsage, onOpen, onLaunch, archived = [] }: AllRunsProps) {
  const [usage, setUsage] = useState<Usage | null>(null);
  const [group, setGroup] = useState<Group | ''>('');
  const [query, setQuery] = useState('');

  useEffect(() => {
    let current = true;
    readUsage().then(
      (value) => current && setUsage(value),
      () => {},
    );
    return () => {
      current = false;
    };
    // `readUsage` is a new function on every render of the caller.
  }, [runs]);

  const now = new Date();
  const priced = usage?.priced ?? false;
  const all = runRows(runs, launches, now)
    .filter((row) => !archived.includes(row.key))
    .map((row) => ({ ...row, ...named(row) }));
  const wanted = query.trim().toLowerCase();
  const rows = all
    .filter((row) => !group || row.status.group === group)
    .filter((row) => `${row.id} ${row.title} ${row.journal?.id ?? ''}`.toLowerCase().includes(wanted));
  const headings = ['ID', 'Title', 'Stage', 'Waiting for', 'Branch', 'Sessions', 'Tokens', ...(priced ? ['Cost'] : []), 'Updated'];
  const numeric = ['Sessions', 'Tokens', 'Cost'];

  return (
    <div className="all-runs">
      <h1>All runs</h1>
      <div className="all-runs-tools">
        <div className="all-runs-groups" role="group" aria-label="Show runs">
          {[['', 'All'] as const, ...GROUPS].map(([value, label]) => (
            <button key={value} type="button" className="file" aria-current={group === value} onClick={() => setGroup(value)}>
              {label}
            </button>
          ))}
        </div>
        <input aria-label="Search by title or ID" placeholder="Search by title or ID" value={query} onChange={(event) => setQuery(event.target.value)} />
      </div>
      {rows.length === 0 ? (
        <p className="note">{all.length === 0 ? 'No runs yet.' : 'No run matches.'}</p>
      ) : (
        <div className="table-wrap">
          <table aria-label="All runs">
            <thead>
              <tr>
                {headings.map((name) => (
                  <th key={name} scope="col" className={numeric.includes(name) ? 'number' : undefined}>
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const spent = usage?.runs.find((run) => run.id === row.journal?.id)?.usage;
                const waits = row.status.group === 'waiting';
                const at = row.at ? new Date(row.at) : null;
                return (
                  <tr key={row.key}>
                    <td>{row.id || '—'}</td>
                    <td className="all-runs-title">
                      <button type="button" className="link" title={row.journal?.id} onClick={() => (row.launch ? onLaunch(row.key) : onOpen(row.key))}>
                        {row.title}
                      </button>
                    </td>
                    <td>
                      {/* A waiting run says what it waits for in its own column; here it keeps its phase. */}
                      {waits ? (
                        row.journal?.stage || '—'
                      ) : (
                        <span className="run-state" data-tone={row.status.tone}>
                          {row.status.label}
                        </span>
                      )}
                    </td>
                    <td>
                      {waits ? (
                        <span className="run-state" data-tone={row.status.tone}>
                          {row.status.label}
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="all-runs-branch" title={row.branch}>
                      {row.branch || '—'}
                    </td>
                    <td className="number">{row.journal?.sessions || '—'}</td>
                    <td className="number">{spent?.total ?? '—'}</td>
                    {priced ? <td className="number">{spent?.cost || '—'}</td> : null}
                    <td>{at && !Number.isNaN(at.getTime()) ? formatRelative(at, now) : '—'}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
