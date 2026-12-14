# Yellow Pages

Runnable ClickHouse notebooks in the browser — [chdb-wasm](https://github.com/chdb-io/chdb-wasm), no backend.
Live: https://pavol.kutaj.com/yellow_pages/

- `notebooks/*.md` — Markdown; each ```` ```sql ```` block is a runnable cell
- `index.html` — the whole app
- `dist/` — engine, built by `./build.sh` (wasm gzipped: GitHub's 100MB file limit)
- `coi-serviceworker.js` — adds COOP/COEP on GitHub Pages
- `release2nb.py <version>` — release call (slides on presentations.clickhouse.com + video captions) → notebook that runs on fiddle.clickhouse.com at that version; `verify.mjs <notebook>` runs every cell and lists failures
- `yt2nb.py <youtube-url>` — video → notebook; `fmtnb.mjs` — format SQL cells

Local: `npm i && ./build.sh && node server.mjs 8100`

Notebooks are derived from videos by Mark Needham ("Learn ClickHouse with Mark"); datasets are synthetic stand-ins.
Release-call notebooks are derived from the ClickHouse release webinars and their slides; setup data marked `-- reconstructed` is invented.
