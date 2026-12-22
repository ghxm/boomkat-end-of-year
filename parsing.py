import re

from bs4 import BeautifulSoup

HTML_FOLDER = 'html/'
INDEX_URL = 'https://boomkat.com/charts/boomkat-end-of-year-charts-{year}/'


def html_file(url):
    # where the page of a url is saved
    return f'{HTML_FOLDER}{url.replace("/", "___")}.html'


def clean(text):
    # collapse whitespace, None for empty text
    if text is None:
        return None
    text = ' '.join(text.split())
    return text or None


def name_key(name):
    # lowercase name without spaces, hyphens, dots and parentheses
    return name.lower().replace(' ', '_').replace('-', '_').replace('.', '_').replace('(', '').replace(')', '')


def title_full(artist, release, label):
    title = ' — '.join(p for p in [artist, release] if p is not None) or None
    if title is not None and label is not None:
        title = f'{title} ({label})'
    return title


def parse_index(html, year):
    # charts linked on the index page of a year, in page order

    bs = BeautifulSoup(html, 'lxml')
    charts = []

    # layout from 2026 on: charts are linked by name and have no numeric id
    links = bs.find_all('a', href=re.compile(f'charts-{year}/entries/'))

    if links:
        for i, link in enumerate(links, start=1):
            img = link.find('img')
            charts.append({
                # own chart id: year followed by the position on the index page
                'chart_id': year * 1000 + i,
                'curator': clean(link.get('aria-label') or link.get_text()),
                'url': link.get('href'),
                'img_url': img.get('src') if img is not None else None,
            })
        return charts

    # layout up to 2025: charts are linked by Boomkat's numeric id
    for link in bs.find_all('a', href=re.compile(f'{year}/[0-9]')):
        img = link.find()
        charts.append({
            'chart_id': int(link.get('href').split('/')[-1]),
            'curator': clean(img.get('alt').replace(str(year), '').replace(':', '')),
            'url': link.get('href'),
            'img_url': img.get('src'),
        })

    return charts


def parse_chart(html):
    # items of a chart page, in page order

    bs = BeautifulSoup(html, 'lxml')

    chart_list = bs.find(class_='chart-items')

    if chart_list is not None:
        items = [parse_item_2026(li) for li in chart_list.find_all('li', class_='chart-item')]
    else:
        items = [parse_item_2018(div) for div in bs.find_all('div', class_='chart-item')]

    for position, item in enumerate(items, start=1):
        item['position'] = position
        item['title_full'] = title_full(item['artist'], item['release'], item['label'])

    return items


def parse_item_2026(li):
    # layout from 2026 on

    def text(el):
        return clean(el.get_text()) if el is not None else None

    # artist and release are links for items in the shop and plain text otherwise
    title = li.find('h2') or li.select_one('.items-start.leading-tight')
    parts = [text(p) for p in title.find_all(['a', 'span'])]
    if len(parts) != 2:
        raise ValueError(f'expected artist and release, found {parts}')

    release_link = li.find('a', href=re.compile('/releases/'))
    boomkat_url = release_link.get('href') if release_link is not None else None

    description = None
    for p in li.find_all('p'):
        if p.find_parent(class_='chart-item__comment') is None:
            description = p.get_text().strip() or None
            break

    comment = li.find(class_='chart-item__comment')
    cover = li.find('img', class_='chart-item__cover')
    rank = text(li.find(class_='chart-item__rank'))

    return {
        # unranked lists show no rank
        'rank': int(rank) if rank is not None else None,
        'artist': parts[0],
        'release': parts[1],
        'label': text(li.find('a', href=re.compile('^/labels/'))),
        'genre': ', '.join(text(g) for g in li.find_all('a', href=re.compile('^/genres/'))) or None,
        'description': description,
        'curator_comment': comment.get_text('\n').strip() or None if comment is not None else None,
        # the release code in /artists/<artist>/releases/<code>/<title>
        'shop_item_id': boomkat_url.strip('/').split('/')[-2] if boomkat_url is not None else None,
        'shop_slug': boomkat_url.strip('/').split('/')[-1] if boomkat_url is not None else None,
        'boomkat_url': boomkat_url,
        'img_url': cover.get('src') if cover is not None else None,
    }


def parse_item_2018(div):
    # layout from 2018 to 2025

    def text(class_):
        el = div.find(class_=class_)
        return clean(el.get_text()) if el is not None else None

    link = div.find(class_='chart-item-title').find('a')
    boomkat_url = link.get('href') if link is not None else None

    review = div.find(class_='chart-item-review')
    description = None
    if review is not None:
        # the saved pages hold the description cut off, followed by a "more" link
        for more in review.find_all('a', class_='more'):
            more.decompose()
        description = review.get_text().strip() or None

    img = div.find(class_='chart-item-image').find('img')

    return {
        'rank': int(text('chart-item-bauble')),
        'artist': text('release__artist'),
        'release': text('release__title'),
        'label': text('release__label'),
        'genre': None,
        'description': description,
        'curator_comment': None,
        # the product name in /products/<product>
        'shop_item_id': boomkat_url.split('/')[-1] if boomkat_url is not None else None,
        'shop_slug': boomkat_url.split('/')[-1] if boomkat_url is not None else None,
        'boomkat_url': boomkat_url,
        'img_url': img.get('src') if img is not None else None,
    }
