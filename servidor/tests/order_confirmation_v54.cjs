/* V54 simulated order acknowledgement tests; no production API or sales. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const src=fs.readFileSync(path.join(__dirname,'..','web','premium_online.js'),'utf8');
function extract(start,end){
 const a=src.indexOf(start),b=src.indexOf(end,a+start.length);
 assert(a>=0&&b>a,'Missing fragment '+start+' to '+end);
 return src.slice(a,b);
}
const helper=extract('async function refreshAfterConfirmedOrder(){','function completeCheckout(order){');
const checkoutCode=extract('async function checkout(){','async function exportExcel(){');
const guardCode=extract('async function guardOfflineDraftDuplicate(){','async function checkout(){');
const syncCode=extract('async function syncOfflineOrder(id){','async function refreshAfterConfirmedOrder(){');
function checkout(d){return new Function('d',
 "const {state,can,guardOfflineDraftDuplicate,serial,totalCart,draftSave,render,api,completeCheckout,refreshAfterConfirmedOrder,notice,errText,reconcilePending}=d;"+
 checkoutCode+"return {checkout,retryPending};")(d)}
function guard(d){return new Function('d',
 "const {state,totalCart,window}=d;"+guardCode+"return guardOfflineDraftDuplicate;")(d)}
function refresh(d){return new Function('d',
 "const {refresh,notice}=d;"+helper+"return refreshAfterConfirmedOrder;")(d)}
function offline(d){return new Function('d',
 "const {offlineScope,offlineStore,state,navigator,window,mxn,api,notice,refreshAfterConfirmedOrder,showOfflineOutbox,errText}=d;"+
 syncCode+"return syncOfflineOrder;")(d)}
async function run(){
 const messages=[];let attempts=0,refreshes=0,completed=0;
 const state={bid:'biz-demo',role:'owner',me:{user:{id:'owner-demo'}},cart:[
  {product_id:'p1',quantity:1,extra_ids:[],note:'',subtotal:9500}
 ],mode:'here',tableId:'table1',customer:'Prueba',pendingSubmission:null,orderKey:null,draftPersisted:true,offline:false};
 const save=()=>{state.draftPersisted=true};
 const uiRefresh=refresh({refresh:async()=>{refreshes++;throw Error('Refresh failed after confirmation')},
  notice:(...args)=>messages.push(args)});
 await uiRefresh();
 assert.equal(refreshes,1);
 assert(messages.some(x=>String(x[0]).includes('Pedido confirmado')));
 const deps={state,can:(...roles)=>roles.includes('owner'),guardOfflineDraftDuplicate:async()=>{},serial:()=> 'v54-confirm-key-00001',
  totalCart:()=>9500,draftSave:save,render:()=>{},
  api:async()=>{attempts++;return {order:{id:'confirmed-1',folio:7}}},
  completeCheckout:order=>{completed++;state.pendingSubmission=null;state.cart=[];state.orderKey=null},
  refreshAfterConfirmedOrder:uiRefresh,notice:(...args)=>messages.push(args),errText:e=>e.message,
  reconcilePending:async()=>false};
 await checkout(deps).checkout();
 assert.equal(attempts,1);assert.equal(completed,1);
 assert.equal(state.pendingSubmission,null);
 assert.equal(state.cart.length,0);
 assert.equal(refreshes,2);
 Object.assign(state,{cart:[{product_id:'p1',quantity:1,extra_ids:[],note:'',subtotal:9500}],
  pendingSubmission:null,orderKey:null});
 deps.api=async()=>{attempts++;const e=Error('Price changed');e.httpStatus=422;throw e};
 await assert.rejects(checkout(deps).checkout(),/Corrige el carrito/);
 assert.equal(state.pendingSubmission,null);
 assert.equal(state.cart.length,1);
 deps.api=async()=>{attempts++;throw Object.assign(Error('timeout'),{name:'AbortError'})};
 await assert.rejects(checkout(deps).checkout(),/timeout/);
 assert(state.pendingSubmission?.client_key);
 deps.api=async()=>{attempts++;return {order:{id:'confirmed-after-timeout',folio:8}}};
 await checkout(deps).retryPending();
 assert.equal(state.pendingSubmission,null);
 assert.equal(completed,2);
 const pending={status:'pending_review',payload:{mode:'here',table_id:'table1',
  customer:'Prueba',expected_total_cents:9500,lines:[{product_id:'p1',quantity:1,extra_ids:[],note:''}]}};
 const w={indexedDB:{},KiosTapOfflineStore:{list:async()=>[pending]}};
 Object.assign(state,{cart:[{product_id:'p1',quantity:1,extra_ids:[],note:'',subtotal:9500}],
  mode:'here',tableId:'table1',customer:'Prueba'});
 const block=guard({state,totalCart:()=>9500,window:w});
 await assert.rejects(block(),/coincide con un pedido offline pendiente/);
 w.KiosTapOfflineStore.list=async()=>[{...pending,status:'confirmed'}];await block();
 w.KiosTapOfflineStore.list=async()=>[{...pending,payload:{...pending.payload,table_id:'different'}}];await block();
 let row={id:'00000000-0000-4000-8000-000000000009',status:'uncertain',
  payload:{...pending.payload,client_key:'00000000-0000-4000-8000-000000000009'}};
 const marks=[];let get=0,post=0,present=0;
 const storage={list:async()=>[row],mark:async(ctx,id,status,detail)=>{marks.push(status);row={...row,status,...detail};return row}};
 const env={offlineScope:()=>({userId:'owner-demo',bid:'biz-demo'}),offlineStore:()=>storage,state,
  navigator:{onLine:true},window:{confirm:()=>true},mxn:n=>'$'+n/100,
  api:async(url,method)=>{if(method==='POST'){post++;return {order:{id:'unexpected',folio:99}}}
   get++;return {found:true,order:{id:'already-in-server',folio:11}}},
  notice:(...args)=>messages.push(args),refreshAfterConfirmedOrder:uiRefresh,
  showOfflineOutbox:async()=>{present++},errText:e=>e.message};
 await offline(env)(row.id);
 assert.equal(get,1);assert.equal(post,0);
 assert.equal(row.status,'confirmed');
 assert.deepEqual(marks,['uncertain','confirmed']);
 assert.equal(present,1);
 row={...row,status:'pending_review'};marks.length=0;
 env.api=async(url,method)=>{if(method==='POST'){post++;const e=Error('Quote changed');e.httpStatus=422;throw e}
   get++;return {found:false}};
 await assert.rejects(offline(env)(row.id),/Quote changed/);
 assert.equal(row.status,'needs_review');
 assert.deepEqual(marks,['uncertain','needs_review']);
 // Error reading IndexedDB does not permanently block online checkout if the
 // owner explicitly accepts the duplicate risk. Without consent, fail safely.
 const blockedStore={indexedDB:{},confirm:()=>false,KiosTapOfflineStore:{list:async()=>{throw Error('IDB blocked')}}};
 await assert.rejects(guard({state,totalCart:()=>9500,window:blockedStore})(),/Pedido cancelado/);
 blockedStore.confirm=()=>true;
 await guard({state,totalCart:()=>9500,window:blockedStore})();
 // Async duplicate lookup must never authorize a request after tenant switch.
 state.bid='original-business';state.pendingSubmission=null;state.orderKey=null;
 let postSwitch=0;
 const unsafe={...deps,api:async()=>{postSwitch++;return {order:{id:'unsafe',folio:19}}},
  guardOfflineDraftDuplicate:async()=>{state.bid='another-business'}};
 await assert.rejects(checkout(unsafe).checkout(),/Cambió el negocio/);
 assert.equal(postSwitch,0,'Tenant change must prevent POST');
 console.log('ORDER_CONFIRMATION_V54_ACK_REFRESH_OFFLINE_RETRY_OK');
}
run().catch(e=>{console.error(e);process.exitCode=1});
