// The phone remote opens from the phone itself (Chris, 2026-12-02: "I want
// it to be as close to instant as possible").
//
// Every open used to fetch the page through Cloudflare and the Google gate:
// 150 to 850 ms before anything drew, while the Mini itself answers in 5 ms.
// This worker keeps the last copy of the page and of its script and style.
// An open draws that copy at once and fetches a new one behind it, for the
// next open. Only the remote's own pages and files: every other request goes
// past it untouched.
//
// - A copy drawn from here says so (data-cached on <body>), so remote.js
//   reads the TV again before it trusts the status baked into it.
// - The gate said "sign in again" (a redirect, 401 or 403): the copy is
//   dropped and the page reloads, so the sign-in shows as before.
// - A new version of the remote: the page reloads itself the next time the
//   phone hides it, so nobody sees it flash.
'use strict';

const CACHE = 'remote-v1';
// The remote's addresses, as the server reads them (no trailing slash).
const PAGES = new Set(['/', '/remote', '/living-room', '/living-room/remote']);
// Its files, each asked for by a hash of its bytes (?v=), so a kept copy is
// right until the hash changes.
const FILES = new Set(['/remote.js', '/remote.css', '/tvos/skins.css', '/tvos/skins-data.js',
  '/tvos/skins.js', '/island-map.js', '/motion.js']);
// Words the address may carry for the page itself: a link sent from
// YouTube's share sheet (remote.js, "Sent from another app").
const PAGE_WORDS = new Set(['send']);

const pageKey = url => url.pathname.replace(/\/+$/, '') || '/';
const version = text => (/remote\.js\?v=([0-9a-f]+)/.exec(text) || [])[1] || '';

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil((async () => {
  for (const name of await caches.keys()) if (name !== CACHE) await caches.delete(name);
  await self.clients.claim();
})()));

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (req.mode === 'navigate' && PAGES.has(pageKey(url))
      && [...url.searchParams.keys()].every(k => PAGE_WORDS.has(k))) {
    e.respondWith(page(e, pageKey(url)));
  } else if (FILES.has(url.pathname) && url.searchParams.get('v')) {
    e.respondWith(file(req));
  }
});

async function tell(msg) {
  for (const c of await self.clients.matchAll({type: 'window'})) c.postMessage(msg);
}

// The page: the kept copy at once, and a fresh one fetched for next time.
async function page(e, key) {
  const cache = await caches.open(CACHE);
  const kept = await cache.match(key);
  const keptText = kept ? await kept.text() : '';
  const fresh = fetch(key, {credentials: 'include', cache: 'no-store', redirect: 'manual'})
    .then(async r => {
      const html = (r.headers.get('Content-Type') || '').startsWith('text/html');
      if (r.status === 200 && r.type === 'basic' && html) {
        const text = await r.clone().text();
        await cache.put(key, r.clone());
        const was = version(keptText);
        const now = version(text);
        if (now) await prune(cache, [now, was].filter(Boolean));
        if (kept && was && now && was !== now) tell({remote: 'update'});
      } else if (r.type === 'opaqueredirect' || r.status === 401 || r.status === 403) {
        // The gate wants a sign-in. Forget the copy, so the page asks again.
        await cache.delete(key);
        if (kept) tell({remote: 'signin'});
      }
      return r;
    });
  if (!kept) {
    // Nothing kept yet: return the same fresh fetch instead of hitting the server twice.
    try { return await fresh; } catch { return Response.error(); }
  }
  e.waitUntil(fresh.catch(() => {}));
  const text = keptText.replace('<body ', '<body data-cached="1" ');
  return new Response(text, {headers: {'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store'}});
}

// A file asked for by its hash: the kept copy, else the network (then kept).
async function file(req) {
  const cache = await caches.open(CACHE);
  const kept = await cache.match(req.url);
  if (kept) return kept;
  const r = await fetch(req);
  if (r.status === 200 && r.type === 'basic') await cache.put(req.url, r.clone());
  return r;
}

// Files from older versions go, while keeping both the new version and the
// version served to the currently booting page.
async function prune(cache, keep) {
  const keepSet = new Set(Array.isArray(keep) ? keep : [keep]);
  for (const req of await cache.keys()) {
    const u = new URL(req.url);
    if (FILES.has(u.pathname) && !keepSet.has(u.searchParams.get('v'))) await cache.delete(req);
  }
}
