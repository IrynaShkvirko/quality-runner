import { useEffect, useState } from 'react';
import type { Abilities } from './api';

const SECTIONS: [keyof Abilities, string][] = [
  ['skills', 'Skills'],
  ['agents', 'Subagents'],
  ['guards', 'Guards'],
];

function Items({ title, items }: { title: string; items: Abilities[keyof Abilities] }) {
  const facts = [...new Set(items.flatMap((item) => item.facts.map(([label]) => label)))];
  return (
    <div className="table-wrap">
      <table aria-label={title}>
        <thead>
          <tr>
            {['Name', 'What it does', ...facts].map((name) => (
              <th key={name} scope="col">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.name}>
              <th scope="row">
                <code>{item.name}</code>
              </th>
              <td>{item.description.replaceAll('`', '') || 'No description.'}</td>
              {facts.map((name) => (
                <td key={name} className="muted">
                  {item.facts.find(([label]) => label === name)?.[1] ?? '—'}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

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
        What a run can use, and what checks it. All of it is built in. Some guards act only in their phase or when a setting turns them on. All of these change through git. MCP servers are on the Connections page.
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
              {found[key].length === 0 ? <p className="intro">None found.</p> : <Items title={title} items={found[key]} />}
            </section>
          ))
        : null}
    </div>
  );
}
