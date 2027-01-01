/*
 * Reads a test-case file (skills/quality-runner/assets/templates/_TEST_CASE_TEMPLATE.md) as a list of cases with
 * their results. Only the view changes: the file stays as the run wrote it.
 */
import { sectionsOf, type Part } from './documents';

/** As the run report counts them (skills/quality-runner/scripts/run/run-report.py). */
export type Result = 'failed' | 'candidate' | 'refuted' | 'blocked' | 'not_executed' | 'none' | 'deferred' | 'code' | 'passed';

const LIVE: [string, Result][] = [
  ['✅', 'passed'],
  ['🔴', 'failed'],
  ['⚠', 'failed'],
  ['🟡', 'candidate'],
  ['🟣', 'refuted'],
  ['⚪', 'blocked'],
  ['❌', 'not_executed'],
];

export interface Verdict {
  /** `Live` or `Static`, with the platform when the file names one. */
  name: string;
  live: boolean;
  text: string;
  /** `Why`, `Action`, `Evidence`, in the file's order. */
  notes: [string, string][];
}

export interface TestCase {
  id: string;
  title: string;
  result: Result;
  /** `Priority`, `Role`, `Preconditions`, `Steps`… as written. */
  fields: Record<string, string>;
  verdicts: Verdict[];
  bugs: string[];
}

const HEAD = /^#{3,4} (TC-[0-9A-Z]+\.\d+[a-z]?)\b\s*(.*)$/;
const LABEL = /^\*\*([A-Z][^*:]{1,40}):\*\*\s*(.*)$/;
const VERDICT = /^(Static|Live) verdict(.*)$/;
const NOTE = /^\s*[•*-] ([A-Z][\w ]{1,20}): (.*)$/;

const withoutMark = (text: string): string => text.replace(/^(?:[\p{Extended_Pictographic}\uFE0F]+\s*)+/u, '');

function resultOf(fields: Record<string, string>, verdicts: (Verdict & { mark: string })[]): Result {
  const found = verdicts
    .filter((verdict) => verdict.live)
    .map(({ mark }): Result => LIVE.find(([emoji]) => mark.startsWith(emoji))?.[1] ?? 'not_executed');
  // With a verdict for each platform the case is as good as the worst of them.
  const worst = ORDER.find((result) => found.includes(result));
  if (worst) return worst;
  if (verdicts.some(({ live, mark }) => !live && mark.startsWith('✅'))) return 'code';
  return fields['Deferred reason'] !== undefined ? 'deferred' : 'none';
}

export const ORDER: Result[] = ['failed', 'candidate', 'refuted', 'blocked', 'not_executed', 'none', 'deferred', 'code', 'passed'];

function caseOf(id: string, title: string, lines: string[]): TestCase {
  const fields: Record<string, string> = {};
  const verdicts: (Verdict & { mark: string })[] = [];
  let add: (line: string) => void = () => {};
  for (const line of lines) {
    const [, label, rest = ''] = LABEL.exec(line) ?? [];
    const verdict = label ? VERDICT.exec(label) : null;
    if (verdict) {
      const now = { name: verdict[1] + verdict[2], live: verdict[1] === 'Live', mark: rest, text: withoutMark(rest), notes: [] as [string, string][] };
      verdicts.push(now);
      add = (more) => {
        const note = NOTE.exec(more);
        if (note) now.notes.push([note[1], note[2]]);
        else if (more.trim() && now.notes.length) now.notes[now.notes.length - 1][1] += `\n${more.trim()}`;
        else if (more.trim()) now.text += ` ${more.trim()}`;
      };
    } else if (label) {
      fields[label] = rest;
      add = (more) => {
        fields[label] += `\n${more}`;
      };
    } else if (!/^-{3,}$/.test(line)) {
      add(line);
    }
  }
  for (const name of Object.keys(fields)) fields[name] = fields[name].trim();
  // What ran live says which bugs are real; until then the code's verdict does.
  const live = verdicts.filter((verdict) => verdict.live);
  const told = (live.length ? live : verdicts).map(({ text }) => text).join(' ');
  return {
    id,
    title,
    result: resultOf(fields, verdicts),
    fields,
    verdicts: verdicts.map(({ mark: _, ...verdict }) => verdict),
    bugs: [...new Set(told.match(/\bBUG-\d+\b/g) ?? [])],
  };
}

export interface TestCases {
  cases: TestCase[];
  /** The rest of the file: coverage map, checklist, questions. */
  others: Part[];
}

/** Null when the file holds no test case, as the coverage matrix does. */
export function testCasesOf(text: string): TestCases | null {
  const cases: TestCase[] = [];
  const rest: string[] = [];
  let open: { id: string; title: string; lines: string[] } | null = null;
  let fenced = false;
  const close = () => {
    if (open) cases.push(caseOf(open.id, open.title, open.lines));
    open = null;
  };
  for (const line of text.replace(/\r\n/g, '\n').split('\n')) {
    const head = fenced ? null : HEAD.exec(line);
    if (/^\s*(```|~~~)/.test(line)) fenced = !fenced;
    if (head) {
      close();
      open = { id: head[1], title: head[2], lines: [] };
    } else {
      if (!fenced && /^#{1,3} /.test(line)) close();
      (open?.lines ?? rest).push(line);
    }
  }
  close();
  if (!cases.length) return null;
  return { cases, others: sectionsOf(rest.join('\n')).sections.filter((part) => part.title !== 'Cases') };
}
