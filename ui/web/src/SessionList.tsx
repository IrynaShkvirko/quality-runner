/*
 * The sessions of a started run in the side panel: each with its skills and subagents, and what they all cost.
 */
import { useEffect, useState } from 'react';
import type { RunSession, SessionCall } from './api';
import { duration } from './RunSteps';

const GLYPH = { running: '●', done: '✓', finished: '✓', failed: '✕', interrupted: '○', stopped: '○', rate_limited: '○' };
const WORD = { running: 'running', finished: 'completed', failed: 'failed', stopped: 'stopped', rate_limited: 'rate limited' };

const clock = (seconds: number): string =>
  new Date(seconds * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
/** `claude-opus-5-6-20260101` reads as `opus-5-6`. */
const short = (model: string): string => model.replace(/^claude-/, '').replace(/-\d{8}$/, '');
const count = (tokens: number): string => (tokens < 1000 ? `${tokens}` : `${(tokens / 1000).toFixed(1)}K`);

function Glyph({ state }: { state: keyof typeof GLYPH }) {
  return (
    <span className="step-glyph" data-state={state === 'finished' ? 'done' : state}>
      <span aria-hidden="true">{GLYPH[state]}</span>
      <span className="sr-only">{state}</span>
    </span>
  );
}

function Call({ call, now }: { call: SessionCall; now: number }) {
  const end = call.ended ?? (call.state === 'running' ? now : null);
  const facts = [
    clock(call.started),
    end === null ? '' : duration(end - call.started),
    call.tokens ? `${count(call.tokens)} tok` : '',
  ];
  return (
    <li>
      <div className="session-row">
        <Glyph state={call.state} />
        <span className="session-label" title={call.label}>
          <span className="muted">{call.kind} </span>
          {call.label}
        </span>
      </div>
      <p className="session-facts muted">{facts.filter(Boolean).join(' · ')}</p>
    </li>
  );
}

export function SessionList({ sessions }: { sessions: RunSession[] }) {
  const running = sessions.some((row) => row.state === 'running');
  const [now, setNow] = useState(() => Date.now() / 1000);

  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => clearInterval(timer);
  }, [running]);

  const total = sessions.reduce((sum, row) => sum + row.cost_usd, 0);
  return (
    <>
      <ul className="sessions" aria-label="Sessions">
        {sessions.map((row, index) => {
          const end = row.ended ?? (row.state === 'running' ? now : null);
          return (
            <li key={index}>
              <div className="session-row">
                <Glyph state={row.state} />
                <span className="session-label">
                  <strong>{row.phase}</strong>
                  <span className="muted">
                    {' · '}
                    {[WORD[row.state], short(row.model)].filter(Boolean).join(' · ')}
                  </span>
                </span>
                <span className="session-time">{end === null ? '' : duration(end - row.started)}</span>
              </div>
              {row.calls.length ? (
                <ul aria-label={`Used in ${row.phase}`}>
                  {row.calls.map((call) => (
                    <Call key={call.id} call={call} now={now} />
                  ))}
                </ul>
              ) : null}
            </li>
          );
        })}
      </ul>
      {total ? (
        <p className="session-total">
          <span className="muted">Total (at API prices)</span>
          <span>${total.toFixed(2)}</span>
        </p>
      ) : null}
    </>
  );
}
