import { useState } from 'react';
import type { Launch, Panel, ThreadLog, Timeline, Upload, Usage } from './api';
import { PermissionCard } from './PermissionCard';
import { PhaseEnd } from './PhaseEnd';
import { RunReport, unasked } from './RunReport';
import { RunThread } from './RunThread';
import { QuestionCard } from './QuestionCard';
import { RunInput } from './RunInput';
import { CONTINUE, Recovery } from './Recovery';
import { RunCard } from './RunCard';
import { TestProgress } from './TestProgress';
import { RunHeader, type PanelSwitch } from './RunHeader';
import type { RunActions } from './RunMenu';
import { askedFor } from './runStatus';

const STATE: Record<Launch['state'], string> = {
  queued: 'Queued',
  running: 'Running…',
  finished: 'The session ended',
  failed: 'The run failed',
  stopped: 'Stopped',
  rate_limited: 'Stopped by a usage limit',
};

/** The two values of `gates.mode`, as `every-phase` or not. */
const STOPS: [boolean, string, string][] = [
  [false, 'Once, after Define', 'It still asks before writing to an environment and before filing bugs.'],
  [true, 'After every phase', 'You approve each phase before the next one starts.'],
];

interface StartRunProps {
  launch: Launch | null;
  /** Archive and Delete of the shown run. */
  actions?: RunActions;
  /** The project's `gates.mode`: what a run does when the command does not say. */
  gates: string;
  /** How the shown run closed, '' while it is open. */
  over?: string;
  /** The form for another run, although one was already started. */
  compose: boolean;
  /** A session is going, this run's or another's: only one goes at a time. */
  busy?: boolean;
  onStarted: () => void;
  readTimeline: (run: string) => Promise<Timeline>;
  readUsage?: () => Promise<Usage>;
  /** Shows the run's own page. */
  onOpen?: (run: string) => void;
  onConsole?: () => void;
  readPanel?: () => Promise<Panel | null>;
  readThread?: () => Promise<ThreadLog | null>;
  onOpenDocument?: (path: string) => void;
  panel?: PanelSwitch;
  onStart: (args: string, notes: string, files: Upload[]) => Promise<void>;
  onStop: () => Promise<void>;
  onAnswer: (id: string, answer: string, files?: Upload[]) => Promise<void>;
  onNext: (id: string, message?: string, files?: Upload[]) => Promise<void>;
  onDecide: (id: string, request: string, allow: boolean, all?: boolean) => Promise<void>;
  onDrop: (id: string) => Promise<void>;
}

export function StartRun({ launch, gates, over = '', compose, busy = false, onStarted, readTimeline, readUsage, onOpen, onConsole, readPanel, readThread, onOpenDocument, panel, onStart, onStop, onAnswer, onDrop, onNext, onDecide, actions }: StartRunProps) {
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const [chosen, setChosen] = useState<boolean | null>(null);
  /** The session whose message box you turned to the phase that ended. */
  const [asking, setAsking] = useState('');
  const everyPhase = chosen ?? gates === 'every-phase';
  const running = launch?.state === 'running';
  const queued = launch?.state === 'queued';
  const question = running ? null : launch?.question;
  const permissions = running ? (launch?.permissions ?? []) : [];
  const report = question && launch ? unasked(launch.message, question.question) : '';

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

  const failure = error ? (
    <p role="alert" className="note error">
      {error}
    </p>
  ) : null;

  if (compose || !launch) {
    return (
      <>
        <h1>What should be tested?</h1>
        <p className="lead">
          Say what to test in your own words: the ticket or pull request (or a feature name), web or mobile, the
          environment, and anything else worth knowing. To write tests for a feature whose cases were run live, type{' '}
          <code>automate {'{feature}'}</code>, with case ids to automate only those.
        </p>
        <RunInput
          disabled={sending}
          onSend={(args, notes, files) =>
            act(async () => {
              const mode = everyPhase ? 'every-phase' : 'single-approval';
              const flag = mode !== gates && !/(^|\s)(--)?gates[= ]/.test(args) ? ` --gates ${mode}` : '';
              await onStart(args + flag, notes, files);
              onStarted();
            })
          }
        />
        <fieldset className="stops">
          <legend>When should it stop for you?</legend>
          {STOPS.map(([every, title, meaning]) => (
            <label key={title}>
              <input type="radio" name="stops" checked={everyPhase === every} onChange={() => setChosen(every)} />
              <span>
                <strong>{title}</strong> <span className="muted">{meaning}</span>
              </span>
            </label>
          ))}
        </fieldset>
        {busy ? <p className="note">A run is going. A new one is queued and starts when its session ends.</p> : null}
        {failure}
      </>
    );
  }

  const asked = askedFor(launch.command);
  // It ended without a question and cannot go on, so it waits for words of yours. An automate run never has a next
  // phase and a closed one needs none; a session that failed or was stopped says that itself.
  const stuck = launch.state === 'finished' && launch.can_next === false && !launch.automate && !over;
  const handsOver = launch.state === 'finished' && !question && Boolean(launch.hands_over);
  const toNext = handsOver && asking !== launch.id;
  const waiting = Boolean(question || permissions.length) || stuck;
  return (
    <>
      <RunHeader {...actions} launch={launch} panel={panel} onOpen={onOpen} onConsole={onConsole} onStop={() => void act(onStop)} />
      <section className="thread" aria-label="Last started run">
        <RunThread launch={launch} asked={asked} read={readThread} waits={question?.question ?? permissions[0]?.id}>
          <RunCard
            launch={launch}
            status={question ? 'Waiting for your answer' : permissions.length ? 'Waiting for your permission' : over && launch.state === 'finished' ? over : STATE[launch.state]}
            waiting={waiting}
            readTimeline={readTimeline}
            readUsage={readUsage}
            onOpen={onOpen}
            onConsole={onConsole}
          >
            {running || queued ? (
              <button type="button" className="secondary" disabled={sending} onClick={() => void act(onStop)}>
                {queued ? 'Remove from queue' : 'Stop'}
              </button>
            ) : null}
          </RunCard>
        </RunThread>
        {launch.progress ? (
          <TestProgress
            progress={launch.progress}
            onFix={
              running || queued || question || sending
                ? undefined
                : () =>
                    void act(async () => {
                      // A run of its own: `automate {feature} --fix` counts the rounds and asks before the push.
                      await onStart(`automate ${asked.split(' ')[1]} --fix`, '', []);
                      onStarted();
                    })
            }
          />
        ) : null}
        {!running && launch.message && !question ? (
          <section className="card report" aria-label="Report">
            <RunReport message={launch.message} />
          </section>
        ) : null}
        {failure}
        {permissions.map((request) => (
          <PermissionCard
            key={request.id}
            request={request}
            phase={launch.automate ? '' : launch.sessions?.at(-1)?.phase}
            disabled={sending}
            onDecide={(allow, all) => void act(() => onDecide(launch.id, request.id, allow, all))}
          />
        ))}
        {launch.started_after ? (
          <p className="muted">{launch.started_after} closed and its checks passed, so the next phase started by itself.</p>
        ) : null}
        {running && launch.batches ? (
          <p className="muted">The last session filled its context, so a fresh one goes on with the rest of the plan.</p>
        ) : null}
        <Recovery launch={launch} disabled={sending} onStop={() => void act(onStop)} onContinue={() => void act(() => onAnswer(launch.id, CONTINUE))} />
        {running && launch.allow_all ? <p className="waiting">All actions are allowed until this phase ends.</p> : null}
        {queued ? <p className="muted">It starts by itself when the running session ends.</p> : null}
        {running || queued ? null : (
          <>
            <PhaseEnd launch={launch} disabled={sending} readTimeline={readTimeline} onNext={() => void act(() => onNext(launch.id))} />
            {question ? (
              <QuestionCard
                key={question.question}
                question={question}
                disabled={sending}
                onAnswer={(answer) => void act(() => onAnswer(launch.id, answer))}
                ticket={launch.name?.split(' · ')[0]}
                asked={launch.asked ?? undefined}
                run={launch.run}
                readTimeline={readTimeline}
                readPanel={readPanel}
                onOpenDocument={onOpenDocument}
                onOpenRun={onOpen}
                stated={report.toLowerCase().includes(question.question.toLowerCase())}
                onRequestChanges={() => document.querySelector<HTMLTextAreaElement>('.dock textarea')?.focus()}
              >
                {report ? <RunReport message={report} /> : null}
              </QuestionCard>
            ) : null}
            {launch.resume ? (
              <details className="terminal">
                <summary>{question || stuck ? 'Answer in your terminal' : 'Carry on in your terminal'}</summary>
                <code>{launch.resume}</code>
              </details>
            ) : null}
          </>
        )}
      </section>
      <div className="dock">
        {busy && !running && !queued ? <p className="note">Another run is going. Your message is queued and sent when its session ends.</p> : null}
        {handsOver ? (
          <fieldset className="send-to">
            <legend>Send to</legend>
            {[true, false].map((next) => (
              <label key={String(next)}>
                <input type="radio" name="send-to" checked={toNext === next} onChange={() => setAsking(next ? '' : launch.id)} />
                {next ? 'The next phase, which starts it' : 'The phase that ended'}
              </label>
            ))}
          </fieldset>
        ) : null}
        {launch.later ? (
          <div className="later">
            <p>{running ? 'Sends when this phase ends' : 'Not sent yet'}</p>
            <blockquote>{launch.later}</blockquote>
            {running || queued ? null : (
              <button type="button" disabled={sending} onClick={() => void act(() => (toNext ? onNext(launch.id, launch.later) : onAnswer(launch.id, launch.later!)))}>
                Send it
              </button>
            )}
            <button type="button" disabled={sending} onClick={() => void act(() => onDrop(launch.id))}>
              Remove
            </button>
          </div>
        ) : null}
        <RunInput
          key={launch.id}
          noFiles={running}
          reply
          placeholder={running ? 'Write a message. It is sent when this phase ends…' : question ? 'Or write your own answer…' : toNext ? 'Write a message to start the next phase with…' : undefined}
          disabled={sending || queued}
          onSend={(text, _, files) => act(() => (toNext && !running ? onNext(launch.id, text, files) : onAnswer(launch.id, text, files)))}
        />
      </div>
    </>
  );
}
