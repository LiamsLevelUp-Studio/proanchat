const CACHE_NAME = 'proanchat-shell-v7';
const SHELL_ASSETS = [
  '/',
  '/index.html',
  '/download.html',
  '/manifest.webmanifest',
  '/apple-touch-icon.png',
  '/pwa-192x192.png',
  '/pwa-512x512.png',
  '/pwa-maskable-512x512.png',
  'https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/dist/umd/supabase.min.js'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS).catch(() => {}))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  // Cache immutable versioned CDN dependencies (e.g. supabase-js@2.45.4) cache-first
  if (url.origin === 'https://cdn.jsdelivr.net' && url.pathname.includes('@')) {
    event.respondWith(
      caches.match(req).then((cached) => {
        if (cached) return cached;
        return fetch(req).then((res) => {
          if (res && (res.ok || res.type === 'opaque')) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((c) => c.put(req, copy)).catch(() => {});
          }
          return res;
        });
      })
    );
    return;
  }

  if (url.origin !== self.location.origin) return;

  if (req.mode === 'navigate') {
    const isDl = /^\/download(\.html)?(\/|$)/i.test(url.pathname) || url.searchParams.get('page') === 'download';
    const fallbackKey = isDl ? '/download.html' : '/index.html';
    event.respondWith((async () => {
      const cache = await caches.open(CACHE_NAME);
      const cached = await cache.match(fallbackKey);
      const netPromise = fetch(req).then((res) => {
        if (res && res.ok) {
          cache.put(fallbackKey, res.clone()).catch(() => {});
        }
        return res;
      }).catch(() => null);
      if (cached) {
        // Serve cached HTML immediately (0ms) and refresh cache silently in background
        event.waitUntil(netPromise);
        return cached;
      }
      const fresh = await netPromise;
      return fresh || caches.match(fallbackKey);
    })());
    return;
  }

  event.respondWith(
    caches.match(req).then((cached) => {
      if (cached) return cached;
      return fetch(req).then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((c) => c.put(req, copy)).catch(() => {});
        }
        return res;
      });
    })
  );
});
