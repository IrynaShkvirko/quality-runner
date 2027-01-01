import { Fragment, useState, type ReactNode } from 'react';
import { Markdown } from './components/Markdown';
import { changesOf, dated, structured, type Context, type Item } from './context';

const FIRST = 5;
const PULL = /^(https:\/\/[^/\s]+\/[^/\s]+\/[^/\s]+)\/pull\/\d+/;
const COUNT = /^(\d+) of (\d+)$/;

const Out = ({ to, children }: { to: string; children: ReactNode }) =>
  /^https?:\/\//i.test(to) ? (
    <a href={to} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  ) : (
    <span>{children}</span>
  );

const Facts = ({ children }: { children: ReactNode }) => <dl className="facts">{children}</dl>;

const Fact = ({ name, children }: { name: string; children: ReactNode }) => (
  <div>
    <dt>{name}</dt>
    <dd>{children}</dd>
  </div>
);

const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** `Fields:` and `Parts:` say, for each part of the source, how much of it the run read. */
function ReadParts({ value }: { value: string }) {
  return (
    <ul className="plain">
      {value.split(' · ').map((part) => {
        const at = part.indexOf(':');
        const name = sentence(part.slice(0, at).replace(/_/g, ' '));
        const state = part.slice(at + 1).trim();
        const count = COUNT.exec(state);
        let said = state;
        if (name === 'Diff' && state === 'file list only') said = 'file names and line counts only, no code';
        else if (state === 'empty' || state === '0 of 0') said = 'there are none';
        else if (count) said = count[1] === count[2] ? `all ${count[2]} read` : `${count[1]} of ${count[2]} read`;
        return <li key={part}>{at < 0 ? part : `${name}: ${said}`}</li>;
      })}
    </ul>
  );
}

/** The one-line summary of a pull request, one fact to a row. */
function Pull({ value, repo }: { value: string; repo: string }) {
  return (
    <>
      {value.split(' · ').map((part) => {
        const branches = /^(.+?)\s*→\s*(\S+)(?:\s*\(base ([0-9a-f]{7,40})\))?$/.exec(part);
        const size = /^\+(\d+)\s*\/\s*[-−](\d+)$/.exec(part);
        const commit = /^commit ([0-9a-f]{7,40})\s*(.*)$/.exec(part);
        const sha = (id: string) => (repo ? <Out to={`${repo}/commit/${id}`}>{id}</Out> : id);
        if (branches)
          return (
            <Fact key={part} name="Branch">
              <code>{branches[1]}</code> → <code>{branches[2]}</code>
              {branches[3] ? <> (base {sha(branches[3])})</> : null}
            </Fact>
          );
        if (size)
          return (
            <Fact key={part} name="Changes">
              <span className="added">+{size[1]}</span> <span className="removed">−{size[2]}</span>
            </Fact>
          );
        if (commit)
          return (
            <Fact key={part} name="Commit">
              {sha(commit[1])} {commit[2]}
            </Fact>
          );
        return (
          <Fact key={part} name="State">
            {sentence(part.toLowerCase())}
          </Fact>
        );
      })}
    </>
  );
}

function Files({ value, repo, head, pull }: { value: string; repo: string; head: string; pull: string }) {
  const [all, setAll] = useState(false);
  const changes = changesOf(value);
  return (
    <section className="changes" aria-label="Changed files">
      <h4>Files ({changes.length})</h4>
      <ul>
        {(all ? changes : changes.slice(0, FIRST)).map((change) => (
          <li key={change.path}>
            <Out to={change.whole && repo && head ? `${repo}/blob/${head}/${encodeURI(change.path)}` : pull && `${pull}/files`}>
              {change.path}
            </Out>
            {change.added ? (
              <span className="counts">
                <span className="added">+{change.added}</span> <span className="removed">−{change.removed}</span>
              </span>
            ) : null}
          </li>
        ))}
      </ul>
      {changes.length > FIRST ? (
        <button type="button" className="secondary" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? 'Show less' : `Show all ${changes.length}`}
        </button>
      ) : null}
    </section>
  );
}

function ItemCard({ item }: { item: Item }) {
  const value = (name: string) => item.fields.find((field) => field.name === name)?.value ?? '';
  const source = value('Source');
  const repo = PULL.exec(source)?.[1] ?? '';
  const head = /\bhead ([0-9a-f]{7,40})\b/.exec(value('Updated'))?.[1] ?? '';
  return (
    <article className="item" aria-label={`${item.id} ${item.ref}`}>
      <h3>
        {item.id} · {item.kind} · {item.ref}
      </h3>
      <Facts>
        {item.fields.map(({ name, value: text }) => {
          if (name === 'Read by' || name === 'Files') return null; // the first is about the run itself
          if (name === 'PR') return <Pull key={name} value={text} repo={repo} />;
          if (name === 'Source')
            return (
              <Fact key={name} name={name}>
                <Out to={text}>{text}</Out>
              </Fact>
            );
          if (name === 'Updated')
            return (
              <Fragment key={name}>
                <Fact name={name}>{dated(text.split(' · ')[0])}</Fact>
                {head ? (
                  <Fact name="Head">{repo ? <Out to={`${repo}/commit/${head}`}>{`${repo}/commit/${head}`}</Out> : head}</Fact>
                ) : null}
              </Fragment>
            );
          if (name === 'Fields' || name === 'Parts')
            return (
              <Fact key={name} name="What was read">
                <ReadParts value={text} />
              </Fact>
            );
          return (
            <Fact key={name} name={name}>
              {name === 'Status' ? sentence(text.replace(/^complete$/, 'completed').replace(/-/g, ' ')) : dated(text)}
            </Fact>
          );
        })}
      </Facts>
      {item.extra ? <Markdown>{item.extra}</Markdown> : null}
      {value('Files') ? <Files value={value('Files')} repo={repo} head={head} pull={repo ? source : ''} /> : null}
      {item.quote ? (
        <div className="excerpt">
          <h4>Excerpt</h4>
          <Markdown>{structured(item.quote)}</Markdown>
        </div>
      ) : null}
    </article>
  );
}



export function ContextView({ context }: { context: Context }) {
  const { header, items } = context;
  const source = (item: Item) => item.fields.find((field) => field.name === 'Source')?.value ?? '';
  // The address the run was given: the ticket's own, or the pull request's when there is no ticket.
  const main = items.find((item) => item.ref === context.feature) ?? items.find((item) => /^https?:/.test(source(item)));
  const url = main ? source(main) : '';
  const depth = header['link depth'];
  return (
    <div className="context">
      <h2>Context — {context.feature}</h2>
      <Facts>
        <Fact name="Feature">{/^https?:/.test(url) ? <Out to={url}>{url}</Out> : context.feature}</Fact>
        {header.fetched ? <Fact name="Fetched">{dated(header.fetched)}</Fact> : null}
        {header.store ? (
          <Fact name="Saved text">
            {({ excerpt: 'Excerpt of each source', full: 'Full text', links: 'Links only, no text' } as Record<string, string>)[
              header.store
            ] ?? header.store}
          </Fact>
        ) : null}
        {depth ? <Fact name="Links followed">{`${depth} ${depth === '1' ? 'level' : 'levels'} from the start`}</Fact> : null}
        {header.entry ? <Fact name="Started from">{header.entry}</Fact> : null}
        {header.ticket ? <Fact name="Ticket">{header.ticket}</Fact> : null}
      </Facts>
      {context.intro ? <Markdown>{context.intro}</Markdown> : null}
      {context.others.map((text) => (
        <Markdown key={text}>{dated(text)}</Markdown>
      ))}
      <h2>Items</h2>
      {items.map((item) => (
        <ItemCard key={item.id} item={item} />
      ))}
      {context.freshness.length ? (
        <>
          <h2>Freshness</h2>
          <div className="table-wrap freshness">
            <table>
              <thead>
                <tr>
                  {['Checked', 'Phase', 'Result', 'Decision'].map((name) => (
                    <th key={name}>{name}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {context.freshness.map((row) => (
                  <tr key={row.join('|')}>
                    {row.map((cell, i) => (
                      <td key={i}>{dated(cell)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
    </div>
  );
}
