import { useEffect, useState } from 'react';
import type { Phase, RunSession, Timeline } from './api';
import { duration } from './RunSteps';

const STATE: Record<Phase['state'], string> = {
  done: 'done',
  waiting: 'waiting for you',
  running: 'in progress',
  pending: 'not started',
  skipped: 'not in this run',
  unknown: 'unknown',
};

/** Shown until the run has a journal to read them from. */
const AHEAD: Phase[] = ['Explore', 'Define', 'Design', 'Verify', 'Execute', 'Report'].map((name, index) => ({
  id: `P${index + 1}`,
  name,
  state: 'pending',
}));

/** How long the sessions of each phase worked, in seconds. One whose end is not known is left out. */
function worked(sessions: RunSession[], now: number): Record<string, number> {
  const times: Record<string, number> = {};
  for (const { phase, state, started, ended } of sessions) {
    const end = ended ?? (state === 'running' ? now : null);
    if (end !== null) times[phase] = (times[phase] ?? 0) + end - started;
  }
  return times;
}

interface PhaseTimelineProps {
  runId: string;
  /** A new value reads the run again. */
  stamp: unknown;
  read: (run: string) => Promise<Timeline>;
  /** Also name the current phase and its number, above the list. */
  summary?: boolean;
  /** The run's sessions, for the time each phase took. */
  sessions?: RunSession[];
  /** The list's accessible name, where the page has a second one. */
  label?: string;
}

export function PhaseTimeline({ runId, stamp, read, summary, sessions = [], label = 'Phases' }: PhaseTimelineProps) {
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [error, setError] = useState('');
  const [now, setNow] = useState(() => Date.now() / 1000);
  const running = sessions.some((session) => session.state === 'running');

  useEffect(() => {
    if (!running) return;
    setNow(Date.now() / 1000);
    const timer = setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => clearInterval(timer);
  }, [running]);

  useEffect(() => {
    if (!runId) return;
    let current = true;
    read(runId).then(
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
    // `read` is a new function on every render of the caller.
  }, [runId, stamp]);

  if (error) {
    return (
      <p role="alert" className="note error">
        {error}
      </p>
    );
  }
  const phases = runId ? timeline?.phases : AHEAD;
  if (!phases) return <p className="note">Loading…</p>;
  const times = worked(sessions, now);
  const current = phases.findIndex((phase) => phase.state === 'waiting' || phase.state === 'running');
  return (
    <>
      {summary && current >= 0 ? (
        <p className="run-stage" data-state={phases[current].state}>
          {phases[current].name} {current + 1}/{phases.length}
        </p>
      ) : null}
      <ol className="phases" aria-label={label}>  
        {phases.map((phase) => (
          <li
            key={phase.id}
            className="phase"
            data-state={phase.state}
            title={STATE[phase.state]}
            aria-current={phase.state === 'waiting' || phase.state === 'running' ? 'step' : undefined}
          >
            {phase.state === 'done' ? <span aria-hidden="true">✓ </span> : null}
            {phase.name}
            {phase.state === 'waiting' ? ' · gate' : null}
            <span className="sr-only"> {STATE[phase.state]}</span>
            {phase.name in times ? (
              <span className="phase-time" title="Time worked, without the time it waited for you">
                {duration(times[phase.name])}
              </span>
            ) : null}
          </li>
        ))}
      </ol>
    </>
  );
}
