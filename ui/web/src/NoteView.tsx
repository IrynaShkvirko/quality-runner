import { useEffect, useState } from 'react';
import { Markdown } from './components/Markdown';

interface NoteViewProps {
  path: string;
  title: string;
  read: (path: string) => Promise<string>;
}

/** One document. The caller gives it a `key`, so another note starts from an empty state. */
export function NoteView({ path, title, read }: NoteViewProps) {
  const [content, setContent] = useState<string | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let current = true;
    read(path).then(
      (text) => current && setContent(text),
      (failure: Error) => current && setError(failure.message),
    );
    return () => {
      current = false;
    };
    // `read` is a new function on every render of the caller; the file only changes with `path`.
  }, [path]);

  return (
    <article className="card document" aria-label={title}>
      {error ? (
        <p role="alert" className="note error">
          {error}
        </p>
      ) : content === null ? (
        <p className="note">Loading…</p>
      ) : (
        <Markdown>{content}</Markdown>
      )}
    </article>
  );
}
