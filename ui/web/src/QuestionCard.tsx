/*
 * The decision a run waits on: what it reports, the document to look at, and the answer. A question that asks to accept
 * the recommendations has Approve and Request changes; any other has its own choices. Your own words go in the message
 * box below.
 */
import { useEffect, useState, type ReactNode } from 'react';
import type { Panel, Question, Timeline } from './api';
import { Markdown } from './components/Markdown';

/** The option of a gate question that takes every recommendation. */
export const ACCEPT_ALL = /^accept all\b/i;

/** The document a phase's decision is about, the first kind that exists. */
const ABOUT: Record<string, string[]> = {
  Explore: ['note', 'context'],
  Define: ['note', 'context'],
  Design: ['test_cases', 'plan', 'note'],
  Verify: ['test_cases', 'note'],
  Execute: ['report', 'test_cases'],
  Report: ['report', 'test_cases'],
};

const NAME: Record<string, string> = { context: 'context', note: 'feature note', plan: 'test plan', test_cases: 'test cases', report: 'report' };

export const ago = (seconds: number): string => {
  const minutes = Math.floor(seconds / 60);
  if (minutes < 1) return 'just now';
  return minutes < 60 ? `${minutes} min ago` : `${Math.floor(minutes / 60)} h ago`;
};

interface QuestionCardProps {
  question: Question;
  disabled: boolean;
  onAnswer: (answer: string) => void;
  /** The ticket key, '' when the command names none. */
  ticket?: string;
  /** Seconds since 1970. */
  asked?: number;
  /** The id of the run, '' until it has a journal. */
  run?: string;
  readTimeline?: (run: string) => Promise<Timeline>;
  readPanel?: () => Promise<Panel | null>;
  onOpenDocument?: (path: string) => void;
  onOpenRun?: (run: string) => void;
  /** Takes you to the message box. */
  onRequestChanges?: () => void;
  /** The report the question came with. */
  children?: ReactNode;
  /** The report already asks the question, so it is not asked twice. */
  stated?: boolean;
}

export function QuestionCard({
  question,
  disabled,
  onAnswer,
  ticket,
  asked,
  run = '',
  readTimeline,
  readPanel,
  onOpenDocument,
  onOpenRun,
  onRequestChanges,
  children,
  stated = false,
}: QuestionCardProps) {
  const [picked, setPicked] = useState('');
  const [phase, setPhase] = useState('');
  const [files, setFiles] = useState<Panel['artifacts']>([]);
  const accept = question.options.find((option) => ACCEPT_ALL.test(option));

  useEffect(() => {
    let current = true;
    // Both are extra: without them the card still asks.
    if (run) {
      readTimeline?.(run).then(
        (timeline) => {
          const now = timeline.phases.find((entry) => entry.state === 'waiting' || entry.state === 'running');
          if (current && now) setPhase(now.name);
        },
        () => {},
      );
    }
    readPanel?.().then(
      (panel) => current && setFiles(panel?.artifacts ?? []),
      () => {},
    );
    return () => {
      current = false;
    };
    // The readers are new functions on every render of the caller.
  }, [run]);

  const about = (ABOUT[phase] ?? []).map((kind) => files.find((file) => file.kind === kind)).find(Boolean);

  return (
    <article className="question decision" aria-label="Question">
      <p className="decision-head">
        <strong>
          <span aria-hidden="true">● </span>Needs your decision
        </strong>
        {ticket ? <span>· {ticket}</span> : null}
        {phase ? <span>· {phase}</span> : null}
        {asked ? <span>· asked {ago(Date.now() / 1000 - asked)}</span> : null}
      </p>
      {children}
      {about && onOpenDocument ? (
        <button type="button" className="secondary decision-open" onClick={() => onOpenDocument(about.path)}>
          Open the {NAME[about.kind]}
        </button>
      ) : null}
      {stated ? null : (
        <div className="asking" role="heading" aria-level={2}>
          <Markdown>{question.question.replace(/^[a-z](?=[a-z]*\s)/, (letter) => letter.toUpperCase())}</Markdown>
        </div>
      )}
      {accept ? null : (
        <div className="choices" role="group" aria-label="Options">
          {question.options.map((option) => (
            <button
              key={option}
              type="button"
              className="choice"
              aria-pressed={picked === option}
              disabled={disabled}
              onClick={() => setPicked(option)}
            >
              {option}
            </button>
          ))}
        </div>
      )}
      <div className="decision-actions">
        {accept ? (
          <>
            <button type="button" className="approve" title={accept} disabled={disabled} onClick={() => onAnswer(accept)}>
              Approve
            </button>
            <button type="button" className="secondary" disabled={disabled} onClick={onRequestChanges}>
              Request changes
            </button>
          </>
        ) : (
          <button type="button" className="approve" disabled={disabled || !picked} onClick={() => onAnswer(picked)}>
            Send answer
          </button>
        )}
        {accept || picked ? null : <span className="muted">Choose an answer, or write your own below.</span>}
        {run && onOpenRun ? (
          <button type="button" className="link" onClick={() => onOpenRun(run)}>
            Open run →
          </button>
        ) : null}
      </div>
    </article>
  );
}
