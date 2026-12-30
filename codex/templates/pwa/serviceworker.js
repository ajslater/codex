// {% load static %}
const CACHE_PREFIX = "codex-pwa-v";
// The version changes these bytes, so each release installs a new worker.
const STATIC_CACHE_NAME = CACHE_PREFIX + "{{ version }}";
const OFFLINE_PATH = "{% static 'pwa/offline.html' %}";
// Cache offline page on install
addEventListener("install", (event) => {
  this.skipWaiting();
  event.waitUntil(
    (async () => {
      const cache = await caches.open(STATIC_CACHE_NAME);
      return cache.add(OFFLINE_PATH);
    })(),
  );
});
// Clear old caches on activate
addEventListener("activate", (event) => {
  event.waitUntil(
    Promise.all([
      /*
       * Pair with skipWaiting() so the new SW takes control of
       * already-open pages immediately. Without this, replacing a
       * stale SW (e.g. one with a stale CSP) would need a second
       * reload to take effect.
       */
      globalThis.clients.claim(),
      (async () => {
        const cacheNames = await caches.keys();
        return Promise.all(
          cacheNames
            .filter((cacheName) => cacheName.startsWith(CACHE_PREFIX))
            .filter((cacheName) => cacheName !== STATIC_CACHE_NAME)
            .map((cacheName) => caches.delete(cacheName)),
        );
      })(),
    ]),
  );
});
// Answer a page load that cannot reach the server with the offline page
addEventListener("fetch", (event) => {
  /*
   * Everything but a page load goes to the browser untouched, so a
   * failed API call or image fails as itself instead of as an HTML
   * page, and requests run under the page's CSP rather than the SW's
   * snapshot taken at install time.
   */
  if (event.request.mode !== "navigate") {
    return;
  }
  event.respondWith(
    (async () => {
      try {
        return await fetch(event.request);
      } catch {
        return caches.match(OFFLINE_PATH);
      }
    })(),
  );
});
