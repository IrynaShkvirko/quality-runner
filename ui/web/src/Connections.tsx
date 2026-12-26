/*
 * Adapted from jarvis-agent, web/src/features/connections/ConnectionsPage.tsx at commit 741cd75,
 * Copyright (c) 2026 Ivan Lapa, MIT License.
 */
import { useEffect, useState } from 'react';
import type { Connection } from './api';

const LABEL: Record<Connection['status'], string> = {
  ok: '✓ Connected',
  warning: '⚠ Warning',
  failed: '✕ Error',
  not_configured: 'Not configured',
};

export function Connections({ read }: { read: (id?: string) => Promise<Connection[]> }) {
  const [found, setFound] = useState<Connection[] | null>(null);
  const [checking, setChecking] = useState<Record<string, boolean>>({});
  const [error, setError] = useState('');

  const check = async (id: string) => {
    setError('');
    setChecking((now) => ({ ...now, [id]: true }));
    try {
      const [fresh] = await read(id);
      setFound((now) => now?.map((old) => (old.id === id && fresh ? fresh : old)) ?? null);
    } catch (failure) {
      setError((failure as Error).message);
    }
    setChecking((now) => ({ ...now, [id]: false }));
  };

  useEffect(() => {
    let current = true;
    read().then(
      (all) => current && setFound(all),
      (failure: Error) => current && setError(failure.message),
    );
    return () => {
      current = false;
    };
    // `read` is a new function on every render of the caller; the checks run once when the page opens.
  }, []);

  return (
    <div className="connections">
      <h1>Connections</h1>
      {error ? (
        <p role="alert" className="note error">
          {error}
        </p>
      ) : null}
      {found === null && !error ? <p className="note">Checking connections…</p> : null}
      <ul>
        {found?.map((connection) => (
          <li key={connection.id} aria-label={connection.name}>
            <div>
              <h2>{connection.name}</h2>
              <p>
                <strong data-status={connection.status}>{LABEL[connection.status]}</strong> — {connection.summary}
              </p>
              {connection.details.length ? (
                <dl>
                  {connection.details.map(([label, value]) => (
                    <div key={label}>
                      <dt>{label}:</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
              ) : null}
              <p className="checked">Checked at {new Date(connection.checked).toLocaleTimeString()}</p>
            </div>
            <button
              type="button"
              className="secondary"
              disabled={checking[connection.id]}
              aria-label={`Check again ${connection.name}`}
              onClick={() => void check(connection.id)}
            >
              {checking[connection.id] ? 'Checking…' : 'Check again'}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
