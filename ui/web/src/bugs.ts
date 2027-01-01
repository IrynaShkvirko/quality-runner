/*
 * Gathers what a run wrote about each bug of a feature into one record. A run describes a bug up to four times: a line
 * in the feature note when it is found, a block in the note's report, the exact ticket in the drafts file, and the
 * ticket's key in the writes file. The later and fuller text wins.
 */
import { dated } from './context';

export interface Bug {
  id: string;
  title: string;
  severity: string;
  /** `found` until the live run has said something. */
  seen: 'live' | 'refuted' | 'found';
  /** A ticket's key, or '' when none was created. */
  ticket: string;
  /** Why there is no ticket, or what was decided instead. */
  decision: string;
  /** `[name, Markdown]`, in the order to read them. */
  parts: [string, string][];
  files: string[];
  apis: string[];
  cases: string[];
}

export interface BugSources {
  note: string;
  drafts?: string;
  writes?: string;
}

const KEY = /\b[A-Z][A-Z0-9]+-\d+\b/;
const RANK = ['blocker', 'critical', 'major', 'normal', 'medium', 'minor', 'low', 'trivial'];

const sectionOf = (text: string, heading: RegExp): string => {
  const lines = text.split('\n');
  const at = lines.findIndex((line) => heading.test(line));
  if (at < 0) return '';
  const level = /^#+/.exec(lines[at])![0].length;
  const end = lines.findIndex((line, i) => i > at && (/^(#+) /.exec(line)?.[1].length ?? 9) <= level);
  return lines.slice(at + 1, end < 0 ? undefined : end).join('\n');
};

const cells = (line: string): string[] =>
  line.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map((cell) => cell.replace(/\\\|/g, '|').trim());

const rows = (text: string): string[][] =>
  text.split('\n').filter((line) => /^\s*\|/.test(line) && !/^[\s|:-]+$/.test(line)).map(cells);

/** The statements of a bug's line, which ` · ` separates, but not inside `code` or brackets. */
function statementsOf(text: string): string[] {
  const all = [''];
  let depth = 0;
  for (const part of text.split(/(`[^`]*`| · |[()])/)) {
    if (part === '(') depth += 1;
    if (part === ')') depth = Math.max(0, depth - 1);
    if (part === ' · ' && depth === 0) all.push('');
    else all[all.length - 1] += part;
  }
  return all.map((part) => part.trim()).filter(Boolean);
}

/** `- [ ] BUG-1: …` with the lines under it, by bug. */
function found(note: string): Map<string, { text: string; under: string[] }> {
  const all = new Map<string, { text: string; under: string[] }>();
  let open: { text: string; under: string[] } | undefined;
  for (const line of sectionOf(note, /^### Suspected bugs/).split('\n')) {
    const item = /^- \[[ xX]\] \**(BUG-\d+)\**(?: → ([A-Z][A-Z0-9]+-\d+))?[:\s·—-]+(.*)$/.exec(line);
    if (item) all.set(item[1], (open = { text: `${item[3]}${item[2] ? ` · ticket ${item[2]}` : ''}`, under: [] }));
    else if (/^- /.test(line)) open = undefined;
    else if (open && line.trim()) open.under.push(line.trim().replace(/^[-*] /, ''));
  }
  return all;
}

/** The blocks `> **BUG-1 · title**` of the note's report, each `**Name:** text` of them by name. */
function reported(note: string): Map<string, { title: string; parts: Map<string, string> }> {
  const all = new Map<string, { title: string; parts: Map<string, string> }>();
  let open: { title: string; parts: Map<string, string> } | undefined;
  for (const line of note.split('\n')) {
    const head = /^> \*\*(BUG-\d+) · (.+?)\*\*\s*$/.exec(line);
    if (head) all.set(head[1], (open = { title: head[2], parts: new Map() }));
    else if (!line.startsWith('>')) open = undefined;
    else {
      const part = /^> \*\*([^*:]+):\*\* (.*)$/.exec(line);
      if (open && part) open.parts.set(part[1].replace(/ \(.*\)$/, ''), part[2]);
    }
  }
  return all;
}

const inReport = (note: string): Map<string, string> => {
  const table = rows(sectionOf(note, /^#### 1\. /));
  const at = (table[0] ?? []).findIndex((name) => /^Severity/.test(name));
  return new Map(table.slice(1).flatMap((row) => {
    const id = /\bBUG-\d+\b/.exec(row[1] ?? '')?.[0];
    return id && at >= 0 && row[at] ? [[id, row[at]]] : [];
  }));
};

interface Draft {
  title: string;
  severity: string;
  parts: Map<string, string>;
}

function drafted(text: string): Map<string, Draft> {
  const all = new Map<string, Draft>();
  for (const block of text.split(/^## (?=BUG-\d+ · )/m).slice(1)) {
    const [head = '', ...rest] = block.split('\n');
    const [, id = '', title = ''] = /^(BUG-\d+) · (.*)$/.exec(head) ?? [];
    const parts = new Map<string, string>();
    let name = '';
    for (const line of rest) {
      // Its own headings are of the same level as the bug's: what the drafts file adds after the bugs is no part of one.
      const heading = /^## (.+)$/.exec(line)?.[1] ?? /^\*\*(Evidence)[^*]*\*\*\s*$/.exec(line)?.[1];
      if (heading && /^(Summary comment|Publish)\b/.test(heading)) break;
      if (heading) name = heading.trim();
      if (!heading && name) parts.set(name, `${parts.get(name) ?? ''}${line}\n`);
    }
    all.set(id, { title, severity: /^Severity: ([^·\n]+)/m.exec(block)?.[1].trim() ?? '', parts });
  }
  return all;
}

const PATH = /`([\w@.()[\]/-]+\.[A-Za-z]{1,5})((?::[\d,:–-]+)?)`/g;

/** One line to a file, with the fullest path the run gave and every place in it. */
function filesIn(text: string): string[] {
  const all = new Map<string, { path: string; lines: Set<string> }>();
  for (const [, path, at] of text.matchAll(PATH)) {
    if (!/\.(?:[cm]?[jt]sx?|py|rb|go|java|kt|swift|php|cs|vue|svelte|html|s?css|sql|ya?ml|json|dart|rs|scala|ex|erb)$/.test(path)) continue;
    const name = path.slice(path.lastIndexOf('/') + 1);
    const same = [...all.entries()].find(([, file]) => file.path === path || file.path.endsWith(`/${path}`) || path.endsWith(`/${file.path}`));
    const key = same?.[0] ?? `${name} ${path}`;
    const file = same?.[1] ?? { path, lines: new Set<string>() };
    if (path.length > file.path.length) file.path = path;
    for (const line of at.slice(1).split(',')) if (line) file.lines.add(line);
    all.set(key, file);
  }
  const range = (line: string) => line.split(/[-–]/).map(Number) as [number, number?];
  const inside = (line: string, other: string) => {
    const [[from, to = from], [start, end = start]] = [range(line), range(other)];
    return line !== other && from >= start && to <= end;
  };
  return [...all.values()].map(({ path, lines }) => {
    const places = [...lines].filter((line, _, every) => !every.some((other) => inside(line, other)));
    return places.length ? `${path}:${places.join(', ')}` : path;
  });
}

/** `GET /api/blog/:id`, with the ids of one run taken out. */
function apisIn(text: string): string[] {
  const all = [...text.matchAll(/(?<![\w/.-])(?:(GET|POST|PUT|PATCH|DELETE) )?((?:\/[\w.:{}-]+)*\/(?:api|graphql|rest|v\d)(?:\/[\w.:{}-]+)*)/g)].map(([, method = '', path]) => [
    method,
    path.replace(/[.:]+$/, '').replace(/\/(?:[0-9a-f]{24}|[0-9a-f-]{36}|\d+)(?=\/|$)/g, '/:id'),
  ]);
  const named = new Set(all.filter(([method]) => method).map(([, path]) => path));
  return [...new Set(all.filter(([method, path]) => method || (!named.has(path) && !/^\/api$/.test(path))).map((api) => api.join(' ').trim()))];
}

/** `1. a · 2. b` as a list. */
const steps = (text: string): string => text.replace(/ · (?=\d+\. )/g, '\n');
/** The run's own grading of its source. */
const withoutLevel = (text: string): string => text.replace(/[,·]?\s*level: [\w-]+/g, '').trim();

const isLive = (text: string): boolean => /(?<!not )(?:confirmed live|live-confirmed)/i.test(text);

export function bugsOf({ note, drafts = '', writes = '' }: BugSources): Bug[] {
  const clean = (text: string) => text.replace(/\r\n/g, '\n').replace(/<!--[\s\S]*?-->/g, '');
  const first = found(clean(note));
  const report = reported(clean(note));
  const graded = inReport(clean(note));
  const ready = drafted(clean(drafts));
  const filed = new Map(rows(sectionOf(clean(writes), /^## Bugs/)).map(([id, title = '', ticket = '']) => [id, { title, ticket }]));
  const decided = new Map(rows(sectionOf(clean(writes), /^## Duplicate search/)).map((row) => [row[0], row[4] ?? '']));

  const ids = [...new Set([...first.keys(), ...report.keys(), ...ready.keys(), ...filed.keys()])].filter((id) => /^BUG-\d+$/.test(id));
  const bugs = ids.map((id): Bug => {
    const line = first.get(id);
    const statements = line ? statementsOf(line.text) : [];
    const told = report.get(id)?.parts ?? new Map<string, string>();
    const draft = ready.get(id);
    const under = (name: string) => line?.under.find((text) => text.startsWith(name))?.replace(/^[^:]*(?:\([^)]*\))?[^:]*: /, '') ?? '';
    const live = statements.filter((text) => /\blive-confirmed\b|\bconfirmed live\b/i.test(text)).join(' ') || under('live');
    const ticketText = filed.get(id)?.ticket ?? /ticket (\S+)$/.exec(line?.text ?? '')?.[1] ?? '';
    const ticket = /^not-filed/.test(ticketText) ? '' : (KEY.exec(ticketText)?.[0] ?? '');
    const other = decided.get(id) ?? '';
    const cause = draft?.parts.get('Root cause') ?? told.get('Divergence') ?? under('mechanism');
    const actual = draft?.parts.get('Actual') ?? told.get('Actual') ?? '';
    const everything = [line?.text ?? '', ...(line?.under ?? []), cause, actual, draft?.parts.get('Expected') ?? ''].join('\n');
    const severity = draft?.severity || graded.get(id) || /\bseverity (\w+)/.exec(line?.text ?? '')?.[1] || '';
    const parts: [string, string][] = [
      ['What happens', draft?.parts.get('Description') ?? (draft || report.has(id) || filed.has(id) ? (statements[0] ?? '') : '')],
      ['Steps', draft?.parts.get('Steps to reproduce') ?? steps(told.get('Steps') ?? '')],
      ['Expected', withoutLevel(draft?.parts.get('Expected') ?? told.get('Expected') ?? '')],
      ['Actual', actual],
      ['Cause', cause],
      ['Evidence', draft?.parts.get('Evidence') ?? live],
    ];
    return {
      id,
      title: draft?.title || filed.get(id)?.title || report.get(id)?.title || statements[0] || id,
      severity: severity.replace(/\s*\(.*$/, ''),
      seen: isLive(`${line?.text} ${line?.under.join(' ')}`) ? 'live' : /refuted|not reproduced/i.test(line?.text ?? '') ? 'refuted' : 'found',
      ticket,
      decision: /^not-filed/.test(ticketText) ? ticketText.replace(/^not-filed:?\s*/, '') : ticket || /^(?:new-bug\b.*)?$/.test(other) ? '' : other.replace(/^(needs|not-a)-/, (words) => words.replace(/-/g, ' ')),
      parts: parts.map(([name, text]): [string, string] => [name, dated(text).trim()]).filter(([, text]) => text),
      // What comes after "vs" is what the code is compared with.
      files: filesIn([...statements.map((text) => text.split(' vs ')[0]), ...(line?.under ?? []).filter((text) => text.startsWith('mechanism')), cause].join('\n')),
      apis: apisIn(everything),
      cases: [...new Set(statements.filter((text) => /^cases? TC-/.test(text)).join(' ').match(/TC-[\dA-Z]+\.\d+[a-z]?/g) ?? [])],
    };
  });
  const rank = ({ severity }: Bug) => (RANK.indexOf(severity.toLowerCase()) + 1 || RANK.length + 1);
  return bugs.sort((a, b) => rank(a) - rank(b) || Number(a.id.slice(4)) - Number(b.id.slice(4)));
}
