#!/bin/bash
# Assemble dist/ from the chdb-wasm npm package. GitHub rejects files >100MB, and the
# wasm is ~158MB, so it ships gzipped (28MB); index.html inflates it in the browser.
set -e; cd "$(dirname "$0")"; S=node_modules/chdb-wasm/dist; rm -rf dist; mkdir -p dist/st
cp $S/*.js $S/*.mjs dist/; cp $S/st/*.js $S/st/*.mjs dist/st/ 2>/dev/null || true
gzip -9 -c $S/chdb.wasm > dist/chdb.wasm.gz; gzip -9 -c $S/st/chdb.wasm > dist/st/chdb.wasm.gz
du -sh dist
