# Finds the Apple Music album or song for a Boomkat chart entry.

import re
import unicodedata
from difflib import SequenceMatcher

VARIOUS = {'various', 'various artists', 'various arists', 'va', 'v a'}
SUFFIX = re.compile(r'\s*(-\s*(single|ep|lp)|[(\[](single|ep|lp)[)\]]|\s(ep|lp))\s*$', re.I)
FEAT = re.compile(r'\s*[(\[]\s*(feat|ft|featuring)\b[^()\[\]]*[)\]]|\s+(feat|ft|featuring)\b\.?\s[^(\[]*', re.I)
SEPARATORS = re.compile(r'\s*(?:,|&|/|\+|\b(?:x|and|with|feat|ft|featuring|vs|meets)\b\.?)\s*', re.I)
URL = re.compile(r'\s*[-–(]?\s*(https?://|www\.)\S+', re.I)
BRACKETS = re.compile(r'\s*[(\[{][^()\[\]{}]*[)\]}]\s*$')
EDITION = re.compile(r'\b(deluxe|expanded|remastered|anniversary|special|limited|bonus)\s+(version|edition)\b', re.I)
JOINERS = {'and', 'x', 'with', 'feat', 'ft', 'featuring', 'vs', 'meets', 'the'}
# words that make it a different release or recording
VERSION_WORDS = {'remix', 'remixes', 'remixed', 'rmx', 'edit', 'edits', 'mix', 'live', 'dub', 'dubs', 'version', 'versions',
                 'instrumental', 'instrumentals', 'variations', 'variation', 'acoustic', 'demo', 'demos', 'rework', 'reworks',
                 'vip', 'part', 'pt', 'vol', 'volume', 'session', 'sessions', 'extended', 'karaoke', 'tribute', 'mixed', 'reworked', 'revisited', 'excerpt', 'outtakes'}

ROMAN = {'ii', 'iii', 'iv', 'v', 'vi', 'vii', 'viii', 'ix', 'x'}


def normalize(text):
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in text if not unicodedata.combining(c))
    text = SUFFIX.sub('', text.lower()).replace('&', ' and ')
    return ' '.join(re.sub(r'[^\w\s]', ' ', text).split())


def core(title):
    # title without links, guests and trailing brackets such as (Label) or (Deluxe Version)
    title = FEAT.sub('', URL.sub('', title))
    while BRACKETS.search(title) and BRACKETS.sub('', title).strip():
        title = BRACKETS.sub('', title)
    return SUFFIX.sub('', title).strip()


def variants(title):
    # brackets that name a specific version, e.g. (Moritz Mix)
    texts = {normalize(b) for b in re.findall(r'[(\[{]([^()\[\]{}]*)[)\]}]', EDITION.sub('', FEAT.sub('', title)))}
    return {t for t in texts if ' ' in t and VERSION_WORDS & set(t.split())}


def version(title):
    # version words and numbers, which have to be the same in both titles for an inexact match
    words = normalize(EDITION.sub('', FEAT.sub('', URL.sub('', title)))).split()
    last = normalize(core(title)).split()[-1:]
    return {'vol' if w == 'volume' else w for w in words if w in VERSION_WORDS} | set(re.findall(r'\d+', core(title))) | ROMAN & set(last)


def names(artist):
    return set(normalize(artist).split()) - JOINERS


def people(artist):
    # the single artists of a credit such as "A, B & C"
    return {normalize(p) for p in SEPARATORS.split(artist)} - {''}


def label_key(label):
    return normalize(label or '').replace(' records', '').replace(' recordings', '')


def artist_grade(artist, label, attributes):
    # 2: same names, 1: partly the same, 0: different
    apple, apple_label = attributes['artistName'], label_key(attributes.get('recordLabel'))
    if normalize(artist) in VARIOUS:
        return 2 if normalize(apple) in VARIOUS else 0
    a, b = names(artist), names(apple)
    if a and a == b or normalize(artist) == normalize(apple) != '':
        return 2
    # partly: a shared artist, names within each other (one word only on the same label), or Apple's label as artist
    if people(artist) & people(apple) or label_key(artist) == apple_label != '':
        return 1
    if (a <= b or b <= a) and (len(a & b) > 1 or a & b and label_key(label) == apple_label != ''):
        return 1
    return 0


def similar(a, b, threshold):
    return SequenceMatcher(None, a, b).ratio() >= threshold


def grade(artist, title, label, candidate):
    # how well an Apple Music album or song fits:
    # exact   same title, same artist names
    # artist  same title, artist names only partly the same
    # title   same title apart from brackets, guests and links
    # fuzzy   small spelling differences
    a = candidate['attributes']
    who = artist_grade(artist, label, a)
    if who and normalize(a['name']) == normalize(title) != '':
        return 'exact' if who == 2 else 'artist'
    if version(a['name']) != version(title) or variants(a['name']) != variants(title):
        return None
    x, y = normalize(core(title)), normalize(core(a['name']))
    if who and x == y != '':
        return 'title'
    if len(x) > 5 and similar(x, y, 0.9) and (who or similar(normalize(artist), normalize(a['artistName']), 0.85)):
        return 'fuzzy'
    return None


def find(am, artist, title, label):
    # best (grade, album or song), (None, None) if nothing fits
    if not artist or not title:
        return None, None

    def best(candidates, grades):
        # full releases before singles of the same name
        candidates = sorted(candidates, key=lambda c: c['attributes']['name'].endswith('- Single'))
        for wanted in grades:
            for candidate in candidates:
                if grade(artist, title, label, candidate) == wanted:
                    return wanted, candidate

    good = ('exact', 'artist', 'title')
    terms = [core(title) if normalize(artist) in VARIOUS else f'{artist} {core(title)}', core(title)]
    albums, songs = [], []
    for term in filter(None, dict.fromkeys(terms)):  # a title can be just a link
        more_albums, more_songs = am.search(term[:200])
        albums += more_albums
        songs += more_songs
        if found := best(albums, good):
            return found
    return best(songs, good) or best(albums, ('fuzzy',)) or best(songs, ('fuzzy',)) or (None, None)
