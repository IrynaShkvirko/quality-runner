import { useEffect, useState } from 'react';
import type { Launch, Limits } from './api';
import { usePopover } from './popover';
import type { Page } from './Sidebar';
import { savedTheme, showTheme } from './theme';

/** The pages under Settings, each a tab. */
export const SETTINGS: [Page, string][] = [
  ['connections', 'Connections'],
  ['capabilities', 'Capabilities'],
  ['config', 'Config & limits'],
];

/** The word each page is under. The pages of a run, and the list of all runs, are under Runs. */
const under = (page: Page): string =>
  page === 'overview' || page === 'documents' || page === 'usage' ? page : SETTINGS.some(([value]) => value === page) ? 'settings' : 'runs';

interface TopBarProps {
  page: Page;
  launches: Launch[];
  busy: boolean;
  live: boolean;
  onPage: (page: Page) => void;
  /** Back to the run that was looked at last. */
  onRuns: () => void;
  onRefresh: () => void;
  readLimits?: () => Promise<Limits>;
}

export function TopBar({ page, launches, busy, live, onPage, onRuns, onRefresh, readLimits }: TopBarProps) {
  const [theme, setTheme] = useState(savedTheme);

  useEffect(() => {
    showTheme(theme);
    try {
      localStorage.setItem('qr-theme', theme);
    } catch {
      // The choice then lasts as long as the page.
    }
  }, [theme]);

  const words: [string, string, () => void][] = [
    ['overview', 'Overview', () => onPage('overview')],
    ['runs', 'Runs', onRuns],
    ['documents', 'Documents', () => onPage('documents')],
    ['usage', 'Usage', () => onPage('usage')],
    ['settings', 'Settings', () => onPage(SETTINGS[0][0])],
  ];
  return (
    <header className="appbar">
      <div className="brand">
        <strong>Quality Runner</strong>
        <span className="badge">LOCAL</span>
        <button type="button" className="live" data-live={live} disabled={busy} title="Refresh" onClick={onRefresh}>
          <span role="status">● {live ? 'Live' : 'Reconnecting…'}</span>
        </button>
      </div>
      <nav aria-label="Main">
        {words.map(([value, label, go]) => (
          <button key={value} type="button" className="appbar-page" aria-current={under(page) === value} onClick={go}>
            {label}
          </button>
        ))}
      </nav>
      {readLimits ? <Meters read={readLimits} stamp={launches.map((launch) => launch.state).join()} /> : null}
      <button
        type="button"
        className="icon-button"
        aria-label={theme === 'dark' ? 'Light theme' : 'Dark theme'}
        onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <circle cx="12" cy="12" r="9" />
          <path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor" />
        </svg>
      </button>
    </header>
  );
}

/** What is used of the subscription, as the last run reported it; opened, also as bars and with today's tokens. */
function Meters({ read, stamp }: { read: () => Promise<Limits>; stamp: string }) {
  const [limits, setLimits] = useState<Limits | null>(null);
  const { open, setOpen, box } = usePopover<HTMLDivElement>();

  useEffect(() => {
    let current = true;
    read().then(
      (value) => current && setLimits(value),
      () => {},
    );
    return () => {
      current = false;
    };
    // `read` is a new function on every render of the caller.
  }, [stamp]);

  const windows = (
    [
      ['5h', limits?.five_hour],
      ['Week', limits?.seven_day],
    ] as const
  ).map(([label, window]) => ({ label, used: window ? Math.min(100, Math.round(window.utilization * 100)) : null }));
  const said = (used: number | null) => (used === null ? '—' : `${used}%`);
  return (
    <div className="menu-anchor" ref={box}>
      <button type="button" className="appbar-plan" title="Plan" aria-expanded={open} onClick={() => setOpen(!open)}>
        {windows.map(({ label, used }) => (
          <span key={label}>
            <span className="muted">{label}</span> {said(used)}
          </span>
        ))}
      </button>
      {open ? (
        <section className="meters" aria-label="Plan">
          <span className="muted">Plan</span>
          {windows.map(({ label, used }) => (
            <div key={label}>
              <span>
                {label} {said(used)}
              </span>
              <div className="meter">
                <div style={{ width: `${used ?? 0}%` }} />
              </div>
            </div>
          ))}
          <span className="muted">Quality Runner today {limits?.tokens ?? '—'}</span>
        </section>
      ) : null}
    </div>
  );
}
