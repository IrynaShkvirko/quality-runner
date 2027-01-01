/* How far an automate run got with its tests: runs of each file, the check, the review and the pull request. */
import type { AutomateProgress, PullStatus } from './api';

const file = ({ failed, passed }: AutomateProgress['files'][number], limit: number): string =>
  passed ? 'passed' : failed ? `${failed} of ${limit} failed runs used` : 'no run yet';

function said({ state, draft, review, passed = 0, pending = 0, failed = [], stale }: PullStatus): string {
  if (state === 'unknown') return 'It cannot be read: check that gh is signed in.';
  const parts = [state === 'open' && draft ? 'draft' : state];
  if (state === 'open') {
    if (failed.length) parts.push(`${failed.length} failed: ${failed.join(', ')}`);
    if (pending) parts.push(`${pending} still running`);
    if (passed) parts.push(`${passed} passed`);
    if (review) parts.push(review);
  }
  return parts.join(' · ') + (stale ? ' · the last read failed, so this may be old' : '');
}

/** Whether the open pull request holds something a fix round could answer: a failed check, a review or a comment. */
const reported = ({ state, review, failed = [], changes = [] }: PullStatus): boolean =>
  state === 'open' &&
  (failed.length > 0 || review === 'changes requested' || changes.some((change) => /^(review|comment) by /.test(change.text)));

interface TestProgressProps {
  progress: AutomateProgress;
  /** Starts a fix round; left out while this run is going or waiting. */
  onFix?: () => void;
}

export function TestProgress({ progress, onFix }: TestProgressProps) {
  const { files, max_attempts: limit, check, review, pull_request: address, pull } = progress;
  return (
    <section className="phase-checks tests" aria-label="Tests">
      <h2>Tests</h2>
      <ul>
        {files.map((entry) => (
          <li key={entry.name} data-state={entry.passed ? 'passed' : entry.failed ? 'failed' : 'ahead'}>
            <code>{entry.name}</code> — {file(entry, limit)}
          </li>
        ))}
      </ul>
      {check ? (
        <p data-state={check.passed ? 'passed' : 'failed'}>
          Check of {check.commit}: {check.passed ? `passed, ${check.tests} tests, each ${check.repeat} times` : 'failed'}
        </p>
      ) : null}
      {review.map((row) => (
        <p key={row.round} data-state={row.verdict === 'PASS' ? 'passed' : 'failed'}>
          Review round {row.round}: {row.verdict} · {row.musts} Must, {row.shoulds} Should
        </p>
      ))}
      {address.startsWith('https://') ? (
        <p>
          Pull request:{' '}
          <a href={address} target="_blank" rel="noreferrer">
            {address}
          </a>
        </p>
      ) : null}
      {pull ? <p data-state={pull.failed?.length || pull.review === 'changes requested' ? 'failed' : 'ahead'}>{said(pull)}</p> : null}
      {pull?.changes?.length ? (
        <ul aria-label="Changes on the pull request">
          {pull.changes.map((change, index) => (
            <li key={`${change.at} ${index}`}>
              <time dateTime={change.at}>{new Date(change.at).toLocaleString()}</time> · {change.text}
            </li>
          ))}
        </ul>
      ) : null}
      {onFix && pull && reported(pull) ? (
        <p>
          <button type="button" className="primary next" onClick={onFix}>
            Fix what it reports
          </button>
        </p>
      ) : null}
    </section>
  );
}
