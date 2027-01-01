import { useEffect, useState } from 'react';
import type { Launch, Timeline } from './api';
import { PhaseChecks } from './PhaseChecks';

/** What each phase does, said beside the button that starts it. */
const DOES: Record<string, string> = {
  Explore: 'reads the ticket and the code',
  Define: 'settles the rules the feature must follow',
  Design: 'writes the test cases',
  Verify: 'checks the test cases against the code',
  Execute: 'runs the test cases on the environment',
  Report: 'sums up the results and drafts the bugs',
};

interface PhaseEndProps {
  launch: Launch;
  disabled: boolean;
  readTimeline: (run: string) => Promise<Timeline>;
  onNext: () => void;
}

/** What a session that ended leaves: the checks of its phase and the way to the next one. */
export function PhaseEnd({ launch, disabled, readTimeline, onNext }: PhaseEndProps) {
  const [next, setNext] = useState('');
  const run = launch.run ?? '';
  const ended = launch.state === 'finished' && !launch.question;
  const ready = ended && launch.can_next !== false;
  const failed = ended && Boolean(launch.checks?.some((check) => !check.ok));

  useEffect(() => {
    if (!run || !ready) return;
    let current = true;
    // The name is extra: without it the button still starts the phase.
    readTimeline(run).then(
      ({ phases }) => {
        const ahead = phases.findLastIndex((phase) => phase.state === 'done') + 1;
        // Execute stops between its batches: then it is not done, and it is what goes on.
        if (current) setNext(phases.slice(ahead).find((phase) => phase.state !== 'skipped')?.name ?? '');
      },
      () => {},
    );
    return () => {
      current = false;
    };
    // `readTimeline` is a new function on every render of the caller.
  }, [run, ready, launch.id]);

  return (
    <PhaseChecks checks={launch.checks ?? []}>
      {ready || failed ? (
        <div className="phase-next">
          {ready ? (
            <button type="button" className="primary next" disabled={disabled} onClick={onNext}>
              Start next phase
            </button>
          ) : null}
          {failed ? (
            <button type="button" className="secondary" disabled={disabled} onClick={onNext}>
              Check again and start next phase
            </button>
          ) : null}
          {ready && DOES[next] ? (
            <span className="muted">
              Next: <strong>{next}</strong> {DOES[next]}.
            </span>
          ) : null}
        </div>
      ) : null}
    </PhaseChecks>
  );
}
