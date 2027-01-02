import { useEffect, useState } from 'react';
import type { Launch, Run } from './api';
import { GROUPS, runRows, type Group } from './runStatus';
import { RunCardRow } from './RunRow';

const STATUS: Record<string, string> = { 'in-progress': 'In progress', closed: 'Closed' };

export const statusLabel = (status: string): string => STATUS[status] ?? (status || 'No status');

export type Page = 'console' | 'run' | 'compose' | 'documents' | 'runs' | 'usage' | 'connections' | 'config' | 'capabilities' | 'overview';

const FILTERS = [
  ['', 'All runs'],
  ['waiting', 'Waiting for you'],
  ['in-progress', 'In progress'],
  ['closed', 'Closed'],
  ['archived', 'Archived'],
] as const;

const FILTERED: Record<string, Group[]> = { waiting: ['waiting'], 'in-progress': ['working', 'unfinished'], closed: ['settled'] };

interface SidebarProps {
  runs: Run[];
  /** The runs started from this page, and the one that is shown. */
  launches: Launch[];
  shownKey: string;
  onLaunch: (key: string) => void;
  page: Page;
  selectedId: string;
  onPage: (page: Page) => void;
  onRun: (id: string) => void;
  /** The keys of the runs put out of the list; they show under the Archived filter. */
  archived?: string[];
  onArchive?: (key: string, archived: boolean) => void;
}

export function Sidebar({ runs, launches, shownKey, onLaunch, page, selectedId, onPage, onRun, archived = [], onArchive }: SidebarProps) {
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('');
  const [filtering, setFiltering] = useState(false);
  // In a narrow window the list is above the page, where an open one would push the page off the screen.
  const [collapsed, setCollapsed] = useState(() => window.matchMedia?.('(max-width: 760px)').matches ?? false);
  const [settledClosed, setSettledClosed] = useState(false);
  const now = useNow();

  const rows = runRows(runs, launches, now)
    .map(({ key, status, journal, launch, repo, at, title, branch }) => {
      const shown = key === shownKey;
      return {
        key,
        status,
        repo,
        at,
        // The run on the screen is named so until it has a name of its own.
        title: launch && shown && !launch.name && !journal?.name ? 'Current run' : title,
        hint: launch ? undefined : key,
        branch,
        current: launch ? shown && page === 'run' && !selectedId : key === selectedId,
        open: () => (launch ? onLaunch(key) : onRun(key)),
      };
    })
    .filter((row) => `${row.hint ?? ''} ${row.title} ${row.repo ?? ''} ${row.branch ?? ''}`.toLowerCase().includes(query.trim().toLowerCase()))
    .filter((row) => archived.includes(row.key) === (filter === 'archived'))
    .filter((row) => !filter || filter === 'archived' || FILTERED[filter].includes(row.status.group));
  // A search or a filter is looking for something: closing Settled does not hide what it finds.
  const looking = query.trim() !== '' || filter !== '';

  const fold = (
    <button
      type="button"
      className="tool"
      aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
      aria-expanded={!collapsed}
      onClick={() => setCollapsed(!collapsed)}
    >
      <Icon path={collapsed ? 'm6 7 5 5-5 5M13 7l5 5-5 5' : 'm11 7-5 5 5 5M18 7l-5 5 5 5'} />
    </button>
  );
  return (
    <aside className="sidebar" aria-label="Sidebar" data-collapsed={collapsed}>
      {collapsed ? (
        <div className="tools">{fold}</div>
      ) : (
        <>
          <div className="tools">
            <label className="search">
              <Icon path="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M4 16v3a1 1 0 0 0 1 1h3M17 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0m-1 3 4 4" />
              <input aria-label="Search runs" placeholder="Search runs..." value={query} onChange={(event) => setQuery(event.target.value)} />
            </label>
            <button type="button" className="tool" aria-label="Filter runs" aria-expanded={filtering} data-on={filter !== ''} onClick={() => setFiltering(!filtering)}>
              <Icon path="M4 5h16l-6 7v6l-4 2v-8z" />
            </button>
            <button type="button" className="tool" aria-label="New run" onClick={() => onPage('compose')}>
              <Icon path="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18m0 5v8m-4-4h8" />
            </button>
            {fold}
          </div>
          {filtering ? (
            <div className="filters" role="group" aria-label="Show">
              {FILTERS.map(([value, label]) => (
                <button key={value} type="button" className="file" aria-current={filter === value} onClick={() => setFilter(value)}>
                  {label}
                </button>
              ))}
            </div>
          ) : null}
          <button type="button" className="all-runs-link" aria-current={page === 'runs'} onClick={() => onPage('runs')}>
            <Icon path="M4 5h16v14H4zM4 10h16M4 14.5h16M9 10v9" />
            All runs
          </button>
          <div className="scroll">
            <div className="runs" role="group" aria-label="Runs">
              {GROUPS.map(([group, heading]) => {
                const mine = rows.filter(({ status }) => status.group === group);
                if (mine.length === 0) return null;
                const closed = group === 'settled' && settledClosed && !looking;
                const title = (
                  <>
                    {heading}
                    <span className="run-count">{mine.length}</span>
                  </>
                );
                return (
                  <section key={group} className="run-group" aria-label={heading} data-group={group}>
                    <h2>
                      {group === 'settled' ? (
                        <button type="button" aria-expanded={!closed} onClick={() => setSettledClosed(!settledClosed)}>
                          {title}
                        </button>
                      ) : (
                        <span>{title}</span>
                      )}
                    </h2>
                    {closed ? null : (
                      <ul>
                        {mine.map(({ key, open, ...row }) => (
                          <li key={key}>
                            <RunCardRow
                              {...row}
                              now={now}
                              onClick={open}
                              archived={filter === 'archived'}
                              onArchive={onArchive && (() => onArchive(key, filter !== 'archived'))}
                            />
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                );
              })}
            </div>
            {rows.length === 0 ? (
              <p className="note">{runs.length === 0 ? 'No runs yet.' : 'No run matches.'}</p>
            ) : null}
          </div>
        </>
      )}
    </aside>
  );
}

/** The time, renewed often enough for "5 minutes ago" to stay true. */
function useNow(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 30_000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

export function Icon({ path }: { path: string }) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={path} />
    </svg>
  );
}
