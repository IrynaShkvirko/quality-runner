import { useEffect, useState } from 'react';
import type { DocumentEntry } from './api';
import { bugsOf, type Bug, type BugSources } from './bugs';
import { Markdown } from './components/Markdown';
import { sentence, sentences } from './sentences';

const SEEN: Record<Bug['seen'], string> = { live: 'Confirmed live', refuted: 'Not reproduced', found: 'Not confirmed yet' };

const nameOf = (path: string): string => path.slice(path.lastIndexOf('/') + 1);

/** The files that tell about the bugs of a feature: its note, and the drafts and writes named after it. */
export function sourcesOf(note: DocumentEntry, documents: DocumentEntry[]): Partial<Record<keyof BugSources, DocumentEntry>> {
  const feature = nameOf(note.path).replace(/\.md$/, '');
  const named = (name: string, kind: string) => documents.find((entry) => entry.kind === kind && nameOf(entry.path) === name);
  return {
    note,
    drafts: named(`${feature}.drafts.md`, 'writes') ?? named(`${feature}.bug-drafts.md`, 'note'),
    writes: named(`${feature}.md`, 'writes'),
  };
}

function Row({ name, children }: { name: string; children: string }) {
  return children ? (
    <div>
      <dt>{name}</dt>
      <dd>
        <Markdown>{children}</Markdown>
      </dd>
    </div>
  ) : null;
}

const coded = (names: string[]): string => names.map((name) => `- \`${name}\``).join('\n');

function BugCard({ bug, first }: { bug: Bug; first: boolean }) {
  const [shown, setShown] = useState(first);
  return (
    <section className="fold bug">
      <h2>
        <button type="button" aria-expanded={shown} onClick={() => setShown(!shown)}>
          <span className="bug-head">
            <span className="bug-title">
              {bug.id} · {sentence(bug.title)}
            </span>
            <span className="bug-facts">
              {bug.severity ? (
                <span className="bug-severity" data-severity={bug.severity.toLowerCase()}>
                  {sentence(bug.severity.toLowerCase())}
                </span>
              ) : null}
              <span>{SEEN[bug.seen]}</span>
              <span>{bug.ticket ? `Filed as ${bug.ticket}` : bug.decision ? sentence(bug.decision.split(/[:(]/)[0].trim()) : 'No ticket yet'}</span>
            </span>
          </span>
        </button>
      </h2>
      {shown ? (
        <div className="fold-body">
          <dl className="facts">
            {bug.parts.map(([name, text]) => (
              <Row key={name} name={name}>
                {sentences(text)}
              </Row>
            ))}
            <Row name="Files">{coded(bug.files)}</Row>
            <Row name="APIs">{coded(bug.apis)}</Row>
            <Row name="Test cases">{bug.cases.join(', ')}</Row>
            <Row name="No ticket">{sentence(bug.decision)}</Row>
          </dl>
        </div>
      ) : null}
    </section>
  );
}

interface BugsViewProps {
  note: DocumentEntry;
  documents: DocumentEntry[];
  read: (path: string) => Promise<string>;
}

/** The bugs of one feature, the most severe first. The caller gives it a `key`, so another feature starts fresh. */
export function BugsView({ note, documents, read }: BugsViewProps) {
  const [bugs, setBugs] = useState<Bug[] | null>(null);
  const [error, setError] = useState('');
  const sources = sourcesOf(note, documents);
  const stamp = Object.values(sources).map((entry) => entry && `${entry.path} ${entry.modified}`).join(' ');

  useEffect(() => {
    let current = true;
    const { drafts, writes } = sources;
    Promise.all([read(note.path), drafts ? read(drafts.path) : '', writes ? read(writes.path) : '']).then(
      ([text, draft, write]) => {
        if (!current) return;
        setBugs(bugsOf({ note: text, drafts: draft, writes: write }));
        setError('');
      },
      (failure: Error) => current && setError(failure.message),
    );
    return () => {
      current = false;
    };
    // `read` and `sources` are new on every render; `stamp` says when one of the files is another.
  }, [stamp]);

  if (error) {
    return (
      <p role="alert" className="note error">
        {error}
      </p>
    );
  }
  if (!bugs) return <p className="note">Loading…</p>;
  if (!bugs.length) return <p className="note">No bugs recorded for this feature.</p>;
  return (
    <div className="folds">
      {bugs.map((bug, i) => (
        <BugCard key={bug.id} bug={bug} first={i === 0} />
      ))}
    </div>
  );
}
