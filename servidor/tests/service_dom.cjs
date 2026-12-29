const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {JSDOM}=require(process.env.JSDOM_MODULE||'jsdom');
const web=path.join(__dirname,'../web');let committed=false,lost=true,received=[],store={};
const order={id:'order-1',folio:1,total_cents:10000,status:'pending',revision:0,settled_cents:0,items:[{name:'Meal',quantity:1}],service_managed:0};
function boot(){const dom=new JSDOM(fs.readFileSync(web+'/service_workflow.html','utf8'),{url:'https://test.invalid/servicio?business=b1',runScripts:'outside-only'}),w=dom.window;
w.HTMLDialogElement.prototype.showModal=function(){this.open=true};w.HTMLDialogElement.prototype.close=function(){this.open=false};w.AbortController=global.AbortController;w.setInterval=()=>0;
for(const [k,v]of Object.entries(store))w.sessionStorage.setItem(k,v);
w.fetch=async(url,options={})=>{let data;const method=options.method||'GET';if(url==='/api/me')data={user:{id:'u1'},businesses:[{id:'b1',name:'Test',role:'owner'}]};else if(url.endsWith('/modules'))data={orders:{enabled:true},navigation:['orders','cashier','kitchen']};else if(url.endsWith('/orders'))data={orders:[{...order}]};else if(url.endsWith('/tender-summary'))data={methods:[]};else if(url.endsWith('/shift'))data={shift:{id:'shift-1',expected_cents:committed?4000:1000}};else if(url.endsWith('/payments')&&method==='POST'){const p=JSON.parse(options.body);received.push(p);if(!committed){committed=true;Object.assign(order,{settled_cents:5000,revision:1,service_managed:1});}if(lost){lost=false;throw Error('Lost response');}data={change_cents:2000,remaining_cents:5000};}else throw Error('Unexpected '+method+' '+url);return {ok:true,status:200,json:async()=>data};};w.eval(fs.readFileSync(web+'/service_workflow.js','utf8'));return dom;}
const tick=()=>new Promise(r=>setTimeout(r,10));
(async()=>{let dom=boot();await tick();let w=dom.window,d=w.document;d.querySelector('[data-action=pay]').click();await tick();d.querySelector('[name=cash]').value='30.00';d.querySelector('[name=card]').value='20.00';d.querySelector('[name=received]').value='50.00';d.querySelector('[name=confirmed]').checked=true;d.querySelector('#editor').dispatchEvent(new w.Event('submit',{bubbles:true,cancelable:true}));await tick();assert.equal(received.length,1);assert.deepEqual(received[0].tenders,[{method:'cash',amount_cents:3000,tip_cents:0,received_cents:5000},{method:'card',amount_cents:2000,tip_cents:0}]);assert.ok(d.querySelector('[data-action=recover]'));
for(let i=0;i<w.sessionStorage.length;i++){const k=w.sessionStorage.key(i);store[k]=w.sessionStorage.getItem(k);}dom.window.close();dom=boot();await tick();w=dom.window;d=w.document;d.querySelector('[data-action=recover]').click();await tick();assert.equal(received.length,2);assert.deepEqual(received[1],received[0]);assert.equal(w.sessionStorage.length,0);assert.ok(d.querySelector('#orders').textContent.includes('$50.00'));dom.window.close();
const off=new JSDOM(fs.readFileSync(web+'/offline.html','utf8'),{url:'https://test.invalid/sin-conexion',runScripts:'outside-only'});w=off.window;w.setInterval=()=>0;w.localStorage.setItem('kt-offline-session','session1');w.sessionStorage.setItem('kt-offline-context',JSON.stringify({session:'session1',savedAt:Date.now(),draftKey:'draft',bid:'b1',userId:'u1',name:'Test'}));w.localStorage.setItem('kt-offline-catalog-u1-b1',JSON.stringify({tables:[],products:[{id:'p1',name:'Meal',price_cents:10000,available:true,extras:[{id:'e1',name:'Cheese',price_cents:2000}]}]}));
// Wait for the real offline store to migrate the old catalog, then for each
// durable write to complete before dispatching the next change event.
w.indexedDB=require(process.env.FAKE_IDB_MODULE||'fake-indexeddb').indexedDB;
w.eval(fs.readFileSync(web+'/offline_store_v53.js','utf8'));
w.eval(fs.readFileSync(web+'/offline.js','utf8'));
d=w.document;
async function until(predicate){
 const end=Date.now()+5000;
 while(!predicate()){
  if(Date.now()>end)throw Error('Offline UI timeout: '+d.querySelector('#message')?.textContent);
  await new Promise(resolve=>setTimeout(resolve,10));
 }
}
await until(()=>d.querySelector('#catalog input'));
const box=d.querySelector('#catalog input');box.checked=true;box.dispatchEvent(new w.Event('change'));d.querySelector('#catalog button').click();
await until(()=>d.querySelector('#cart input[type=number]:enabled'));
const qty=d.querySelector('#cart input[type=number]');qty.value='2';qty.dispatchEvent(new w.Event('change'));
await until(()=>!qty.isConnected&&d.querySelector('#cart input[type=number]:enabled')?.value==='2');
const note=d.querySelector('#cart input:not([type=number])');note.value='Sin cebolla';note.dispatchEvent(new w.Event('change'));
await until(()=>!note.isConnected&&d.querySelector('#cart input[placeholder="Indicaciones"]:enabled')?.value==='Sin cebolla');
const {draft}=await w.KiosTapOfflineStore.readDraft({userId:'u1',bid:'b1'});
assert.equal(draft.cart[0].subtotal,24000);assert.equal(draft.cart[0].quantity,2);assert.equal(draft.cart[0].note,'Sin cebolla');assert.deepEqual(draft.cart[0].extra_ids,['e1']);off.window.close();console.log('PASS service DOM: mixed payload, lost response/reload/exact replay, offline extras/quantity/note');})().catch(e=>{console.error(e);process.exit(1)});
