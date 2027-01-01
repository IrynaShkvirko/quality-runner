import { useEffect, useState } from 'react';
import { Markdown } from './components/Markdown';
import { parseContext } from './context';
import { ContextView } from './ContextView';
import { sectionsOf, tidy } from './documents';
import { DocumentSections } from './DocumentSections';
import { noteOf } from './notes';
import { planOf } from './testPlan';
import { TestPlanView } from './TestPlanView';
import { testCasesOf } from './testCases';
import { TestCasesView } from './TestCasesView';

/** JSON is indented; a file that is not valid JSON is shown as it is. */
function indented(text: string): string {
  try {
    return JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    return text;
  }
}

interface DocumentViewProps {
  path: string;
  /** The server's document kind, e.g. `note`. */
  kind: string;
  read: (path: string) => Promise<string>;
  /** Changes when the file does: it is read again, and what you opened stays open. */
  version?: string;
}

/** One file. The caller gives it a `key`, so another file starts from an empty state. */
export function DocumentView({ path, kind, read, version }: DocumentViewProps) {
  const [content, setContent] = useState<string | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let current = true;
    read(path).then(
      (text) => {
        if (!current) return;
        setContent(text);
        setError('');
      },
      (failure: Error) => current && setError(failure.message),
    );
    return () => {
      current = false;
    };
    // `read` is a new function on every render of the caller; only these say that the file is another.
  }, [path, version]);

  if (error) {
    return (
      <p role="alert" className="note error">
        {error}
      </p>
    );
  }
  if (content === null) return <p className="note">Loading…</p>;
  if (path.endsWith('.json')) {
    return (
      <div className="markdown">
        <pre>
          <code>{indented(content)}</code>
        </pre>
      </div>
    );
  }
  const context = parseContext(content);
  if (context) return <ContextView context={context} />;
  const tests = kind === 'test_cases' ? testCasesOf(content) : null;
  if (tests) return <TestCasesView found={tests} />;
  const plan = kind === 'plan' ? planOf(content) : null;
  if (plan) return <TestPlanView plan={plan} />;
  const doc = kind === 'note' ? noteOf(content) : sectionsOf(content);
  if (doc.sections.length) return <DocumentSections doc={doc} />;
  return <Markdown>{doc.intro || tidy(content)}</Markdown>;
}
