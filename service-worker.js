const CACHE_NAME = "sarkari-nokri-v1";
const APP_PREFIX = "/Sarkari-nokri-ki-jankari/";
const APP_FILES = [
  APP_PREFIX + "education.html",
  APP_PREFIX + "premium/rajasthan-gk/",
  APP_PREFIX + "free-test/",
  APP_PREFIX + "icon.svg"
];
self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(APP_FILES)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key !== CACHE_NAME).map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", event => {
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  event.respondWith(fetch(request).then(response => {
    if (response && response.ok) {
      const copy = response.clone();
      caches.open(CACHE_NAME).then(cache => cache.put(request, copy));
    }
    return response;
  }).catch(() => caches.match(request).then(cached => cached || caches.match(APP_PREFIX + "education.html"))));
});