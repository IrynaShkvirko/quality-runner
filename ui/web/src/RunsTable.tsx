import { Fragment, useEffect, useState } from 'react';
import type { Run, Usage, UsageRow } from './api';

const LONGEST = 8;

/** `2.02M` and `15k`, as the server writes them, back as a number: near enough for the length of a bar. */
const amount = (text: string): number => parseFloat(text) * ({ k: 1e3, M: 1e6 }[text.slice(-1)] ?? 1) || 0;

/** The runs that spent the most, each as a bar. With one run there is nothing to compare. */
function Bars({ usage, runs }: { usage: Usage; runs: Run[] }) {
  const spent = usage.runs
    .flatMap(({ id, usage: row }) => (row ? [{ id, total: row.total, tokens: amount(row.total) }] : []))
    .sort((one, other) => other.tokens - one.tokens);
  if (spent.length < 2) return null;
  const shown = spent.slice(0, LONGEST);
  return (
    <figure className="usage-bars">
      <figcaption>{shown.length < spent.length ? `The ${LONGEST} runs that used the most tokens` : 'Tokens per run'}</figcaption>
      <ul>
        {shown.map(({ id, total, tokens }) => {
          const name = runs.find((run) => run.id === id)?.name || id;
          return (
            <li key={id}>
              <span className="usage-name" title={id}>
                {name}
              </span>
              <span className="meter" aria-hidden="true">
                <span style={{ width: `${(tokens / (shown[0].tokens || 1)) * 100}%` }} />
              </span>
              <span className="number">{total}</span>
            </li>
          );
        })}
      </ul>
    </figure>
  );
}

interface RunsTableProps {
  /** The sidebar's list: a refresh hands in a new one, and the table is read again. */
  runs: Run[];
  read: () => Promise<Usage>;
  onOpen: (run: string) => void;
}

export function RunsTable({ runs, read, onOpen }: RunsTableProps) {
  const [usage, setUsage] = useState<Usage | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let current = true;
    read().then(
      (value) => {
        if (!current) return;
        setUsage(value);
        setError('');
      },
      (failure: Error) => current && setError(failure.message),
    );
    return () => {
      current = false;
    };
    // `read` is a new function on every render of the caller.
  }, [runs]);

  if (error) {
    return (
      <p role="alert" className="note error">
        {error}
      </p>
    );
  }
  if (!usage) return <p className="note">Loading…</p>;
  if (usage.runs.length === 0) return <p className="note">No runs yet.</p>;

  const unsplit = usage.runs.some((run) => run.usage?.unsplit);
  const numbers = [...usage.columns, ...(unsplit ? ['without a split'] : []), 'total', ...(usage.priced ? ['cost'] : [])];
  const cells = (row: UsageRow) =>
    [...row.counts, ...(unsplit ? [row.unsplit || '0'] : []), row.total, ...(usage.priced ? [row.cost] : [])].map(
      (value, index) => (
        <td key={numbers[index]} className="number">
          {value}
        </td>
      ),
    );

  return (
    <div className="usage">
      <h1>Token usage</h1>
      <Bars usage={usage} runs={runs} />
      <div className="table-wrap">
        <table aria-label="Tokens per run and phase">
          <thead>
            <tr>
              <th scope="col">Run / phase</th>
              {numbers.map((name) => (
                <th key={name} scope="col" className="number">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {usage.runs.map((run) => (
              <Fragment key={run.id}>
                <tr className="run-row">
                  <th scope="row">
                    <button type="button" className="link" onClick={() => onOpen(run.id)}>
                      {run.id}
                    </button>
                  </th>
                  {run.usage ? (
                    cells(run.usage)
                  ) : (
                    <td colSpan={numbers.length} className="muted">
                      {run.note}
                    </td>
                  )}
                </tr>
                {run.phases.map((phase) => (
                  <tr key={phase.phase}>
                    <th scope="row" className="phase-name">
                      {phase.phase === '-' ? 'no phase yet' : phase.phase}
                    </th>
                    {cells(phase)}
                  </tr>
                ))}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">
        {usage.priced ? 'Cost is tokens at your configured list prices, not a bill.' : 'No prices are configured, so no cost is shown.'}
      </p>
    </div>
  );
}
