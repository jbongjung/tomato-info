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
 * 페이지·데이터 요청은 HTTP 캐시까지 우회(no-store)해서,
 * 배포 직후에도 옛 화면(예: 숨긴 카드)이 남지 않게 한다.
 * 새 서비스 워커가 활성화되면 페이지가 controllerchange를 받아
 * 입력 중이 아닐 때 새로고침해 새 화면으로 바꾼다.
 * 페이지는 5분마다 reg.update()로 새 버전을 확인하므로,
 * 앱을 켜 둔 상태에서도 업데이트가 반영된다.
 */
const CACHE_VERSION = 'v171';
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
      // HTTP 캐시에 남은 옛 index.html을 새 캐시에 복사하지 않게 우회한다.
      .then((cache) => cache.addAll(
        SHELL_FILES.map((url) => new Request(url, { cache: 'no-store' }))
      ))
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
      // 화면 새로고침은 페이지가 맡는다. 입력 중이면 미뤘다가 끝나면 바꾸므로,
      // 여기서 강제로 navigate하면 적던 글이 날아갈 수 있어 하지 않는다.
  );
});

// 쿼리(?t=...)를 뗀 주소를 캐시 키로 쓴다.
function cacheKeyFor(url) {
  const clean = new URL(url.href);
  clean.search = '';
  clean.hash = '';
  return clean.href;
}

// 응답에 캐시 여부·받은 시각을 표시해, 페이지가 오프라인 기준시각을 띄울 수 있게 한다.
async function withCacheMark(response, fromCache, cachedAt) {
  try {
    const headers = new Headers(response.headers);
    headers.delete('content-encoding');
    headers.delete('content-length');
    headers.set('x-tomato-from-cache', fromCache ? '1' : '0');
    if (cachedAt) headers.set('x-tomato-cached-at', String(cachedAt));
    const body = await response.clone().arrayBuffer();
    return new Response(body, {
      status: response.status,
      statusText: response.statusText,
      headers
    });
  } catch (err) {
    return response;
  }
}

async function networkFirst(request, cacheName, useCleanKey) {
  const cache = await caches.open(cacheName);
  const key = useCleanKey ? cacheKeyFor(new URL(request.url)) : request;
  try {
    // GitHub Pages의 HTTP 캐시(최대 10분)에 옛 페이지가 남아 있어도
    // 네트워크에서 새로 받아 배포가 바로 반영되게 한다.
    const response = await fetch(request, { cache: 'no-store' });
    if (response && response.ok) {
      const stamped = await withCacheMark(response, false, Date.now());
      cache.put(key, stamped.clone());
      return stamped;
    }
    return response;
  } catch (err) {
    const cached = await cache.match(key);
    if (cached) {
      const cachedAt = Number(cached.headers.get('x-tomato-cached-at') || 0) ||
        Date.parse(cached.headers.get('date') || '') || 0;
      return withCacheMark(cached, true, cachedAt);
    }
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

  // 서비스 워커 파일 자체는 캐시로 답하면 안 된다. 페이지가 이 파일로
  // 새 웹 버전을 감지하는데, 옛 복사본을 주면 옛 화면에 영원히 머문다.
  if (sameOrigin && url.pathname.endsWith('/sw.js')) {
    event.respondWith(fetch(request, { cache: 'no-store' }));
    return;
  }

  // 앱 버전 파일도 네트워크 우선 (옛 버전 정보가 캐시에 남으면 업데이트 안내가 안 뜬다)
  if (sameOrigin && url.pathname.endsWith('/app-version.json')) {
    event.respondWith(networkFirst(request, DATA_CACHE, true));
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
