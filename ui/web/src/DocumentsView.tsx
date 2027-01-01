import { useEffect, useState, type KeyboardEvent } from 'react';
import type { DocumentEntry } from './api';
import { BugsView } from './BugsView';
import { DocumentView } from './DocumentView';

/** The server's document kinds, in the order the method writes them. Bugs are gathered from a feature's files. */
const KINDS = [
  { kind: 'context', label: 'Context', empty: 'No context files yet.' },
  { kind: 'note', label: 'Feature notes', empty: 'No feature notes yet.' },
  { kind: 'plan', label: 'Test plan', empty: 'No test plan yet. A run writes one when it designs the cases.' },
  { kind: 'test_cases', label: 'Test cases', empty: 'No test cases yet.' },
  { kind: 'bugs', label: 'Bugs', empty: 'No bugs yet.' },
  { kind: 'report', label: 'Reports', empty: 'No reports yet.' },
];

const fileName = (path: string): string => path.slice(path.lastIndexOf('/') + 1).replace(/\.md$/, '');

interface DocumentsViewProps {
  documents: DocumentEntry[];
  read: (path: string) => Promise<string>;
  /** The path of the file to open first. */
  initial?: string;
}

export function DocumentsView({ documents, read, initial }: DocumentsViewProps) {
  const filesOf = (kind: string) =>
    documents
      .filter((entry) => (kind === 'bugs' ? entry.kind === 'note' && !entry.path.endsWith('.bug-drafts.md') : entry.kind === kind))
      .sort((a, b) => b.modified.localeCompare(a.modified));
  const [kind, setKind] = useState(
    () => documents.find((entry) => entry.path === initial)?.kind ?? KINDS.find((tab) => filesOf(tab.kind).length > 0)?.kind ?? 'context',
  );
  const [wanted, setWanted] = useState(initial ?? '');

  const files = filesOf(kind);
  // The newest file opens by itself, also when the chosen one is gone after a refresh.
  const open = files.find((entry) => entry.path === wanted) ?? files[0];

  // Stay on the file being read when the live feed brings a newer one.
  useEffect(() => {
    if (open && open.path !== wanted) setWanted(open.path);
  }, [open?.path]);

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
    if (step === 0) return;
    const index = KINDS.findIndex((tab) => tab.kind === kind);
    const next = KINDS[(index + step + KINDS.length) % KINDS.length]!.kind;
    setKind(next);
    document.getElementById(`tab-${next}`)?.focus();
  };

  return (
    <div className="documents">
      <div role="tablist" aria-label="Documents" className="tabs">
        {KINDS.map((tab) => (
          <button
            key={tab.kind}
            id={`tab-${tab.kind}`}
            type="button"
            role="tab"
            className="tab"
            aria-selected={tab.kind === kind}
            aria-controls="document-panel"
            tabIndex={tab.kind === kind ? 0 : -1}
            onClick={() => setKind(tab.kind)}
            onKeyDown={onKeyDown}
          >
            {tab.label} {tab.kind === 'bugs' ? null : <span className="count">{filesOf(tab.kind).length}</span>}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="document-panel" aria-labelledby={`tab-${kind}`}>
        {open ? (
          <>
            <ul className="files" aria-label="Files">
              {files.map((entry) => (
                <li key={entry.path}>
                  <button
                    type="button"
                    className="file"
                    title={entry.path}
                    aria-current={entry.path === open.path}
                    onClick={() => setWanted(entry.path)}
                  >
                    {fileName(entry.path)}
                  </button>
                </li>
              ))}
            </ul>
            <article className="card document" aria-label={fileName(open.path)}>
              {kind === 'bugs' ? (
                <BugsView key={`bugs ${open.path}`} note={open} documents={documents} read={read} />
              ) : (
                <DocumentView key={open.path} path={open.path} version={open.modified} kind={open.kind} read={read} />
              )}
            </article>
          </>
        ) : (
          <p className="note">{KINDS.find((tab) => tab.kind === kind)!.empty}</p>
        )}
      </div>
    </div>
  );
}
