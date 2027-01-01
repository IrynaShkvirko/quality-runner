/* The checks the server ran on a phase's files, apart from anything the run says about them. */
import type { ReactNode } from 'react';
import type { Launch } from './api';

interface PhaseChecksProps {
  checks: NonNullable<Launch['checks']>;
  /** What to do next, under the checks it depends on. */
  children?: ReactNode;
}

export function PhaseChecks({ checks, children }: PhaseChecksProps) {
  if (!checks.length) return children;
  const failed = checks.filter((check) => !check.ok);
  return (
    <section className="phase-checks" aria-label="Phase checks" data-failed={failed.length > 0}>
      <h2>
        {failed.length ? `${failed.length} of ${checks.length} checks failed` : `${checks.length} of ${checks.length} checks passed`}
      </h2>
      {failed.map((check) => (
        <details key={check.name} open>
          <summary>{check.name}</summary>
          <pre>{check.detail}</pre>
        </details>
      ))}
      {failed.length ? <p>The next phase is held. Send a message to have them fixed, or fix the files yourself.</p> : null}
      {children}
    </section>
  );
}
