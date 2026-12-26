/*
 * Adapted from jarvis-agent, web/src/components/Markdown.tsx at commit 741cd75,
 * Copyright (c) 2026 Ivan Lapa, MIT License. New here: images are not loaded, and only web links are followed.
 */
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';

const WEB_LINK = /^(https?:|mailto:)/i;

const components: Components = {
  // A wide table scrolls by itself instead of breaking its words.
  table: ({ children }) => (
    <div className="md-table">
      <table>{children}</table>
    </div>
  ),
  // A relative link would open this app, not the file the note means, so it stays text.
  a: ({ href, children }) =>
    href && WEB_LINK.test(href) ? (
      <a href={href} target="_blank" rel="noopener noreferrer">
        {children}
      </a>
    ) : (
      <span>{children}</span>
    ),
  // Loading an image would tell its host that the note was opened.
  img: ({ alt }) => <span className="image-stub">[image{alt ? `: ${alt}` : ''}]</span>,
};

/**
 * Text written by an agent or copied from a ticket, so it is not trusted. Raw HTML is never interpreted:
 * no raw-HTML plugin is installed. `remark-gfm` adds tables and task lists.
 */
export function Markdown({ children }: { children: string }) {
  return (
    <div className="markdown">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {children}
      </ReactMarkdown>
    </div>
  );
}
