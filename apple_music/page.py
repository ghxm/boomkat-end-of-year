# Writes the web page docs/index.html with a link to every playlist in playlists.csv.
# Usage: python apple_music/page.py

import csv
import os
from html import escape
from itertools import groupby

HERE = os.path.dirname(os.path.abspath(__file__))
PLAYLISTS = os.path.join(HERE, 'playlists.csv')
PAGE = os.path.join(HERE, '..', 'docs', 'index.html')

HTML = '''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Boomkat End of Year Charts on Apple Music</title>
  <meta name="description" content="Apple Music playlists of the Boomkat End of Year Charts, one per chart.">
  <style>
    :root {{ --bg: #fff; --fg: #1d1d1f; --muted: #6e6e73; --link: #0a5ccc; --line: #e5e5ea; }}
    @media (prefers-color-scheme: dark) {{
      :root {{ --bg: #111; --fg: #f5f5f7; --muted: #a1a1a6; --link: #6cb0ff; --line: #2c2c2e; }}
    }}
    body {{ background: var(--bg); color: var(--fg); font: 17px/1.5 system-ui, -apple-system, sans-serif; margin: 0; }}
    main {{ max-width: 34rem; margin: 0 auto; padding: 3rem 1rem; }}
    h1 {{ font-size: 1.6rem; line-height: 1.25; margin: 0 0 0.5rem; }}
    h2 {{ font-size: 1.2rem; margin: 2rem 0 0.5rem; }}
    p {{ margin: 0 0 1rem; }}
    a {{ color: var(--link); text-decoration: none; }}
    a:hover .name, p a:hover {{ text-decoration: underline; }}
    ul {{ list-style: none; padding: 0; margin: 0 0 2rem; }}
    li {{ border-top: 1px solid var(--line); }}
    li:last-child {{ border-bottom: 1px solid var(--line); }}
    li a {{ display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; padding: 0.6rem 0; }}
    .name {{ min-width: 0; overflow-wrap: anywhere; }}
    .found {{ color: var(--muted); font-size: 0.9rem; white-space: nowrap; font-variant-numeric: tabular-nums; }}
    footer {{ color: var(--muted); font-size: 0.9rem; }}
  </style>
</head>
<body>
  <main>
    <h1>Boomkat End of Year Charts on Apple Music</h1>
    <p>Apple Music playlists of the End of Year Charts on <a href="https://boomkat.com">boomkat.com</a>, one per chart. The numbers show how many entries of a chart were found on Apple Music. What you can play may differ by country.</p>
{years}
    <footer>
      <p>Not affiliated with Boomkat.</p>
    </footer>
  </main>
</body>
</html>
'''

YEAR = '''    <h2>{year}</h2>
    <ul>
{items}
    </ul>'''

ITEM = '      <li><a href="{url}"><span class="name">{curator}</span> <span class="found">{found} of {entries} found</span></a></li>'


def main():

    with open(PLAYLISTS, newline='') as f:
        rows = [r for r in csv.DictReader(f) if r['url']]

    # newest year first, charts in the order of the Boomkat page
    rows.sort(key=lambda r: (-int(r['year']), int(r['chart_id'])))

    years = [YEAR.format(year=year, items='\n'.join(ITEM.format(**{k: escape(v) for k, v in r.items()}) for r in group))
             for year, group in groupby(rows, key=lambda r: r['year'])]

    os.makedirs(os.path.dirname(PAGE), exist_ok=True)
    with open(PAGE, 'w') as f:
        f.write(HTML.format(years='\n'.join(years)))

    print(f'{len(rows)} playlists written to {os.path.relpath(PAGE)}')


if __name__ == '__main__':
    main()
