const CACHE_NAME = 'packmate-v1';
const urlsToCache = [
    '/',
    '/static/style.css',
    '/static/app.js',
    '/static/manifest.json'
];

self.addEventListener('install', event => {
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then(cache => cache.addAll(urlsToCache))
    );
});

self.addEventListener('fetch', event => {
    event.respondWith(
        caches.match(event.request)
            .then(response => {
                if (response) {
                    return response;
                }
                return fetch(event.request).catch(() => {
                    // If offline and request is for API, return cached response? For simplicity, just fail.
                    return new Response('Offline', { status: 503 });
                });
            })
    );
});