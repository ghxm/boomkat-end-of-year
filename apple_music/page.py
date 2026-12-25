# Writes the web page docs/index.html with a link to every playlist in playlists.csv.
# Usage: python apple_music/page.py

import csv
import os
import re
import unicodedata
from html import escape
from itertools import groupby

HERE = os.path.dirname(os.path.abspath(__file__))
PLAYLISTS = os.path.join(HERE, 'playlists.csv')
PAGE = os.path.join(HERE, '..', 'docs', 'index.html')

# Boomkat's own charts, listed before the A to Z of the curators
HOUSE = re.compile(r'Boomkat |(Albums Of The Year|Discoveries|Reissues & Archival)$')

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
    html {{ scroll-padding-top: 9rem; }}
    header, main, footer, .bar {{ max-width: 34rem; margin: 0 auto; padding: 0 1rem; }}
    header {{ padding-top: 3rem; }}
    footer {{ padding-bottom: 3rem; }}
    [hidden] {{ display: none !important; }}
    nav {{ position: sticky; top: 0; z-index: 1; background: var(--bg); border-bottom: 1px solid var(--line); }}
    .bar {{ padding-top: 0.6rem; padding-bottom: 0.3rem; }}
    .search {{ display: flex; gap: 0.5rem; }}
    .search a {{ flex: none; width: 2.4rem; display: grid; place-items: center; border: 1px solid var(--muted); border-radius: 0.5rem; }}
    .bar input {{ flex: 1; min-width: 0; box-sizing: border-box; font: inherit; color: inherit; background: var(--bg); border: 1px solid var(--muted); border-radius: 0.5rem; padding: 0.35rem 0.7rem; }}
    .row {{ position: relative; display: flex; justify-content: space-between; overflow-x: auto; scrollbar-width: none; }}
    .row::-webkit-scrollbar {{ display: none; }}
    .row a {{ flex: none; min-width: 1.1rem; padding: 0.45rem 0.35rem; text-align: center; font-variant-numeric: tabular-nums; }}
    .letters {{ font-size: 0.9rem; }}
    .letters a {{ min-width: 1rem; padding-left: 0.1rem; padding-right: 0.1rem; }}
    .row a[aria-current] {{ color: var(--fg); font-weight: 600; }}
    .row a:not([href]) {{ color: var(--muted); opacity: 0.45; }}
    @media (max-width: 34rem) {{ .letters {{ display: grid; grid-template-columns: repeat(14, 1fr); }} .letters a {{ min-width: 0; padding: 0.3rem 0; }} }}
    h1 {{ font-size: 1.6rem; line-height: 1.25; margin: 0 0 0.5rem; }}
    h2 {{ font-size: 1.2rem; margin: 0; }}
    .year {{ display: flex; justify-content: space-between; align-items: center; margin: 2rem 0 0.5rem; }}
    button {{ font: inherit; font-size: 0.9rem; color: var(--link); background: none; border: 1px solid var(--muted); border-radius: 0.5rem; padding: 0.3rem 0.7rem; cursor: pointer; }}
    button:disabled {{ color: var(--muted); cursor: default; opacity: 0.6; }}
    dialog {{ color: inherit; background: var(--bg); border: 1px solid var(--muted); border-radius: 0.75rem; box-sizing: border-box; width: min(26rem, calc(100% - 2rem)); padding: 1.25rem; }}
    dialog::backdrop {{ background: rgb(0 0 0 / 0.5); }}
    dialog p {{ margin: 0.5rem 0 1rem; min-height: 4.5rem; }}
    p {{ margin: 0 0 1rem; }}
    a {{ color: var(--link); text-decoration: none; }}
    a:hover .name {{ text-decoration: underline; }}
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
  <header>
    <h1>Boomkat End of Year Charts on Apple Music</h1>
  </header>
  <nav>
    <div class="bar">
      <div class="search">
        <input type="search" placeholder="Search names" aria-label="Search names" autocomplete="off" spellcheck="false">
        <a href="#" aria-label="Back to top" title="Back to top">&uarr;</a>
      </div>
      <div class="row years">{year_links}</div>
      <div class="row letters">{letter_links}</div>
    </div>
  </nav>
  <main>
{years}
    <p class="none" hidden>No charts found.</p>
  </main>
  <footer>
    <p>Not affiliated with Boomkat.</p>
  </footer>
  <dialog>
    <h2></h2>
    <p role="status"></p>
    <button class="start">Continue</button>
    <button class="close">Cancel</button>
  </dialog>
  <script>
{script}
  </script>
  <script type="module" src="import.js"></script>
</body>
</html>
'''

YEAR = '''    <section id="{year}">
    <div class="year"><h2>{year}</h2><button data-year="{year}">Add all to Apple Music</button></div>
    <ul>
{items}
    </ul>
    </section>'''

ITEM = '      <li{id}><a href="{url}"><span class="name">{curator}</span> <span class="found">{found} of {entries} found</span></a></li>'

SCRIPT = '''
const nav = document.querySelector('nav')
const input = nav.querySelector('input')
const years = [...nav.querySelectorAll('.years a')]
const letters = [...nav.querySelectorAll('.letters a')]
const sections = [...document.querySelectorAll('section')]
const simple = text => text.normalize('NFKD').replace(/[\\u0300-\\u036f]/g, '').replace(/\u2019/g, "'").toLowerCase()
const items = [...document.querySelectorAll('li')].map(li => [li, simple(li.querySelector('.name').textContent)])
let current

// marks the year on screen and points the letters to it
function update() {
  const shown = sections.filter(s => !s.hidden)
  const line = nav.getBoundingClientRect().bottom + 40
  const section = shown.filter(s => s.getBoundingClientRect().top <= line).pop() || shown[0]
  if (!section || section === current) return
  current = section
  for (const a of years) {
    if (a.textContent !== section.id) { a.removeAttribute('aria-current'); continue }
    a.setAttribute('aria-current', 'true')
    a.parentNode.scrollLeft = a.offsetLeft - (a.parentNode.clientWidth - a.offsetWidth) / 2
  }
  for (const a of letters) {
    const id = section.id + '-' + a.dataset.letter
    if (document.getElementById(id)) a.href = '#' + id
    else a.removeAttribute('href')
  }
}

// keeps the names that contain every word of the search, in all years
function search() {
  const words = simple(input.value).split(/\\s+/).filter(Boolean)
  for (const [li, name] of items) li.hidden = !words.every(w => name.includes(w))
  for (const s of sections) s.hidden = !s.querySelector('li:not([hidden])')
  for (const a of years) {
    if (document.getElementById(a.textContent).hidden) a.removeAttribute('href')
    else a.href = '#' + a.textContent
  }
  nav.querySelector('.letters').hidden = words.length > 0
  for (const b of document.querySelectorAll('button[data-year]')) b.hidden = words.length > 0
  document.querySelector('.none').hidden = sections.some(s => !s.hidden)
  if (nav.getBoundingClientRect().top <= 0) scrollTo(0, document.querySelector('main').offsetTop - nav.offsetHeight)
  resize()
}

function resize() {
  document.documentElement.style.scrollPaddingTop = nav.offsetHeight + 'px'
  current = null
  update()
}

input.addEventListener('input', search)
addEventListener('scroll', update, {passive: true})
nav.addEventListener('click', () => setTimeout(update))  // after the jump
addEventListener('resize', resize)
search()
'''.strip()


def sort_key(name):
    # lower case without accents, starting at the first letter or digit
    name = ''.join(c for c in unicodedata.normalize('NFKD', name) if not unicodedata.combining(c))
    return re.sub(r'^[\W_]+', '', name).lower()


def letter(name):
    first = sort_key(name)[:1]
    return first if 'a' <= first <= 'z' else '0'


def items(rows):
    # the list of one year, the first name of each letter gets an id to jump to
    seen = set()
    for r in rows:
        x = letter(r['curator'])
        jump = not HOUSE.match(r['curator']) and x not in seen
        if jump:
            seen.add(x)
        yield ITEM.format(id=f' id="{r["year"]}-{x}"' if jump else '', **{k: escape(v) for k, v in r.items()})


def main():

    with open(PLAYLISTS, newline='') as f:
        rows = [r for r in csv.DictReader(f) if r['url']]

    # newest year first, Boomkat's own charts, then curators from A to Z
    rows.sort(key=lambda r: (-int(r['year']), not HOUSE.match(r['curator']), sort_key(r['curator'])))

    years = {year: YEAR.format(year=year, items='\n'.join(items(group)))
             for year, group in groupby(rows, key=lambda r: r['year'])}
    letters = '0abcdefghijklmnopqrstuvwxyz'

    os.makedirs(os.path.dirname(PAGE), exist_ok=True)
    with open(PAGE, 'w') as f:
        f.write(HTML.format(
            years='\n'.join(years.values()),
            year_links=''.join(f'<a href="#{y}">{y}</a>' for y in years),
            letter_links=''.join(f'<a data-letter="{x}">{"#" if x == "0" else x.upper()}</a>' for x in letters),
            script=SCRIPT))

    print(f'{len(rows)} playlists written to {os.path.relpath(PAGE)}')


if __name__ == '__main__':
    main()
