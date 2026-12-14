#!/usr/bin/env node
// fmtnb.mjs [files...] — format every ```sql cell in notebooks with ClickHouse's formatQuery (chdb-wasm in node)
import { AsyncChdb } from 'chdb-wasm';
import { readFileSync, writeFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path'; import { fileURLToPath } from 'node:url';
const root = dirname(fileURLToPath(import.meta.url)), NB = join(root, 'notebooks');
const files = process.argv.length > 2 ? process.argv.slice(2) : readdirSync(NB).filter(f => f.endsWith('.md')).map(f => join(NB, f));
const db = await AsyncChdb.create({ moduleUrl: join(root, 'node_modules/chdb-wasm/dist/chdb.mjs') });
const lit = q => "'" + q.replace(/\\/g, '\\\\').replace(/'/g, "\\'") + "'";
function split(sql) { // same quote/comment-aware splitter as the page
  const out = []; let cur = '', i = 0, q = null;
  while (i < sql.length) { const c = sql[i], n = sql[i+1];
    if (q) { cur += c; if (c === '\\') cur += sql[++i] ?? ''; else if (c === q) q = null; }
    else if (c === "'" || c === '"' || c === '`') { q = c; cur += c; }
    else if (c === '-' && n === '-') { while (i < sql.length && sql[i] !== '\n') cur += sql[i++]; continue; }
    else if (c === '/' && n === '*') { const e = sql.indexOf('*/', i+2), j = e < 0 ? sql.length : e+2; cur += sql.slice(i, j); i = j; continue; }
    else if (c === ';') { out.push(cur); cur = ''; } else cur += c;
    i++; }
  out.push(cur); return out.map(s => s.trim()).filter(s => s.replace(/--.*$/gm, '').trim());
}
async function fmt(code) {
  const res = [];
  for (const st of split(code)) {
    const m = st.match(/^((?:\s*--[^\n]*\n)*)([\s\S]*)$/), head = m[1].trim(), body = m[2];
    if (/--|\/\*/.test(body.replace(/'(?:[^'\\]|\\.)*'/g, ''))) { res.push(st + ';'); continue; }
    try { res.push((head ? head + '\n' : '') + (await db.query(`SELECT formatQuery(${lit(body)}) FORMAT TSVRaw`)).text().trim() + ';'); }
    catch { res.push(st + ';'); }
  }
  return res.join('\n\n');
}
for (const f of files) {
  const md = readFileSync(f, 'utf8'), parts = md.split(/(```sql\n[\s\S]*?\n```)/);
  for (let i = 1; i < parts.length; i += 2) parts[i] = '```sql\n' + await fmt(parts[i].slice(7, -4)) + '\n```';
  writeFileSync(f, parts.join('')); console.log('formatted', f);
}
await db.terminate();
