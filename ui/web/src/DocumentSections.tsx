import { useState } from 'react';
import { Markdown } from './components/Markdown';
import type { Doc, Part } from './documents';

/** One heading that opens and closes what is under it. `inner` sets how its test cases start. */
function Section({ part, level, open, inner }: { part: Part; level: 2 | 3; open: boolean; inner: boolean }) {
  const [shown, setShown] = useState(open);
  const Heading = level === 2 ? 'h2' : 'h3';
  return (
    <section className="fold" data-level={level}>
      <Heading>
        <button type="button" aria-expanded={shown} onClick={() => setShown(!shown)}>
          {part.title}
        </button>
      </Heading>
      {shown ? (
        <div className="fold-body">
          {part.body ? <Markdown>{part.body}</Markdown> : null}
          {part.parts.map((under, i) => (
            <Section key={i} part={under} level={3} open={inner} inner={inner} />
          ))}
        </div>
      ) : null}
    </section>
  );
}

/** A long file as a list of headings to open. The first is open; the rest wait until asked for. */
export function DocumentSections({ doc }: { doc: Doc }) {
  // A new `turn` remounts the sections, which sets every one of them the same way, test cases included.
  const [set, setSet] = useState<{ to: 'first' | 'all' | 'none'; turn: number }>({ to: 'first', turn: 0 });
  const choose = (to: 'all' | 'none') => setSet(({ turn }) => ({ to, turn: turn + 1 }));
  return (
    <div className="folds">
      {doc.intro ? <Markdown>{doc.intro}</Markdown> : null}
      {doc.sections.length > 1 ? (
        <div className="fold-tools">
          <button type="button" className="secondary" onClick={() => choose('all')}>
            Expand all
          </button>
          <button type="button" className="secondary" onClick={() => choose('none')}>
            Collapse all
          </button>
        </div>
      ) : null}
      {doc.sections.map((part, i) => (
        <Section
          key={`${set.turn} ${i}`}
          part={part}
          level={2}
          open={set.to === 'all' || (set.to === 'first' && i === 0)}
          inner={set.to === 'all'}
        />
      ))}
    </div>
  );
}
