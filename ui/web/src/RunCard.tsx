/*
 * The status of a started run: the current phase, the time, what it spent, the latest step and the actions.
 */
import { useEffect, useState, type ReactNode } from 'react';
import type { Launch, Timeline, Usage, UsageRow } from './api';
import { PhaseTimeline } from './PhaseTimeline';
import { duration, RunSteps } from './RunSteps';

interface RunCardProps {
  launch: Launch;
  /** What the run is doing, in words. */
  status: string;
  waiting: boolean;
  readTimeline: (run: string) => Promise<Timeline>;
  readUsage?: () => Promise<Usage>;
  onOpen?: (run: string) => void;
  onConsole?: () => void;
  /** The Stop button, while there is something to stop. */
  children?: ReactNode;
}

export function RunCard({ launch, status, waiting, readTimeline, readUsage, onOpen, onConsole, children }: RunCardProps) {
  const running = launch.state === 'running';
  const steps = launch.steps ?? [];
  const run = launch.run ?? '';
  const stamp = `${launch.state} ${steps.length}`;
  const [now, setNow] = useState(() => Date.now() / 1000);
  const [spent, setSpent] = useState<{ run: string; row: UsageRow } | null>(null);

  useEffect(() => {
    if (!running) return;
    setNow(Date.now() / 1000);
    const timer = setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => clearInterval(timer);
  }, [running]);

  useEffect(() => {
    if (!run || !readUsage) return;
    let current = true;
    // The counts are extra: without them the card shows the rest.
    readUsage().then(
      (usage) => {
        const row = usage.runs.find((entry) => entry.id === run)?.usage;
        if (current && row) setSpent({ run, row });
      },
      () => {},
    );
    return () => {
      current = false;
    };
  }, [run, stamp]);

  const latest = running ? (steps.findLast((step) => step.state === 'running') ?? steps.at(-1)) : undefined;
  const command = latest ? `${latest.name} ${latest.detail}`.trim() : '';
  const counts = spent?.run === run ? spent.row : null;
  const end = running ? now : launch.ended;

  return (
    <article className="run-card" aria-label="Run status" data-state={waiting ? 'waiting' : launch.state}>
      <div className="run-head">
        <span className="run-key">{launch.name?.split(' · ')[0] || 'Run'}</span>
        <p className="launch-state" data-state={waiting ? 'waiting' : launch.state}>
          {status}
        </p>
        {launch.started && end ? <span className="run-elapsed">elapsed {duration(end - launch.started)}</span> : null}
      </div>
      {launch.automate ? null : <PhaseTimeline runId={run} stamp={stamp} read={readTimeline} sessions={launch.sessions} summary />}
      {counts ? (
        <p className="run-counts" title="The whole run so far. The cost is at API prices, not a bill.">
          <span>tokens {counts.total}</span>
          {counts.cost ? <span>cost {counts.cost}</span> : null}
        </p>
      ) : null}
      <RunSteps key={launch.id} steps={steps} hidden={launch.hidden ?? 0} running={running} />
      <div className="run-foot">
        <code className="run-command" title={command}>
          {command}
        </code>
        {run && onOpen ? (
          <button type="button" className="secondary" onClick={() => onOpen(run)}>
            Open run
          </button>
        ) : null}
        {onConsole ? (
          <button type="button" className="secondary" onClick={onConsole}>
            Console
          </button>
        ) : null}
        {children}
      </div>
    </article>
  );
}
