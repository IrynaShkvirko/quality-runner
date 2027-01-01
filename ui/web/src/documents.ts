/*
 * Gets a run's Markdown file ready to be read on the page. Only the view changes: the file stays as it was written.
 */
import { dated } from './context';

export interface Part {
  title: string;
  body: string;
  parts: Part[];
}

export interface Doc {
  intro: string;
  sections: Part[];
}

const FENCE = /^\s*(```|~~~)/;
/** `**Priority:** High` and `> Status: done` are one fact to a line, which Markdown would run together. */
const FACT = /^(\*\*[^*\n]+:\*\*|> [A-Z][\w ]{0,20}:\s)/;
/** Sections that are a table and an explanation of it: with no rows there is nothing to tell. */
const TABLE_ONLY = ['Quarantine', 'Code suspects'];

/** Splits the text into code blocks, left exactly as they are, and everything else. */
export function outsideCode(text: string, change: (prose: string) => string): string {
  const out: string[] = [];
  let prose: string[] = [];
  let fence = '';
  const flush = () => {
    if (prose.length) out.push(change(prose.join('\n')));
    prose = [];
  };
  for (const line of text.split('\n')) {
    const mark = FENCE.exec(line)?.[1] ?? '';
    if (fence) {
      out.push(line);
      if (mark === fence) fence = '';
    } else if (mark) {
      flush();
      out.push(line);
      fence = mark;
    } else {
      prose.push(line);
    }
  }
  flush();
  return out.join('\n');
}

/** No HTML comments (inline code keeps its own), dates without times, one fact to a line. */
export function tidy(text: string): string {
  return outsideCode(text.replace(/\r\n/g, '\n'), (prose) => {
    const bare = prose.replace(/(`[^`\n]*`)|<!--[\s\S]*?-->/g, (_, code: string | undefined) => code ?? '');
    const lines = dated(bare).split('\n');
    return lines.map((line, i) => (line.trim() && !/^\s*[#|]/.test(line) && FACT.test(lines[i + 1] ?? '') ? `${line}\\` : line)).join('\n');
  });
}

/** The text before the first heading that `mark` matches, then one `[title, body]` for each such heading. */
function cut(text: string, mark: RegExp): [string, [string, string][]] {
  const before: string[] = [];
  const found: [string, string[]][] = [];
  let fence = '';
  for (const line of text.split('\n')) {
    const code = FENCE.exec(line)?.[1] ?? '';
    const heading = fence ? null : mark.exec(line);
    if (code) fence = fence ? (code === fence ? '' : fence) : code;
    if (heading) found.push([heading[1].trim(), []]);
    else (found.length ? found[found.length - 1][1] : before).push(line);
  }
  const clean = (lines: string[]) => lines.join('\n').trim().replace(/(^|\n)-{3,}$/, '').trim();
  return [clean(before), found.map(([title, lines]) => [title, clean(lines)])];
}

function hasRows(body: string): boolean {
  const lines = body.split('\n').map((line) => line.trim());
  return lines.some((line, i) => line.startsWith('|') && /^\|[\s|:-]+\|$/.test(lines[i - 1] ?? ''));
}

export function sectionsOf(text: string): Doc {
  const [intro, found] = cut(tidy(text), /^## (.+)$/);
  const sections = found.flatMap(([title, body]) => {
    if (!body || (TABLE_ONLY.includes(title) && !hasRows(body))) return [];
    // A test case is long enough to be folded away by itself.
    const [lead, cases] = cut(body, /^### (TC-.+)$/);
    return [{ title, body: lead, parts: cases.map(([name, text]) => ({ title: name, body: text, parts: [] })) }];
  });
  return { intro, sections };
}
