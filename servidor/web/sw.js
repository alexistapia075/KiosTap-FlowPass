/* KiosTap V53 static offline workspace.
 * Authenticated APIs, private customer records, orders and business screens
 * NEVER enter Cache Storage. Local data lives in scoped IndexedDB instead.
 */
const CACHE='kiostap-static-v057-offline-controls';
const CORE=['/sin-conexion','/offline.js','/offline_store_v53.js','/manifest.webmanifest'];
const OPTIONAL=['/kiostap-icon-192.png','/kiostap-icon-512.png','/kiostap-icon-maskable-512.png'];
self.addEventListener('install',e=>e.waitUntil((async()=>{
 const c=await caches.open(CACHE);
 await c.addAll(CORE); // Core is mandatory. Do not claim offline readiness otherwise.
 await Promise.allSettled(OPTIONAL.map(p=>c.add(p)));
 await self.skipWaiting();
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
 for(const key of await caches.keys())if(key.startsWith('kiostap-static-')&&key!==CACHE)await caches.delete(key);
 await self.clients.claim();
})()));
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url);
 if(u.origin!==self.location.origin||e.request.method!=='GET')return;
 if([...CORE,...OPTIONAL].includes(u.pathname)){
  e.respondWith((async()=>{
   const c=await caches.open(CACHE);
   try{
    const res=await fetch(e.request);
    if(!res.ok)throw Error('Recurso temporalmente no disponible');
    if(res.type!=='opaque')await c.put(u.pathname,res.clone());
    return res;
   }catch{const cached=await c.match(u.pathname);return cached||Response.error()}
  })());
  return;
 }
 if(e.request.mode==='navigate'&&['/','/cloud','/mesas','/inventario','/servicio'].includes(u.pathname)){
  // Never cache a logged-in page, even if online. Use the public offline screen.
  e.respondWith((async()=>{try{const r=await fetch(e.request);if(r.ok)return r;return await caches.match('/sin-conexion')||r}catch{return await caches.match('/sin-conexion')||Response.error()}})());
 }
});