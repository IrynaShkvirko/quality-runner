import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { ContextView } from '../ContextView';
import { changesOf, parseContext, structured } from '../context';

afterEach(cleanup);

const SHA = '0a3f3bced9bf49937ecf74c18e390da6bd71b3c0';
const FILE = `# Context — KEY-4

<!-- a note to the writer -->

> feature: KEY-4 · fetched: 2026-12-12T13:40Z · store: excerpt · link depth: 1

## Connections

| Source | Status | Detail |
|---|---|---|
| jira | connected | probe answered |

## Links

| From | Link | Relation | Item |
|---|---|---|---|

## Items

### CTX-1 · ticket · KEY-4
- **Source:** https://acme.atlassian.net/browse/KEY-4
- **Updated:** 2026-12-12T15:33:05.555+0200 · **Fetched:** 2026-12-12T13:40Z
- **Status:** complete
- **Fields:** Description: read · Comments: 0 of 0

> Details are in the notes. Backend (server/): views are tracked; admin views excluded. QA notes: run \`npm run setup; npm test\`.

### CTX-2 · pr · acme/blog#1
- **Source:** https://github.com/acme/blog/pull/1
- **Updated:** 2026-12-12T13:35:22Z · head ${SHA} · **Fetched:** 2026-12-12T13:55Z
- **Parts:** review_comments: empty · commits: 1 of 1 · diff: file list only
- **Read by:** main session
- **PR:** feat/a → main (base b9ac7c5) · OPEN · +20/−3 · commit 0a3f3bc feat: add it
- **Files:** a/b/one.js +1/-0 · …/two.js +2/-0 · a/c.js +3/-1 · d.js +1/-0 · e.js +1/-0 · f.js +1/-0

## Freshness

| Checked | Phase | Result | Decision |
|---|---|---|---|
| 2026-12-12T16:10Z | P2 | unchanged | unchanged |
`;

describe('context file', () => {
  it('lays it out with dates, links and no sections that say nothing', () => {
    const page = render(<ContextView context={parseContext(FILE)!} />).container;
    const text = page.textContent ?? '';

    for (const gone of ['Connections', 'Links 0', 'note to the writer', 'main session', 'T13:', 'T16:']) {
      expect(text).not.toContain(gone);
    }
    expect(screen.queryByRole('heading', { name: 'Links' })).toBeNull();
    expect(text).toContain('Completed');
    expect(text).toContain('Comments: there are none');
    expect(text).toContain('Review comments: there are none');
    expect(screen.getAllByRole('link', { name: 'https://acme.atlassian.net/browse/KEY-4' })).toHaveLength(2);
    expect(screen.getByRole('link', { name: `https://github.com/acme/blog/commit/${SHA}` })).toBeTruthy();
    expect(screen.getByText('QA notes')).toBeTruthy();
  });

  it('shows five files, then all, each a link', () => {
    render(<ContextView context={parseContext(FILE)!} />);

    expect(screen.getByRole('link', { name: 'a/b/two.js' }).getAttribute('href')).toBe(
      `https://github.com/acme/blog/blob/${SHA}/a/b/two.js`,
    );
    expect(screen.queryByRole('link', { name: 'f.js' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Show all 6' }));
    expect(screen.getByRole('link', { name: 'f.js' })).toBeTruthy();
  });

  it('rebuilds shortened paths, keeps code whole and leaves other files alone', () => {
    expect(changesOf('x/analytics/a.js +1/-0 · …/analytics/index.js +1/-0')[1].path).toBe('x/analytics/index.js');
    expect(changesOf('…/a.js +1/-0')[0].whole).toBe(false);
    expect(structured('One. Two: `a; b`; three (c; d).')).toBe('- One.\n\n**Two**\n\n- `a; b`\n- three (c; d).');
    expect(parseContext('# Notes\n\ntext')).toBeNull();
  });

  it('starts each labelled part of an excerpt, and each item of its list, on a new line', () => {
    const line = '**Description** As an admin. **Scope** * Add a panel * Show 6 - 8 rows **Acceptance criteria** 1. Newest first. 2. Delete asks. **Dependency:** PR 3';
    const parts = [
      '**Description**\n\nAs an admin.',
      '**Scope**\n\n* Add a panel\n* Show 6 - 8 rows',
      '**Acceptance criteria**\n\n1. Newest first.\n2. Delete asks.',
      '**Dependency:**\n\nPR 3',
    ];
    expect(structured(line)).toBe(parts.join('\n\n'));
    expect(structured(`## Panel\n${line}`)).toBe(`## Panel\n\n${parts.join('\n\n')}`);
    expect(structured('> Merge it first. **Scope** - Add - Show')).toBe('> \n> Merge it first.\n> \n> **Scope**\n> \n> - Add\n> - Show\n>');
  });

  it('leaves bold words, code and lists that have their own lines alone', () => {
    for (const text of [
      'Press **Save** to keep it.\nThen close.',
      '- **Scope:** one **Note:** two\n- three',
      'Run `a **Scope** - b` now.\nThen close.',
      '```\n**Scope** - Add - Show\n```',
    ]) {
      expect(structured(text)).toBe(text);
    }
  });
});
