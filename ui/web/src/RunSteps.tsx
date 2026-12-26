/*
 * The tool calls of a started run; a subagent's own calls are indented under it.
 *
 * Adapted from jarvis-agent, `web/src/features/chat/RunSteps.tsx` at commit 741cd75,
 * Copyright (c) 2026 Ivan Lapa, MIT License.
 */
import { useEffect, useState } from 'react';
import type { Step } from './api';

const GLYPH: Record<Step['state'], string> = { running: '●', done: '✓', failed: '✕', interrupted: '○' };

const duration = (seconds: number): string => {
  const whole = Math.max(0, Math.round(seconds));
  return whole < 60 ? `${whole}s` : `${Math.floor(whole / 60)}m ${whole % 60}s`;
};

function Row({ step, now }: { step: Step; now: number }) {
  return (
    <div className="step">
      <span className="step-glyph" data-state={step.state}>
        <span aria-hidden="true">{GLYPH[step.state]}</span>
        <span className="sr-only">{step.state}</span>
      </span>
      <span className="step-name">{step.name}</span>
      <span className="step-detail" title={step.detail}>
        {step.detail}
      </span>
      <span className="step-time">{duration((step.ended ?? now) - step.started)}</span>
    </div>
  );
}

export function RunSteps({ steps, hidden, running }: { steps: Step[]; hidden: number; running: boolean }) {
  const [now, setNow] = useState(() => Date.now() / 1000);

  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => clearInterval(timer);
  }, [running]);

  if (!steps.length) return null;
  const known = new Set(steps.map((step) => step.id));
  const count = steps.length + hidden;
  return (
    <details className="steps-box" open={running}>
      <summary>
        {count} {count === 1 ? 'step' : 'steps'}
      </summary>
      {hidden ? <p className="muted">{hidden} earlier steps are not shown.</p> : null}
      <ul className="steps" aria-label="Steps">
        {steps
          .filter((step) => !known.has(step.parent))
          .map((step) => {
            const children = steps.filter((child) => child.parent === step.id);
            return (
              <li key={step.id}>
                <Row step={step} now={now} />
                {children.length ? (
                  <ul className="steps" aria-label={`Used by ${step.detail || step.name}`}>
                    {children.map((child) => (
                      <li key={child.id}>
                        <Row step={child} now={now} />
                      </li>
                    ))}
                  </ul>
                ) : null}
              </li>
            );
          })}
      </ul>
    </details>
  );
}
