// Import buttons of the page: copies the playlists of a year into folders of the visitor's Apple Music library.

const FOLDER = 'Boomkat End of Year'
const MUSICKIT = 'https://js-cdn.music.apple.com/musickit/v3/musickit.js'
const ATTEMPTS = 6 // waits 1, 2, 4, ... seconds between attempts
const AT_ONCE = 4 // playlists at the same time
const RETRY_WAIT = 30000 // new playlists show up in the library with a delay, a retry waits for them

const sleep = ms => new Promise(r => setTimeout(r, ms))
const chunks = (list, n) => Array.from({length: Math.ceil(list.length / n)}, (_, i) => list.slice(i * n, i * n + n))

// api(method, path, body) sends one request and returns the answer, {} if there is none
export function client(developerToken, userToken, fetchFn = (...args) => fetch(...args), wait = sleep) {
  return async (method, path, body) => {
    for (let attempt = 1; ; attempt++) {
      const last = attempt === ATTEMPTS
      let r
      try {
        r = await fetchFn('https://api.music.apple.com' + path, {
          method,
          body: body && JSON.stringify(body),
          headers: {
            Authorization: 'Bearer ' + developerToken,
            'Music-User-Token': userToken,
            ...(body && {'Content-Type': 'application/json'}),
          },
        })
      } catch (e) {
        // dropped connection: only lookups are safe to repeat
        if (method !== 'GET' || last) throw e
        await wait(1000 * 2 ** (attempt - 1))
        continue
      }
      if (!last && (r.status === 429 || (method === 'GET' && r.status >= 500))) {
        await wait(1000 * 2 ** (attempt - 1))
        continue
      }
      if (!r.ok && r.status !== 404) throw Object.assign(new Error(`Apple Music answered ${r.status}`), {status: r.status})
      const text = await r.text()
      return text && r.ok ? JSON.parse(text) : {}
    }
  }
}

// everything in a folder, all pages
async function children(api, folder) {
  const items = []
  for (let next = `/v1/me/library/playlist-folders/${folder}/children`; next;) {
    const page = await api('GET', next + (next.includes('?') ? '&' : '?') + 'limit=100')
    items.push(...page.data || [])
    next = page.next
  }
  return items
}

// id of the folder at path, created if needed
async function openFolder(api, path) {
  let parent = 'p.playlistsroot'
  for (const name of path) {
    const found = (await children(api, parent)).find(c => c.type === 'library-playlist-folders' && c.attributes?.name === name)
    if (found) {
      parent = found.id
      continue
    }
    const body = {attributes: {name}}
    if (parent !== 'p.playlistsroot') body.relationships = {parent: {data: [{id: parent, type: 'library-playlist-folders'}]}}
    parent = (await api('POST', '/v1/me/library/playlist-folders', body)).data[0].id
  }
  return parent
}

// playlists: [{name, songs: [id, ...]}], a second run continues where the first one stopped
export async function importPlaylists(api, path, playlists, progress = () => {}) {
  const storefront = (await api('GET', '/v1/me/storefront')).data[0].id
  const folder = await openFolder(api, path)
  const existing = new Map((await children(api, folder)).map(c => [c.attributes?.name, c.id]))
  const result = {present: 0, songs: 0, unavailable: 0, failed: []}
  let done = 0

  async function one({name, songs}) {
    // songs that exist in the visitor's country, in chart order
    const available = new Set()
    for (const ids of chunks(songs, 300)) {
      for (const s of (await api('GET', `/v1/catalog/${storefront}/songs?ids=${ids.join(',')}`)).data || []) available.add(s.id)
    }
    const wanted = songs.filter(id => available.has(id))
    result.unavailable += songs.length - wanted.length

    let id = existing.get(name)
    let have = 0
    if (id) {
      // from an earlier run: continue after its last song
      have = (await api('GET', `/v1/me/library/playlists/${id}/tracks?limit=1`)).meta?.total || 0
      if (have >= wanted.length) result.present++
    } else {
      id = (await api('POST', '/v1/me/library/playlists', {
        attributes: {name, isPublic: false},
        relationships: {parent: {data: [{id: folder, type: 'library-playlist-folders'}]}},
      })).data[0].id
    }
    for (const ids of chunks(wanted.slice(have), 500)) {
      await api('POST', `/v1/me/library/playlists/${id}/tracks`, {data: ids.map(id => ({id, type: 'songs'}))})
      result.songs += ids.length
    }
  }

  const queue = [...playlists]
  await Promise.all(Array.from({length: AT_ONCE}, async () => {
    for (let p; (p = queue.shift());) {
      try {
        await one(p)
      } catch (e) {
        console.error(p.name, e)
        result.failed.push(p.name)
      }
      progress(++done, playlists.length)
    }
  }))
  return result
}

// the window that opens from the buttons

const number = n => n.toLocaleString('en-US')

async function load(path) {
  const r = await fetch(path)
  if (!r.ok) throw new Error(`${path}: ${r.status}`)
  return r
}

function loadScript(src) {
  return new Promise((resolve, reject) => {
    document.head.append(Object.assign(document.createElement('script'), {src, onload: resolve, onerror: reject}))
  })
}

function setup(dialog) {
  const [title, status, start, close] = ['h2', 'p', '.start', '.close'].map(s => dialog.querySelector(s))
  const say = text => { status.textContent = text }
  let token, music
  let running = false
  let retryFrom = 0

  async function open(year) {
    title.textContent = `Add ${year} to Apple Music`
    start.hidden = false
    start.disabled = true
    close.textContent = 'Cancel'
    say('Loading…')
    dialog.showModal()
    try {
      // everything is loaded here, so that the sign-in window can open right on the next click
      const playlists = await (await load(`songs/${year}.json`)).json()
      token ??= (await (await load('token.txt')).text()).trim()
      if (!window.MusicKit) await loadScript(MUSICKIT)
      music ??= await MusicKit.configure({developerToken: token, app: {name: document.title, build: '1'}})
      const songs = playlists.reduce((n, p) => n + p.songs.length, 0)
      say(`Adds ${number(playlists.length)} playlists with ${number(songs)} songs to your library, in the folder ${FOLDER} / ${year}.`)
      start.onclick = () => run(year, playlists)
      start.disabled = false
    } catch (e) {
      console.error(e)
      say('This is not available right now.')
    }
  }

  async function run(year, playlists) {
    running = start.disabled = close.disabled = true
    try {
      say('Waiting for the Apple Music sign-in.')
      const user = await music.authorize()
      if (!user) throw new Error('no sign-in')
      if (retryFrom > Date.now()) {
        say('Checking what was already added. Keep this page open.')
        await sleep(retryFrom - Date.now())
      }
      say('Adding playlists. Keep this page open.')
      const r = await importPlaylists(client(token, user), [FOLDER, year], playlists,
        (n, all) => say(`${n} of ${all} playlists. Keep this page open.`))
      const text = [`Done, ${number(r.songs)} songs added.`]
      if (r.present) text.push(`${r.present} playlists were already there.`)
      if (r.unavailable) text.push(`${number(r.unavailable)} songs are not available in your country.`)
      if (r.failed.length) text.push(`${r.failed.length} playlists are not complete, continue to finish them.`)
      say(text.join(' '))
      start.hidden = !r.failed.length
      if (r.failed.length) retryFrom = Date.now() + RETRY_WAIT
    } catch (e) {
      console.error(e)
      retryFrom = Date.now() + RETRY_WAIT
      say(e.status === 403
        ? 'Apple Music refused access. This needs an active subscription.'
        : 'Stopped. Continue to pick up where it left off.')
    }
    running = start.disabled = close.disabled = false
    close.textContent = 'Close'
  }

  close.onclick = () => dialog.close()
  dialog.addEventListener('cancel', e => { if (running) e.preventDefault() })
  addEventListener('beforeunload', e => { if (running) e.preventDefault() })
  for (const b of document.querySelectorAll('button[data-year]')) b.onclick = () => open(b.dataset.year)
}

if (globalThis.document) setup(document.querySelector('dialog'))
