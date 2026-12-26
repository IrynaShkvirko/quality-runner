/*
 * Adapted from jarvis-agent, web/src/features/capabilities/CapabilitiesPage.tsx at commit 741cd75,
 * Copyright (c) 2026 Ivan Lapa, MIT License.
 */
import { useEffect, useState } from 'react';
import type { Abilities } from './api';

const SECTIONS: [keyof Abilities, string][] = [
  ['skills', 'Skills'],
  ['agents', 'Subagents'],
  ['guards', 'Guards'],
];

export function Capabilities({ read }: { read: () => Promise<Abilities> }) {
  const [found, setFound] = useState<Abilities | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let current = true;
    read().then(
      (abilities) => current && setFound(abilities),
      (failure: Error) => current && setError(failure.message),
    );
    return () => {
      current = false;
    };
    // `read` is a new function on every render of the caller; the files are read when the page opens.
  }, []);

  return (
    <div className="capabilities">
      <h1>Capabilities</h1>
      <p className="intro">
        What a run can use, and what checks it. Some guards act only in their phase or when a setting turns them on. All of these change through git. MCP servers are on the Connections page.
      </p>
      {error ? (
        <p role="alert" className="note error">
          {error}
        </p>
      ) : null}
      {found === null && !error ? <p className="intro">Loading capabilities…</p> : null}
      {found
        ? SECTIONS.map(([key, title]) => (
            <section key={key} aria-label={title}>
              <h2>{title}</h2>
              {found[key].length === 0 ? <p className="intro">None found.</p> : null}
              <ul>
                {found[key].map((item) => (
                  <li key={item.name} aria-label={item.name}>
                    <h3>
                      {item.name} <span className="badge">Built-in</span>
                    </h3>
                    <p>{item.description.replaceAll('`', '') || 'No description.'}</p>
                    {item.facts.length ? (
                      <p className="facts">{item.facts.map(([label, value]) => `${label}: ${value}`).join(' · ')}</p>
                    ) : null}
                  </li>
                ))}
              </ul>
            </section>
          ))
        : null}
    </div>
  );
}
