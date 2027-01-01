# Quality Runner deck

Talk slides in English, as one self-contained file: `index.html`. Open it in a browser.

Keys: `→` or space for next, `←` back, `P` presenter panel with speaker notes, `F` fullscreen, `T` timer.

`.github/workflows/pages.yml` publishes the deck to GitHub Pages, with the docs site under `/docs/`. In the repository, set **Settings → Pages →
Source** to **GitHub Actions** once.

The file holds copies of some repository files (the file and layer viewers) and of `docs/images/web-app.png`. They do
not update by themselves: when the method changes, update the slides and the copies.

## The docs site

`npm ci`, then `npm run docs:dev` to preview `docs/` while you edit. A new page is listed by hand in the sidebar of
`docs/.vitepress/config.mts`.
