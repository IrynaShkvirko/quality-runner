/*
 * Reads the context file a run writes (skills/quality-runner/assets/templates/_CONTEXT_TEMPLATE.md) so the page can
 * lay it out. Only the view changes: the file stays as the run wrote it, and anything not recognised is still shown.
 */
export interface Field {
  name: string;
  value: string;
}

export interface Item {
  id: string;
  kind: string;
  ref: string;
  fields: Field[];
  quote: string;
  extra: string;
}

export interface Context {
  feature: string;
  header: Record<string, string>;
  intro: string;
  items: Item[];
  freshness: string[][];
  others: string[];
}

const TIME = /(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?/g;

/** A time of day is noise on this page: `2026-12-12T13:40Z` reads as `2026-12-12`. */
export const dated = (text: string): string => text.replace(TIME, '$1');

const cells = (line: string): string[] =>
  line.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map((cell) => cell.replace(/\\\|/g, '|').trim());

/** `head abc` and the like sit after the time on the same line, with `·` between them. */
function fieldsOf(line: string): Field[] {
  return line.split(/\s·\s(?=\*\*[^*]+:\*\*)/).flatMap((part) => {
    const found = /^\*\*([^*]+):\*\*\s*(.*)$/.exec(part);
    return found ? [{ name: found[1], value: found[2] }] : [];
  });
}

function itemOf(block: string): Item {
  const [heading, ...lines] = block.split('\n');
  const [id = '', kind = '', ...ref] = heading.split(' · ');
  const item: Item = { id, kind, ref: ref.join(' · '), fields: [], quote: '', extra: '' };
  const quote: string[] = [];
  const extra: string[] = [];
  let open: Field | undefined;
  for (const line of lines) {
    const bullet = /^- (\*\*.*)$/.exec(line);
    if (bullet) {
      const found = fieldsOf(bullet[1]);
      item.fields.push(...found);
      open = found[found.length - 1];
      if (!found.length) extra.push(line);
    } else if (open && /^\s+[-*] /.test(line)) {
      const entry = line.replace(/^\s+[-*] /, '');
      open.value = open.value ? `${open.value} · ${entry}` : entry;
    } else if (line.startsWith('>')) {
      quote.push(line.replace(/^> ?/, ''));
      open = undefined;
    } else if (line.trim()) {
      extra.push(line);
    }
  }
  item.quote = quote.join('\n').trim();
  item.extra = extra.join('\n');
  return item;
}

/** `null` when the text is not a context file with items; the caller then shows it as plain Markdown. */
export function parseContext(text: string): Context | null {
  const clean = text.replace(/\r\n/g, '\n').replace(/<!--[\s\S]*?-->/g, '');
  const [top, ...sections] = clean.split(/\n## /);
  const title = /^\s*# Context — (.+)$/m.exec(top);
  if (!title) return null;
  const context: Context = { feature: title[1].trim(), header: {}, intro: '', items: [], freshness: [], others: [] };
  const intro: string[] = [];
  for (const line of top.split('\n')) {
    if (line.startsWith('> feature:')) {
      for (const part of line.slice(2).split(' · ')) {
        const at = part.indexOf(':');
        context.header[part.slice(0, at).trim()] = part.slice(at + 1).trim();
      }
    } else if (line.trim() && !line.startsWith('# ')) {
      intro.push(line);
    }
  }
  context.intro = intro.join('\n');
  for (const section of sections) {
    const name = section.split('\n', 1)[0].trim();
    const body = section.slice(section.indexOf('\n') + 1);
    const rows = body.split('\n').filter((line) => line.trim().startsWith('|'));
    if (name === 'Connections') continue; // the state of your tools, not of this feature
    if (name === 'Links' && rows.length <= 2) continue;
    if (name === 'Items') {
      const [before, ...blocks] = `\n${body}`.split(/\n### /);
      context.items = blocks.map(itemOf);
      if (before.trim()) context.others.push(before.trim());
    } else if (name === 'Freshness' && rows.length > 2) {
      context.freshness = rows.slice(2).map(cells);
    } else {
      context.others.push(`## ${section.trim()}`);
    }
  }
  return context.items.length ? context : null;
}

/** Cuts at `;` and at the end of a sentence, but never inside `code` or brackets. */
export function clauses(text: string): string[] {
  const found: string[] = [];
  let code = false;
  let depth = 0;
  let from = 0;
  for (let i = 0; i < text.length; i += 1) {
    const at = text[i];
    if (at === '`') code = !code;
    if (code) continue;
    if (at === '(') depth += 1;
    if (at === ')') depth = Math.max(0, depth - 1);
    const ends =
      at === ';' || (at === '.' && /^\s+[A-Z`]/.test(text.slice(i + 1)) && !/\b(e\.g|i\.e|etc|vs)$/.test(text.slice(0, i)));
    if (ends && depth === 0) {
      found.push(text.slice(from, at === ';' ? i : i + 1).trim());
      from = i + 1;
    }
  }
  found.push(text.slice(from).trim());
  return found.filter(Boolean);
}

/** `* a * b` and `1. a 2. b` written on one line, as one line for each item. Other text comes back as it is. */
function listed(text: string): string {
  const plain = withoutCode(text);
  const starts: number[] = [];
  if (/^1\. /.test(plain)) {
    for (let at = 0, next = 1; at >= 0; at = plain.indexOf(` ${next}. `, at + 1)) {
      starts.push(at ? at + 1 : 0);
      next += 1;
    }
  } else if (/^[*-] /.test(plain)) {
    // A dash or a star inside an item is followed by a small letter or a number, unless every item starts that way.
    const item = /^. [a-z]/.test(plain) ? /[^\s\d]/ : /[^\sa-z\d]/;
    for (let at = 0; at >= 0; at = plain.indexOf(` ${plain[0]} `, at + 1)) {
      if (!at) starts.push(0);
      else if (item.test(plain[at + 3] ?? ' ')) starts.push(at + 1);
    }
  }
  return starts.length ? starts.map((at, i) => text.slice(at, starts[i + 1]).trim()).join('\n') : text;
}

/** The same length, with `code` blanked out, so that nothing inside it is taken for a label or a list. */
export const withoutCode = (text: string): string => text.replace(/`[^`]*`/g, (code) => '`'.repeat(code.length));

/**
 * Puts each bold label of a line (`**Scope** * a * b **Out of scope** * c`) on a line of its own, with its text below.
 * Bold words in a sentence are not labels: a label ends with a colon, or a list or a new sentence follows it.
 */
export function labelled(line: string): string {
  const quote = /^(?:> ?)*/.exec(line)![0];
  const text = line.slice(quote.length);
  if (/^(\s|#|\||[*+-] |\d+\. )/.test(text)) return line;
  const plain = withoutCode(text);
  const labels = [...plain.matchAll(/(?<=^|\s)\*\*[A-Z][^*`]{0,40}\*\*:?(?=\s|$)/g)].filter((found) => {
    const before = plain.slice(0, found.index).trimEnd();
    const after = plain.slice(found.index + found[0].length).trimStart();
    return /:/.test(found[0].slice(-3)) || /^([*-]|1\.) /.test(after) || (/(^|[.!?:)"])$/.test(before) && /^([A-Z`"]|$)/.test(after));
  });
  if (!labels.length) return line;
  const blocks = [text.slice(0, labels[0].index).trim()];
  labels.forEach((found, i) => {
    blocks.push(found[0], listed(text.slice(found.index + found[0].length, labels[i + 1]?.index).trim()));
  });
  const spaced = ['', ...blocks.filter(Boolean).join('\n\n').split('\n'), ''];
  return spaced.map((row) => `${quote}${row}`).join('\n');
}

/** One long paragraph becomes headed lists, and every bold label starts a line. Other lines are left as they are. */
export function structured(text: string): string {
  let code = false;
  const lines = text.split('\n').map((line) => {
    const fence = /^\s*(```|~~~)/.test(line);
    if (fence) code = !code;
    return code || fence ? line : labelled(line);
  });
  const spaced = lines.join('\n').trim();
  if (spaced.includes('\n')) return spaced;
  const parts = clauses(text);
  if (parts.length < 3) return text;
  const out: string[] = [];
  for (const part of parts) {
    const label = /^([A-Z][\w /-]{1,30}(?:\([^)`]*\))?):\s+(.+)$/.exec(part);
    if (label) out.push('', `**${label[1]}**`, '');
    const body = label ? label[2] : part;
    out.push(`- ${body}`);
  }
  return out.join('\n').trim();
}

export interface Change {
  path: string;
  /** False when the run shortened the path and the folder it left out cannot be told. */
  whole: boolean;
  added: string;
  removed: string;
}

/** `…/name` stands for the folder of the last path written in full. */
export function changesOf(value: string): Change[] {
  let folder: string[] = [];
  return value.split(' · ').filter(Boolean).map((entry) => {
    const found = /^(.*?)\s+\+(\d+)\s*\/\s*[-−](\d+)$/.exec(entry.trim());
    let path = (found ? found[1] : entry).trim().replace(/^`|`$/g, '');
    let whole = true;
    const short = /^(?:\.\.\.|…)\/(.+)$/.exec(path);
    if (short) {
      const rest = short[1].split('/');
      const shared = folder.lastIndexOf(rest[0]);
      whole = folder.length > 0;
      if (whole) path = [...(shared < 0 ? folder : folder.slice(0, shared)), ...rest].join('/');
    } else {
      folder = path.split('/').slice(0, -1);
    }
    return { path, whole, added: found?.[2] ?? '', removed: found?.[3] ?? '' };
  });
}
