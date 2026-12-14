/* 영월 토마토 하우스 PWA 서비스 워커
 *
 * 전략
 * - 페이지(index.html): 네트워크 우선. 새 배포가 바로 반영되고,
 *   오프라인이면 마지막으로 본 페이지를 보여준다.
 * - 데이터(data/*.json)와 날씨(open-meteo): 네트워크 우선.
 *   4시간마다 갱신되는 시세·소식이 캐시에 막히지 않으며,
 *   오프라인이면 마지막으로 받은 값을 보여준다.
 *   페이지가 ?t=타임스탬프로 캐시를 우회하므로, 저장할 때는
 *   쿼리를 뗀 주소를 키로 써서 오프라인에서도 찾을 수 있게 한다.
 * - 아이콘·사진·지도 라이브러리 등 정적 파일: 캐시 우선 + 뒤에서 갱신.
 *
 * 캐시 버전을 올리면 옛 캐시는 활성화 때 지워진다.
 * (페이지와 데이터는 네트워크 우선이라 버전을 안 올려도 최신이 보인다.)
 */
const CACHE_VERSION = 'v100';
const SHELL_CACHE = 'tomato-shell-' + CACHE_VERSION;
const DATA_CACHE = 'tomato-data-' + CACHE_VERSION;
const RUNTIME_CACHE = 'tomato-runtime-' + CACHE_VERSION;
const KNOWN_CACHES = [SHELL_CACHE, DATA_CACHE, RUNTIME_CACHE];

const SHELL_FILES = [
  './',
  './index.html',
  './manifest.webmanifest',
  './icons/toma-mato-192.png',
  './icons/toma-mato-512.png',
  './icons/toma-mato-maskable-512.png',
  './icons/toma-mato-apple-180.png',
  './icons/toma-mato-run-sprite-v2.png',
  './assets/banner-wc2.jpg',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE)
      .then((cache) => cache.addAll(SHELL_FILES))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(
        names.filter((name) => !KNOWN_CACHES.includes(name))
          .map((name) => caches.delete(name))
      ))
      .then(() => self.clients.claim())
  );
});

// 쿼리(?t=...)를 뗀 주소를 캐시 키로 쓴다.
function cacheKeyFor(url) {
  const clean = new URL(url.href);
  clean.search = '';
  clean.hash = '';
  return clean.href;
}

async function networkFirst(request, cacheName, useCleanKey) {
  const cache = await caches.open(cacheName);
  const key = useCleanKey ? cacheKeyFor(new URL(request.url)) : request;
  try {
    const response = await fetch(request);
    if (response && response.ok) {
      cache.put(key, response.clone());
    }
    return response;
  } catch (err) {
    const cached = await cache.match(key);
    if (cached) return cached;
    throw err;
  }
}

async function cacheFirst(request) {
  const cache = await caches.open(RUNTIME_CACHE);
  const cached = await cache.match(request);
  const network = fetch(request)
    .then((response) => {
      if (response && (response.ok || response.type === 'opaque')) {
        cache.put(request, response.clone());
      }
      return response;
    })
    .catch(() => cached);
  return cached || network;
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  const sameOrigin = url.origin === self.location.origin;

  // 페이지 이동: 네트워크 우선, 오프라인이면 저장된 첫 화면
  if (request.mode === 'navigate') {
    event.respondWith(
      networkFirst(request, SHELL_CACHE, true).catch(async () => {
        const cache = await caches.open(SHELL_CACHE);
        return (await cache.match('./index.html')) || (await cache.match('./'));
      })
    );
    return;
  }

  // 시세·소식 등 데이터 파일: 네트워크 우선 (갱신이 캐시에 막히지 않게)
  if (sameOrigin && url.pathname.includes('/data/') && url.pathname.endsWith('.json')) {
    event.respondWith(networkFirst(request, DATA_CACHE, true));
    return;
  }

  // 날씨: 네트워크 우선, 오프라인이면 마지막 예보
  if (url.hostname === 'api.open-meteo.com') {
    event.respondWith(networkFirst(request, DATA_CACHE, false));
    return;
  }

  // 장부·사진 목록(구글 시트)은 항상 최신이어야 하므로 캐시하지 않는다.
  if (url.hostname.endsWith('script.google.com') ||
      url.hostname.endsWith('script.googleusercontent.com')) {
    return;
  }

  // 아이콘, 병해충 사진, 지도 라이브러리 등 정적 파일
  if (sameOrigin || url.hostname === 'unpkg.com') {
    event.respondWith(cacheFirst(request));
  }
});
