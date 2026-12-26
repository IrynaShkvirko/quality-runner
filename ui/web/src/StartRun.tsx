import { useState, type FormEvent } from 'react';
import type { Launch } from './api';
import { Markdown } from './components/Markdown';
import { PermissionCard } from './PermissionCard';
import { QuestionCard } from './QuestionCard';
import { RunSteps } from './RunSteps';

const STATE: Record<Launch['state'], string> = {
  running: 'Running…',
  finished: 'The session ended',
  failed: 'The run failed',
  stopped: 'Stopped',
  rate_limited: 'Stopped by a usage limit',
};

interface StartRunProps {
  launch: Launch | null;
  onStart: (args: string) => Promise<void>;
  onStop: () => Promise<void>;
  onAnswer: (id: string, answer: string) => Promise<void>;
  onNext: (id: string) => Promise<void>;
  onDecide: (id: string, request: string, allow: boolean) => Promise<void>;
}

export function StartRun({ launch, onStart, onStop, onAnswer, onNext, onDecide }: StartRunProps) {
  const [draft, setDraft] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const running = launch?.state === 'running';
  const question = running ? null : launch?.question;
  const permissions = running ? (launch?.permissions ?? []) : [];

  const act = async (action: () => Promise<void>) => {
    setSending(true);
    setError('');
    try {
      await action();
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setSending(false);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void act(async () => {
      await onStart(draft);
      setDraft('');
    });
  };

  return (
    <>
      <h1>Start a run</h1>
      <p className="lead">The same words as after the command: what to test, then web, mobile or both, then --env NAME.</p>
      <form className="card token-form" onSubmit={submit}>
        <input
          aria-label="Run arguments"
          placeholder="Ticket key, pull request link or feature name"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
        <button className="primary" disabled={sending || running || !draft.trim()}>
          Start
        </button>
      </form>
      {error ? (
        <p role="alert" className="note error">
          {error}
        </p>
      ) : null}
      {launch ? (
        <section className="card launch" aria-label="Last started run">
          <p className="launch-state" data-state={question || permissions.length ? 'waiting' : launch.state}>
            {question ? 'Waiting for your answer' : permissions.length ? 'Waiting for your permission' : STATE[launch.state]}
          </p>
          <code>{launch.command}</code>
          <RunSteps key={launch.id} steps={launch.steps ?? []} hidden={launch.hidden ?? 0} running={running} />
          {permissions.map((request) => (
            <PermissionCard
              key={request.id}
              request={request}
              disabled={sending}
              onDecide={(allow) => void act(() => onDecide(launch.id, request.id, allow))}
            />
          ))}
          {running ? (
            <button type="button" className="secondary" disabled={sending} onClick={() => void act(onStop)}>
              Stop
            </button>
          ) : (
            <>
              {launch.message ? <Markdown>{launch.message}</Markdown> : null}
              {question ? (
                <QuestionCard
                  key={question.question}
                  question={question}
                  disabled={sending}
                  onAnswer={(answer) => void act(() => onAnswer(launch.id, answer))}
                />
              ) : null}
              {launch.state === 'finished' && !question ? (
                <button type="button" className="primary next" disabled={sending} onClick={() => void act(() => onNext(launch.id))}>
                  Start next phase
                </button>
              ) : null}
              <p className="muted">{question ? 'Or answer in your terminal:' : 'To carry on, run this in your terminal:'}</p>
              <code>{launch.resume}</code>
            </>
          )}
        </section>
      ) : null}
    </>
  );
}
