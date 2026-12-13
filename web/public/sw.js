// Ders Paketi service worker: uygulama kabuğunu önbelleğe alır, çevrimdışı açılışta son sürümü gösterir.
// API (başka alan adı), Supabase ve indirilen dosyalar önbelleğe alınmaz; ders verisi cihazda tutulmaz.
const CACHE = 'dp-kabuk-v1'
const SHELL = ['/', '/manifest.webmanifest', '/favicon.svg', '/icons/icon-192.png']

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()))
})

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (e) => {
  const req = e.request
  if (req.method !== 'GET') return
  const url = new URL(req.url)
  if (url.origin !== self.location.origin) return
  // Sayfa gezintisi: önce ağ (yeni sürüm hemen gelir), ağ yoksa önbellekteki kabuk.
  if (req.mode === 'navigate') {
    e.respondWith(
      fetch(req).then((res) => {
        const copy = res.clone()
        caches.open(CACHE).then((c) => c.put('/', copy))
        return res
      }).catch(() => caches.match('/')),
    )
    return
  }
  // Adı içeriğe göre değişen dosyalar (assets), tema önizlemeleri ve simgeler: önce önbellek.
  if (url.pathname.startsWith('/assets/') || url.pathname.startsWith('/temalar/') || url.pathname.startsWith('/icons/')) {
    e.respondWith(
      caches.match(req).then((hit) => hit || fetch(req).then((res) => {
        if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)) }
        return res
      })),
    )
  }
})
