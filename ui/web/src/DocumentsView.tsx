/*
 * The tabs are adapted from jarvis-agent, web/src/features/tasks/ArtifactTabs.tsx at commit 741cd75,
 * Copyright (c) 2026 Ivan Lapa, MIT License. The kinds and the list of files are quality-runner's own.
 */
import { useEffect, useState, type KeyboardEvent } from 'react';
import type { DocumentEntry } from './api';
import { DocumentView } from './DocumentView';

/** The server's document kinds, in the order the method writes them. */
const KINDS = [
  { kind: 'context', label: 'Context', empty: 'No context files yet.' },
  { kind: 'note', label: 'Feature notes', empty: 'No feature notes yet.' },
  { kind: 'test_cases', label: 'Test cases', empty: 'No test cases yet.' },
  { kind: 'report', label: 'Reports', empty: 'No reports yet.' },
];

const fileName = (path: string): string => path.slice(path.lastIndexOf('/') + 1).replace(/\.md$/, '');

interface DocumentsViewProps {
  documents: DocumentEntry[];
  read: (path: string) => Promise<string>;
}

export function DocumentsView({ documents, read }: DocumentsViewProps) {
  const filesOf = (kind: string) =>
    documents.filter((entry) => entry.kind === kind).sort((a, b) => b.modified.localeCompare(a.modified));
  const [kind, setKind] = useState(() => KINDS.find((tab) => filesOf(tab.kind).length > 0)?.kind ?? 'context');
  const [wanted, setWanted] = useState('');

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
            {tab.label} <span className="count">{filesOf(tab.kind).length}</span>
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
              <DocumentView key={`${open.path} ${open.modified}`} path={open.path} read={read} />
            </article>
          </>
        ) : (
          <p className="note">{KINDS.find((tab) => tab.kind === kind)!.empty}</p>
        )}
      </div>
    </div>
  );
}
