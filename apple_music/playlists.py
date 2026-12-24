# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx==0.28.1", "pyjwt[crypto]==2.15.1"]
# [tool.uv]
# exclude-newer = "2026-12-16T00:00:00Z"
# ///
# Builds one public Apple Music playlist per Boomkat chart from boomkat.db.
# Usage:
#   uv run --env-file <.env> apple_music/playlists.py match 2026          look up all entries of a year, writes matches.csv
#   uv run --env-file <.env> apple_music/playlists.py build 2026001 ...   create or complete the playlists of these charts

import csv
import os
import re
import sqlite3
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from client import AppleMusic, song_key
from matching import find

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, '..', 'boomkat.db')
MATCHES = os.path.join(HERE, 'matches.csv')
PLAYLISTS = os.path.join(HERE, 'playlists.csv')
FOLDER = ('boomkat', 'end-of-year')
WORKERS = 8  # lookups at the same time
CHARTS = 4  # playlists built at the same time

MATCH_COLUMNS = ['item_id', 'artist', 'release', 'label', 'boomkat_url', 'match', 'apple_type', 'apple_id',
                 'apple_artist', 'apple_name', 'apple_label', 'apple_date', 'apple_url']
PLAYLIST_COLUMNS = ['chart_id', 'year', 'curator', 'entries', 'found', 'tracks', 'name', 'library_id', 'url']


def query(sql, *args):
    con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    return con.execute(sql, args).fetchall()


def read(path):
    if not os.path.exists(path):
        return []
    with open(path, newline='') as f:
        return list(csv.DictReader(f))


def write(path, columns, rows):
    with open(path + '.new', 'w', newline='') as f:
        writer = csv.DictWriter(f, columns)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(path + '.new', path)


def match(year):
    # items that are already in matches.csv keep their row, so corrections by hand stay (marked as manual)
    rows = read(MATCHES)
    done = {int(r['item_id']) for r in rows}
    items = [i for i in query("""
        SELECT DISTINCT items.id, artist, release, label, boomkat_url
        FROM chart_items JOIN charts ON charts.id = chart_id JOIN items ON items.id = item_id
        WHERE year = ? ORDER BY items.id""", year) if i['id'] not in done]

    am = AppleMusic()
    pool = ThreadPoolExecutor(WORKERS)
    results = pool.map(lambda i: find(am, i['artist'], i['release'], i['label']), items)
    for n, (item, (grade, found)) in enumerate(zip(items, results), start=1):
        a = found['attributes'] if found else {}
        rows.append({
            'item_id': item['id'], 'artist': item['artist'], 'release': item['release'], 'label': item['label'],
            'boomkat_url': item['boomkat_url'], 'match': grade or 'none',
            'apple_type': found['type'] if found else None, 'apple_id': found['id'] if found else None,
            'apple_artist': a.get('artistName'), 'apple_name': a.get('name'), 'apple_label': a.get('recordLabel'),
            'apple_date': a.get('releaseDate'), 'apple_url': a.get('url'),
        })
        if n % 100 == 0 or n == len(items):
            write(MATCHES, MATCH_COLUMNS, sorted(rows, key=lambda r: int(r['item_id'])))
            print(f'{n}/{len(items)}', flush=True)


def slug(text):
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', '-', text.lower().replace("'", '').replace('’', '')).strip('-')


def build(chart_ids):
    am = AppleMusic()
    pool = ThreadPoolExecutor(WORKERS)
    lock = Lock()
    matches = {int(r['item_id']): r for r in read(MATCHES)}
    playlists = {int(r['chart_id']): r for r in read(PLAYLISTS)}

    def save(row):
        with lock:
            playlists[int(row['chart_id'])] = row
            write(PLAYLISTS, PLAYLIST_COLUMNS, [playlists[c] for c in sorted(playlists)])

    def build_chart(chart_id):
        chart = query('SELECT year, name FROM charts JOIN curators ON curators.id = curator_id WHERE charts.id = ?', chart_id)[0]
        items = [r['item_id'] for r in query('SELECT item_id FROM chart_items WHERE chart_id = ? ORDER BY position', chart_id)]
        missing = [i for i in items if i not in matches]
        if missing:
            raise ValueError(f'chart {chart_id}: {len(missing)} entries are not in matches.csv, run match {chart["year"]} first')

        # songs in chart order, without repeats
        chosen = [matches[i] for i in items if matches[i]['apple_id']]
        tracks = list(pool.map(lambda m: am.songs(m['apple_type'], m['apple_id']), chosen))
        found = sum(bool(t) for t in tracks)
        songs = list({s['id']: s for t in tracks for s in t}.values())
        if not songs:
            print(f'{chart["name"]}: nothing found on Apple Music, no playlist')
            return

        row = playlists.get(chart_id, {'chart_id': chart_id})
        row.update(year=chart['year'], curator=chart['name'], entries=len(items), found=found, tracks=len(songs))
        if not row.get('library_id'):
            row['name'] = f'boomkat-{chart["year"]}-{slug(chart["name"])}'
            description = (f'{chart["name"]}, from the Boomkat End of Year Charts {chart["year"]}. '
                           'Entries that are not on Apple Music are missing.')
            with lock:  # so that a new folder is created only once
                folder = am.folder(*FOLDER, str(chart['year']))
                existing = am.playlists_in(folder)
            # a playlist from an interrupted run is used again
            row['library_id'] = existing.get(row['name']) or am.create_playlist(row['name'], description, folder)
            # saved right away, so a rerun after an error does not create the playlist twice
            save(row)

        # library copies can have another catalog id or none, so songs are also recognized by artist, title and album
        present = am.playlist_songs(row['library_id'])
        ids = {s['attributes'].get('playParams', {}).get('catalogId') for s in present}
        keys = {song_key(s) for s in present}
        new = [s['id'] for s in songs if s['id'] not in ids and song_key(s) not in keys]
        am.add_songs(row['library_id'], new)
        global_id = am.playlist(row['library_id']).get('playParams', {}).get('globalId')
        row['url'] = f'https://music.apple.com/playlist/{row["name"]}/{global_id}' if global_id else None
        save(row)
        print(f'{row["name"]}: {found} of {len(items)} entries, {len(songs)} tracks, {len(new)} added, {row["url"]}', flush=True)

    # several charts at the same time, an error in one does not stop the others
    with ThreadPoolExecutor(CHARTS) as charts:
        jobs = {c: charts.submit(build_chart, c) for c in chart_ids}
    failed = {c: j.exception() for c, j in jobs.items() if j.exception()}
    for chart_id, error in failed.items():
        print(f'chart {chart_id} FAILED: {error!r}')
    if failed:
        sys.exit(1)


if __name__ == '__main__':

    if len(sys.argv) == 3 and sys.argv[1] == 'match':
        match(int(sys.argv[2]))
    elif len(sys.argv) > 2 and sys.argv[1] == 'build':
        build([int(c) for c in sys.argv[2:]])
    else:
        sys.exit('usage: playlists.py match <year> | build <chart id> ...')
