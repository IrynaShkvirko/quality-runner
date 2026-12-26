import { useEffect, useState } from 'react';
import type { Phase, Run, Timeline } from './api';

const STATE: Record<Phase['state'], string> = {
  done: 'done',
  waiting: 'waiting for you',
  running: 'in progress',
  pending: 'not started',
  skipped: 'not in this run',
  unknown: 'unknown',
};

interface PhaseTimelineProps {
  run: Run;
  read: (run: string) => Promise<Timeline>;
}

export function PhaseTimeline({ run, read }: PhaseTimelineProps) {
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let current = true;
    read(run.id).then(
      (value) => {
        if (!current) return;
        setTimeline(value);
        setError('');
      },
      (failure: Error) => current && setError(failure.message),
    );
    return () => {
      current = false;
    };
    // A refresh hands in a new `run`; `read` is a new function on every render of the caller.
  }, [run]);

  if (error) {
    return (
      <p role="alert" className="note error">
        {error}
      </p>
    );
  }
  if (!timeline) return <p className="note">Loading…</p>;
  const at = timeline.phases.findIndex((phase) => phase.state === 'waiting');
  return (
    <>
      {timeline.waiting ? (
        <p className="waiting">
          Waiting for you{at < 0 ? '' : ` · ${timeline.phases[at]!.name} ${at + 1}/${timeline.phases.length}`}
        </p>
      ) : null}
      <ol className="phases" aria-label="Phases">
        {timeline.phases.map((phase) => (
          <li key={phase.id} className="phase" data-state={phase.state}>
            <span>
              {phase.state === 'done' ? <span aria-hidden="true">✓ </span> : null}
              {phase.name}
            </span>
            <span className="phase-state">{STATE[phase.state]}</span>
          </li>
        ))}
      </ol>
    </>
  );
}
