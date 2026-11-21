/* KiosTap V53: IDB atomic local orders, per-business isolation and safe sync contract.
 * Run with INDEXEDDB_MODULE=/path/to/node_modules/fake-indexeddb.
 */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.join(__dirname,'..'),web=path.join(root,'web');
const read=n=>fs.readFileSync(path.join(web,n),'utf8');
const storeJs=read('offline_store_v53.js'),offlineJs=read('offline.js'),main=read('premium_online.js'),page=read('offline.html'),sw=read('sw.js');
const server=fs.readFileSync(path.join(root,'server.py'),'utf8');
new Function('window',storeJs);
new Function('window','document','navigator',offlineJs);
new Function(main);new Function('self','caches','fetch','Response',sw);
assert(server.includes("@app.get('/offline_store_v53.js')"),'IDB module must have explicit FastAPI static route');
assert(page.includes('/offline_store_v53.js')&&page.includes('/offline.js'),'Offline scripts missing');
assert(page.includes('id="queue-order"')&&page.includes('id="offline-queue"'),'Local order queue UI missing');
const workerCache=sw.match(/const CACHE='([^']+)'/)[1];
assert(main.includes(workerCache)&&offlineJs.includes(workerCache),'Cache contracts must agree');
assert(sw.includes("'/sin-conexion'")&&sw.includes("'/offline_store_v53.js'"));
assert(/req.method!=='GET'/.test(sw),'Do not cache mutations');
assert(main.includes('orders/by-client-key/'),'Reconcile before replay');
assert(main.includes('async function discardOfflineOrder(id)'));
async function exercise(){
 const fake=require(process.env.INDEXEDDB_MODULE||'fake-indexeddb');
 const window={indexedDB:fake.indexedDB,crypto:{randomUUID:()=> '00000000-0000-4000-8000-'+String(++window.counter).padStart(12,'0')},counter:0};
 new Function('window',storeJs)(window);
 const db=window.KiosTapOfflineStore;
 const ctx={userId:'owner-a',bid:'business-a'},other={userId:'owner-b',bid:'business-a'},otherBiz={userId:'owner-a',bid:'business-b'};
 const catalog={products:[{id:'p1',name:'Taco',price_cents:9500,available:true,extras:[]}],tables:[{id:'t1',name:'Mesa 1'}]};
 await db.prepare(ctx,catalog);
 assert.equal((await db.snapshot(ctx)).catalog.products[0].name,'Taco');
 assert.equal(await db.snapshot(other),null);
 const first=await db.writeDraft(ctx,{cart:[{product_id:'p1',name:'Taco',quantity:2,extra_ids:[],extras:[],note:'Sin cebolla',subtotal:19000}],
  mode:'here',tableId:'t1',customer:'Prueba',orderKey:null,pendingSubmission:null},0);
 assert.equal(first.revision,1);
 assert.equal((await db.readDraft(ctx)).draft.cart.length,1);
 await assert.rejects(db.writeDraft(ctx,db.baseDraft(),0),/otra pestaña/);
 const outcomes=await Promise.allSettled([db.enqueue(ctx,1),db.enqueue(ctx,1)]);
 assert.equal(outcomes.filter(x=>x.status==='fulfilled').length,1,'Concurrent queueing must not create two orders');
 const item=(await db.list(ctx))[0];
 assert.equal(item.payload.expected_total_cents,19000);
 assert.equal(item.payload.client_key,item.id);
 assert.equal(item.status,'pending_review');
 assert.equal(item.payload.table_id,'t1');
 assert.equal(item.payload.lines[0].note,'Sin cebolla');
 assert.equal((await db.readDraft(ctx)).draft.cart.length,0,'Queued cart must clear in same atomic transaction');
 assert.equal((await db.list(other)).length,0,'Different user must not see queue');
 assert.equal((await db.list(otherBiz)).length,0,'Different business must not see queue');
 await db.mark(ctx,item.id,'uncertain',{message:'Conexión caída'});
 assert.equal((await db.list(ctx))[0].status,'uncertain');
 await db.mark(ctx,item.id,'needs_review',{message:'Precios cambiaron'});
 assert.equal((await db.list(ctx))[0].lastError,'Precios cambiaron');
 await assert.rejects(db.mark(other,item.id,'confirmed'),/no pertenece/);
 await db.mark(ctx,item.id,'confirmed',{orderId:'server-order',folio:27});
 assert.equal((await db.list(ctx))[0].folio,27);
 await assert.rejects(db.mark(ctx,item.id,'pending_review'),/cerrado/);
 assert.throws(()=>db.validatePayload({...db.baseDraft(),cart:[]}),/Agrega/);
 const bad={...db.baseDraft(),cart:[{product_id:'p1',quantity:100,extra_ids:[],subtotal:9500}]};
 assert.throws(()=>db.validatePayload(bad),/Corrige/);
 const stale=await db.readDraft(ctx);
 await db.writeDraft(ctx,{...db.baseDraft(),cart:[{product_id:'p1',name:'Taco',quantity:1,extra_ids:[],extras:[],note:'',subtotal:9500}]},stale.revision);
 const again=await db.enqueue(ctx,stale.revision+1);
 assert.notEqual(again.id,item.id);
 assert.equal((await db.list(ctx)).length,2);
 await db.mark(ctx,again.id,'discarded',{message:'Recreado manualmente'});
 assert.equal((await db.list(ctx))[1].status,'discarded');
 await assert.rejects(db.mark(ctx,again.id,'pending_review'),/cerrado/);
 console.log('OFFLINE_OUTBOX_V53_ATOMIC_REPLAY_SCOPES_OK');
}
exercise().catch(err=>{console.error(err);process.exitCode=1});
