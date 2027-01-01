import { copyFile } from 'node:fs/promises';
import { join, posix } from 'node:path';
import { defineConfig } from 'vitepress';

// The docs site on GitHub Pages under /docs/, next to the talk slides at the site root (.github/workflows/pages.yml).
// The sources are plain Markdown that also reads well on github.com.

const REPO = 'https://github.com/IrynaShkvirko/quality-runner';
const SLIDES = 'https://irynashkvirko.github.io/quality-runner/';

export default defineConfig({
  title: 'Quality Runner Docs',
  description: 'A Claude Code agent that takes a feature from a ticket to verified test cases',
  base: '/quality-runner/docs/',
  cleanUrls: true,
  // a local notes file that git ignores: never part of the site
  srcExclude: ['IMPROVEMENTS.md'],
  markdown: {
    // The docs write placeholders such as <name> and {{name}} as text: Vue must not read them as tags or code.
    html: false,
    config(md) {
      for (const rule of ['text', 'code_inline'] as const) {
        const render = md.renderer.rules[rule]!;
        md.renderer.rules[rule] = (...args) => render(...args).replace(/\{\{/g, '&#123;&#123;');
      }
      // Links are written for github.com: the ones that leave docs/ open the file on GitHub.
      md.core.ruler.after('inline', 'github-links', (state) => {
        const from = posix.dirname(String(state.env.relativePath ?? ''));
        for (const block of state.tokens) {
          for (const token of block.children ?? []) {
            const href = token.type === 'link_open' ? token.attrGet('href') : null;
            if (!href || /^([a-z]+:|#|\/)/i.test(href)) continue;
            const target = posix.normalize(posix.join(from, href));
            if (!target.startsWith('../')) continue;
            token.attrSet('href', `${REPO}/blob/main/${target.slice(3)}`);
            token.attrSet('target', '_blank');
          }
        }
      });
    },
  },
  // how-it-works.html is a page of its own, copied in buildEnd; localhost links are the reader's own machine
  ignoreDeadLinks: [/how-it-works/, /^http:\/\/localhost/],
  themeConfig: {
    nav: [
      { text: 'Slides', link: SLIDES, target: '_self' },
      { text: 'Setup', link: '/setup' },
      { text: 'Usage', link: '/usage' },
    ],
    sidebar: [
      {
        text: 'Start',
        items: [
          { text: 'Home', link: '/' },
          { text: 'Setup', link: '/setup' },
          { text: 'Usage', link: '/usage' },
          { text: 'Troubleshooting', link: '/troubleshooting' },
        ],
      },
      {
        text: 'How it works',
        items: [
          { text: 'Visual overview', link: '/how-it-works.html', target: '_self' },
          { text: 'Safety and security', link: '/safety' },
          { text: 'Costs and observability', link: '/costs-and-observability' },
        ],
      },
      {
        text: 'Reference',
        items: [
          { text: 'Repository layout', link: '/repository-layout' },
          { text: 'Event schema', link: '/event-schema' },
          { text: 'Other agents', link: '/other-agents' },
        ],
      },
    ],
    outline: [2, 3],
    search: { provider: 'local' },
    socialLinks: [{ icon: 'github', link: REPO }],
    editLink: { pattern: `${REPO}/edit/main/docs/:path` },
  },
  async buildEnd(site) {
    await copyFile(join(site.srcDir, 'how-it-works.html'), join(site.outDir, 'how-it-works.html'));
  },
});
