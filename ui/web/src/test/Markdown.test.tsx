import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { Markdown } from '../components/Markdown';

afterEach(cleanup);

const show = (text: string) => render(<Markdown>{text}</Markdown>).container;

describe('Markdown', () => {
  it('shows raw HTML as text and runs nothing', () => {
    const page = show('<script>alert(1)</script>\n\n<img src="x" onerror="alert(1)">\n\n<iframe src="x"></iframe>');

    expect(page.querySelector('script, img, iframe')).toBeNull();
    expect(page.textContent).toContain('alert(1)');
  });

  it('follows web links only', () => {
    const page = show('[ok](https://example.com) [bad](javascript:alert(1)) [file](./other.md) [data](data:text/html,x)');

    expect([...page.querySelectorAll('a')].map((link) => link.getAttribute('href'))).toEqual(['https://example.com']);
    expect(screen.getByText('ok').getAttribute('rel')).toBe('noopener noreferrer');
  });

  it('does not load images', () => {
    const page = show('![diagram](https://example.com/pixel.png)');

    expect(page.querySelector('img')).toBeNull();
    expect(page.textContent).toContain('[image: diagram]');
  });

  it('renders tables and read-only task lists', () => {
    const page = show('| a | b |\n|---|---|\n| 1 | 2 |\n\n- [x] done');

    expect(screen.getByRole('table')).toBeTruthy();
    expect(page.querySelector('input')?.disabled).toBe(true);
  });
});
