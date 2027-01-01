/*
 * The run's conversation above the run card: what you sent, what the agent wrote, and the tool calls between them folded
 * into "Worked for …". What the agent said last is left to the report and the question below, once it has stopped.
 */
import { Fragment, useEffect, useRef, useState, type ReactNode } from 'react';
import type { Launch, ThreadItem, ThreadLog } from './api';
import { RunReport } from './RunReport';

/** How close to the end of the thread, in pixels, still counts as reading the newest of it. */
const NEAR = 240;

const worked = (seconds: number): string => {
  const whole = Math.round(seconds);
  return whole < 60 ? `${whole}s` : `${Math.floor(whole / 60)}m ${whole % 60}s`;
};

const same = (one: string, other: string): boolean => one.trim() === other.trim();

/** Each run of five words in a text, without its Markdown marks. */
function phrases(text: string): string[] {
  const words = text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
  return words.slice(4).map((_, i) => words.slice(i, i + 5).join(' '));
}

/**
 * Whether `later` says `earlier` again. A hook that refuses the end of a turn makes the run write its message once
 * more, mostly in the same words with what was asked for added.
 */
function saidAgain(earlier: string, later: string): boolean {
  if (same(earlier, later)) return true;
  const said = phrases(earlier);
  const again = new Set(phrases(later));
  // A short message shares its few phrases too easily to tell.
  return said.length >= 20 && said.filter((phrase) => again.has(phrase)).length >= said.length * 0.6;
}

/** Without a message the run went on to write again, and the words the report or the question card already shows. */
function unrepeated(items: ThreadItem[], launch: Launch): ThreadItem[] {
  const once = items.filter((item, index) => {
    if (item.kind !== 'claude') return true;
    const next = items.slice(index + 1).find((other) => other.kind === 'claude' || other.kind === 'you');
    return !(next?.kind === 'claude' && saidAgain(item.text, next.text));
  });
  if (launch.state === 'running') return once;
  const shown = [launch.message, launch.question?.question ?? ''].filter(Boolean);
  const from = once.map((item) => item.kind).lastIndexOf('you');
  return once.filter((item, index) => index < from || item.kind !== 'claude' || !shown.some((text) => saidAgain(item.text, text)));
}

interface RunThreadProps {
  launch: Launch;
  /** The run command's arguments, shown until the conversation is read. */
  asked: string;
  read?: () => Promise<ThreadLog | null>;
  /** What the run waits for: a new value brings its card below the conversation into view. */
  waits?: string;
  /** The run card. It stays under the message that started the run, and what comes later goes below it. */
  children?: ReactNode;
}

export function RunThread({ launch, asked, read, waits = '', children }: RunThreadProps) {
  const [log, setLog] = useState<ThreadLog | null>(null);
  const end = useRef<HTMLDivElement>(null);
  /** What the page was brought to last; null before the conversation was shown. */
  const shown = useRef<string | null>(null);

  useEffect(() => {
    let current = true;
    // A failure leaves what was read before: the run card and the report do not depend on it.
    read?.().then(
      (found) => current && setLog(found),
      () => {},
    );
    return () => {
      current = false;
    };
    // `launch` is a new object each time the run has news; the reader is new on every render of the caller.
  }, [launch]);

  const items = log ? unrepeated(log.items, launch) : [];

  useEffect(() => {
    const at = end.current;
    if (!at) return;
    const near = at.getBoundingClientRect().top - window.innerHeight < NEAR;
    const asks = waits !== '' && waits !== shown.current;
    const card = asks && (near || shown.current === null) ? document.querySelector<HTMLElement>('.thread .decision') : null;
    shown.current = waits;
    // A tall card is shown from its top, so that it can be read from there.
    if (card) card.scrollIntoView?.({ block: card.offsetHeight > window.innerHeight / 2 ? 'start' : 'end' });
    else if (near) at.scrollIntoView?.({ block: 'end' });
  }, [items.length, waits]);

  if (!items.length) {
    return (
      <>
        <p className="bubble">{asked}</p>
        {launch.files?.length ? <p className="muted bubble-files">Attached: {launch.files.join(', ')}</p> : null}
        {children}
        {launch.sent ? <p className="bubble">{launch.sent}</p> : null}
      </>
    );
  }

  const first = items.findIndex((item) => item.kind === 'you');
  return (
    <>
      {first < 0 ? children : null}
      {items.map((item, index) => {
        if (item.kind === 'phase') {
          return (
            <p key={item.seq} className="phase-break">
              Next phase
            </p>
          );
        }
        if (item.kind === 'answered') {
          return (
            <div key={item.seq} className="answered">
              <p className="answered-at">
                Answered · {new Date(item.at * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}
              </p>
              <p className="answered-pick">
                <span aria-hidden="true">✓</span>
                {item.chosen}
              </p>
              {item.others.length ? (
                <details>
                  <summary>Other options ({item.others.length})</summary>
                  <ul>
                    {item.others.map((option) => (
                      <li key={option}>{option}</li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </div>
          );
        }
        if (item.kind === 'you') {
          return [
            <p key={item.seq} className="bubble">
              {item.text}
            </p>,
            item.files.length ? (
              <p key={`${item.seq}-files`} className="muted bubble-files">
                Attached: {item.files.join(', ')}
              </p>
            ) : null,
            index === first ? <Fragment key="card">{children}</Fragment> : null,
          ];
        }
        if (item.kind === 'claude') {
          return (
            <div key={item.seq} className="said">
              <RunReport message={item.text} />
            </div>
          );
        }
        return (
          <details key={item.seq} className="work">
            <summary>
              Worked for {worked(item.ended - item.started)} · {item.calls.length} {item.calls.length === 1 ? 'step' : 'steps'}
            </summary>
            <ul>
              {item.calls.map((call, index) => (
                <li key={index} data-state={call.state}>
                  {call.name} {call.detail}
                  {call.state === 'ok' ? '' : ` · ${call.state}`}
                </li>
              ))}
            </ul>
          </details>
        );
      })}
      <div ref={end} />
    </>
  );
}
