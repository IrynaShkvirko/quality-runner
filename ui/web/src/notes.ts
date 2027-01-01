/*
 * Lays out a feature note (skills/quality-runner/assets/templates/_FEATURE_NOTE_TEMPLATE.md) for reading: one statement
 * to a line, names in capitals, and nothing that only tells the run how to fill the note in. The file is not changed.
 */
import { clauses, labelled, withoutCode } from './context';
import { outsideCode, sectionsOf, type Doc } from './documents';

/** Paragraphs of the template written for the run, not for the reader. */
const FOR_THE_RUN = /^> (?:\*\*Structure — |Filled by \*\*Phase \d)/;
const ITEM = /^(\s*)([-*] )(\[[ xX]\] )?(.*)$/;
const PHASE = /^P\d+ — /;
/** A short name before a colon: `Scope (ownership)`, `✓bug`. A name from code, like `blogTitle`, is not one. */
const NAME = /^(?!.*[a-z][A-Z])✓?[A-Za-z][\w/+-]*(?: [\w/+-]+){0,3}(?: \([^)]*\))?$/;
/** Shorter text reads well on one line, whatever it holds. */
const LONG = 120;

/** The same length, with `code` and brackets blanked out. */
const plain = (text: string): string => withoutCode(text).replace(/\([^()]*\)/g, (part) => '('.repeat(part.length));

/** Capitals, except in `code` and brackets, where the writing can matter. */
const capitals = (text: string): string =>
  text.replace(/(`[^`]*`|\([^()]*\))|[^`(]+/g, (part, kept: string | undefined) => kept ?? part.toUpperCase());

function withoutHints(text: string): string {
  let hidden = false;
  return text.split('\n').filter((line) => {
    hidden = FOR_THE_RUN.test(line) || (hidden && line.startsWith('>'));
    return !hidden;
  }).join('\n');
}

/** `Scope: the panel` as its name and the rest, or no name. */
function named(text: string, isName: (name: string) => boolean): [string, string] {
  const bold = /^\*\*([^*:]+):?\*\*:?\s+(.*)$/.exec(text);
  if (bold && /:/.test(text.slice(0, text.length - bold[2].length))) return [bold[1], bold[2]];
  const at = plain(`${text} `).indexOf(': ');
  const name = text.slice(0, at);
  return at > 0 && !/[*`]/.test(name) && isName(name) ? [name, text.slice(at + 1).trim()] : ['', text];
}

const withName = (text: string, isName: (name: string) => boolean): string => {
  const [name, rest] = named(text, isName);
  return name ? `**${capitals(name)}:** ${rest}`.trimEnd() : text;
};

const startsBig = (name: string): boolean => /^[A-Z]/.test(name) && NAME.test(name);

/** What was decided at a phase's gate. Here `accepted — ✓bug: …` also holds two statements. */
const decisions = (text: string): string[] =>
  clauses(text).flatMap((clause) => {
    const starts = [...plain(clause).matchAll(/ — (?=✓?[a-z][a-z ]{0,18}: )/g)].map((found) => found.index);
    return [0, ...starts].map((at, i) => clause.slice(at ? at + 3 : 0, starts[i]));
  });

function item(line: string): string {
  const [, indent, mark, box = '', text] = ITEM.exec(line)!;
  const start = `${indent}${mark}${box}`;
  if (PHASE.test(text)) {
    const [name, rest] = named(text, () => true);
    const found = decisions(rest).map((part) => withName(part, (words) => NAME.test(words)));
    if (name && found.length > 1) return [`${start}**${capitals(name)}**`, ...found.map((part) => `${indent}  - ${part}`)].join('\n');
    return withName(line.slice(start.length), () => true).replace(/^/, start);
  }
  const [name, rest] = named(text, startsBig);
  const found = text.length > LONG ? clauses(rest).map((part) => withName(part, startsBig)) : [];
  if (found.length < 2) return start + withName(text, startsBig);
  if (name) return [`${start}**${capitals(name)}**`, ...found.map((part) => `${indent}  - ${part}`)].join('\n');
  return start + found.join(`\\\n${indent}  `);
}

/** A paragraph, or one in a quote. */
function paragraph(line: string): string {
  const parts = labelled(line);
  if (parts !== line) return parts.replace(/^((?:> ?)*)(\*\*[^*]+\*\*:?)$/gm, (_, quote: string, name: string) => quote + capitals(name));
  const quote = /^(?:> ?)*/.exec(line)![0];
  const found = line.length > LONG ? clauses(line.slice(quote.length)) : [];
  return found.length > 1 ? found.map((part) => quote + withName(part, startsBig)).join('\\\n') : line;
}

const heading = (line: string): string =>
  line.length > 70 || /\b[A-Z]+-\w*\d/.test(line) ? line : capitals(line);

/** Tables, numbered lists, headings and rules keep their lines; so does text with line breaks of its own. */
const fixed = (line: string): boolean =>
  /^(?:\s|$|\||#|\d+\. |-{3,}|={3,})|(?:\\| {2})$/.test(line.replace(/^(?:> ?)*/, ''));

/** One statement to a line, for the lines outside code blocks. */
function inLines(prose: string): string {
  const lines = prose.split('\n');
  const out: string[] = [];
  for (let i = 0; i < lines.length; i += 1) {
    let line = lines[i];
    const isItem = ITEM.test(line);
    const quoted = line.startsWith('> ');
    if (!isItem && (fixed(line) || /\\$/.test(lines[i - 1] ?? '') || /^> [-*] /.test(line))) {
      out.push(/^#{3,} /.test(line) ? heading(line) : line);
      continue;
    }
    const first = i;
    for (; i + 1 < lines.length; i += 1) {
      const next = lines[i + 1];
      const goesOn = isItem
        ? /^\s+\S/.test(next) && !ITEM.test(next) && !/^\s*(\d+\. |\|)/.test(next)
        : next.startsWith('> ') === quoted && !fixed(next) && !/^(> )?[-*] /.test(next) && !next.startsWith('>>');
      if (!goesOn || /(\\| {2})$/.test(lines[i])) break;
      line = `${line} ${quoted && !isItem ? next.slice(2) : next.trim()}`;
    }
    const laidOut = isItem ? item(line) : paragraph(line);
    out.push(laidOut === line ? lines.slice(first, i + 1).join('\n') : laidOut);
  }
  return out.join('\n');
}

export function noteOf(text: string): Doc {
  const doc = sectionsOf(withoutHints(text.replace(/\r\n/g, '\n')));
  return { intro: doc.intro, sections: doc.sections.map((part) => ({ ...part, body: outsideCode(part.body, inLines) })) };
}
