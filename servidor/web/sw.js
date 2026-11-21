/* KiosTap V66. Only the public offline shell and static assets are cached.
 * NEVER cache API responses, private business screens, user sessions or orders.
 * Pending offline orders live in scoped IndexedDB, never in Cache Storage.
 */
const CACHE='kiostap-static-v066-reliable';
const CORE=['/sin-conexion','/offline.js','/offline_store_v53.js','/manifest.webmanifest'];
const OPTIONAL=['/kiostap-icon-192.png','/kiostap-icon-512.png','/kiostap-icon-maskable-512.png'];
const OFFLINE_ROUTES=new Set(['/','/cloud','/simple','/classic','/mesas','/inventario','/servicio']);

self.addEventListener('install',event=>event.waitUntil((async()=>{
 const cache=await caches.open(CACHE);
 // Installation is successful only if the entire offline engine can load.
 // "reload" prevents stale responses from the browser HTTP cache.
 await cache.addAll(CORE.map(url=>new Request(url,{cache:'reload'})));
 await Promise.allSettled(OPTIONAL.map(url=>cache.add(url)));
 await self.skipWaiting();
})()));

self.addEventListener('activate',event=>event.waitUntil((async()=>{
 // Only evict previous static caches after the new mandatory shell is present.
 const cache=await caches.open(CACHE);
 for(const path of CORE)if(!await cache.match(path))
  throw Error('Falta un recurso esencial del modo sin conexión: '+path);
 await self.clients.claim();
 for(const name of await caches.keys())
  if(name.startsWith('kiostap-static-')&&name!==CACHE)await caches.delete(name);
})()));

async function staticCached(request,pathname){
 const cache=await caches.open(CACHE);
 const saved=await cache.match(pathname);
 // A versioned static cache is definitive and works even in Airplane Mode.
 if(saved)return saved;
 // First-use recovery: do not cache non-success responses.
 try{
  const live=await fetch(request);
  if(live.ok && live.type!=='opaque')await cache.put(pathname,live.clone());
  return live;
 }catch{return Response.error()}
}
async function offlineShell(){
 const cache=await caches.open(CACHE);
 return await cache.match('/sin-conexion')||Response.error();
}
self.addEventListener('message',event=>{
 if(event.data?.type==='KIOS_TAP_OFFLINE_STATUS'){
  const port=event.ports?.[0];
  if(port)port.postMessage({version:66,cache:CACHE});
 }
});

self.addEventListener('fetch',event=>{
 const req=event.request;
 if(req.method!=='GET')return;
 const url=new URL(req.url);
 if(url.origin!==self.location.origin)return;
 if(CORE.includes(url.pathname)||OPTIONAL.includes(url.pathname)){
  event.respondWith(staticCached(req,url.pathname));
  return;
 }
 if(req.mode==='navigate'&&OFFLINE_ROUTES.has(url.pathname)){
  event.respondWith((async()=>{
   // Avoid waiting for an unreachable server when the OS already knows it
   // is offline. Otherwise allow a brief connection attempt, then show shell.
   if(self.navigator?.onLine===false)return offlineShell();
   let timeout;
   try{
    const controller=new AbortController();
    timeout=setTimeout(()=>controller.abort(),10000);
    const response=await fetch(req,{signal:controller.signal});
    if(response.ok)return response;
    return offlineShell();
   }catch{return offlineShell()}
   finally{if(timeout)clearTimeout(timeout)}
  })());
 }
});
