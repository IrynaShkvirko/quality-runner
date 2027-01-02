import { useEffect, useState, type KeyboardEvent } from 'react';
import type { DocumentEntry } from './api';
import { BugsView } from './BugsView';
import { DocumentView } from './DocumentView';
import { FeatureList, featureRows, featuresOf, named, OTHER } from './FeatureList';

/** The tabs of a feature, in the order the method writes the files. Bugs are gathered from its note and drafts. */
const TABS = [
  { kind: 'context', label: 'Context', empty: 'No context file' },
  {
    kind: 'plan',
    label: 'Test plan',
    empty: 'No test plan',
    why: 'A run writes one when it designs the test cases; runs made before test plans existed have none.',
  },
  { kind: 'test_cases', label: 'Test cases', empty: 'No test cases' },
  { kind: 'bugs', label: 'Bugs', empty: 'No bugs' },
  { kind: 'report', label: 'Reports', empty: 'No report' },
];

const fileName = (path: string): string => path.slice(path.lastIndexOf('/') + 1).replace(/\.md$/, '');

interface DocumentsViewProps {
  documents: DocumentEntry[];
  read: (path: string) => Promise<string>;
  /** The path of the file to open first. */
  initial?: string;
}

export function DocumentsView({ documents, read, initial }: DocumentsViewProps) {
  // The drafts and writes of a run are only read by the Bugs tab.
  const shown = documents.filter((entry) => entry.kind !== 'writes').sort((a, b) => b.modified.localeCompare(a.modified));
  const rows = featureRows(shown);
  const features = rows.map((row) => row.name);
  const first = shown.find((entry) => entry.path === initial);
  const [wantedFeature, setWantedFeature] = useState<string | null>(first ? featuresOf(first)[0]! : null);
  // The feature with the newest file opens by itself.
  const feature = wantedFeature !== null && features.includes(wantedFeature) ? wantedFeature : (features[0] ?? OTHER);

  const own = shown.filter((entry) => featuresOf(entry).includes(feature));
  const note = own.find((entry) => entry.kind === 'note' && !entry.path.endsWith('.bug-drafts.md'));
  const filesOf = (kind: string) => (kind === 'bugs' ? (note && feature !== OTHER ? [note] : []) : own.filter((entry) => entry.kind === kind));

  // A feature note has no tab: it is shown only when a run's card or panel asked for it.
  const [kind, setKind] = useState(
    () => first?.kind ?? TABS.find((tab) => filesOf(tab.kind).length > 0)?.kind ?? 'context',
  );
  const [wanted, setWanted] = useState(initial ?? '');

  const current = rows.find((row) => row.name === feature);
  const counts: Record<string, number> = { test_cases: current?.cases ?? 0, bugs: current?.bugs ?? 0, report: filesOf('report').length };
  const files = filesOf(kind);
  const open = files.find((entry) => entry.path === wanted) ?? files[0];
  const tab = TABS.find((found) => found.kind === kind);

  // Stay on what is being read when the live feed brings a newer file.
  useEffect(() => {
    if (features.length && feature !== wantedFeature) setWantedFeature(feature);
    if (open && open.path !== wanted) setWanted(open.path);
  }, [feature, open?.path]);

  const pick = (next: string) => {
    setWantedFeature(next);
    if (kind === 'note') setKind('context');
  };

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
    if (step === 0) return;
    const index = TABS.findIndex((found) => found.kind === kind);
    const next = TABS[(index + step + TABS.length) % TABS.length]!.kind;
    setKind(next);
    document.getElementById(`tab-${next}`)?.focus();
  };

  return (
    <div className="documents">
      {rows.length ? <FeatureList features={rows} selected={feature} onPick={pick} /> : null}
      <div className="feature-documents">
        {current ? <h2 className="feature-title">{named(current)}</h2> : null}
        <div role="tablist" aria-label="Documents" className="tabs">
          {TABS.map((found) => (
            <button
              key={found.kind}
              id={`tab-${found.kind}`}
              type="button"
              role="tab"
              className="tab"
              aria-selected={found.kind === kind}
              aria-controls="document-panel"
              tabIndex={found.kind === kind || (!tab && found === TABS[0]) ? 0 : -1}
              onClick={() => setKind(found.kind)}
              onKeyDown={onKeyDown}
            >
              {found.label}
              {counts[found.kind] ? <span className="count"> {counts[found.kind]}</span> : null}
            </button>
          ))}
        </div>
        <div role="tabpanel" id="document-panel" aria-label={tab ? tab.label : 'Feature note'}>
          {open ? (
            <>
              {files.length > 1 ? (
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
              ) : null}
              <article className="card document" aria-label={fileName(open.path)}>
                {kind === 'bugs' ? (
                  <BugsView key={`bugs ${open.path}`} note={open} documents={documents} read={read} />
                ) : (
                  <DocumentView key={open.path} path={open.path} version={open.modified} kind={open.kind} read={read} />
                )}
              </article>
            </>
          ) : (
            <p className="note">
              {tab?.empty ?? 'No feature note'}
              {feature ? ` for ${feature}` : ''} yet.{tab && 'why' in tab ? ` ${tab.why}` : ''}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
