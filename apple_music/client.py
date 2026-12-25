# Small Apple Music API client: catalog search, library folders and playlists.

import os
import time
from pathlib import Path

import httpx
import jwt

from matching import normalize

API = 'https://api.music.apple.com'
LANGUAGE = 'en-GB'  # English catalog names, e.g. "Various Artists"
ADD_BATCH = 500  # songs per add request
ATTEMPTS = 7  # waits 1, 2, 4, ... seconds between attempts
RETRY_STATUS = {429, 500, 502, 503, 504}


def developer_token(valid=12 * 3600, **claims):
    # signed token for the Apple Music API, valid for this many seconds
    now = int(time.time())
    key = Path(os.environ['APPLE_PRIVATE_KEY_PATH']).expanduser().read_text()
    return jwt.encode({'iss': os.environ['APPLE_TEAM_ID'], 'iat': now, 'exp': now + valid, **claims},
                      key, algorithm='ES256', headers={'kid': os.environ['APPLE_KEY_ID']})


def song_key(song):
    # artist, title and album, the same for a catalog song and its copy in the library
    return tuple(normalize(song['attributes'].get(k) or '') for k in ('artistName', 'name', 'albumName'))


class AppleMusic:

    def __init__(self):
        self.http = httpx.Client(base_url=API, timeout=30, headers={
            'Authorization': f'Bearer {developer_token()}',
            'Music-User-Token': os.environ['APPLE_MUSIC_USER_TOKEN'],
        })
        self.folders = {}
        self.listings = {}
        self.storefront = self.get('/v1/me/storefront')['data'][0]['id']

    def request(self, method, path, retry, **kwargs):
        for attempt in range(ATTEMPTS):
            try:
                r = self.http.request(method, path, **kwargs)
            except httpx.TransportError:
                # dropped connection or timeout: only lookups are safe to repeat
                if method != 'GET' or attempt == ATTEMPTS - 1:
                    raise
                time.sleep(2 ** attempt)
                continue
            if r.status_code not in retry or attempt == ATTEMPTS - 1:
                break
            time.sleep(2 ** attempt)
        r.raise_for_status()
        return r

    def get(self, path, **params):
        return self.request('GET', path, RETRY_STATUS, params=params or None).json()

    def post(self, path, body):
        # retried on rate limits only: after a server error the change may already be made
        r = self.request('POST', path, {429}, json=body)
        return r.json() if r.content else {}

    def get_all(self, path):
        # all pages of a list, [] for an empty one (404)
        try:
            page = self.get(path, limit=100)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return []
            raise
        items = page.get('data', [])
        while page.get('next'):
            page = self.get(page['next'])
            items += page.get('data', [])
        return items

    # catalog

    def search(self, term):
        # albums and songs for a search term
        results = self.get(f'/v1/catalog/{self.storefront}/search', term=term, types='albums,songs', limit=25, l=LANGUAGE)['results']
        return results.get('albums', {}).get('data', []), results.get('songs', {}).get('data', [])

    def songs(self, kind, id):
        # songs of an album, or a single song, that can be streamed now
        # (tracks that are not out yet have no playParams)
        path = f'/v1/catalog/{self.storefront}/{kind}/{id}'
        tracks = self.get_all(f'{path}/tracks') if kind == 'albums' else self.get(path)['data']
        return [t for t in tracks if t['type'] == 'songs' and t['attributes'].get('playParams')]

    # library

    def folder(self, *path):
        # id of the library folder at path, created if needed
        # (remembered during a run, because Apple lists new folders with a delay)
        if path in self.folders:
            return self.folders[path]
        parent = 'p.playlistsroot'
        for name in path:
            children = self.get_all(f'/v1/me/library/playlist-folders/{parent}/children')
            found = [c for c in children if c['type'] == 'library-playlist-folders' and c['attributes'].get('name') == name]
            if found:
                parent = found[0]['id']
                continue
            body = {'attributes': {'name': name}}
            if parent != 'p.playlistsroot':
                body['relationships'] = {'parent': {'data': [{'id': parent, 'type': 'library-playlist-folders'}]}}
            parent = self.post('/v1/me/library/playlist-folders', body)['data'][0]['id']
        self.folders[path] = parent
        return parent

    def playlists_in(self, folder_id):
        # name -> id of the playlists in a folder, as listed when first asked
        if folder_id not in self.listings:
            children = self.get_all(f'/v1/me/library/playlist-folders/{folder_id}/children')
            self.listings[folder_id] = {c['attributes']['name']: c['id'] for c in children if c['type'] == 'library-playlists'}
        return self.listings[folder_id]

    def create_playlist(self, name, description, folder_id):
        # public playlist: shown on the Apple Music profile and in search
        return self.post('/v1/me/library/playlists', {
            'attributes': {'name': name, 'description': description, 'isPublic': True},
            'relationships': {'parent': {'data': [{'id': folder_id, 'type': 'library-playlist-folders'}]}},
        })['data'][0]['id']

    def playlist(self, playlist_id):
        return self.get(f'/v1/me/library/playlists/{playlist_id}')['data'][0]['attributes']

    def playlist_songs(self, playlist_id):
        # songs in a library playlist, in order
        return self.get_all(f'/v1/me/library/playlists/{playlist_id}/tracks')

    def add_songs(self, playlist_id, song_ids):
        # appends to the end of the playlist, in order
        for i in range(0, len(song_ids), ADD_BATCH):
            self.post(f'/v1/me/library/playlists/{playlist_id}/tracks',
                      {'data': [{'id': s, 'type': 'songs'} for s in song_ids[i:i + ADD_BATCH]]})
