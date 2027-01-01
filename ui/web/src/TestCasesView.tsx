import { Fragment, useState } from 'react';
import { Markdown } from './components/Markdown';
import { dated } from './context';
import { DocumentSections } from './DocumentSections';
import { sentence, sentences } from './sentences';
import { ORDER, type Result, type TestCase, type TestCases, type Verdict } from './testCases';

const WORD: Record<Result, string> = {
  failed: 'Failed',
  candidate: 'Possible bug',
  refuted: 'No bug after all',
  blocked: 'Blocked',
  not_executed: 'Not run',
  none: 'No result yet',
  deferred: 'Deferred',
  code: 'Checked in code only',
  passed: 'Passed',
};

/** What a case is about, in the order it is carried out. */
const BODY = ['Deferred reason', 'Preconditions', 'Steps', 'Expected final result'];
const ABOUT = ['Severity', 'Type', 'Behavior', 'Role'];

const text = (value: string): string => sentences(dated(value));

function Row({ name, children }: { name: string; children: string }) {
  if (!children.trim()) return null;
  return (
    <div>
      <dt>{name}</dt>
      <dd>
        <Markdown>{text(children)}</Markdown>
      </dd>
    </div>
  );
}

function Told({ verdict }: { verdict: Verdict }) {
  return (
    <>
      <Row name={verdict.name.replace(/^Live/, 'Live result').replace(/^Static/, 'From the code')}>{verdict.text}</Row>
      {verdict.notes.map(([name, note], i) => (
        <Row key={i} name={name}>
          {note}
        </Row>
      ))}
    </>
  );
}

function Details({ test }: { test: TestCase }) {
  const live = test.verdicts.filter((verdict) => verdict.live);
  const about = ABOUT.filter((name) => test.fields[name]).map((name) => `${name}: ${sentence(test.fields[name])}`);
  const earlier = live.length ? test.verdicts.filter((verdict) => !verdict.live) : [];
  return (
    <div className="case-body">
      {about.length ? <p className="muted">{about.join(' · ')}</p> : null}
      <dl className="facts">
        {BODY.map((name) => (
          <Row key={name} name={name}>
            {test.fields[name] ?? ''}
          </Row>
        ))}
        {(live.length ? live : test.verdicts).map((verdict, i) => (
          <Told key={i} verdict={verdict} />
        ))}
      </dl>
      {test.fields.Notes || earlier.length ? (
        <details>
          <summary>Notes</summary>
          <dl className="facts">
            <Row name="Notes">{test.fields.Notes ?? ''}</Row>
            {earlier.map((verdict, i) => (
              <Told key={i} verdict={verdict} />
            ))}
          </dl>
        </details>
      ) : null}
    </div>
  );
}

/** The test cases of a feature in one table: filter by result or priority, and open a case to read it. */
export function TestCasesView({ found }: { found: TestCases }) {
  const [result, setResult] = useState<Result | ''>('');
  const [priority, setPriority] = useState('');
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState<string[]>([]);

  const { cases, others } = found;
  const results = ORDER.filter((value) => cases.some((test) => test.result === value));
  const levels = [...new Set(cases.map((test) => test.fields.Priority).filter(Boolean))];
  const ranked = ['Critical', 'High', 'Medium', 'Low'];
  levels.sort((a, b) => (ranked.indexOf(a) + 1 || 9) - (ranked.indexOf(b) + 1 || 9));
  const wanted = query.trim().toLowerCase();
  const shown = cases.filter(
    (test) =>
      (!result || test.result === result) &&
      (!priority || test.fields.Priority === priority) &&
      `${test.id} ${test.title} ${test.bugs.join(' ')}`.toLowerCase().includes(wanted),
  );
  const toggle = (id: string) => setOpen((ids) => (ids.includes(id) ? ids.filter((one) => one !== id) : [...ids, id]));

  return (
    <div className="cases">
      <div className="case-filters">
        <div role="group" aria-label="Result" className="case-results">
          <button type="button" className="file" aria-pressed={result === ''} onClick={() => setResult('')}>
            All {cases.length}
          </button>
          {results.map((value) => (
            <button key={value} type="button" className="file" aria-pressed={result === value} onClick={() => setResult(result === value ? '' : value)}>
              <span className="case-dot" data-result={value} aria-hidden="true" />
              {WORD[value]} {cases.filter((test) => test.result === value).length}
            </button>
          ))}
        </div>
        <div className="case-search">
          <input type="search" aria-label="Search test cases" placeholder="Search by id, title or bug" value={query} onChange={(event) => setQuery(event.target.value)} />
          <select aria-label="Priority" value={priority} onChange={(event) => setPriority(event.target.value)}>
            <option value="">Any priority</option>
            {levels.map((level) => (
              <option key={level}>{level}</option>
            ))}
          </select>
        </div>
      </div>
      {shown.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Case</th>
                <th scope="col">Title</th>
                <th scope="col">Priority</th>
                <th scope="col">Result</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((test, i) => {
                const isOpen = open.includes(test.id);
                return (
                  <Fragment key={`${test.id} ${i}`}>
                    <tr>
                      <td>{test.id}</td>
                      <td className="case-title">
                        <button type="button" aria-expanded={isOpen} onClick={() => toggle(test.id)}>
                          {sentence(test.title)}
                        </button>
                        {test.bugs.length ? <span className="muted">{test.bugs.join(', ')}</span> : null}
                      </td>
                      <td>{test.fields.Priority ?? '—'}</td>
                      <td className="case-result" data-result={test.result}>
                        {WORD[test.result]}
                      </td>
                    </tr>
                    {isOpen ? (
                      <tr>
                        <td colSpan={4} className="case-open">
                          <Details test={test} />
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="note">No test case matches.</p>
      )}
      {others.length ? (
        <details className="case-rest">
          <summary>Coverage map and the rest of the file</summary>
          <DocumentSections doc={{ intro: '', sections: others.map((part) => ({ ...part, body: sentences(part.body) })) }} />
        </details>
      ) : null}
    </div>
  );
}
