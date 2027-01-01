/*
 * Starts sentences with a capital letter, for text a run wrote in short notes. Names from code stay as they are.
 */
import { outsideCode } from './documents';

/** A plain word: not `useBlog`, `qa-work/cards`, `blogRoutes.js` or `isPublished:`. */
const WORD = /^([a-z])(?=[a-z']*(?:[\s,;]|$))/;
/** What a line of Markdown can begin with before its text. */
const LEAD = /^(\s*(?:> ?)*(?:[-*•] |\d+\. |#{1,6} )?(?:\[[ xX]\] )?)(.*)$/;

const big = (text: string): string => text.replace(WORD, (letter) => letter.toUpperCase());

/** The text, and each sentence after a full stop in it. An abbreviation such as "e.g." ends no sentence. */
export const sentence = (text: string): string =>
  text
    .split(/(`[^`]*`)/)
    .map((part, i) => (i % 2 ? part : part.replace(/([a-z\d)"”]{2}[.?!] )([a-z][^.?!]*)/g, (_, end: string, next: string) =>
      /\b(?:vs|etc|no|incl|approx)\. $/.test(end) ? end + next : end + big(next))))
    .join('')
    .replace(WORD, (letter) => letter.toUpperCase());

const cell = (text: string): string => text.replace(/^(\s*)(.*)$/, (_, space: string, rest: string) => space + sentence(rest));

const line = (text: string): string => {
  if (/^\s*\|/.test(text)) return /^[\s|:-]+$/.test(text) ? text : text.split(/(?<!\\)\|/).map(cell).join('|');
  const [, lead = '', rest = ''] = LEAD.exec(text) ?? [];
  return lead + sentence(rest);
};

/** Every list item, table cell and paragraph; a line that goes on from the one before is left alone. */
export const sentences = (text: string): string =>
  outsideCode(text, (prose) =>
    prose
      .split('\n')
      .map((now, i, all) => {
        const before = all[i - 1] ?? '';
        const goesOn = before.trim() !== '' && !/^\s*(?:\||[-*•] |\d+\. |#|> )/.test(now) && !/[.?!:]$/.test(before.trim());
        return goesOn ? now : line(now);
      })
      .join('\n'),
  );
