import { useEffect, useState } from 'react';
import type { Settings } from './api';

export function ConfigView({ read }: { read: () => Promise<Settings> }) {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let current = true;
    read().then(
      (found) => current && setSettings(found),
      (failure: Error) => current && setError(failure.message),
    );
    return () => {
      current = false;
    };
    // `read` is a new function on every render of the caller; the file is read when the page opens.
  }, []);

  return (
    <div className="config">
      <h1>Config &amp; limits</h1>
      {error || settings?.error ? (
        <p role="alert" className="note error">
          {error || settings?.error}
        </p>
      ) : null}
      {settings === null && !error ? <p className="note">Loading config…</p> : null}
      {settings ? (
        <p className="note">
          Read from <code>{settings.path}</code>. To change a value, edit the file; this page is read-only.
        </p>
      ) : null}
      {settings?.problems.map((problem) => (
        <p key={problem} role="alert" className="note error">
          ⚠ {problem}
        </p>
      ))}
      {settings && !settings.error ? (
        <>
          <h2>Limits</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Parameter</th>
                  <th scope="col">Value</th>
                  <th scope="col">Meaning</th>
                </tr>
              </thead>
              <tbody>
                {settings.limits.map(([name, value, meaning]) => (
                  <tr key={name}>
                    <th scope="row">
                      <code>{name}</code>
                    </th>
                    <td className="value">{value}</td>
                    <td>{meaning}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h2>Runs started from this page</h2>
          <div className="table-wrap">
            <table>
              <tbody>
                {settings.web.map(([label, value]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    <td className="value">{value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h2>All settings</h2>
          {settings.sections.map((section) => (
            <details key={section.name}>
              <summary>{section.name}</summary>
              <dl>
                {section.rows.map((row) => (
                  <div key={row.key}>
                    <dt>
                      <code>{row.key}</code>
                    </dt>
                    <dd>
                      {row.value}
                      {row.set ? null : <span className="default">default</span>}
                    </dd>
                  </div>
                ))}
              </dl>
            </details>
          ))}
        </>
      ) : null}
    </div>
  );
}
