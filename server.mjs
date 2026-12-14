// Local preview: repo root, with COOP/COEP (on GitHub Pages coi-serviceworker.js does this).
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
const root = dirname(fileURLToPath(import.meta.url));
const WEB = root;
const port = Number(process.argv[2] || 8100);
const MIME = {'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.wasm':'application/wasm','.json':'application/json','.md':'text/markdown; charset=utf-8'};
createServer(async (req, res) => {
  res.setHeader('Cross-Origin-Opener-Policy','same-origin');
  res.setHeader('Cross-Origin-Embedder-Policy','credentialless');
  res.setHeader('Cross-Origin-Resource-Policy','cross-origin');
  try {
    const p = normalize(decodeURIComponent(req.url.split('?')[0])).replace(/^([/\\]|\.\.[/\\])+/, '');
    const f = !p ? join(WEB,'index.html') : join(WEB,p);
    res.setHeader('Content-Type', MIME[extname(f)] || 'application/octet-stream');
    res.end(await readFile(f));
  } catch { res.statusCode = 404; res.end('not found'); }
}).listen(port, '127.0.0.1', () => console.log(`yellow_pages: http://localhost:${port}/`));
