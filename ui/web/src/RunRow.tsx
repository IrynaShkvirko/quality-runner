/*
 * One run in the list: its repository and last activity, its title, its branch and state.
 */
import type { Status } from './runStatus';

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ['day', 86_400],
  ['hour', 3_600],
  ['minute', 60],
];

const formatter = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });

/** "just now", "5 minutes ago", "yesterday". */
export function formatRelative(at: Date, now: Date): string {
  const seconds = Math.round((at.getTime() - now.getTime()) / 1000);
  const found = UNITS.find(([, size]) => Math.abs(seconds) >= size);
  return Math.abs(seconds) < 45 || !found ? 'just now' : formatter.format(Math.round(seconds / found[1]), found[0]);
}

interface RunCardRowProps {
  current: boolean;
  repo?: string;
  /** ISO 8601. */
  at?: string;
  title: string;
  hint?: string;
  branch?: string;
  status: Status;
  now: Date;
  onClick: () => void;
}

export function RunCardRow({ current, repo, at, title, hint, branch, status, now, onClick }: RunCardRowProps) {
  const time = at ? new Date(at) : null;
  return (
    <button type="button" className="run" aria-current={current} onClick={onClick}>
      <span className="run-line">
        {repo ? (
          <>
            <span className="run-badge" aria-hidden="true">
              {repo.split('/').pop()?.charAt(0).toUpperCase()}
            </span>
            <span className="run-repo" title={repo}>
              {repo}
            </span>
          </>
        ) : null}
        {time && !Number.isNaN(time.getTime()) ? (
          <time className="run-time" dateTime={time.toISOString()} title={time.toLocaleString()}>
            {formatRelative(time, now)}
          </time>
        ) : null}
      </span>
      <span className="run-title" title={hint ?? title}>
        {title}
      </span>
      <span className="run-line">
        {branch ? (
          <span className="run-branch" title={branch}>
            {branch}
          </span>
        ) : null}
        <span className="run-state" data-tone={status.tone}>
          {status.label}
        </span>
      </span>
    </button>
  );
}
