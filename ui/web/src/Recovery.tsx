import { useEffect, useState } from 'react';
import type { Launch } from './api';

/** Minutes of silence before a running session is called quiet: longer while a tool or a subagent is at work. */
const QUIET = 5;
const QUIET_AT_WORK = 20;

const ENDED: Partial<Record<Launch['state'], string>> = {
  failed: 'The session failed before it finished.',
  stopped: 'The session was stopped before it finished.',
  rate_limited: 'The session hit a usage limit. Continue when the limit has reset.',
};

export const CONTINUE = 'Continue from where you stopped.';

interface RecoveryProps {
  launch: Launch;
  disabled: boolean;
  onStop: () => void;
  onContinue: () => void;
}

/** What to do about a session that did not get to its end: one that went quiet, failed or was stopped. */
export function Recovery({ launch, disabled, onStop, onContinue }: RecoveryProps) {
  const [, tick] = useState(0);    // silence brings no new state, so the card looks again by itself
  const running = launch.state === 'running';

  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => tick((count) => count + 1), 15000);
    return () => clearInterval(timer);
  }, [running]);

  if (running) {
    const atWork = launch.steps?.some((step) => step.state === 'running');
    const since = launch.heard ?? launch.started;
    const minutes = since ? Math.floor((Date.now() / 1000 - since) / 60) : 0;
    if (launch.permissions?.length || minutes < (atWork ? QUIET_AT_WORK : QUIET)) return null;
    return (
      <div className="recovery" role="status">
        <p>Nothing has come from the session for {minutes} minutes. It may be stuck.</p>
        <button type="button" disabled={disabled} onClick={onStop}>
          Stop session
        </button>
      </div>
    );
  }
  if (!launch.can_continue) return null;
  return (
    <div className="recovery" role="status">
      <p>{ENDED[launch.state]}</p>
      <button type="button" disabled={disabled} onClick={onContinue}>
        Continue
      </button>
    </div>
  );
}
