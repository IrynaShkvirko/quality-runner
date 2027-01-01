import { describe, expect, it } from 'vitest';
import { noteOf } from '../notes';

const body = (text: string): string => noteOf(`# Note\n\n## 1. Progress\n\n${text}\n`).sections[0].body;

describe('a feature note', () => {
  it('leaves out what is written for the run and keeps the facts', () => {
    const doc = noteOf('# KEY-4\n\n> Status: done\n\n> **Structure — three kinds of data** (skill\n> `SKILL.md`).\n\n## 3. Define\n\n> Filled by **Phase 2** by the method\n> in the skill.\n\nText\n');

    expect(doc.intro).toBe('# KEY-4\n\n> Status: done');
    expect(doc.sections[0].body).toBe('Text');
  });

  it('gives each decision of a phase its line, with its name in capitals', () => {
    const text = '- [x] P1 — gate passed 2026-12-29 ("yes"): scope as proposed — in: the panel (a; b); out (ticket): paging,\n  a counter. Project knowledge: nothing saved.\n- [ ] P4 — gate passed YYYY-MM-DD: {what goes on}';

    expect(body(`### Done\n${text}`)).toBe(
      [
        '### DONE',
        '- [x] **P1 — GATE PASSED 2026-12-29 ("yes")**',
        '  - scope as proposed',
        '  - **IN:** the panel (a; b)',
        '  - **OUT (ticket):** paging, a counter.',
        '  - **PROJECT KNOWLEDGE:** nothing saved.',
        '- [ ] **P4 — GATE PASSED YYYY-MM-DD:** {what goes on}',
      ].join('\n'),
    );
  });

  it('splits long items and paragraphs, and leaves short ones, code names and tables alone', () => {
    const long = 'the list is read again after each action, with the status filter kept as it was before the action';

    expect(body(`- Services: ${long}; \`a; b\` is next`)).toBe(`- **SERVICES**\n  - ${long}\n  - \`a; b\` is next`);
    expect(body(`> Stopped: ${long}; next is P4\n> (static).`)).toBe(`> **STOPPED:** ${long}\\\n> next is P4 (static).`);
    expect(body('- Scope (ownership): one; two')).toBe('- **SCOPE (ownership):** one; two');
    for (const text of ['- blogTitle: a name', '| A: b; c |\n|---|\n| D: e; f |', '### BUG-1 Lost comment', '1. Open it: a page', 'Short; text']) {
      expect(body(text)).toBe(text);
    }
  });
});
