#!/usr/bin/env python3
"""yt2nb.py <youtube-url|playlist-url|id> [--model sonnet] — video -> runnable notebook.
Pipeline: yt-dlp captions (timestamped) -> `claude -p` -> notebooks/<id>.md -> index.json
"""
import json, re, subprocess, sys, tempfile, pathlib, argparse
ROOT = pathlib.Path(__file__).parent; NB = ROOT / 'notebooks'

PROMPT = """Convert this video transcript into a runnable ClickHouse notebook in Markdown.
Rules:
- First line: `# <title>`; then a blockquote with the source link.
- Sections (##) follow the video, each with a timestamp link
  [mm:ss](https://youtu.be/{id}?t=<seconds>) and 2-5 short bullets of narration.
- Every query/DDL shown or described becomes a ```sql cell. Cells must be self-contained
  and run in order on ONE embedded ClickHouse (chDB wasm): no cluster, no network, no
  external files. Replace external datasets with small inline data
  (INSERT ... SELECT FROM numbers()/generateRandom, or VALUES).
- Reconstruct queries from speech faithfully; if the speaker only talks about something
  that can't run here (Cloud UI, S3, SSH, clients), keep it as plain bullets or a ```text block.
- Never invent claims the speaker didn't make. Mark guessed SQL with a `-- reconstructed` comment.
- Output ONLY the markdown, no preamble, no outer code fence.

TITLE: {title}
TRANSCRIPT:
{tx}
"""

COOKIES = []
def sh(*a):
    if a[0] == 'yt-dlp': a = (*a[:1], *COOKIES, *a[1:])
    return subprocess.run(a, capture_output=True, text=True)

def transcript(vid, tmp):
    sh('yt-dlp', '--no-update', '--skip-download', '--write-subs', '--write-auto-subs', '--sub-langs', 'en.*',
       '--sub-format', 'json3', '-o', f'{tmp}/%(id)s', f'https://youtu.be/{vid}')
    f = next(pathlib.Path(tmp).glob(f'{vid}*.json3'), None)
    if not f: return None
    out, last = [], -99
    for ev in json.load(open(f)).get('events', []):
        t = ''.join(s.get('utf8', '') for s in ev.get('segs', [])).replace('\n', ' ').strip()
        if not t: continue
        s = ev['tStartMs'] // 1000
        if s - last >= 15 or not out:  # stamp every ~15s
            out.append(f'[{s//60:02d}:{s%60:02d} t={s}] {t}'); last = s
        else: out[-1] += ' ' + t
    return '\n'.join(out)

def convert(vid, model):
    title = sh('yt-dlp', '--no-update', '--print', '%(title)s', f'https://youtu.be/{vid}').stdout.strip() or vid
    with tempfile.TemporaryDirectory() as tmp:
        tx = transcript(vid, tmp)
    if not tx: print(f'!! no captions for {vid}', file=sys.stderr); return
    r = sh('claude', '-p', '--model', model, PROMPT.format(id=vid, title=title, tx=tx))
    md = re.sub(r'^```(?:markdown|md)?\n|\n```\s*$', '', r.stdout.strip())
    if r.returncode or not md: print('!! claude failed', r.stderr[:300], file=sys.stderr); return
    (NB / f'yt-{vid}.md').write_text(md + '\n')
    subprocess.run(['node', str(ROOT / 'fmtnb.mjs'), str(NB / f'yt-{vid}.md')], capture_output=True)
    idx = json.load(open(NB / 'index.json')); idx = [n for n in idx if n['id'] != f'yt-{vid}']
    idx.append({'id': f'yt-{vid}', 'title': title, 'desc': f'https://youtu.be/{vid}'})
    json.dump(idx, open(NB / 'index.json', 'w'), indent=1)
    print(f'ok  {title}  ->  http://localhost:8100/?nb=yt-{vid}')

ap = argparse.ArgumentParser(); ap.add_argument('url'); ap.add_argument('--model', default='sonnet')
ap.add_argument('--limit', type=int, default=0, help='max videos for playlists')
ap.add_argument('--cookies-from-browser', help='e.g. chrome — use if YouTube shows the bot check')
a = ap.parse_args()
if a.cookies_from_browser: COOKIES = ['--cookies-from-browser', a.cookies_from_browser]
if 'list=' in a.url:
    ids = sh('yt-dlp', '--no-update', '--flat-playlist', '--print', '%(id)s', a.url).stdout.split()
    for v in ids[:a.limit or None]: convert(v, a.model)
else:
    convert(re.search(r'(?:v=|youtu\.be/|^)([\w-]{11})', a.url).group(1), a.model)
