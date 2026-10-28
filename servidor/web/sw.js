const CACHE='kiostap-static-v042';const FILES=['/manifest.webmanifest'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil((async()=>{for(const key of await caches.keys()){if(key!==CACHE)await caches.delete(key)}await self.clients.claim()})()));
self.addEventListener('fetch',e=>{
  const u=new URL(e.request.url);
  if(e.request.method!=='GET'||u.pathname.startsWith('/api/')||u.pathname.startsWith('/uploads/')||u.pathname.startsWith('/pedido/')||u.pathname.startsWith('/espera/')||u.pathname.startsWith('/platform')||u.pathname.startsWith('/flowpass')||u.pathname.startsWith('/privacidad')||u.pathname.startsWith('/terminos')||u.pathname==='/'||u.pathname==='/cloud')return;
  e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)));
});
