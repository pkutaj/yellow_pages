#!/usr/bin/env python3
"""release2nb.py <version|slides-url> [--video ID] [--model sonnet] — release call -> runnable notebook.
Sources: slides on presentations.clickhouse.com (SQL verbatim + hidden demo scripts) + YouTube captions
(timestamps, narration). Output: notebooks/release-<ver>.md, set to run on Fiddle at that version.
"""
import argparse, html, json, pathlib, re, subprocess, sys, tempfile
ROOT = pathlib.Path(__file__).parent; NB = ROOT / 'notebooks'

PROMPT = """Build a runnable ClickHouse notebook (Markdown) for the ClickHouse {ver} release call.
You get the SLIDES (authoritative: titles, bullet text, SQL, and the presenter's hidden DEMO scripts)
and the video TRANSCRIPT (timestamps + what was said).

Output rules:
- First line `# ClickHouse {ver} release call`. Then a blockquote with links to the video
  (https://youtu.be/{vid}) and the slides ({slides}).
- One `##` section per feature slide, in slide order, same title as the slide. Skip title, agenda,
  community, meetup, hiring, Q&A and other non-feature slides. Group headings (e.g. "Small And
  Nice Features", "Performance Improvements") become a short `## ` divider line only if useful; prefer skipping.
- Under each section: a timestamp link [mm:ss](https://youtu.be/{vid}?t=<seconds>) where the
  presenter starts that slide (find it in the transcript; omit the link if you cannot locate it),
  then 2-5 short bullets: the slide's own points first, plus anything notable the presenter said.
  Keep the slide's credit line (developer name) if present.
- SQL: copy queries from the slide and its DEMO script VERBATIM into ```sql cells. Do not "improve" them.
  Strip trailing result comments from the slide into the text or leave them as comments.
- Cells run on a fresh, stateless ClickHouse {ver} server (fiddle.clickhouse.com): no network access,
  no S3, no files on disk, no clusters, no Cloud features. EVERY `##` SECTION MUST BE SELF-CONTAINED:
  the page replays only that section's earlier CREATE/INSERT/SET statements before each cell.
  So if a query needs a table, create and fill it with a small amount of data in that same section
  (first cell). Mark anything you had to invent with a `-- reconstructed` comment on its first line.
  Use unique table names per section. Start a section's setup cell with DROP TABLE IF EXISTS.
- If a slide's query cannot run in that sandbox (s3(), url(), file() on local paths, Kafka, remote(),
  Cloud, benchmarks on huge datasets, server config), keep it in a ```text block and add one bullet
  saying why it is not runnable here. Do not fake it.
- Benchmarks/timings quoted on slides: report them as the presenter's numbers, never as something the cell will show.
- Never invent claims that are in neither the slides nor the transcript.
- Output ONLY the markdown. No preamble, no outer code fence, no front matter.

=== SLIDES ===
{slides_txt}

=== TRANSCRIPT ===
{tx}
"""

def sh(*a, **k): return subprocess.run(a, capture_output=True, text=True, **k)
def get(u): return sh('curl', '-sfL', u).stdout

def slides_text(page):
    out = []
    for i, sec in enumerate(re.findall(r'<section[^>]*>(.*?)</section>', page, re.S), 1):
        demos = re.findall(r'<!--\s*Demo:?(.*?)-->', sec, re.S)
        sec = re.sub(r'<!--.*?-->', '', sec, flags=re.S)
        sec = re.sub(r'<code[^>]*>(.*?)</code>', lambda m: '\n```sql\n' + m.group(1).strip('\n') + '\n```\n' if '\n' in m.group(1) else '`' + m.group(1) + '`', sec, flags=re.S)
        sec = re.sub(r'<h[12][^>]*>(.*?)</h[12]>', r'\nTITLE: \1\n', sec, flags=re.S)
        sec = re.sub(r'<br\s*/?>', '\n', sec); sec = re.sub(r'</p>', '\n', sec)
        txt = html.unescape(re.sub(r'<[^>]+>', '', sec)); txt = re.sub(r'\n{3,}', '\n\n', txt).strip()
        if not txt and not demos: continue
        out.append(f'--- SLIDE {i} ---\n{txt}' + ''.join(f'\n\nDEMO SCRIPT:\n{html.unescape(d).strip()}' for d in demos))
    return '\n\n'.join(out)

def transcript(vid, cookies):
    cache = ROOT / '.cache/captions' / f'{vid}.json3'   # never download the same captions twice
    if not cache.exists():
        with tempfile.TemporaryDirectory() as tmp:
            r = sh('yt-dlp', '--no-update', *cookies, '--skip-download', '--write-subs', '--write-auto-subs', '--sub-langs', 'en.*',
                   '--sub-format', 'json3', '-o', f'{tmp}/%(id)s', f'https://youtu.be/{vid}')
            fs = sorted(pathlib.Path(tmp).glob(f'{vid}*.json3'), key=lambda f: 'orig' in f.name)
            if not fs:
                print('   yt-dlp: ' + ' | '.join(l for l in r.stderr.splitlines() if l.startswith('ERROR'))[:300], file=sys.stderr); return None
            cache.parent.mkdir(parents=True, exist_ok=True); cache.write_bytes(fs[0].read_bytes())
    if True:
        out, last = [], -99
        for ev in json.load(open(cache)).get('events', []):
            t = ''.join(s.get('utf8', '') for s in ev.get('segs', [])).replace('\n', ' ').strip()
            if not t: continue
            s = ev.get('tStartMs', 0) // 1000
            if s - last >= 30 or not out: out.append(f'[t={s}] {t}'); last = s
            else: out[-1] += ' ' + t
        return '\n'.join(out)

ap = argparse.ArgumentParser(); ap.add_argument('release', help='26.11 or a presentations.clickhouse.com URL')
ap.add_argument('--video'); ap.add_argument('--model', default='sonnet'); ap.add_argument('--engine', help='fiddle tag (default: release version)')
ap.add_argument('--cookies-from-browser'); ap.add_argument('--slides-only', action='store_true', help='build without captions (no timestamps)')
a = ap.parse_args()
if a.release.startswith('http'): url = a.release.rstrip('/') + '/'; ver = re.search(r'release-([\d.]+)', url).group(1)
else:
    ver = a.release; idx = get('https://presentations.clickhouse.com/')
    m = re.search(rf'href="(\d{{4}}-release-{re.escape(ver)}/)"', idx)
    if not m: sys.exit(f'!! no slides for {ver} on presentations.clickhouse.com yet')
    url = 'https://presentations.clickhouse.com/' + m.group(1)
page = get(url)
if '<section' not in page: sys.exit(f'!! could not fetch slides at {url}')
vid = a.video or (re.search(r'youtube\.com/embed/([\w-]{11})', page) or [None, None])[1]
if not vid: sys.exit('!! no video id in slides; pass --video ID')
tx = transcript(vid, ['--cookies-from-browser', a.cookies_from_browser] if a.cookies_from_browser else [])
ap_ok = True
if not tx:
    if not a.slides_only: sys.exit('!! no captions (video not published yet, or YouTube rate limit). Retry later, or pass --slides-only')
    tx = '(not available)'
st = slides_text(page)
print(f'slides {len(st)//1000}KB, transcript {len(tx)//1000}KB, video {vid} -> claude…', file=sys.stderr)
r = sh('claude', '-p', '--model', a.model, input=PROMPT.format(ver=ver, vid=vid, slides=url, slides_txt=st, tx=tx))
md = re.sub(r'^```(?:markdown|md)?\n|\n```\s*$', '', r.stdout.strip())
if r.returncode or not md.startswith('#'): sys.exit('!! claude failed: ' + (r.stderr or r.stdout)[:400])
nid = f'release-{ver}'; f = NB / f'{nid}.md'
f.write_text(f'---\nengine: {a.engine or ver}\nreplay: section\nvideo: {vid}\nslides: {url}\n---\n{md}\n')
j = [n for n in json.load(open(NB / 'index.json')) if n['id'] != nid]
j.append({'id': nid, 'title': f'Release call {ver}', 'desc': url}); json.dump(j, open(NB / 'index.json', 'w'), indent=1)
print(f'ok -> {f}  ({md.count("```sql")} sql cells)   verify: node verify.mjs {f}')
