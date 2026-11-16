/* Public fallback only. Never cache authenticated APIs, orders or booking receipts. */
const CACHE='kiostap-static-v040-brand';
const FILES=['/sin-conexion','/offline.js','/manifest.webmanifest','/kiostap-icon-192.png','/kiostap-icon-512.png','/kiostap-icon-maskable-512.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil((async()=>{for(const key of await caches.keys()){if(key.startsWith('kiostap-static-')&&key!==CACHE)await caches.delete(key)}await self.clients.claim()})()));
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url);
 if(u.origin!==self.location.origin||e.request.method!=='GET')return;
 if(FILES.includes(u.pathname)&&!u.search){e.respondWith(fetch(e.request).catch(()=>caches.match(u.pathname)));return;}
 if(e.request.mode==='navigate'&&['/','/cloud','/mesas','/inventario'].includes(u.pathname)){
  e.respondWith(fetch(e.request).catch(()=>caches.match('/sin-conexion')));
 }
});
