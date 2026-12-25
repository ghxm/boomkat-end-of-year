# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx==0.28.1", "pyjwt[crypto]==2.15.1"]
# [tool.uv]
# exclude-newer = "2026-12-16T00:00:00Z"
# ///
# Writes the song ids of every playlist to docs/songs/<year>.json, for the import buttons on the page.
# Usage: uv run --env-file <.env> apple_music/songs.py

import json
import os
from concurrent.futures import ThreadPoolExecutor

from client import AppleMusic
from playlists import MATCHES, PLAYLISTS, query, read

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'songs')
WORKERS = 6
BATCH = {'albums': 25, 'songs': 300}  # ids per request


def main():
    am = AppleMusic()
    matches = {int(r['item_id']): (r['apple_type'], r['apple_id']) for r in read(MATCHES) if r['apple_id']}
    playlists = read(PLAYLISTS)
    entries = {}
    for r in query('SELECT chart_id, item_id FROM chart_items ORDER BY chart_id, position'):
        if r['item_id'] in matches:
            entries.setdefault(r['chart_id'], []).append(matches[r['item_id']])

    def lookup(job):
        # (kind, id) -> ids of the songs that can be streamed now
        kind, ids = job
        found = {}
        for x in am.get(f'/v1/catalog/{am.storefront}/{kind}', ids=','.join(ids))['data']:
            tracks = [x]
            if kind == 'albums':
                page = x['relationships']['tracks']
                tracks = page['data'] + (am.get_all(page['next']) if page.get('next') else [])
            found[kind, x['id']] = [t['id'] for t in tracks if t['type'] == 'songs' and t['attributes'].get('playParams')]
        return found

    jobs = []
    for kind, size in BATCH.items():
        ids = sorted({i for p in playlists for k, i in entries[int(p['chart_id'])] if k == kind})
        jobs += [(kind, ids[n:n + size]) for n in range(0, len(ids), size)]
    songs = {}
    with ThreadPoolExecutor(WORKERS) as pool:
        for found in pool.map(lookup, jobs):
            songs.update(found)

    os.makedirs(OUT, exist_ok=True)
    for year in sorted({p['year'] for p in playlists}):
        lists = [{'name': p['name'], 'songs': list(dict.fromkeys(s for e in entries[int(p['chart_id'])] for s in songs.get(e, [])))}
                 for p in playlists if p['year'] == year]
        with open(os.path.join(OUT, f'{year}.json'), 'w') as f:
            json.dump(lists, f, separators=(',', ':'))
        print(f'{year}: {len(lists)} playlists, {sum(len(p["songs"]) for p in lists)} songs')


if __name__ == '__main__':
    main()
