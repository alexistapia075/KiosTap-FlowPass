'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {JSDOM}=require('jsdom');
const {IDBFactory}=require('fake-indexeddb');
const web=path.join(__dirname,'../web');
const read=n=>fs.readFileSync(path.join(web,n),'utf8');
const tick=()=>new Promise(r=>setImmediate(r));
async function until(fn){for(let i=0;i<100;i++){if(await fn())return;await tick();}throw Error('condition did not complete');}
async function offline(db,context){
 const dom=new JSDOM(read('offline.html'),{url:'https://kiostap.test/sin-conexion',runScripts:'outside-only'}),w=dom.window;
 Object.defineProperty(w,'indexedDB',{value:db});
 Object.defineProperty(w.navigator,'onLine',{value:false});
 w.structuredClone=structuredClone;w.matchMedia=()=>({matches:false});w.confirm=()=>true;
 w.HTMLElement.prototype.scrollIntoView=function(){};
 w.caches={open:async()=>({match:async()=>({ok:true})})};
 w.localStorage.setItem('kt-offline-session',context.session);
 w.localStorage.setItem('kt-offline-context-v53',JSON.stringify(context));
 w.eval(read('offline_store_v53.js'));
 return {dom,w,boot:()=>w.eval(read('offline.js'))};
}
test('prepared offline catalog renders; saves two orders; reload preserves queue and permits another order',async()=>{
 const db=new IDBFactory(),ctx={userId:'owner',bid:'shop',name:'Prueba',session:'owner:test',draftKey:'draft',savedAt:Date.now()};
 let app=await offline(db,ctx);let w=app.w;
 await w.KiosTapOfflineStore.prepare(ctx,{products:[{id:'torta',name:'Torta',available:true,price_cents:5000,extras:[]}],tables:[]});
 await w.KiosTapOfflineStore.writeDraft(ctx,w.KiosTapOfflineStore.baseDraft(),0);
 app.boot();await until(()=>w.document.querySelector('#catalog button'));
 assert.equal(w.document.querySelector('#workspace').hidden,false);
 for(let i=0;i<2;i++){
  w.document.querySelector('#catalog button').click();
  await until(()=>!w.document.querySelector('#queue-order').disabled);
  w.document.querySelector('#queue-order').click();
  await until(async()=>(await w.KiosTapOfflineStore.list(ctx)).length===i+1);
  await until(()=>w.document.querySelector('#message').textContent.includes('Pedido local guardado'));
 }
 const rows=await w.KiosTapOfflineStore.list(ctx);
 assert.equal(new Set(rows.map(r=>r.id)).size,2);
 assert(rows.every(r=>r.status==='pending_review'&&r.payload.expected_total_cents===5000));
 app.dom.window.close();app=await offline(db,ctx);w=app.w;app.boot();
 await until(()=>w.document.querySelectorAll('.queue-item').length===2);
 assert.equal(w.document.querySelector('#workspace').hidden,false);
 w.document.querySelector('#catalog button').click();await until(()=>!w.document.querySelector('#queue-order').disabled);
 w.document.querySelector('#queue-order').click();
 await until(async()=>(await w.KiosTapOfflineStore.list(ctx)).length===3);
 await until(()=>w.document.querySelector('#message').textContent.includes('Pedido local guardado'));
 app.dom.window.close();
});
test('expired local authorization blocks entry without deleting existing pending orders',async()=>{
 const ctx={userId:'owner',bid:'shop',name:'Prueba',session:'owner:test',draftKey:'draft',savedAt:Date.now()-25*3600000};
 const app=await offline(new IDBFactory(),ctx),w=app.w;
 await w.KiosTapOfflineStore.prepare(ctx,{products:[],tables:[]});
 await w.KiosTapOfflineStore.writeDraft(ctx,{...w.KiosTapOfflineStore.baseDraft(),cart:[{product_id:'p',name:'P',quantity:1,extra_ids:[],subtotal:100}]},0);
 await w.KiosTapOfflineStore.enqueue(ctx,1);app.boot();await tick();
 assert.equal(w.document.querySelector('#workspace').hidden,true);
 assert.equal((await w.KiosTapOfflineStore.list(ctx)).length,1);
 assert.match(w.document.querySelector('#message').textContent,/caducó/);app.dom.window.close();
});
test('all pending orders remain visible even after more than 40 confirmed records',async()=>{
 const ctx={userId:'owner',bid:'shop',name:'Prueba',session:'owner:test',draftKey:'draft',savedAt:Date.now()};
 const app=await offline(new IDBFactory(),ctx),w=app.w,db=w.KiosTapOfflineStore;
 await db.prepare(ctx,{products:[],tables:[]});let revision=0;
 for(let i=0;i<42;i++){
  const draft=await db.writeDraft(ctx,{...db.baseDraft(),cart:[{product_id:'p',name:'P',quantity:1,extra_ids:[],subtotal:100}]},revision);
  const row=await db.enqueue(ctx,draft.revision);revision=draft.revision+1;
  if(i>0)await db.mark(ctx,row.id,'confirmed',{orderId:'server-'+i,folio:i});
 }
 app.boot();await until(()=>w.document.querySelectorAll('.queue-item').length>0);
 assert.match(w.document.querySelector('#queued-count').textContent,/1 pedido pendiente/);
 assert.match(w.document.querySelector('#offline-queue').textContent,/Guardado solo en este dispositivo/);
 app.dom.window.close();
});
test('board request timeout releases polling, keeps last good data, and ignores late response',async()=>{
 const dom=new JSDOM(read('espera.html'),{url:'https://kiostap.test/espera/test',runScripts:'outside-only'}),w=dom.window;
 Object.defineProperty(w.document,'hidden',{value:false});
 const intervals=[],timers=new Map();let tid=0,boardCalls=0,lateResolve;
 w.setInterval=(fn,ms)=>{intervals.push({fn,ms});return intervals.length};
 w.setTimeout=fn=>{timers.set(++tid,fn);return tid};w.clearTimeout=id=>timers.delete(id);
 w.fetch=async url=>{
  if(url==='/api/health')return {ok:true,json:async()=>({mode:'production'})};
  boardCalls++;
  if(boardCalls===2)return new Promise(r=>lateResolve=r);
  return {ok:true,json:async()=>({business:'Prueba',ready:[boardCalls===1?1:3],preparing:[]})};
 };
 w.eval(read('kiostap_public_board_v65.js'));await tick();
 assert.match(w.document.querySelector('#kt65-ready-list').textContent,/#1/);
 const poll=intervals.find(x=>x.ms===4000).fn;poll();await tick();
 for(const fn of [...timers.values()])fn();await tick();
 assert.match(w.document.querySelector('#kt65-board-connection').textContent,/Sin conexión.*Última actualización/);
 assert.match(w.document.querySelector('#kt65-ready-list').textContent,/#1/);
 poll();await tick();assert.equal(boardCalls,3);
 assert.match(w.document.querySelector('#kt65-ready-list').textContent,/#3/);
 lateResolve({ok:true,json:async()=>({business:'Viejo',ready:[2],preparing:[]})});await tick();
 assert.match(w.document.querySelector('#kt65-ready-list').textContent,/#3/);
 dom.window.close();
});
test('production login has no clinics or pilot notice and preserves the operator styles',async()=>{
 const dom=new JSDOM(read('premium_online.html'),{url:'https://kiostap.test/',runScripts:'outside-only'}),w=dom.window;
 w.matchMedia=()=>({matches:false,addEventListener(){},addListener(){}});
 w.fetch=async()=>({ok:true,json:async()=>({status:'ok',mode:'production',version:'66'})});
 w.eval(read('premium_online.js'));await tick();
 assert(w.document.querySelector('#login-form'));
 assert(!w.document.querySelector('a[href*="flowpass-clinicas"]'));
 assert(!w.document.querySelector('#pilot-warning'));
 assert(!w.document.body.textContent.includes('Para pruebas públicas'));
 for(const file of ['kiostap_apple_operator_v62.css','kiostap_apple_operator_v63.css','kiostap_operator_v65.css']){
  assert(w.document.querySelector('link[href^="/'+file+'"]'));
 }
 assert(!read('instalar.html').includes('flowpass-clinicas'));
 assert(!read('premium_online.js').includes('flowpass-clinicas'));
 dom.window.close();
});
