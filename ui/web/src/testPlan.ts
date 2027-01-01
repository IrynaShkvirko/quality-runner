/*
 * Reads a test plan (skills/quality-runner/assets/templates/_TEST_PLAN_TEMPLATE.md).
 */
import { sectionsOf } from './documents';

export interface Rule {
  rule: string;
  risk: string;
}

export interface PlanRow {
  title: string;
  /** Markdown; empty when the section is the table of rules. */
  body: string;
  rules: Rule[];
}

export interface Plan {
  title: string;
  rows: PlanRow[];
}

const RULES = 'What we check';
const KNOWN = ['In scope', 'Regression', 'Out of scope', 'Environment', RULES, 'Not covered', 'Open questions'];

/** The rows of the first table, without its header. */
function rulesOf(body: string): Rule[] {
  return body
    .split('\n')
    .filter((line) => line.trim().startsWith('|'))
    .slice(2)
    .map((line) => {
      const cells = line.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map((cell) => cell.replace(/\\\|/g, '|').trim());
      return { rule: cells[0] ?? '', risk: cells[1] ?? '' };
    })
    .filter((found) => found.rule);
}

/** `null` for a file that is not in the template's form: it is shown as it is. */
export function planOf(text: string): Plan | null {
  const { intro, sections } = sectionsOf(text);
  if (!sections.some((section) => KNOWN.includes(section.title))) return null;
  const rows = sections.map(({ title, body }) => {
    const rules = title === RULES ? rulesOf(body) : [];
    return { title, body: rules.length ? '' : body, rules };
  });
  return { title: /^# (.+)$/m.exec(intro)?.[1] ?? '', rows };
}
