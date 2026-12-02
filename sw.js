/* Sauti Écoute — service worker.
   Coquille de l'application : réseau d'abord, copie locale en secours (elle s'ouvre hors connexion).
   Modules lourds (détection de la parole, bruits ambiants, extraits d'essai) : copie locale d'abord.
   Les appels aux moteurs (son, texte, clés) ne sont jamais mis en cache. */
const BUILD = '1.1.0-a0aac0855b';
const SHELL_CACHE = 'sauti-shell-' + BUILD, ASSET_CACHE = 'sauti-assets-v1', FONT_CACHE = 'sauti-fonts-v1';
const SHELL = ["./","sauti.css?h=6a31c28d32","app.js?h=56f0b4eb49","manifest.webmanifest","capture-worklet.js?h=1740e0ad53","icons/icon-192.png"];
const ASSETS = ["vendor/ort/ort.wasm.min.js?h=b8a78c408c","vendor/ort/ort-wasm-simd-threaded.mjs?h=30ed0b5cd1","vendor/ort/ort-wasm-simd-threaded.wasm?h=4b884c203b","vendor/mediapipe/audio_bundle.mjs?h=9e3f838a47","vendor/mediapipe/wasm/audio_wasm_internal.js?h=83e4a02371","vendor/mediapipe/wasm/audio_wasm_internal.wasm?h=3194915521","vendor/silero_vad_16k_op15.onnx?h=59892301a4","vendor/yamnet.tflite?h=4d8b4a5328","samples/ha.wav?h=6cd961175f","samples/sw.wav?h=32d44b3f46","samples/yo.wav?h=f22f1d4b8c","samples/en.wav?h=75a6e81b76","icons/apple-touch-icon.png?h=47115807c6","icons/icon-192.png?h=a37f0cda04","icons/icon-512.png?h=374f87eb6d","icons/maskable-512.png?h=d54f056a40","vendor/mediapipe/wasm/audio_wasm_internal.js","vendor/mediapipe/wasm/audio_wasm_internal.wasm","icons/icon-192.png","icons/icon-512.png","icons/maskable-512.png","icons/apple-touch-icon.png"];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL_CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k.startsWith('sauti-shell-') && k !== SHELL_CACHE).map((k) => caches.delete(k)));
    const cache = await caches.open(ASSET_CACHE), wanted = new Set(ASSETS.map((a) => new URL(a, self.registration.scope).href));
    for (const req of await cache.keys()) if (!wanted.has(req.url)) await cache.delete(req);
    await self.clients.claim();
  })());
});

async function cacheFirst(request, name) {
  const cache = await caches.open(name), hit = await cache.match(request);
  if (hit) return hit;
  const res = await fetch(request);
  if (res.ok && res.status === 200) cache.put(request, res.clone());
  return res;
}
async function networkFirst(request) {
  const cache = await caches.open(SHELL_CACHE);
  try {
    const res = await Promise.race([fetch(request), new Promise((_, rej) => setTimeout(() => rej(new Error('lent')), 4000))]);
    if (res.ok) cache.put(request, res.clone());
    return res;
  } catch (_) {
    const hit = (await cache.match(request)) || (await cache.match(request, { ignoreSearch: true }));
    if (hit) return hit;
    if (request.mode === 'navigate') { const page = await cache.match('./'); if (page) return page; }
    return fetch(request);
  }
}
async function staleWhileRevalidate(request, name) {
  const cache = await caches.open(name), hit = await cache.match(request);
  const fresh = fetch(request).then((res) => { if (res.ok) cache.put(request, res.clone()); return res; }).catch(() => hit);
  return hit || fresh;
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin === self.location.origin) {
    if (/\/(vendor|samples|icons)\//.test(url.pathname)) event.respondWith(cacheFirst(req, ASSET_CACHE));
    else event.respondWith(networkFirst(req));
  } else if (url.hostname === 'fonts.googleapis.com' || url.hostname === 'fonts.gstatic.com') {
    event.respondWith(staleWhileRevalidate(req, FONT_CACHE));
  }
});
