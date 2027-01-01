/*
 * The started session as a console: its facts and tokens, every event with filters and search, a message box and Stop.
 */
import { useEffect, useState } from 'react';
import type { ConsoleEvent, ConsoleLog, Launch, Upload } from './api';
import { RunInput } from './RunInput';

const FILTERS: Record<string, (event: ConsoleEvent) => boolean> = {
  All: () => true,
  Messages: (event) => event.kind === 'message',
  'Tool calls': (event) => event.kind === 'tool',
  Errors: (event) => isError(event),
  System: (event) => event.kind === 'system' || event.kind === 'finished',
};

const isError = (event: ConsoleEvent): boolean =>
  event.kind === 'error' || event.state === 'failed' || Boolean(event.failed);

const LABEL: Record<ConsoleEvent['kind'], string> = {
  message: 'Message',
  tool: 'Tool',
  system: 'System',
  finished: 'Turn finished',
  error: 'Error',
};

const time = (seconds: number): string => new Date(seconds * 1000).toLocaleTimeString('en-GB');

function Output({ text }: { text: string }) {
  const [all, setAll] = useState(false);
  const long = text.length > 400 || text.split('\n').length > 6;
  return (
    <>
      <pre className="console-output">{long && !all ? `${text.split('\n').slice(0, 6).join('\n').slice(0, 400)}…` : text}</pre>
      {long ? (
        <button type="button" className="link" onClick={() => setAll(!all)}>
          {all ? 'Show less' : 'Show more'}
        </button>
      ) : null}
    </>
  );
}

/** The first text of a call's input, on one line: the command, the path or the question. */
function gist(input = ''): string {
  try {
    const first = Object.values(JSON.parse(input) as Record<string, unknown>).find((value) => typeof value === 'string' && value.trim());
    return typeof first === 'string' ? first.trim().replace(/\s+/g, ' ') : '';
  } catch {
    // A long input, such as a whole file, arrives cut short: its first text is still there.
    return /:\s*"((?:[^"\\\n]|\\.)+)"/.exec(input)?.[1] ?? '';
  }
}

function Row({ event }: { event: ConsoleEvent }) {
  const tool = event.kind === 'tool';
  return (
    <tr data-kind={event.kind}>
      <td className="console-when">{time(event.at)}</td>
      <td className="console-from">{event.who === 'you' ? 'You' : LABEL[event.kind]}</td>
      <td className="console-what">
        {tool ? (
          // What went wrong is open from the start.
          <details open={isError(event)}>
            <summary>
              <strong>{event.name}</strong> <span className="console-gist">{gist(event.input)}</span>
            </summary>
            <p className="muted">Input</p>
            <pre className="console-output">{event.input}</pre>
            {event.output ? (
              <>
                <p className="muted">Output</p>
                <Output text={event.output} />
              </>
            ) : null}
          </details>
        ) : (
          <p className={event.kind === 'system' ? 'muted' : 'console-text'} data-failed={isError(event) || undefined}>
            {event.text}
          </p>
        )}
      </td>
      <td className="console-when">
        {tool ? (
          <>
            <span className="console-state" data-state={event.state}>
              {event.state}
            </span>
            {event.ms != null ? ` · ${event.ms} ms` : null}
            {event.sub ? ' · subagent' : null}
          </>
        ) : null}
      </td>
    </tr>
  );
}

interface ConsoleViewProps {
  /** A new value reads the console again. */
  launch: Launch;
  read: () => Promise<ConsoleLog | null>;
  onBack: () => void;
  onStop: () => Promise<void>;
  onSend: (id: string, text: string, files: Upload[]) => Promise<void>;
}

export function ConsoleView({ launch, read, onBack, onStop, onSend }: ConsoleViewProps) {
  const [log, setLog] = useState<ConsoleLog | null>(null);
  const [filter, setFilter] = useState('All');
  const [query, setQuery] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const running = launch.state === 'running';
  const queued = launch.state === 'queued';

  useEffect(() => {
    let current = true;
    read().then(
      (value) => current && setLog(value),
      (failure: Error) => current && setError(failure.message),
    );
    return () => {
      current = false;
    };
    // `read` is a new function on every render of the caller.
  }, [launch]);

  const act = async (action: () => Promise<void>) => {
    setSending(true);
    setError('');
    try {
      await action();
      return true;
    } catch (failure) {
      setError((failure as Error).message);
      return false;
    } finally {
      setSending(false);
    }
  };

  const wanted = query.trim().toLowerCase();
  const events = (log?.events ?? []).filter(
    (event) =>
      FILTERS[filter](event) &&
      (!wanted || [event.name, event.text, event.input, event.output].join('\n').toLowerCase().includes(wanted)),
  );
  const errors = (log?.events ?? []).filter(isError).length;
  const facts: [string, string | number][] = log
    ? [
        ['Status', running ? 'Running' : launch.state === 'finished' ? 'Idle' : launch.state.replace('_', ' ')],
        ['Model', log.model || '—'],
        ['CLI session', log.id],
        ['Messages sent', log.sends],
      ]
    : [];
  const counts: [string, string][] = log
    ? [
        ['Input tokens', log.input.toLocaleString('en-US')],
        ['Output tokens', log.output.toLocaleString('en-US')],
        ['Cache read', log.cache_read.toLocaleString('en-US')],
        ['Cache write', log.cache_write.toLocaleString('en-US')],
        ['Cost', `$${log.cost_usd.toFixed(2)}`],
        ['Duration', `${(log.duration_ms / 1000).toFixed(1)} s`],
        ['Turns', String(log.turns)],
      ]
    : [];

  return (
    <>
      <header className="topbar">
        <h1>Session · {launch.name?.split(' · ')[0] || 'run'}</h1>
        <button type="button" className="link" onClick={onBack}>
          ← Back to the run
        </button>
      </header>
      <section className="console" aria-label="Console">
        <dl className="console-facts">
          {facts.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        <p className="console-counts" title="Counted when a turn ends. The cost is Claude Code's estimate, not a bill.">
          {counts.map(([label, value]) => (
            <span key={label}>
              {label} <code>{value}</code>
            </span>
          ))}
        </p>
        <div className="console-filters">
          {Object.keys(FILTERS).map((name) => (
            <button key={name} type="button" className="console-filter" aria-pressed={filter === name} onClick={() => setFilter(name)}>
              {name}
            </button>
          ))}
          <input type="search" aria-label="Search events" placeholder="Search events" value={query} onChange={(event) => setQuery(event.target.value)} />
          <span className="muted">{errors ? `${errors} ${errors === 1 ? 'error' : 'errors'}` : 'No errors'}</span>
        </div>
        {log?.dropped ? <p className="muted">{log.dropped} earlier events are not shown.</p> : null}
        {log && !events.length ? <p className="muted">No events match.</p> : null}
        {events.length ? (
          <div className="table-wrap">
            <table className="console-events" aria-label="Events">
              <thead>
                <tr>
                  {['Time', 'From', 'Event', 'State'].map((name) => (
                    <th key={name} scope="col">
                      {name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {events.map((event) => (
                  <Row key={`${log?.id} ${event.seq}`} event={event} />
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
        {error ? (
          <p role="alert" className="note error">
            {error}
          </p>
        ) : null}
      </section>
      <div className="dock">
        <RunInput key={launch.id} reply disabled={sending || running || queued} onSend={(text, _, files) => act(() => onSend(launch.id, text, files))} />
        <button type="button" className="secondary console-stop" disabled={!(running || queued) || sending} onClick={() => void act(onStop)}>
          {queued ? 'Remove from queue' : 'Stop run'}
        </button>
      </div>
    </>
  );
}
