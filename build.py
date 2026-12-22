# Builds boomkat.db, boomkat.db.csv and csv/raw/ from the pages saved in html/.
# Usage: python build.py [output folder]

import os
import re
import sys
import sqlite3
import urllib.parse

import pandas as pd

from parsing import HTML_FOLDER, INDEX_URL, html_file, parse_index, parse_chart, name_key


def norm(text):
    return ' '.join(text.casefold().split()) if text is not None else ''


def read_pages():
    # one row per chart item of all saved years

    saved = set(os.listdir(HTML_FOLDER))
    years = sorted(int(y) for y in re.findall(r'charts-(\d{4})___\.html', ' '.join(saved)))

    charts, rows, missing = [], [], []

    for year in years:

        with open(html_file(INDEX_URL.format(year=year))) as f:
            index = parse_index(f.read(), year)

        for chart in index:

            chart['year'] = year
            chart['type'] = 'eoy'
            chart['url'] = urllib.parse.urljoin('https://boomkat.com/', chart['url'])

            if os.path.basename(html_file(chart['url'])) not in saved:
                missing.append(chart['url'])
                continue

            with open(html_file(chart['url'])) as f:
                items = parse_chart(f.read())

            charts.append(chart)

            for item in items:
                item['chart_id'] = chart['chart_id']
                rows.append(item)

        print(f'{year}: {sum(c["year"] == year for c in charts)} charts')

    if missing:
        print(f'WARNING: {len(missing)} charts are linked on an index page but not saved in {HTML_FOLDER}')
        for url in missing:
            print(f'\t{url}')

    return pd.DataFrame(charts), pd.DataFrame(rows)


def assign_item_ids(rows):
    # Items with a shop link are the same item when the shop id matches.
    # Items without one are the same item when artist and release text match.

    shop_slugs = rows.dropna(subset=['shop_item_id']).drop_duplicates('shop_item_id')
    old_ids = set(shop_slugs.shop_item_id[shop_slugs.shop_item_id == shop_slugs.shop_slug])
    old_artist = {i: norm(a) for i, a in zip(shop_slugs.shop_item_id, shop_slugs.artist) if i in old_ids}

    def key(row):
        if pd.isna(row.shop_item_id):
            return ('text', norm(row.artist), norm(row.release))
        # the shop changed its ids in 2026: a release code continues an older
        # product when the title part of the link and the artist are the same
        if row.shop_item_id != row.shop_slug and old_artist.get(row.shop_slug) == norm(row.artist):
            return ('shop', row.shop_slug)
        return ('shop', row.shop_item_id)

    keys = [key(row) for row in rows.itertuples()]
    ids = {}
    for k in keys:
        ids.setdefault(k, len(ids) + 1)

    rows['item_id'] = [ids[k] for k in keys]

    return rows


def write(charts, rows, out):

    os.makedirs(out, exist_ok=True)

    # item attributes come from the most recent chart that shows them
    item_columns = ['shop_item_id', 'artist', 'release', 'label', 'genre', 'title_full', 'description', 'boomkat_url', 'img_url']
    items = rows.groupby('item_id')[item_columns].last().reset_index().rename(columns={'item_id': 'id'})
    items = items.astype(object).where(items.notna(), None)

    # one curator per name as shown on Boomkat
    curators = charts[['curator']].drop_duplicates().rename(columns={'curator': 'name'})
    curators.insert(0, 'id', range(1, len(curators) + 1))
    curators['name_key'] = curators.name.map(name_key)
    charts = charts.merge(curators.rename(columns={'id': 'curator_id', 'name': 'curator'})[['curator_id', 'curator']], on='curator')

    chart_items = rows[['chart_id', 'item_id', 'position', 'rank', 'curator_comment']].copy()
    chart_items.insert(0, 'id', range(1, len(chart_items) + 1))
    chart_items['rank'] = chart_items['rank'].astype('Int64')

    # database
    db = os.path.join(out, 'boomkat.db')
    if os.path.exists(db):
        os.remove(db)

    con = sqlite3.connect(db)
    con.execute('PRAGMA foreign_keys = ON')
    con.executescript("""
        CREATE TABLE curators (
            id INTEGER PRIMARY KEY,
            name TEXT,
            name_key TEXT
        );
        CREATE TABLE charts (
            id INTEGER PRIMARY KEY,
            curator_id INTEGER REFERENCES curators(id),
            year INTEGER,
            type TEXT,
            url TEXT
        );
        CREATE TABLE items (
            id INTEGER PRIMARY KEY,
            shop_item_id TEXT UNIQUE,
            artist TEXT,
            release TEXT,
            label TEXT,
            genre TEXT,
            title_full TEXT,
            description TEXT,
            boomkat_url TEXT,
            img_url TEXT
        );
        CREATE TABLE chart_items (
            id INTEGER PRIMARY KEY,
            chart_id INTEGER REFERENCES charts(id),
            item_id INTEGER REFERENCES items(id),
            position INTEGER,
            rank INTEGER,
            curator_comment TEXT
        );
        """)

    curators.to_sql('curators', con, if_exists='append', index=False)
    charts.rename(columns={'chart_id': 'id'})[['id', 'curator_id', 'year', 'type', 'url']].to_sql('charts', con, if_exists='append', index=False)
    items.to_sql('items', con, if_exists='append', index=False)
    chart_items.to_sql('chart_items', con, if_exists='append', index=False)
    con.commit()

    assert con.execute('PRAGMA foreign_key_check').fetchall() == []

    # joined dump
    pd.read_sql("""
        SELECT curators.name, charts.year, charts.type, charts.url,
               chart_items.position, chart_items.rank,
               items.artist, items.release, items.label, items.genre, items.title_full, items.description,
               chart_items.curator_comment, items.id AS item_id, items.shop_item_id
        FROM chart_items
        JOIN charts ON charts.id = chart_items.chart_id
        JOIN curators ON curators.id = charts.curator_id
        JOIN items ON items.id = chart_items.item_id
        ORDER BY chart_items.id
        """, con).astype({'rank': 'Int64'}).to_csv(os.path.join(out, 'boomkat.db.csv'), index=False)

    con.close()

    # one file per chart
    raw = rows.merge(charts.rename(columns={'curator': 'chart_curator', 'year': 'chart_year', 'url': 'chart_url'})[['chart_id', 'chart_curator', 'chart_year', 'chart_url']], on='chart_id')
    raw['rank'] = raw['rank'].astype('Int64')
    raw = raw[['item_id', 'shop_item_id', 'position', 'rank', 'artist', 'release', 'title_full', 'label', 'genre', 'description',
               'curator_comment', 'boomkat_url', 'img_url', 'chart_id', 'chart_curator', 'chart_year', 'chart_url']]

    written = set()

    for (year, curator), chart in raw.groupby(['chart_year', 'chart_curator'], sort=False):

        folder = os.path.join(out, 'csv', 'raw', str(year))
        os.makedirs(folder, exist_ok=True)

        path = os.path.join(folder, curator.lower().replace(' ', '_').replace('/', '___') + '.csv')
        if path in written or chart.chart_id.nunique() > 1:
            raise ValueError(f'two charts would be written to {path}')

        chart.to_csv(path, index=False)
        written.add(path)

    # remove files of earlier builds that no chart was written to
    for year in raw.chart_year.unique():
        folder = os.path.join(out, 'csv', 'raw', str(year))
        for name in os.listdir(folder):
            if name.endswith('.csv') and os.path.join(folder, name) not in written:
                os.remove(os.path.join(folder, name))
                print(f'removed leftover file {os.path.join(folder, name)}')

    print(f'{len(curators)} curators, {len(charts)} charts, {len(items)} items, {len(chart_items)} chart items')


if __name__ == '__main__':

    out = sys.argv[1] if len(sys.argv) > 1 else '.'

    charts, rows = read_pages()
    rows = assign_item_ids(rows)
    write(charts, rows, out)
