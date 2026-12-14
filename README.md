# Yellow Pages

Runnable ClickHouse notebooks in the browser — [chdb-wasm](https://github.com/chdb-io/chdb-wasm), no backend.
Live: https://pavol.kutaj.com/yellow_pages/

- `notebooks/*.md` — Markdown; each ```` ```sql ```` block is a runnable cell
- `index.html` — the whole app
- `dist/` — engine, built by `./build.sh` (wasm gzipped: GitHub's 100MB file limit)
- `coi-serviceworker.js` — adds COOP/COEP on GitHub Pages
- `yt2nb.py <youtube-url>` — video → notebook; `fmtnb.mjs` — format SQL cells

Local: `npm i && ./build.sh && node server.mjs 8100`

Notebooks are derived from videos by Mark Needham ("Learn ClickHouse with Mark"); datasets are synthetic stand-ins.
