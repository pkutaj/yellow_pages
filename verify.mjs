#!/usr/bin/env node
// verify.mjs <notebook.md> [--engine TAG] — run every sql cell on Fiddle the way the page does; report failures.
import { readFileSync } from 'node:fs';
const f = process.argv[2], md = readFileSync(f, 'utf8');
const fm = Object.fromEntries((md.match(/^---\n([\s\S]*?)\n---\n/)?.[1] ?? '').split('\n').map(l => [l.slice(0, l.indexOf(':')).trim(), l.slice(l.indexOf(':') + 1).trim()]));
const ei = process.argv.indexOf('--engine'), ver = ei > 0 ? process.argv[ei + 1] : fm.engine || 'latest';
function split(sql) { const out = []; let cur = '', i = 0, q = null;
  while (i < sql.length) { const c = sql[i], n = sql[i+1];
    if (q) { cur += c; if (c === '\\') cur += sql[++i] ?? ''; else if (c === q) q = null; }
    else if (c === "'" || c === '"' || c === '`') { q = c; cur += c; }
    else if (c === '-' && n === '-') { while (i < sql.length && sql[i] !== '\n') cur += sql[i++]; continue; }
    else if (c === '/' && n === '*') { const e = sql.indexOf('*/', i+2), j = e < 0 ? sql.length : e+2; cur += sql.slice(i, j); i = j; continue; }
    else if (c === ';') { out.push(cur); cur = ''; } else cur += c; i++; }
  out.push(cur); return out.map(s => s.trim()).filter(s => s.replace(/--.*$/gm, '').trim()); }
const SETUP = /^\s*(--[^\n]*\n\s*)*(create|insert|alter|drop|set|optimize|truncate|use|rename|system|delete|update|exchange|attach|detach)\b/i;
const cells = []; let sec = 0, title = '';
for (const part of md.split(/(^## .*$|```sql\n[\s\S]*?\n```)/m)) {
  if (part.startsWith('## ')) { sec++; title = part.slice(3); } else if (part.startsWith('```sql')) cells.push({ sec, title, sql: part.slice(7, -4) }); }
let bad = 0;
for (const [i, c] of cells.entries()) {
  const prev = cells.slice(0, i).filter(p => fm.replay !== 'section' || p.sec === c.sec).flatMap(p => split(p.sql)).filter(s => SETUP.test(s));
  const query = [...prev, ...split(c.sql)].map(s => s + ';').join('\n');
  const r = await (await fetch('https://fiddle.clickhouse.com/api/runs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query, version: ver }) })).json();
  const o = r.result?.output ?? JSON.stringify(r), err = o.match(/Code: \d+\. DB::Exception:[^\n]*/);
  if (err) { bad++; console.log(`FAIL cell ${i + 1} [${c.title}]\n     ${err[0].replace('Received from localhost:9000. DB::Exception: ', '').slice(0, 260)}`); }
  await new Promise(r => setTimeout(r, 400));
}
console.log(`\n${cells.length - bad}/${cells.length} cells ok on fiddle ${ver}`);
