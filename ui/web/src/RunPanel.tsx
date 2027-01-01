/*
 * The side panel of a started run: facts, stages, artifacts, its sessions and limits. The header shows or hides it.
 */
import { useEffect, useState } from 'react';
import type { Launch, Limits, Panel, Timeline } from './api';
import { PhaseTimeline } from './PhaseTimeline';
import { SessionList } from './SessionList';

const KIND: Record<string, string> = { context: 'Context', note: 'Feature note', plan: 'Test plan', test_cases: 'Test cases', report: 'Report' };

interface RunPanelProps {
  launch: Launch;
  read: () => Promise<Panel | null>;
  /** A new value reads the panel again: the documents, which a run adds to as it goes. */
  documents: number;
  readTimeline: (run: string) => Promise<Timeline>;
  readLimits?: () => Promise<Limits>;
  /** Shows a document on the Documents page. */
  onOpen: (path: string) => void;
}

export function RunPanel({ launch, read, documents, readTimeline, readLimits, onOpen }: RunPanelProps) {
  const [panel, setPanel] = useState<Panel | null>(null);
  const [limits, setLimits] = useState<Limits | null>(null);
  const stamp = `${launch.id} ${launch.run} ${launch.state} ${documents}`;

  useEffect(() => {
    let current = true;
    // The panel is extra: a failed read keeps what it showed.
    read().then(
      (value) => current && setPanel(value),
      () => {},
    );
    readLimits?.().then(
      (value) => current && setLimits(value),
      () => {},
    );
    return () => {
      current = false;
    };
    // The readers are new functions on every render of the caller.
  }, [stamp]);

  const plan: [string, string][] = [
    ['Plan, 5h', limits?.five_hour],
    ['Plan, week', limits?.seven_day],
  ].flatMap(([label, window]) =>
    window && typeof window === 'object' ? [[label as string, `${Math.round(window.utilization * 100)}% used`]] : [],
  );

  return (
    <aside className="run-panel" aria-label="Run details">
      {panel ? (
        <>
          <section>
            <h2>Facts</h2>
            <dl>
              {panel.facts.map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>
                    {label === 'Repo' && panel.repo_url ? (
                      <a href={panel.repo_url} target="_blank" rel="noreferrer">
                        {value}
                      </a>
                    ) : (
                      value
                    )}
                  </dd>
                </div>
              ))}
            </dl>
          </section>
          {launch.automate ? null : (
            <section>
              <h2>Stages</h2>
              <PhaseTimeline
                runId={launch.run ?? ''}
                stamp={`${launch.state} ${launch.steps?.length ?? 0}`}
                read={readTimeline}
                sessions={launch.sessions}
                label="Stages"
              />
            </section>
          )}
          <section>
            <h2>Artifacts</h2>
            {panel.artifacts.length ? (
              <ul className="run-panel-files">
                {panel.artifacts.map(({ path, kind }) => (
                  <li key={path}>
                    <button type="button" className="file" title={path} onClick={() => onOpen(path)}>
                      {KIND[kind] ?? kind}: {path.slice(path.lastIndexOf('/') + 1)}
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">Nothing written yet.</p>
            )}
          </section>
          <section>
            <h2>Runs</h2>
            {launch.sessions?.length ? (
              <SessionList sessions={launch.sessions} />
            ) : panel.phases.length ? (
              <dl>
                {panel.phases.map((row) => (
                  <div key={row.phase}>
                    <dt>{row.phase}</dt>
                    <dd>{row.cost ? `${row.total} · ${row.cost}` : row.total}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="muted">No tokens recorded yet.</p>
            )}
          </section>
          <section>
            <h2>Limits</h2>
            <dl>
              {[...panel.limits, ...plan].map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </section>
        </>
      ) : null}
    </aside>
  );
}
