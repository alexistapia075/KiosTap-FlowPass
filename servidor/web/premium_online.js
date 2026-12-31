/* Mesa Lista v0.9.5: interfaz premium, sesiones y autorización reales del servidor piloto.
   Los permisos NO dependen del HTML: cada ruta valida sesión, rol y negocio. */
(() => {
'use strict';
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const mxn=v=>new Intl.NumberFormat('es-MX',{style:'currency',currency:'MXN'}).format((Number(v)||0)/100);
const pesos=v=>Math.round(Number(String(v).replace(',','.'))*100);
const stamp=s=>{try{return new Date(s).toLocaleTimeString('es-MX',{hour:'2-digit',minute:'2-digit'})}catch{return '--:--'}};
const serial=()=>globalThis.crypto?.randomUUID?.()??'ml-'+Date.now()+'-'+Math.random().toString(36).slice(2);
let menuImportPreview=null;
let menuOCRAbortController=null;
/* KiosTap Simple is the default operator experience. The former dashboard
   stays available only at /classic for emergency compatibility and review. */
const SIMPLE_MODE=location.pathname!=='/classic';
const titles={overview:'Inicio',home_sales:'Inicio · ver ventas',home_notes:'Inicio · notas personales y de equipo',services:'Mis servicios',licenses:'Mis licencias',nfc:'Tarjetas NFC',dashboard:'Vista general',orders:'Tomar pedidos',catalog:'Menú en consulta',cashier:'Control de caja',finance:'Finanzas y análisis',kitchen:'Pantalla de cocina',history:'Historial de órdenes',products:'Administración del catálogo',staff:'Usuarios y contraseñas',settings:'Configuración del negocio',audit:'Registro de movimientos',platform:'Panel general',messages:'Mensajes'};
const roles={platform:'Administrador general',owner:'Dueño del negocio',cashier:'Cajero · consulta y cobro',kitchen:'Personal de cocina',waiter:'Mesero'};
const pages={platform:['services','platform','dashboard','orders','catalog','cashier','kitchen','history','products','staff','settings','audit'],owner:['services','dashboard','orders','catalog','cashier','kitchen','history','products','staff','settings','audit'],cashier:['services','catalog','cashier','history'],kitchen:['services','kitchen'],waiter:['services','orders','catalog','history']};
const symbols={services:'◈',nfc:'⌁',dashboard:'◫',orders:'✚',catalog:'☷',cashier:'▣',finance:'◫',kitchen:'♨',history:'▤',products:'⚙',staff:'♙',settings:'◈',audit:'≡',platform:'⌘',messages:'✉'};
let runDrag=null;
const state={historyPageIndex:0,productLayout:'grid3',kitchenNote:'',modules:null,token:null,me:null,businesses:[],bid:'',role:'',page:'dashboard',products:[],tables:[],tableId:'',orders:[],staff:[],audit:[],shift:null,platformBusinesses:[],platformNfcOrders:[],platformMessages:[],messages:[],messagesUnread:0,backupStatus:null,financeSummary:null,financeSettings:null,offlineReady:false,offlinePreparationError:'',offlinePreparing:false,financeTrends:null,financeInsights:null,financeTrendDays:7,financeDate:'',expanded:'',quantity:1,note:'',extraIds:new Set(),cart:[],mode:'here',customer:'',orderKey:null,pendingSubmission:null,lastSync:null,draftPersisted:true,editing:null,productPhotoPreviewUrl:'',autoProductPhotosEnabled:false,autoPhotoProgress:null,cashId:'',paidInput:'',modal:null,locked:false,connected:false,offline:!navigator.onLine,mobile:false,search:'',orderCategory:'',cartOpen:false,socket:null,poll:null,switching:false,registration:false,nfcOrder:null,nfcMenuUrl:'',showArchivedStaff:false,showPassword:false,simpleFilter:null,tabHidden:false,onlineCount:0,alertsEnabled:false,audioContext:null,heartbeat:null,reconnectTimer:null,retries:0,refreshing:false,production:false};
const can=(...r)=>r.includes(state.role), business=()=>state.businesses.find(x=>x.id===state.bid)||state.businesses[0]||{name:'Mesa Lista',slug:'',color:'#177b62'};
function notice(msg,bad=false){const root=$('#toast-zone');if(!root)return;const e=document.createElement('div');e.className='toast'+(bad?' error':'');e.textContent=msg;root.append(e);setTimeout(()=>e.remove(),4500)}
function errText(e){return e?.message||'Error inesperado'}
function showModal(html){$('#overlay').innerHTML=`<div class="cloud-modal-cover" data-op="dismiss"><div class="cloud-modal" role="dialog" aria-modal="true">${html}</div></div>`}
function closeModal(){
 if(state.modal==='menu-import'){
  menuImportPreview=null;
  if(menuOCRAbortController){menuOCRAbortController.abort();menuOCRAbortController=null;}
 }
 if(state.productPhotoPreviewUrl){URL.revokeObjectURL(state.productPhotoPreviewUrl);state.productPhotoPreviewUrl='';}
 state.modal=null;$('#overlay').innerHTML='';
}
function modalForm(title,description,body,button='Guardar') {showModal(`<header><h3>${esc(title)}</h3><button class="icon-btn" data-op="close-modal">✕</button></header><div class="modal-body"><p class="cloud-head-note">${esc(description)}</p><form id="cloud-form" class="cloud-form">${body}<button class="btn" type="submit">${esc(button)}</button></form></div>`)}
function status(status){const titles={pending:'Esperando pago',paid:'En preparación',ready:'Lista para entregar',delivered:'Entregado',cancelled:'Cancelado',refunded:'Devuelto',split:'Cuenta dividida'};return `<span class="cloud-pill ${esc(status)}">${esc(titles[status]||status)}</span>`}
function totalCart(){return state.cart.reduce((sum,x)=>sum+x.subtotal,0)}
function draftKey(){return 'mesa-lista-v093-draft-'+(state.me?.user?.id??'x')+'-'+state.bid}
function productDraftKey(){return 'kt-product-draft-v1-'+(state.me?.user?.id??'x')+'-'+state.bid}
function saveProductDraft(form){
 if(!form||form.id!=='cloud-form'||state.modal!=='product')return;
 const data={};
 for(const [key,value] of new FormData(form))if(key!=='photo_file'&&typeof value==='string')data[key]=value;
 data.available=!!form.elements.available?.checked;
 try{localStorage.setItem(productDraftKey(),JSON.stringify({editing:state.editing||null,savedAt:Date.now(),data}))}catch{}
}
function loadProductDraft(id){
 try{
  const saved=JSON.parse(localStorage.getItem(productDraftKey())||'null');
  if(!saved||saved.editing!==(id||null)||Date.now()-saved.savedAt>7*86400000)return null;
  return saved.data&&typeof saved.data==='object'?saved.data:null;
 }catch{return null}
}
function clearProductDraft(){try{localStorage.removeItem(productDraftKey())}catch{}}
function shouldProtectView(){
 return !!runDrag||state.mobile||state.cartOpen||!!state.modal||!!document.querySelector('#overlay .cloud-modal')||
 !!document.activeElement?.closest('input,textarea,select,[contenteditable="true"]');
}
function draftSave(){
 try {
  localStorage.setItem(draftKey(),JSON.stringify({cart:state.cart,mode:state.mode,customer:state.customer,kitchenNote:state.kitchenNote,
    tableId:state.tableId,orderKey:state.orderKey,pendingSubmission:state.pendingSubmission}));
  state.draftPersisted=true;
 }catch {state.draftPersisted=false;}
}
function draftLoad(){
 state.cart=[];state.pendingSubmission=null;state.orderKey=null;
 try {
  const d=JSON.parse(localStorage.getItem(draftKey())||'null');
  state.cart=Array.isArray(d?.cart)?d.cart.filter(x=>x.product_id&&Number.isInteger(x.quantity)&&x.quantity>0):[];
  state.tableId=typeof d?.tableId==='string'?d.tableId:'';
  state.mode=d?.mode==='takeout'?'takeout':'here';
  state.customer=String(d?.customer||'').slice(0,70);
  state.kitchenNote=String(d?.kitchenNote||'').slice(0,500);
  state.orderKey=typeof d?.orderKey==='string'?d.orderKey:null;
  const p=d?.pendingSubmission;
  if(p && typeof p.client_key==='string' && p.client_key.length>=12 &&
     p.payload?.client_key===p.client_key && Array.isArray(p.payload.lines)){
    state.pendingSubmission=p;state.orderKey=p.client_key;
  }
 }catch{state.cart=[];state.pendingSubmission=null}
}
function pendingNotice(){
 if(!state.pendingSubmission)return '';
 return `<div class="cloud-pending" role="status"><strong>${uiIcon("alert-triangle",18)} Pedido enviado sin confirmar</strong>
 <p>No sabemos todavía si el servidor lo recibió. Se conservan los artículos y una clave única para evitar duplicados. No cambies este carrito hasta verificarlo.</p>
 <div class="cloud-actions"><button class="btn btn-light" data-op="pending-check" ${state.offline?'disabled':''}>Comprobar si llegó</button>
 <button class="btn" data-op="pending-retry" ${state.offline?'disabled':''}>Verificar y reintentar</button></div></div>`;
}
function ensureNoPending(){if(state.pendingSubmission)throw Error('Hay un pedido sin confirmar. Compruébalo antes de modificar el carrito.');}
async function reconcilePending(){
 if(!state.pendingSubmission)return false;
 if(state.offline)throw Error('Necesitas conexión para comprobar el pedido.');
 const key=state.pendingSubmission.client_key;
 const result=await api('/businesses/'+encodeURIComponent(state.bid)+'/orders/by-client-key/'+encodeURIComponent(key));
 if(result.found){completeCheckout(result.order);notice('Pedido #'+String(result.order.folio).padStart(3,'0')+' localizado. No se duplicó.');return true;}
 return false;
}

/* V53: owner-reviewed outbox. Never sync automatically on a network event;
   a human checks provisional orders and confirms the upload once. */
const offlineStore=()=>{if(!window.KiosTapOfflineStore)throw Error('No se cargó el almacenamiento local. Actualiza KiosTap con internet.');return window.KiosTapOfflineStore};
function offlineCanTakeOrders(){
 return !!(state.me?.user?.id&&state.bid&&state.modules?.orders?.enabled&&
   (state.role==='owner'||(state.role==='waiter'&&allowedPages().includes('orders'))));
}
function offlineScope(){
 if(!offlineCanTakeOrders())
  throw Error('Esta cuenta necesita permiso de Tomar pedidos para revisar sus pedidos locales.');
 return {userId:state.me.user.id,bid:state.bid};
}
/* V59: offline readiness belongs to THIS browser/app storage partition.
 * Never infer readiness solely from online status or a service worker install. */
const OFFLINE_ASSETS_V59=['/sin-conexion','/offline.js','/offline_store_v53.js','/manifest.webmanifest'];
const OFFLINE_CACHE_V59='kiostap-static-v066-reliable';
function localOfflineContext(){
 try{
  const raw=localStorage.getItem('kt-offline-context-v53');
  const ctx=JSON.parse(raw||'null');
  const session=localStorage.getItem('kt-offline-session');
  if(!ctx||ctx.session!==session||ctx.bid!==state.bid||ctx.userId!==state.me?.user?.id||!Number.isFinite(ctx.savedAt))
   return null;
  if(Date.now()<ctx.savedAt-60000||Date.now()-ctx.savedAt>=86400000)return null;
  return ctx;
 }catch{return null}
}
async function verifyOfflineReady(){
 if(!('serviceWorker' in navigator)||!window.indexedDB||!window.caches||!window.KiosTapOfflineStore)return false;
 const ctx=localOfflineContext();
 if(!ctx)return false;
 try{
  const saved=await offlineStore().snapshot(ctx);
  if(!saved?.catalog||!Array.isArray(saved.catalog.products)||!Array.isArray(saved.catalog.tables))return false;
  const local=await offlineStore().readDraft(ctx);
  if(!local?.draft)return false;
  const cache=await caches.open(OFFLINE_CACHE_V59);
  for(const path of OFFLINE_ASSETS_V59)if(!await cache.match(path))return false;
  const controlled=navigator.serviceWorker.controller;
  if(!controlled||typeof MessageChannel==='undefined')return false;
  return await new Promise(resolve=>{
   const channel=new MessageChannel();
   const timer=setTimeout(()=>resolve(false),1800);
   channel.port1.onmessage=event=>{
    clearTimeout(timer);
    resolve(event.data?.version===66&&event.data?.cache===OFFLINE_CACHE_V59);
    channel.port1.close();
   };
   try{controlled.postMessage({type:'KIOS_TAP_OFFLINE_STATUS'},[channel.port2])}
   catch{clearTimeout(timer);resolve(false)}
  });
 }catch{return false}
}
async function prepareOfflineDevice(){
 if(!offlineCanTakeOrders())
  throw Error('Tu perfil no tiene permiso para preparar la toma de pedidos sin conexión.');
 if(!navigator.onLine)throw Error('Conecta internet para preparar el catálogo y los archivos sin conexión.');
 if(!('serviceWorker' in navigator)||!window.indexedDB||!window.caches)
  throw Error('Safari no permite preparar el almacenamiento seguro en este contexto. Abre KiosTap mediante el icono instalado o Safari con HTTPS.');
 const preparedBid=state.bid,uid=state.me?.user?.id;
 if(!uid)throw Error('Inicia sesión antes de preparar el modo offline.');
 const bid=encodeURIComponent(preparedBid);
 const [products,tables]=await Promise.all([
  api('/businesses/'+bid+'/products'),api('/businesses/'+bid+'/tables')
 ]);
 if(state.bid!==preparedBid||state.me?.user?.id!==uid)
  throw Error('El usuario o negocio cambió durante la preparación; inténtalo de nuevo.');
 const catalog={products:(products.products||[]).map(p=>({
  id:p.id,name:p.name,price_cents:p.price_cents,available:p.available,
  extras:(p.extras||[]).map(e=>({id:e.id,name:e.name,price_cents:e.price_cents}))})),
  tables:(tables.tables||[]).filter(t=>t.active).map(t=>({id:t.id,name:t.name}))};
 const existingSession=localStorage.getItem('kt-offline-session');
 const session=existingSession?.startsWith(uid+':')?existingSession:uid+':'+serial();
 const ctx={userId:uid,bid:preparedBid,name:business().name,session,
            draftKey:draftKey(),savedAt:Date.now()};
 // Preserve existing outbox and drafts for this business/user; never reset IDB.
 await offlineStore().prepare(ctx,catalog);
 if(!await offlineStore().readDraft(ctx)){
  let legacy=null;
  try{legacy=JSON.parse(localStorage.getItem(ctx.draftKey)||'null')}catch{}
  await offlineStore().writeDraft(ctx,legacy&&Array.isArray(legacy.cart)?legacy:offlineStore().baseDraft(),0);
 }
 try{await navigator.storage?.persist?.()}catch{}
 const registration=await navigator.serviceWorker.register('/sw.js',{updateViaCache:'none'});
 await registration.update();
 await navigator.serviceWorker.ready;
 if(!registration.active)throw Error('El servicio offline aún no está activo. Reabre KiosTap con internet.');
 // Cache installation may race on iPhone with a previously installed worker:
 // force required resources into the current versioned cache and verify each.
 const cache=await caches.open(OFFLINE_CACHE_V59);
 await cache.addAll(OFFLINE_ASSETS_V59.map(path=>new Request(path,{cache:'reload'})));
 for(const path of OFFLINE_ASSETS_V59){
  const response=await cache.match(path);
  if(!response?.ok)throw Error('No se guardó el archivo offline '+path);
 }
 const snapshot=await offlineStore().snapshot(ctx);
 const local=await offlineStore().readDraft(ctx);
 if(!snapshot?.catalog||!local?.draft)
  throw Error('No se confirmó el catálogo o el borrador local. Revisa el almacenamiento.');
 // In-flight preparation must never reauthorize a different business or user.
 if(state.bid!==preparedBid||state.me?.user?.id!==uid||!offlineCanTakeOrders())
  throw Error('Cambió la sesión durante la preparación. No se activó el acceso local.');
 // This authorization is only committed once the WHOLE preparation passed.
 localStorage.setItem('kt-offline-session',session);
 localStorage.setItem('kt-offline-context-v53',JSON.stringify(ctx));
 sessionStorage.setItem('kt-offline-context',JSON.stringify(ctx));
 state.offlineReady=await verifyOfflineReady();
 return {products:catalog.products.length,tables:catalog.tables.length,
         pendingActivation:!state.offlineReady,
         validUntil:new Date(ctx.savedAt+86400000)};
}
/* V60: automatic local-first preparation, without a manual button.
 * One job per active session; a fresh online login or catalog update schedules
 * a safe refresh. Failure does not clear the previous cache, drafts or outbox.
 * This does not make never-signed-in devices magically usable without internet.
 */
const OFFLINE_AUTO_CHECK_MS=5*60*1000;
const OFFLINE_AUTO_RETRY_MS=90*1000;
let offlineAutoJob=null,offlineAutoNextRetry=0,offlineAutoLastCheck=0,offlineAutoLastScope='';
function offlineScopeStamp(){return state.me?.user?.id+':'+state.bid}
function offlineSnapshotMatches(snapshot){
 if(!snapshot?.catalog||!Array.isArray(snapshot.catalog.products)||!Array.isArray(snapshot.catalog.tables))return false;
 if(!Array.isArray(state.products)||!Array.isArray(state.tables))return false;
 const simplifyProducts=rows=>rows.map(p=>[p.id,p.name,p.price_cents,
  !!p.available,(p.extras||[]).map(e=>[e.id,e.name,e.price_cents])]);
 const simplifyTables=rows=>rows.filter(t=>t.active!==false).map(t=>[t.id,t.name]);
 return JSON.stringify(simplifyProducts(snapshot.catalog.products))===
         JSON.stringify(simplifyProducts(state.products))&&
        JSON.stringify(simplifyTables(snapshot.catalog.tables))===
         JSON.stringify(simplifyTables(state.tables));
}
function paintOfflineStatus(){
 if(state.page==='services'&&!state.mobile&&!state.modal&&!shouldProtectView())render();
}
async function ensureOfflineAutomatically(reason='session',force=false){
 if(!offlineCanTakeOrders()||!navigator.onLine||!state.token||state.offline)return false;
 if(offlineAutoJob){
  // A user might switch businesses while the previous job is in flight.
  return offlineAutoJob.then(()=>{
   if(offlineCanTakeOrders()&&navigator.onLine&&offlineScopeStamp()!==offlineAutoLastScope)
    scheduleOfflineAuto('new-business');
   return state.offlineReady;
  });
 }
 const scope=offlineScopeStamp();
 if(scope!==offlineAutoLastScope){offlineAutoLastScope=scope;offlineAutoLastCheck=0;offlineAutoNextRetry=0}
 const now=Date.now();
 if(!force&&(now<offlineAutoNextRetry||now-offlineAutoLastCheck<OFFLINE_AUTO_CHECK_MS))return state.offlineReady;
 offlineAutoLastCheck=now;
 offlineAutoJob=(async()=>{
  try{
   state.offlinePreparing=true;state.offlinePreparationError='';
   // A previously healthy cache may remain valid if fresh and identical to
   // current server catalog. Never overwrite the offline outbox on refresh.
   const ready=await verifyOfflineReady();
   let upToDate=false;
   if(ready&&!force){
    const context=localOfflineContext();
    if(context){
     const snapshot=await offlineStore().snapshot(context);
     upToDate=!!snapshot&&Date.now()-snapshot.savedAt<OFFLINE_AUTO_CHECK_MS&&
              Date.now()-context.savedAt<20*60*60*1000&&offlineSnapshotMatches(snapshot);
    }
   }
   if(scope!==offlineScopeStamp())return false;
   if(upToDate){state.offlineReady=true;return true}
   const result=await prepareOfflineDevice();
   if(scope!==offlineScopeStamp())return false;
   state.offlineReady=!result.pendingActivation;
   offlineAutoNextRetry=0;
   // On iOS a newly installed worker can take control only after re-opening.
   // That is not a successful offline-ready state.
   if(result.pendingActivation)
    state.offlinePreparationError='Safari está activando el modo offline. Reabre KiosTap con internet para completar la preparación.';
   return state.offlineReady;
  }catch(e){
   if(scope===offlineScopeStamp()){
    state.offlinePreparationError=errText(e);
    offlineAutoNextRetry=Date.now()+OFFLINE_AUTO_RETRY_MS;
    state.offlineReady=await verifyOfflineReady().catch(()=>false);
   }
   return false;
  }finally{
   if(scope===offlineScopeStamp()){state.offlinePreparing=false;paintOfflineStatus()}
   offlineAutoJob=null;
   if(scope!==offlineScopeStamp()&&offlineCanTakeOrders()&&navigator.onLine)
    scheduleOfflineAuto('account-change');
  }
 })();
 return offlineAutoJob;
}
function scheduleOfflineAuto(reason='session'){
 if(!offlineCanTakeOrders()||!navigator.onLine||state.offline)return;
 // Yield to first paint. Never keep authentication blocked by SW / IDB.
 setTimeout(()=>{ensureOfflineAutomatically(reason).catch(()=>{})},200);
}
async function showOfflineDeviceStatus(){
 const scope=offlineScopeStamp(),ctx=offlineScope();
 const [ready,rows]=await Promise.all([verifyOfflineReady(),offlineStore().list(ctx)]);
 if(scope!==offlineScopeStamp())return;
 state.offlineReady=ready;
 const context=localOfflineContext();
 const pending=rows.filter(x=>!['confirmed','discarded'].includes(x.status)).length;
 const stamp=value=>esc(new Date(value).toLocaleString('es-MX'));
 state.modal='offline-status';
 showModal('<header><h3>Pedidos sin conexión</h3><button class="icon-btn" data-op="close-modal" aria-label="Cerrar">✕</button></header><div class="modal-body">'+
  '<p><strong>'+ (ready?'Dispositivo preparado':'Preparación pendiente o caducada')+'</strong></p>'+
  (context?'<p>Última preparación: '+stamp(context.savedAt)+'<br>Válido hasta: '+stamp(context.savedAt+86400000)+'</p>':'<p>Abre KiosTap con internet para preparar esta instalación.</p>')+
  '<p>Pedidos pendientes: <strong>'+pending+'</strong></p><p>Los pedidos locales no están cobrados ni enviados a cocina. Al recuperar internet, revisa y sincroniza cada pedido.</p>'+
  '<p>La autorización local dura 24 horas y se renueva al usar KiosTap con internet. Safari y la aplicación instalada tienen almacenamiento separado.</p>'+
  '<div class="cloud-actionbar"><button class="btn" data-op="offline-prepare" '+(!navigator.onLine?'disabled':'')+'>Preparar este dispositivo</button><button class="btn btn-light" data-op="offline-review">Revisar pedidos locales</button><button class="btn btn-light" data-op="offline-open">Abrir pedidos locales</button></div><small>KiosTap V66</small></div>');
}
async function showOfflineOutbox(){
 const ctx=offlineScope(),rows=await offlineStore().list(ctx);
 const pending=rows.filter(x=>!['confirmed','discarded'].includes(x.status)).length;
 state.modal='offline-outbox';
 const labels={pending_review:'Pendiente de revisión',uncertain:'Envío incierto · verificar antes de repetir',
  needs_review:'Requiere revisión',confirmed:'Confirmado en KiosTap',discarded:'Descartado tras revisión'};
 const visible=[...rows.filter(x=>!['confirmed','discarded'].includes(x.status)).reverse(),...rows.filter(x=>['confirmed','discarded'].includes(x.status)).slice(-80).reverse()];
 const cards=visible.map(x=>{
  const total=mxn(x.payload.expected_total_cents),summary=x.summary.map(z=>esc(z.quantity+' × '+z.name)).join(' · ');
  const stamp=new Date(x.createdAt).toLocaleString('es-MX');
  return '<article class="kt53-outbox-item"><strong>Pedido local · '+esc(stamp)+'</strong>'+
   '<span class="kt53-outbox-status">'+esc(labels[x.status]||'Pendiente')+'</span>'+
   '<p>'+summary+'</p><b>Total estimado: '+total+'</b>'+
   (x.lastError?'<p class="kt53-outbox-error">'+esc(x.lastError)+'</p>':'')+
   (x.folio?'<p>Folio confirmado #'+esc(x.folio)+'</p>':'')+
   (!['confirmed','discarded'].includes(x.status)?'<button type="button" class="btn" data-op="offline-sync" data-id="'+esc(x.id)+'" '+
     (state.offline?'disabled':'')+'>Verificar y sincronizar</button>'+
     '<button type="button" class="btn btn-light" data-op="offline-discard" data-id="'+esc(x.id)+'" '+(state.offline?'disabled':'')+'>Descartar tras verificar</button>':'')+
   '</article>';
 }).join('');
 showModal('<header><h3>Pedidos offline · '+pending+' por revisar</h3><button class="icon-btn" data-op="close-modal" aria-label="Cerrar">✕</button></header>'+
  '<div class="modal-body"><p class="cloud-head-note">Solo aparecen pedidos guardados en ESTE dispositivo y por tu usuario y negocio. No son ventas cobradas ni comandas recibidas por cocina hasta que el servidor los confirme. Revisa cada pedido antes de sincronizar. Los precios y existencias pueden haber cambiado.</p>'+
  (state.offline?'<div class="cloud-alert">Sin internet: puedes revisar los pedidos, pero no enviarlos.</div>':'')+
  (cards||'<p>No hay pedidos offline guardados para este negocio y usuario.</p>')+'</div>');
}
async function discardOfflineOrder(id){
 const ctx=offlineScope(),bid=state.bid,storage=offlineStore();
 if(state.offline||!navigator.onLine)throw Error('Conéctate antes de descartar un pedido: debemos comprobar que no exista en el servidor.');
 const row=(await storage.list(ctx)).find(x=>x.id===id);
 if(!row||['confirmed','discarded'].includes(row.status))return showOfflineOutbox();
 const found=await api('/businesses/'+encodeURIComponent(bid)+'/orders/by-client-key/'+encodeURIComponent(id));
 if(found.found){
  await storage.mark(ctx,id,'confirmed',{orderId:found.order.id,folio:found.order.folio});
  notice('Este pedido ya existe en KiosTap; no se descartó ni duplicó.');
 }else{
  if(!window.confirm('El servidor no tiene este pedido. ¿DESCARTAR el registro local? No se enviará; consérvalo o recrea el pedido manualmente si todavía debe atenderse.'))return;
  await storage.mark(ctx,id,'discarded',{message:'Descartado explícitamente por el propietario tras verificar que no existe en el servidor'});
  notice('Pedido local descartado. Se conserva la referencia en el historial local.');
 }
 if(state.bid===bid)await showOfflineOutbox();
}

async function syncOfflineOrder(id){
 const ctx=offlineScope(),bid=state.bid,uid=state.me.user.id,storage=offlineStore();
 if(state.offline||!navigator.onLine)throw Error('Necesitas conexión para verificar el pedido');
 const row=(await storage.list(ctx)).find(x=>x.id===id);
 if(!row)throw Error('Pedido local no encontrado para este negocio');
 if(['confirmed','discarded'].includes(row.status))return showOfflineOutbox();
 if(!window.confirm('¿Enviar este pedido de '+mxn(row.payload.expected_total_cents)+'? Los precios y disponibilidad se validarán en el servidor; el pedido no estará cobrado.'))return;
 if(state.bid!==bid||state.me?.user?.id!==uid)throw Error('Cambió el negocio o la sesión. Vuelve a abrir la cola.');
 await storage.mark(ctx,id,'uncertain',{message:'Comprobando si el servidor recibió el pedido…'});
 let confirmedOrder=null;
 try{
  const base='/businesses/'+encodeURIComponent(bid);
  const known=await api(base+'/orders/by-client-key/'+encodeURIComponent(row.id));
  if(state.bid!==bid||state.me?.user?.id!==uid)throw Error('La sesión cambió durante la sincronización.');
  let order;
  if(known.found){order=known.order}
  else {
   const created=await api(base+'/orders','POST',row.payload);
   order=created.order;
  }
  if(!order?.id)throw Error('El servidor no confirmó el pedido. Revisa antes de reenviar.');
  await storage.mark(ctx,id,'confirmed',{orderId:order.id,folio:order.folio});
  confirmedOrder=order;
 }catch(e){
  const incompatible=[400,403,409,422].includes(e.httpStatus);
  await storage.mark(ctx,id,incompatible?'needs_review':'uncertain',{
   message:incompatible?'El servidor rechazó el pedido: '+errText(e)+'. Revisa precios, mesa y disponibilidad. No se envió de nuevo.':'No está confirmado: '+errText(e)+'. Verifica antes de repetir.'});
  try{if(state.bid===bid&&state.me?.user?.id===uid)await showOfflineOutbox()}catch{}
  throw e;
 }
 notice('Pedido local confirmado · folio #'+confirmedOrder.folio+'. No está cobrado.');
 await refreshAfterConfirmedOrder();
 if(state.bid===bid&&state.me?.user?.id===uid)await showOfflineOutbox();
}

/* V54: a successful server acknowledgement is final even if the next UI poll fails.
   Never reclassify a confirmed order as an uncertain POST due to refresh/render. */
async function refreshAfterConfirmedOrder(){
 try{await refresh(true)}
 catch(error){notice('Pedido confirmado por el servidor, pero no se actualizó la pantalla. Recarga o abre Historial; NO repitas el pedido.',true)}
}
function completeCheckout(order){
 const fromHome=homeDraftOpen();
 if(fromHome){
  state.homeDraft=false;state.simpleFilter=null;state.cartOpen=false;
  if(order?.id&&!state.orders.some(o=>o.id===order.id))state.orders.unshift(order)
 }
 state.cart=[];state.orderKey=null;state.pendingSubmission=null;state.customer='';state.kitchenNote='';state.tableId='';state.expanded='';
 draftSave();render();
 if(fromHome&&order?.id)focusRun(order.id);
 if(order){notice('Pedido #'+String(order.folio).padStart(3,'0')+' confirmado · Pagar en Caja');window.KiosTapSound?.emit('order',order.id||order.folio);}
}
function hdr(){return {'Content-Type':'application/json',...(state.token?{Authorization:'Bearer '+state.token}:{})}}
async function api(path,method='GET',payload){
 const ctrl=new AbortController();const timeout=setTimeout(()=>ctrl.abort(),path.endsWith('/auto-photo')?60000:14000);
 try{
  const res=await fetch('/api'+path,{method,headers:hdr(),body:payload===undefined?undefined:JSON.stringify(payload),signal:ctrl.signal,cache:'no-store'});
  const d=await res.json().catch(()=>({}));
  if(res.status===401 && state.token){await logout(false);throw Error('Tu sesión expiró. Inicia sesión nuevamente.');}
  if(!res.ok){const err=new Error(d.detail||d.error||('Error '+res.status));err.httpStatus=res.status;throw err;}
  state.offline=false;state.lastSync=new Date().toISOString();return d;
 }catch(e){
  if(e instanceof TypeError||e.name==='AbortError'){
   state.offline=true;
   // Never redirect after a potentially delivered POST: reconciliation first.
   if(method==='GET'&&state.offlineReady)setTimeout(()=>handoffToOfflineIfSafe(),0);
  }
  throw e;
 }
 finally{clearTimeout(timeout)}
}
let shieldLastCheck=0,shieldSeen=0;
async function checkShieldAlerts(){
 const user=state.me?.user?.id;
 if(!user||state.role==='platform'||!state.token||state.offline||document.hidden||Date.now()-shieldLastCheck<60000)return;
 shieldLastCheck=Date.now();
 try{
  const res=await fetch('/api/account/security/alerts',{cache:'no-store'});
  if(!res.ok||state.me?.user?.id!==user)return;
  const {latest}=await res.json();
  if(state.me?.user?.id!==user||!latest||latest.seq<=shieldSeen)return;
  shieldSeen=latest.seq;
  const root=document.getElementById('toast-zone');if(!root)return;
  document.getElementById('kt-shield-alert')?.remove();
  const alert=document.createElement('div'),link=document.createElement('a');
  alert.id='kt-shield-alert';alert.className='toast';alert.role='status';
  alert.style.pointerEvents='auto';
  link.href='/seguridad';link.style.color='inherit';link.style.textDecoration='underline';
  link.textContent='Nuevo acceso en '+latest.device+' · Revisar sesiones';
  alert.append(link);root.append(alert);
  setTimeout(()=>alert.remove(),15000);
 }catch{}
}
document.addEventListener('visibilitychange',checkShieldAlerts);
setInterval(checkShieldAlerts,60000);
function displayAuth(){document.getElementById('kt-shield-alert')?.remove();shieldLastCheck=0;shieldSeen=0;operatorLive.reset();document.body.dataset.role='locked';state.page='login';$('#overlay').innerHTML='';$('#app').innerHTML=`<main class="kt38-auth-page"><div class="kt38-auth-shell"><section class="kt38-auth-form-column"><div class="kt38-brand"><span class="kt38-brand-icon"><img src="/kiostap-logo-official-64.png?v=40" alt="Logotipo oficial de KiosTap" width="42" height="42" decoding="async"></span><strong>KiosTap</strong><span class="kt38-brand-dot" aria-hidden="true"></span><small>FlowPass</small></div><div class="kt38-form-box"><p class="kt38-eyebrow">${state.registration?'COMIENZA CON KIOSTAP':'TU ESPACIO DE TRABAJO'}</p><h1>${state.registration?'Crea tu negocio':'Bienvenido'}</h1><p class="kt38-subtitle">${state.registration?'Prepara tu espacio para empezar.':'Accede a tu negocio'}</p>
    <form id="login-form" class="cloud-form">
      ${state.registration?`<label>Nombre del negocio<input class="auth-input" name="business_name" required minlength="2" maxlength="100" placeholder="Ej. Café Aurora"></label><label>Enlace del negocio<input class="auth-input" name="slug" pattern="[a-z0-9][a-z0-9-]{2,50}" required placeholder="cafe-aurora"></label><label>Tu nombre<input class="auth-input" name="name" required minlength="2" placeholder="Nombre del dueño"></label>`:''}
      <label>Correo electrónico<input class="auth-input" type="email" name="email" required autocomplete="username" placeholder="tu@negocio.com"></label>
      <label>Contraseña<span class="kt38-password-wrap"><input id="kt38-password" class="auth-input" type="password" name="password" required minlength="${state.registration?12:1}" autocomplete="${state.registration?'new-password':'current-password'}" placeholder="${state.registration?'Mínimo 12 caracteres':'Tu contraseña personal'}"><button type="button" class="kt38-show-password" data-op="auth-password-toggle" aria-label="Mostrar contraseña" aria-pressed="false" title="Mostrar contraseña"><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z"/><circle cx="12" cy="12" r="2.8"/></svg></button></span></label>
      ${state.registration?'':`<label>Código de seguridad (si lo activaste)<input class="auth-input" name="otp" maxlength="16" autocomplete="one-time-code" autocapitalize="none" spellcheck="false" placeholder="Autenticador o recuperación"></label>`}
      ${state.registration?`<label class="legal-check"><input type="checkbox" name="accept_terms" value="true" required> Acepto los <a href="/terminos" target="_blank" rel="noopener">Términos del servicio</a></label><label class="legal-check"><input type="checkbox" name="acknowledge_privacy" value="true" required> Confirmo que leí el <a href="/privacidad" target="_blank" rel="noopener">Aviso de privacidad</a></label>`:''}
      <button type="submit" class="btn kt38-submit">${state.registration?'Crear mi cuenta':'Iniciar sesión →'}</button></form>
    <div class="cloud-login-extra"><button class="btn btn-light kt38-register-cta" data-op="auth-toggle">${state.registration?'Ya tengo una cuenta':'QUIERO HACERME CLIENTE DE KIOSTAP'}</button><button class="btn btn-light" data-op="auth-guest">Soy cliente · Explorar negocios</button><a class="btn btn-light" href="/cliente">Mi perfil de cliente</a><a class="btn btn-light" href="/platform/console">Centro administrativo</a></div>

<p class="kt38-auth-footer"><a href="/privacidad" target="_blank" rel="noopener">Aviso de privacidad</a><span aria-hidden="true">·</span><a href="/terminos" target="_blank" rel="noopener">Términos y condiciones</a></p>
<p class="kt38-auth-help">El acceso de empleados lo administra cada negocio.${state.production?'':' Para pruebas públicas, utiliza datos ficticios.'}</p>
</div></section>
<aside class="kt38-security-panel" aria-label="KiosTap y FlowPass: acceso seguro">
<div class="kt38-security-art" aria-hidden="true"><svg viewBox="0 0 300 290" xmlns="http://www.w3.org/2000/svg" role="presentation">
<defs><linearGradient id="kt38-cloud-grad" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#d8fbef"/><stop offset="1" stop-color="#a3e9e2"/></linearGradient><linearGradient id="kt38-lock-grad" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#66dfb3"/><stop offset=".52" stop-color="#2ecaa3"/><stop offset="1" stop-color="#23bed0"/></linearGradient><linearGradient id="kt38-bail-grad" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#9cffe2"/><stop offset="1" stop-color="#14a77c"/></linearGradient><filter id="kt38-glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="12"/></filter></defs>
<ellipse cx="154" cy="255" rx="63" ry="12" fill="#31b99b" opacity=".20" filter="url(#kt38-glow)"/>
<path d="M59 175c-25 0-43-19-43-42 0-24 19-43 43-43 5 0 10 1 15 2 13-36 43-56 78-56 42 0 74 27 82 64 29-2 49 21 49 48 0 27-22 48-50 48H67c-4 0-6-1-8-1Z" fill="url(#kt38-cloud-grad)" opacity=".83"/>
<path d="M115 143v-26c0-26 17-43 40-43s40 17 40 43v26" stroke="#31bd9c" stroke-width="18" stroke-linecap="round" fill="none"/>
<path d="M115 143v-26c0-26 17-43 40-43s40 17 40 43v26" stroke="url(#kt38-bail-grad)" stroke-width="12" stroke-linecap="round" fill="none"/>
<rect x="98" y="138" width="114" height="95" rx="22" fill="url(#kt38-lock-grad)"/><rect x="100" y="140" width="110" height="91" rx="20" fill="none" stroke="#d5fff1" opacity=".5" stroke-width="2"/>
<circle cx="155" cy="183" r="25" fill="#e7fff6" opacity=".93"/><path d="m144 184 8 8 15-17" stroke="#22ba91" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
</svg></div><div class="kt38-security-message"><strong>Acceso seguro</strong><span>Tu negocio, siempre conectado.</span></div><div class="kt38-security-footer">KiosTap <span aria-hidden="true">·</span> FlowPass</div>
</aside></div></main>`}
async function login(form){const f=Object.fromEntries(new FormData(form));const response=state.registration?await api('/register','POST',{...f,accept_terms:f.accept_terms==='true',acknowledge_privacy:f.acknowledge_privacy==='true',template:'blank'}):await api('/login','POST',{email:f.email,password:f.password,otp:f.otp||''});state.token=response.token;try{sessionStorage.setItem('mesa-v093-token',state.token);sessionStorage.setItem('ml-cloud-token',state.token)}catch{}await authenticate();notice('Sesión iniciada correctamente')}
async function authenticate(){const previousBid=state.bid||new URLSearchParams(location.search).get('business');const me=await api('/me');state.me=me;checkShieldAlerts();try{const active=localStorage.getItem('kt-offline-session');if(!active?.startsWith(me.user.id+':')){localStorage.setItem('kt-offline-session',me.user.id+':'+serial());sessionStorage.removeItem('kt-offline-context')}}catch{};state.businesses=me.businesses||[];state.role=me.user?.is_platform_admin?'platform':'';
if(state.role==='platform' && location.protocol!=='file:'){try{sessionStorage.setItem('kt-platform-token',state.token);sessionStorage.removeItem('mesa-v093-token');sessionStorage.removeItem('ml-cloud-token')}catch{} location.replace('/platform/console');return;}
if(!state.businesses.length){throw Error('Tu cuenta no tiene negocios activos. Pide acceso al dueño.');}
state.bid=state.businesses.some(b=>b.id===previousBid)?previousBid:state.businesses[0].id;
state.role=me.user?.is_platform_admin?'platform':business().role;
state.page=state.role==='platform'?'platform':can('owner')&&new URLSearchParams(location.search).get('view')==='licenses'?'licenses':'services';state.cart=[];draftLoad();await loadModules();if(state.page==='services')state.page=initialSection();if(state.page==='overview')loadHome(true);if(can('owner','platform'))await loadNfcOrder().catch(()=>{state.nfcOrder=null});await refresh(true);if(state.modules?.orders?.enabled&&canWatchOrders())connect();
 verifyOfflineReady().then(ready=>{if(state.me?.user?.id===me.user.id){state.offlineReady=ready;paintOfflineStatus();scheduleOfflineAuto('login')}}).catch(()=>scheduleOfflineAuto('login'));if(state.pendingSubmission)notice('Recuperamos un envío sin confirmar. Revísalo en Pedidos.',true);}
async function logout(server=true){try{localStorage.removeItem('kt-offline-session');localStorage.removeItem('kt-offline-context-v53');sessionStorage.removeItem('kt-offline-context')}catch{};const old=state.token;stopLive();clearBusinessData();state.token=null;state.me=null;state.businesses=[];state.bid='';state.cart=[];state.role='';state.offlineReady=false;state.offlinePreparing=false;state.offlinePreparationError='';state.orderKey=null;state.pendingSubmission=null;state.shift=null;state.modules=null;try{sessionStorage.removeItem('mesa-v093-token');sessionStorage.removeItem('ml-cloud-token')}catch{}if(server&&old){try{await fetch('/api/logout',{method:'POST',headers:{Authorization:'Bearer '+old}})}catch{}}displayAuth()}
function stopLive(){
 if(state.heartbeat)clearInterval(state.heartbeat);state.heartbeat=null;
 if(state.reconnectTimer)clearTimeout(state.reconnectTimer);state.reconnectTimer=null;
 if(state.socket){try{state.socket.close()}catch{}state.socket=null}
 if(state.poll)clearInterval(state.poll);state.poll=null;
 state.connected=false;state.onlineCount=0;
}
// KiosTap Live: one visual queue per signed-in business, independent of page renders.
const operatorLive=(()=>{
 let baseline=null,scope='',queue=[],current=null,timer,host,enabled=true;
 try{enabled=localStorage.getItem('kt-live-operator')!=='off'}catch{}
 const labels={unpaid:'Por cobrar',preparing:'En cocina',ready:'Listo para entregar'};
 const colors={unpaid:'#ffce81',preparing:'#99ceff',ready:'#86efb3'};
 function allowed(stage){
  return stage==='unpaid'?can('owner','platform','cashier','waiter'):
   stage==='preparing'?can('owner','platform','kitchen'):can('owner','platform','cashier','waiter','kitchen');
 }
 function setting(cls){
  if(!SIMPLE_MODE||!state.modules?.orders?.enabled||!canWatchOrders())return '';
  return '<button type="button" class="'+cls+'" data-op="toggle-live" aria-pressed="'+enabled+'">KiosTap Live · '+(enabled?'Activado':'Desactivado')+'</button>';
 }
 function dismiss(){
  clearTimeout(timer);current=null;host?.remove();
 }
 function reset(){
  dismiss();queue=[];baseline=null;scope='';
 }
 function toggle(){
  enabled=!enabled;reset();
  try{localStorage.setItem('kt-live-operator',enabled?'on':'off')}catch{}
  document.querySelectorAll('[data-op="toggle-live"]').forEach(btn=>{
   btn.textContent='KiosTap Live · '+(enabled?'Activado':'Desactivado');
   btn.setAttribute('aria-pressed',String(enabled));
  });
  if(enabled)sync(state.orders);
 }
 function build(){
  const style=document.createElement('style');
  style.textContent=`
   #kt-live-island{position:fixed;top:calc(12px + env(safe-area-inset-top,0px));left:50%;transform:translateX(-50%);
    box-sizing:border-box;width:min(382px,calc(100vw - 24px));display:flex;align-items:center;z-index:99990;
    background:#101513f5;border:1px solid #ffffff26;border-radius:36px;box-shadow:0 12px 36px #001d1933,0 2px 6px #0002;
    padding:7px;backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px)}
   #kt-live-island button{all:unset;display:flex;align-items:center;cursor:pointer;min-height:44px;
    font:600 15px/1.3 system-ui;color:white;border-radius:28px;box-sizing:border-box;touch-action:manipulation}
   #kt-live-island button:focus-visible{outline:2px solid white}
   #kt-live-island button:first-child{flex:1;gap:11px;min-width:0;overflow-wrap:anywhere}
   #kt-live-island button:last-child{justify-content:center;width:44px;color:#cbd5d1;font-size:23px}
   #kt-live-island small{display:block;font:650 12px/1.5 system-ui;color:var(--signal)}
   #kt-live-island i{display:grid;place-items:center;width:44px;height:44px;flex:none;
    border-radius:50%;background:var(--signal);color:#102118;font:700 21px system-ui}
   #kt-live-island button:hover{background:#ffffff0e}
   .kt-run-order.kt-live-focus{outline:3px solid #22b877;outline-offset:3px}
   @media(prefers-reduced-motion:no-preference){
    #kt-live-island{animation:ktLiveIn .28s ease-out}
    @keyframes ktLiveIn{from{opacity:0;transform:translate(-50%,-30%) scale(.91)}}}
  `;
  document.head.append(style);
  const el=document.createElement('aside');
  el.id='kt-live-island';el.setAttribute('aria-label','KiosTap Live');
  el.innerHTML='<button type="button"><i aria-hidden="true"></i><span role="status" aria-atomic="true"><small></small><span></span></span></button><button type="button" aria-label="Cerrar aviso">×</button>';
  el.lastElementChild.onclick=advance;
  el.firstElementChild.onclick=()=>{
   if(!current)return;
   if(shouldProtectView()){notice('Termina la acción actual para abrir el pedido.');return}
   const {id,stage}=current;
   if(!valid()||!state.orders.some(o=>o.id===id&&homeStage(o)===stage)){advance();return}
   state.simpleFilter=null;
   advance();
   navigate('services').catch(e=>notice(errText(e),true));
   const card=Array.from(document.querySelectorAll('.kt-run-order')).find(x=>x.dataset.ticket===String(id));
   if(card){
    card.scrollIntoView({block:'center'});card.classList.add('kt-live-focus');
    setTimeout(()=>card.classList.remove('kt-live-focus'),3500);
   }
  };
  return el;
 }
 function valid(){
  return SIMPLE_MODE&&state.token&&state.bid&&!state.offline&&state.modules?.orders?.enabled&&canWatchOrders();
 }
 function advance(){dismiss();show()}
 function show(){
  if(current||!queue.length||document.hidden||!valid())return;
  current=queue.shift();
  if(!host)host=build();
  const {stage,folio}=current;
  host.style.setProperty('--signal',colors[stage]);
  host.querySelector('i').textContent=({unpaid:'$',preparing:'◷',ready:'✓'})[stage];
  host.querySelector('small').textContent='KiosTap Live · '+labels[stage];
  host.querySelector('span span').textContent='Pedido #'+String(folio).padStart(3,'0')+'  ›';
  document.body.append(host);
  timer=setTimeout(advance,6000);
 }
 function sync(orders){
  if(!enabled||!valid()){reset();return}
  const key=JSON.stringify([state.bid,state.me?.user?.id,state.role]);
  if(scope!==key){reset();scope=key}
  const stages=new Map();
  for(const o of orders){
   const stage=homeStage(o);
   if(!stage||!allowed(stage))continue;
   stages.set(o.id,stage);
   if(baseline&&baseline.get(o.id)!==stage)queue.push({id:o.id,stage,folio:o.folio});
  }
  baseline=stages;
  const relevant=item=>stages.get(item.id)===item.stage;
  queue=queue.filter(relevant);
  if(current&&!relevant(current))dismiss();
  show();
 }
 return {reset,sync,setting,toggle,active:()=>enabled&&!!baseline&&valid()&&!document.hidden};
})();

function sound(){
 if(!state.alertsEnabled)return;
 try{
  const ctx=state.audioContext;
  if(!ctx||ctx.state!=='running')return;
  for(let n=0;n<2;n++){
   const oscillator=ctx.createOscillator(),gain=ctx.createGain();
   oscillator.type='sine';oscillator.frequency.value=n===0?784:988;
   gain.gain.setValueAtTime(.0001,ctx.currentTime+n*.17);
   gain.gain.exponentialRampToValueAtTime(.12,ctx.currentTime+n*.17+.012);
   gain.gain.exponentialRampToValueAtTime(.0001,ctx.currentTime+n*.17+.14);
   oscillator.connect(gain);gain.connect(ctx.destination);
   oscillator.start(ctx.currentTime+n*.17);oscillator.stop(ctx.currentTime+n*.17+.16);
  }
 }catch{}
}
async function activateAlerts(){
 try{
  const Ctor=window.AudioContext||window.webkitAudioContext;
  if(!Ctor)throw Error('Este navegador no permite reproducir avisos');
  if(!state.audioContext)state.audioContext=new Ctor();
  await state.audioContext.resume();
  if(state.audioContext.state!=='running')throw Error('Safari bloqueó el audio: toca nuevamente el botón');
  state.alertsEnabled=true;sound();render();notice('Avisos sonoros activados en este dispositivo');
 }catch(e){notice(errText(e),true)}
}
function reconnectLater(ws){
 if(state.socket!==ws||!state.token)return;
 state.connected=false;state.onlineCount=0;connectionIndicator();
 if(!navigator.onLine)return;
 if(state.reconnectTimer)clearTimeout(state.reconnectTimer);
 const delay=Math.min(30000,1800*Math.pow(1.6,Math.min(state.retries++,7)));
 state.reconnectTimer=setTimeout(()=>{state.reconnectTimer=null;if(state.socket===ws&&state.token)connect()},delay);
}
function connect(){
 stopLive();
 if(!state.token||!state.bid||!canWatchOrders())return;
 const wsPath=(location.protocol==='https:'?'wss://':'ws://')+location.host+'/api/live/'+encodeURIComponent(state.bid);
 try{
  const ws=new WebSocket(wsPath);state.socket=ws;
  ws.onopen=()=>{
   ws.send(JSON.stringify({token:state.token}));
   state.heartbeat=setInterval(()=>{if(ws.readyState===WebSocket.OPEN)ws.send('ping')},12000);
  };
  ws.onmessage=e=>{
   let data={};try{data=JSON.parse(e.data)}catch{}
   if(data.business_id!==state.bid)return;
   if(data.type==='connected'){
     state.connected=true;state.retries=0;
     state.onlineCount=Number(data.payload?.online)||1;connectionIndicator();return;
   }
   if(data.type==='pong')return;
   if(data.type==='presence_changed'){
     state.onlineCount=Math.max(0,Number(data.payload?.online)||0);
     connectionIndicator();return;
   }
   if(data.type==='order_created'&&can('cashier','owner','platform')){
     if(!operatorLive.active())notice('Nueva orden recibida · Caja');sound();
   }
   if(data.type==='status_changed'&&data.payload?.status==='paid'&&can('kitchen','owner','platform')){
     if(!operatorLive.active())notice('Orden #'+String(data.payload?.folio||'')+' pagada: entra a Cocina');sound();
   }
   if(data.type==='status_changed'&&data.payload?.status==='ready'&&can('cashier','owner','platform')){
     if(!operatorLive.active())notice('Orden #'+String(data.payload?.folio||'')+' lista para entregar');sound();
   }
   refresh(false);
  };
  ws.onclose=()=>{
   if(state.heartbeat){clearInterval(state.heartbeat);state.heartbeat=null}
   reconnectLater(ws);
  };
  ws.onerror=()=>{state.connected=false;connectionIndicator()};
 }catch{state.connected=false;connectionIndicator()}
 state.poll=setInterval(()=>{if(!document.hidden&&state.token)refresh(false)},6500);
}
function connectionIndicator(){
 const e=$('#connection');
 if(e){
  const lag=state.lastSync?(Date.now()-Date.parse(state.lastSync)):Infinity;
  const stale=!state.offline&&lag>30000&&!!state.lastSync;
  e.className='cloud-status '+(state.offline||stale?'offline':!state.connected?'partial':'');
  e.textContent=state.offline?'● Sin conexión':stale?'● Sin respuesta reciente':state.connected?'● En tiempo real':'● Actualizando…';
  if(state.lastSync)e.title='Última respuesta del servidor: '+new Date(state.lastSync).toLocaleTimeString('es-MX');
 }
 const peers=$('#online-peers');if(peers)peers.textContent=state.connected?state.onlineCount+' pantalla'+(state.onlineCount===1?'':'s')+' en línea':'Sin confirmación en vivo';
}
if('serviceWorker' in navigator)navigator.serviceWorker.addEventListener('controllerchange',()=>{
 if(!state.token||!offlineCanTakeOrders())return;
 verifyOfflineReady().then(ready=>{state.offlineReady=ready;paintOfflineStatus();if(!ready)scheduleOfflineAuto('worker-update')}).catch(()=>{});
});
function handoffToOfflineIfSafe(){
 if(!state.offlineReady||!offlineCanTakeOrders()||state.pendingSubmission||
    shouldProtectView()||!['services','orders'].includes(state.page))return false;
 if(state.page==='orders'||homeDraftOpen()){
  draftSave();
  if(!state.draftPersisted)return false;
 }
 window.location.assign('/sin-conexion');
 return true;
}
window.addEventListener('online',()=>{state.offline=false;if(state.token&&state.modules?.orders?.enabled&&canWatchOrders()&&!state.socket)connect();
 if(state.token){loadModules().then(()=>refresh(true)).then(()=>scheduleOfflineAuto('reconnected')).catch(()=>scheduleOfflineAuto('reconnected'));}
});
window.addEventListener('offline',()=>{
 state.offline=true;connectionIndicator();
 if(handoffToOfflineIfSafe())return;
 notice(state.offlineReady?'Sin conexión: entra a Pedidos locales para continuar. Se conservó el borrador actual.':'Sin conexión y sin copia local confirmada en esta instalación. Usa datos móviles si es posible.',true);
 if(!shouldProtectView())render();
});
async function refresh(renderIt=false){
 if(state.refreshing&&renderIt&&SIMPLE_MODE&&state.page==='services'){
  const current=state.bid;
  while(state.refreshing&&current===state.bid)await new Promise(resolve=>setTimeout(resolve,50));
  if(current!==state.bid)return;
 }
 if(!state.token||!state.bid||state.switching||state.refreshing)return;state.refreshing=true;const requestedBid=state.bid;const bid=encodeURIComponent(state.bid);
  try{
    const ordering=!!state.modules?.orders?.enabled;
    const visible=new Set(allowedPages());
    const hasProducts=ordering&&staffProductModules.some(k=>visible.has(k));
    const hasOrders=ordering&&staffOrderModules.some(k=>visible.has(k));
    const hasShift=ordering&&visible.has('cashier')&&can('owner','cashier','platform');
    const hasTables=ordering&&(visible.has('orders')||visible.has('cashier'));
    const jobs=[hasProducts?api('/businesses/'+bid+'/products'):Promise.resolve({products:[]}),hasOrders?api('/businesses/'+bid+'/orders'):Promise.resolve({orders:[]})];
    if(hasShift)jobs.push(api('/businesses/'+bid+'/shift'));else jobs.push(Promise.resolve({shift:null}));
    jobs.push(hasTables?api('/businesses/'+bid+'/tables'):Promise.resolve({tables:[]}));
    const [p,o,shift,t]=await Promise.all(jobs);if(requestedBid!==state.bid)return;
    // Avoid rebuilding the entire UI every 6.5s when live data is unchanged.
    const nextProducts=p.products||[],nextOrders=o.orders||[],nextTables=t.tables||[];
    const productStamp=rows=>rows.map(x=>x.id+':'+x.updated_at+':'+x.available).join('|');
    const orderStamp=rows=>rows.map(x=>x.id+':'+x.status+':'+x.revision).join('|');
    const tableStamp=rows=>rows.map(x=>x.id+':'+x.updated_at+':'+x.status).join('|');
    let changed=productStamp(nextProducts)!==productStamp(state.products)||
      orderStamp(nextOrders)!==orderStamp(state.orders)||
      tableStamp(nextTables)!==tableStamp(state.tables)||
      JSON.stringify(shift.shift||null)!==JSON.stringify(state.shift||null);
    state.tables=nextTables;state.products=nextProducts;state.orders=nextOrders;state.shift=shift.shift;updateOrderCounts();operatorLive.sync(nextOrders);
    if(state.page==='overview'&&SIMPLE_MODE)loadHome(changed&&Date.now()-homeUpdated>2500);
    state.lastSync=new Date().toISOString();
    if(offlineCanTakeOrders()&&navigator.onLine&&
       (offlineAutoLastScope!==offlineScopeStamp()||Date.now()-offlineAutoLastCheck>=OFFLINE_AUTO_CHECK_MS))
      scheduleOfflineAuto('catalog-refresh');
    if(state.page==='staff'&&can('owner','platform')){try{state.staff=(await api('/businesses/'+bid+'/staff')).staff||[]}catch{state.staff=[]}}
    if(state.page==='audit'&&can('owner','platform')){try{state.audit=(await api('/businesses/'+bid+'/audit')).audit||[]}catch{state.audit=[]}}
    if(state.page==='platform'&&can('platform')){
      const oldBusinesses=JSON.stringify(state.platformBusinesses),oldNfc=JSON.stringify(state.platformNfcOrders);
      try{state.platformBusinesses=(await api('/platform/businesses')).businesses||[]}catch{}
      try{state.platformNfcOrders=(await api('/platform/nfc-orders')).orders||[]}catch{state.platformNfcOrders=[]}
      const oldMessages=JSON.stringify(state.platformMessages);
      try{state.platformMessages=(await api('/platform/messages')).messages||[]}catch{state.platformMessages=[]}
      changed=changed||oldBusinesses!==JSON.stringify(state.platformBusinesses)||oldNfc!==JSON.stringify(state.platformNfcOrders)||oldMessages!==JSON.stringify(state.platformMessages);
      try{state.backupStatus=await api('/platform/backups/status')}catch{state.backupStatus={status:'Sin información'}}
    }
    if(visible.has('messages')&&!can('platform')){
      const opened=state.page==='messages';
      try{
        const result=await api('/businesses/'+bid+'/messages'+(opened?'':'/unread-count'));
        if(requestedBid!==state.bid)return;
        if(opened && state.page==='messages'){
          changed=changed||JSON.stringify(state.messages)!==JSON.stringify(result.messages);
          state.messages=result.messages||[];
        }
        const unread=opened?0:result.unread||0;
        changed=changed||state.messagesUnread!==unread;
        state.messagesUnread=unread;
      }catch(error){
        if(requestedBid!==state.bid)return;
        if(error.status===403||error.httpStatus===403){
          state.messages=[];state.messagesUnread=0;
          if(state.modules?.navigation)state.modules.navigation=state.modules.navigation.filter(k=>k!=='messages');
          if(state.page==='messages'){state.page='services';render();return}
          changed=true;
        }
      }
    }else{state.messages=[];state.messagesUnread=0}
    // Background polling must never destroy an open drawer or an unsaved form.
    if(!shouldProtectView()&&(renderIt||changed||state.page==='staff'||state.page==='audit'))render();else connectionIndicator();
  }catch(e){if(!state.offline)notice(errText(e),true);connectionIndicator()}finally{state.refreshing=false}
}
const pageTrail=[];
async function navigate(page,{fromBack=false}={}){
 if(!allowedPages().includes(page)){notice('Este módulo no está contratado o tu perfil no tiene permiso.',true);return;}
 const bid=state.bid;
 if(SIMPLE_MODE&&!fromBack&&page!==state.page&&allowedPages().includes(state.page)){
  if(page==='overview'||(page==='services'&&!allowedPages().includes('overview')))pageTrail.length=0;
  else{pageTrail.push(state.page);if(pageTrail.length>15)pageTrail.shift();}
 }
 state.homeDraft=false; state.page=page;state.search='';if(page==='history')state.historyPageIndex=0;state.orderCategory='';state.cartOpen=false;state.mobile=false;
 if(page==='overview')homeData=null;
 // Safari must paint the requested page on the FIRST tap, even if a fetch
 // is still in flight. Do not block the UI on the roundtrip to Render.
 render();window.scrollTo(0,0);
 if(page==='overview')await loadHome(true);
 if(page==='finance'){
   try{await loadFinance();if(state.page===page&&state.bid===bid)render()}catch(e){notice(errText(e),true)}
  }
  if(page==='services'||page==='licenses'){
   try{await loadModules();if(state.bid===bid&&state.page===page)render()}catch(e){notice('No se pudo actualizar la licencia: '+errText(e),true);}
  }
 // Background fetch only redraws when data actually changed; forms and
 // open menus remain protected by shouldProtectView().
 await refresh(false);
}
function clearBusinessData(){homeRequest++;homeData=null;homeUpdated=0;roleConfig=null;homePeriod=1;pageTrail.length=0;state.messages=[];state.messagesUnread=0;state.platformMessages=[];operatorLive.reset();state.homeDraft=false;state.runCash=null;clearRunDrag();pageTrail.length=0;state.products=[];state.tables=[];state.tableId='';state.orders=[];state.staff=[];state.audit=[];state.shift=null;state.modules=null;state.financeSummary=null;state.financeSettings=null;state.offlineReady=false;state.offlinePreparing=false;state.offlinePreparationError='';state.financeTrends=null;state.financeInsights=null;state.financeTrendDays=7;state.financeDate='';state.cart=[];state.orderKey=null;state.pendingSubmission=null;state.customer='';state.kitchenNote='';state.mode='here';state.expanded='';state.cartOpen=false;state.orderCategory='';state.simpleFilter=null;state.autoProductPhotosEnabled=false;state.autoPhotoProgress=null;}
async function setBusiness(id){
 if(!state.businesses.some(b=>b.id===id))return;
 // Re-selecting the SAME establishment must not erase its local offline grant.
 // Changing establishments invalidates the local grant to prevent cross-tenant use.
 if(id!==state.bid){try{sessionStorage.removeItem('kt-offline-context');localStorage.removeItem('kt-offline-context-v53')}catch{}}
 stopLive();clearBusinessData();state.bid=id;state.role=state.me?.user?.is_platform_admin?'platform':business().role;state.cart=[];draftLoad();state.page=state.role==='platform'?'platform':'services';state.simpleFilter=null;state.modules=null;render();await loadModules();if(state.page==='services')state.page=initialSection();if(state.page==='overview')loadHome(true);if(can('owner','platform'))await loadAutoPhotoSettings();if(state.modules?.orders?.enabled&&canWatchOrders())connect();await refresh(true);state.offlineReady=await verifyOfflineReady();if(state.page==='services')render();scheduleOfflineAuto('business-switch');}
async function operatorBack(){
 if(!SIMPLE_MODE||state.page==='overview'||(state.page==='services'&&!allowedPages().includes('overview')))return;
 let dest;
 while(pageTrail.length&&!dest){
  const prior=pageTrail.pop();
  if(prior!==state.page&&allowedPages().includes(prior))dest=prior;
 }
 if(!dest&&allowedPages().includes('overview'))dest='overview';
 await navigate(dest||'services',{fromBack:true});
}
function operatorHeaderNav(){
 if(!SIMPLE_MODE||state.page==='overview'||(state.page==='services'&&!allowedPages().includes('overview')))return '';
 return '<button type="button" class="kt65-back-btn" data-op="operator-back" aria-label="Volver a la pantalla anterior" title="Volver">'+uiIcon('arrow-left',21)+'<span>Volver</span></button>';
}
function pageHeader(kicker,title,description,actions=''){return `<header class="page-head"><div><p class="eyebrow">${esc(kicker)}</p><h1 class="page-title">${esc(title)}</h1><p class="page-desc">${esc(description)}</p></div>${actions?`<div class="page-actions">${actions}</div>`:''}</header>`}
function blank(icon,title,description){const map={'shopping-cart':'shopping-cart','🔒':'lock-keyhole','🍽️':'utensils','🧾':'receipt','🍳':'chef-hat','🍲':'chef-hat','🥡':'package','🏬':'store','✓':'circle-check','◌':'clipboard-list','lock-keyhole':'lock-keyhole','utensils':'utensils','receipt':'receipt','chef-hat':'chef-hat','package':'package','store':'store'};return `<div class="cloud-empty"><span class="emoji">${uiIcon(map[icon]||'clipboard-list',28)}</span><strong>${title}</strong><p>${description}</p></div>`}
async function loadModules(){const bid=state.bid;if(!bid)return;const modules=await api('/businesses/'+encodeURIComponent(bid)+'/modules');if(state.bid===bid)state.modules=modules;}
const sharedPages=new Set(['services','licenses','staff','settings','audit','platform','nfc','messages']);
const staffModuleChoices=['overview','home_sales','home_notes','dashboard','orders','catalog','cashier','kitchen','history','products','settings','messages'];
const staffModuleDefaults={cashier:['catalog','cashier','history'],kitchen:['kitchen'],waiter:['orders','catalog','history']};
const staffOrderModules=['dashboard','orders','cashier','kitchen','history'];
const staffProductModules=['dashboard','orders','catalog','cashier','kitchen','products'];
function allowedPages(){
 const selected=Array.isArray(state.modules?.navigation)?state.modules.navigation.filter(k=>!['home_sales','home_notes'].includes(k)&&(SIMPLE_MODE||k!=='overview')):(pages[state.role]||[]);
 return [...new Set(['services',...(state.role==='owner'?['messages']:[]),...selected.filter(k=>k!=='messages'||state.role!=='platform'),...(state.role==='owner'||state.role==='platform'?['finance','licenses','nfc']:[])])].filter(k=>
   (state.modules?.orders?.enabled||sharedPages.has(k)) &&
   (state.role==='owner'||state.role==='platform'||k==='services'||staffModuleChoices.includes(k))
 );
}
function canWatchOrders(){return allowedPages().some(k=>staffOrderModules.includes(k))}
function nav(){
 if(!SIMPLE_MODE)return allowedPages().map(k=>[k,symbols[k],titles[k]]);
 const granted=new Set(allowedPages());
 const priority=can('owner','platform')?['services','orders','kitchen','cashier','finance','nfc','messages']:
  can('waiter')?['services','orders','history','messages']:
  can('cashier')?['services','cashier','history','messages']:
  can('kitchen')?['services','kitchen','messages']:['services','messages'];
 const first=can('owner','platform')?['overview','services','cashier','finance']:[initialSection(),'overview','services'];
 const all=[...new Set([...(state.modules?.dock||[]),...first,...priority,'kitchen','cashier','orders','history','messages','catalog'])];
 return all.filter(k=>granted.has(k)&&Object.hasOwn(dockLabels,k)).map(k=>[k,symbols[k],k==='services'&&!state.modules?.orders?.enabled?'Inicio':dockLabels[k]]);

}
function readOperatorTheme(){if(window.KiosTapTheme)return window.KiosTapTheme.read();try{return localStorage.getItem('kiostap-operator-theme')==='dark'?'dark':'light'}catch{return 'light'}}
function readableOperatorAccent(hex){
 // Preserve the business's accent but darken very light colors for white labels.
 let rgb=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16));
 const lum=values=>values.map(v=>{const s=v/255;return s<=.04045?s/12.92:Math.pow((s+.055)/1.055,2.4)}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
 for(let i=0;i<18&&1.05/(lum(rgb)+.05)<4.5;i++)rgb=rgb.map(v=>Math.max(0,Math.floor(v*.9)));
 return '#'+rgb.map(v=>v.toString(16).padStart(2,'0')).join('');
}

function uiIcon(name,size=22){
 if(window.KiosTapIcons?.svg)return window.KiosTapIcons.svg(name,size);
 return '<svg class="kt-ui-icon" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" aria-hidden="true"><circle cx="12" cy="12" r="8"/></svg>';
}
function simpleIcon(kind){if(kind==='overview')return uiIcon('home');if(kind==='services')return uiIcon('clipboard-list');if(kind==='nfc')return '<svg class="kt-ui-icon kt-nfc-hand-icon" width="22" height="22" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12.2 13.1V6.8a1.8 1.8 0 0 1 3.6 0v5.1-7a1.8 1.8 0 0 1 3.6 0v7.2-5.3a1.8 1.8 0 0 1 3.6 0v7.1-3.2a1.8 1.8 0 0 1 3.6 0v9.1c0 5.1-3.6 8.7-8.7 8.7h-2.2c-2.6 0-4.7-1.1-6.1-3.1l-4.1-5.6a2 2 0 0 1 3.1-2.5l2.4 2.6V13.1a1.8 1.8 0 0 1 3.6 0"/><path d="M10.2 4.1a8 8 0 0 1 0 11.3M6.7 1.8a12.8 12.8 0 0 1 0 16.1"/></svg>';return window.KiosTapIcons?.page?.(kind,22)||uiIcon('circle-check')}
function moduleCheckboxes(selected=[]){
 const chosen=new Set(selected);
 return '<fieldset class="kt-staff-module-list"><legend>Secciones disponibles</legend>'+
 staffModuleChoices.map(k=>'<label class="kt-staff-module-item"><input type="checkbox" name="modules" value="'+k+'" '+(chosen.has(k)?'checked':'')+'><span>'+esc(k==='dashboard'?'Vista clásica con ventas':titles[k])+'</span></label>').join('')+
 '</fieldset><p class="cloud-head-note">Mensajes permite leer y responder en nombre del negocio. Las opciones controlan la visibilidad; el cobro y los cambios en Cocina dependen del rol y la licencia. Operación conserva el acceso a tus herramientas autorizadas.</p>';
}
function serviceCard(active,icon,title,desc,action,button,detail=''){
icon=uiIcon(title==='KiosTap'?'store':title.includes('FlowPass')?'calendar-days':'package');
return `<article class="module-card ${active?'is-active':'is-locked'}"><div class="module-icon">${icon}</div><div class="module-meta"><span>${active?'ACTIVO':'NO CONTRATADO'}</span></div><h3>${esc(title)}</h3><p>${esc(desc)}</p>${detail?`<p class="module-detail">${esc(detail)}</p>`:''}<button class="btn ${active?'':'btn-light'}" data-op="${action}" ${!action?'disabled':''}>${esc(button)}</button></article>`;
}
// Brand images are tenant-owned, validated URLs from the server, never arbitrary CSS.
function validatedCover(){
 const uri=business()?.hero_image||'';
 return /^\/uploads\/[a-zA-Z0-9_-]+\/hero-[0-9a-f-]{36}\.webp$/.test(uri)?uri:'';
}
function heroPhoto(){
 const uri=validatedCover();
 return uri?'<img class="kt-hero-photo" src="'+esc(uri)+'" alt="" loading="lazy" decoding="async">':'';
}
function heroLogo(){
 const uri=business()?.logo||'';
 const safe=/^\/uploads\/[a-zA-Z0-9_-]+\/logo-[0-9a-f-]{36}\.webp$/.test(uri);
 return safe?'<img class="kt-hero-logo" src="'+esc(uri)+'" alt="Logo de '+esc(business().name)+'" decoding="async">':'';
}
function dashboardHero(){
 return '<section class="kt-dashboard-hero">'+heroPhoto()+
 '<div class="kt-hero-content">'+heroLogo()+'<p class="eyebrow">TU ESTABLECIMIENTO</p><h2>'+esc(business().name)+'</h2><p>Todo lo que sucede en tu negocio, en un solo lugar.</p></div></section>';
}
function menuWidgetSettings(){
 return `<section class="card panel"><h2 class="section-title">Menú digital</h2><p>Diseña la portada, los bloques y los accesos flotantes. Cada cliente elige la vista de los productos.</p><button type="button" class="btn" data-design-menu="${esc(business().id)}">Editar interfaz del menú</button></section>`;
}
function designMenu(b){
 const config=JSON.parse(b.menu_widgets||'{}'),names={cover:'Portada',rewards:'Recompensas',featured:'Destacados',menu:'Menú',cart:'Ver carrito',sound:'Sonido',club:'Lealtad'};
 const normal=['cover','rewards','featured','menu'],floating=['cart','sound','club'];
 const cell=(x,y,w,h)=>({x,y,w,h});
 let y=0;
 const original={layout:{},floating:{cart:cell(1,14,6,2),sound:cell(7,0,1,1),club:cell(0,0,3,1)}};
 for(const k of config.order||normal.slice(0,3)){
  const h=k==='rewards'?1:2;
  original.layout[k]=cell(0,y,4,h);y+=h;
 }
 original.layout.menu=cell(0,y,4,1);
 const copy=x=>JSON.parse(JSON.stringify(x));
 let draft=copy(config.layout?{layout:config.layout,floating:config.floating}:original);
 let layer='layout',selected=Object.keys(draft.layout)[0]||'cover',drag=null;
 const undo=[],dialog=document.createElement('dialog');
 dialog.id='km-designer';
 dialog.innerHTML=`<form method="dialog"><header><div><small>MENÚ DIGITAL</small><h2>Editar interfaz</h2></div><button aria-label="Cerrar sin guardar">×</button></header></form>
 <div class="kd-body"><div class="kd-stage"><div class="kd-board"><iframe title="Vista del menú del cliente" tabindex="-1"></iframe><div data-grid="layout"></div><div data-grid="floating"></div></div></div>
 <section><div class="kd-tabs"><button data-layer="layout">Bloques · 4 × 8</button><button data-layer="floating">Flotantes · 8 × 16</button></div>
 <div class="kd-actions kd-view"><button data-clean>Vista cliente</button><button data-tone></button></div><p id="kd-preview-status" role="status">Cargando la carta…</p><p id="kd-tip"></p><div id="kd-list"></div><div class="kd-info"><strong></strong><output aria-live="polite"></output></div>
 <div id="kd-edit"><div class="kd-fields">${['Columna','Fila','Ancho','Alto'].map((label,i)=>`<label>${label}<input type="number" min="1" step="1" data-axis="${'xywh'[i]}"></label>`).join('')}</div>
 <button data-remove>Quitar de la cuadrícula</button></div>
 <div class="kd-actions"><button data-undo>Deshacer</button><button data-reset>Restablecer</button></div>
 <details><summary>Elegir destacados</summary><p>Hasta 8. Si no seleccionas ninguno se usan los primeros 5 con foto.</p>${state.products.map(p=>`<label><input type="checkbox" data-feature="${esc(p.id)}" ${config.featured?.includes(p.id)?'checked':''}> ${esc(p.name)}</label>`).join('')}</details>
 <p id="kd-msg" role="status"></p></section></div>
 <footer><button data-cancel>Cancelar</button><button data-save-menu>Guardar menú digital</button></footer>`;
 document.body.append(dialog);
 const q=s=>dialog.querySelector(s),board=q('.kd-board'),msg=q('#kd-msg');
 const count=()=>layer==='layout'?4:8;
 const grid=()=>draft[layer];
 const fits=(r,key)=>r.x>=0&&r.y>=0&&r.w>=1&&r.h>=1&&r.x+r.w<=count()&&r.y+r.h<=2*count()&&
  !Object.entries(grid()).some(([k,t])=>k!==key&&r.x<t.x+t.w&&t.x<r.x+r.w&&r.y<t.y+t.h&&t.y<r.y+r.h);
 function remember(){undo.push(copy(draft));if(undo.length>50)undo.shift()}
 const frame=q('iframe'),status=q('#kd-preview-status');
 let ready=false,scheduled=0,revision=0,showOnly=false,theme=document.documentElement.dataset.ktTheme==='dark'?'dark':'light';
 const picks=()=>[...dialog.querySelectorAll('[data-feature]:checked')].map(c=>c.dataset.feature);
 function align(){
  const scale=board.clientWidth/390;
  if(!scale)return;
  frame.style.transform='scale('+scale+')';
  const doc=frame.contentDocument;
  if(!ready||!doc)return;
  for(const [id,selector] of [['layout','#km-board'],['floating','#km-floats']]){
   const host=q('[data-grid="'+id+'"]'),node=doc.querySelector(selector);
   if(!node)continue;
   const rect=node.getBoundingClientRect();
   const step=id==='layout'?parseFloat(frame.contentWindow.getComputedStyle(node).gridAutoRows)+7:0;
   const pad=id==='layout'?3.5:0;
   Object.assign(host.style,{left:(rect.left-pad)*scale+'px',top:(rect.top-pad)*scale+'px',width:(rect.width+2*pad)*scale+'px',height:(step?8*step:rect.height)*scale+'px'});
   host.style.setProperty('--kd-pad',scale*(pad||2)+'px');
  }
 }
 const observer=new ResizeObserver(align);observer.observe(board);
 function refresh(){
  cancelAnimationFrame(scheduled);
  const id=++revision;
  scheduled=requestAnimationFrame(async()=>{
   if(!ready||!dialog.open)return;
   const config=copy(draft);
   if(drag?.next)config[layer][selected]=drag.next;
   config.featured=picks().slice(0,8);
   try{
    const shown=await frame.contentWindow.showMenuDraft(config,theme);
    if(id!==revision||!shown)return;
    frame.contentWindow.scrollTo(0,0);
    align();
    const missing=[];
    if(config.layout.rewards&&!shown.rewards)missing.push('Recompensas');
    if(config.floating.club&&!shown.club)missing.push('Lealtad');
    if(config.layout.featured&&!shown.featured)missing.push('Destacados');
    for(const el of board.querySelectorAll('.kd-hint')){
     const label=names[el.parentElement.dataset.key];
     el.textContent='';
     if(missing.includes(label)){
      const hint=document.createElement('span');hint.textContent=label;el.append(hint);
     }
    }
    status.textContent=missing.length?'Sin contenido visible: '+missing.join(', ')+'.':'Vista de 390 px · Carrito vacío · Sin saldo personal';
   }catch{
    status.textContent='No se pudo cargar la carta pública. Revisa la conexión o el estado del menú.';
   }
  });
 }
 frame.onload=()=>{ready=true;refresh()};
 frame.src='/menu-preview?embed=1&shop='+encodeURIComponent(b.slug);
 function position(el,r){
  el.style.gridArea=`${r.y+1} / ${r.x+1} / span ${r.h} / span ${r.w}`;
 }
 function fields(r){
  q('.kd-info strong').textContent=names[selected];q('output').textContent=r?`${r.w} × ${r.h}`:'Sin colocar';
  q('#kd-edit').hidden=!r;
  if(r)for(const input of dialog.querySelectorAll('[data-axis]')){
   const a=input.dataset.axis;input.value=r[a]+('xy'.includes(a)?1:0);input.max=count()*('yh'.includes(a)?2:1);
  }
 }
 function draw(){
  board.dataset.layer=layer;
  for(const btn of dialog.querySelectorAll('[data-layer]'))btn.setAttribute('aria-pressed',btn.dataset.layer===layer);
  q('#kd-tip').textContent=layer==='layout'?'Arrastra un bloque o desliza sus esquinas. Menú abre el catálogo completo.':'Se mantienen en pantalla sobre los bloques. Al quitarlos vuelven a su posición habitual.';
  for(const host of dialog.querySelectorAll('[data-grid]')){
   const id=host.dataset.grid;
   host.innerHTML='';
   for(const [key,r] of Object.entries(draft[id])){
    const el=document.createElement('button');el.type='button';el.dataset.key=key;
    el.setAttribute('aria-label',`${names[key]}, ${r.w} por ${r.h}`);
    el.tabIndex=id===layer?0:-1;
    el.setAttribute('aria-pressed',id===layer&&selected===key);
    el.innerHTML='<div class="kd-hint"></div>'+['nw','ne','se','sw'].map(d=>`<i data-corner="${d}"></i>`).join('');
    position(el,r);host.append(el);
   }
  }
  q('#kd-list').innerHTML=(layer==='layout'?normal:floating).map(k=>`<button data-select="${k}" aria-pressed="${selected===k}">${grid()[k]?'':'＋ '}${names[k]}</button>`).join('');
  q('[data-undo]').disabled=!undo.length;
  fields(grid()[selected]);refresh();
 }
 function change(r){
  if(!fits(r,selected)){msg.textContent='Elige un espacio libre dentro de la cuadrícula.';fields(grid()[selected]);return}
  remember();grid()[selected]=r;msg.textContent='';draw();
 }
 board.onpointerdown=e=>{
  const el=e.target.closest('[data-key]');
  if(!el||drag||e.button!==0)return;
  selected=el.dataset.key;msg.textContent='';
  const r=grid()[selected];
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,r,el,corner:e.target.dataset.corner||'',rect:el.parentElement.getBoundingClientRect()};
  board.setPointerCapture(e.pointerId);el.setAttribute('aria-pressed','true');fields(r);
 };
 board.onpointermove=e=>{
  if(!drag||e.pointerId!==drag.id)return;
  const {r,rect,corner,el}=drag,dx=Math.round((e.clientX-drag.x)*count()/rect.width),dy=Math.round((e.clientY-drag.y)*2*count()/rect.height);
  const a={...r};
  if(!corner){a.x+=dx;a.y+=dy}
  else{
   if(corner.includes('w')){a.x+=dx;a.w-=dx}else a.w+=dx;
   if(corner.includes('n')){a.y+=dy;a.h-=dy}else a.h+=dy;
  }
  const ok=fits(a,selected);el.classList.toggle('kd-bad',!ok);
  drag.next=ok?a:null;msg.textContent=ok?'':'Ese espacio no está disponible.';
  if(ok){position(el,a);fields(a);refresh()}
 };
 board.onpointerup=e=>{
  if(!drag||e.pointerId!==drag.id)return;
  const {next,r}=drag;drag=null;
  if(next&&JSON.stringify(next)!==JSON.stringify(r))change(next);else draw();
 };
 board.onlostpointercapture=board.onpointercancel=()=>{if(drag){drag=null;draw()}};
 dialog.onchange=e=>{
  if(e.target.matches('[data-feature]')){refresh();return}
  const a=e.target.dataset.axis;
  if(a){const value=e.target.valueAsNumber;if(!Number.isInteger(value)){fields(grid()[selected]);return}
   change({...grid()[selected],[a]:value-('xy'.includes(a)?1:0)})}
 };
 dialog.addEventListener('click',async e=>{
  const btn=e.target.closest('button');if(!btn||drag)return;
  const d=btn.dataset;msg.textContent='';
  if('clean' in d){
   showOnly=!showOnly;board.classList.toggle('kd-clean',showOnly);
   btn.textContent=showOnly?'Volver a editar':'Vista cliente';
   frame.contentWindow.scrollTo(0,0);align();return;
  }
  if('tone' in d){
   theme=theme==='dark'?'light':'dark';refresh();
   btn.textContent=theme==='dark'?'Ver modo claro':'Ver modo oscuro';return;
  }
  if('cancel' in d){dialog.close();return}
  if(showOnly){showOnly=false;board.classList.remove('kd-clean');q('[data-clean]').textContent='Vista cliente';frame.contentWindow.scrollTo(0,0)}
  if(d.layer){layer=d.layer;selected=Object.keys(grid())[0]||(layer==='layout'?'cover':'cart')}
  else if(d.select||d.key){
   selected=d.select||d.key;
   if(!grid()[selected]){
    for(let i=0;i<count()*count()*2;i++){const r=cell(i%count(),Math.floor(i/count()),1,1);if(fits(r,selected)){change(r);return}}
    msg.textContent='Reduce otro bloque para hacer espacio.';
   }
  }else if('remove' in d){remember();delete grid()[selected]}
  else if('undo' in d&&undo.length){draft=undo.pop()}
  else if('reset' in d){remember();draft=copy(original)}
  else if('saveMenu' in d){
   if(business()?.id!==b.id){dialog.close();return}
   const featured=[...dialog.querySelectorAll('[data-feature]:checked')].map(c=>c.dataset.feature);
   if(featured.length>8){msg.textContent='Elige hasta 8 productos.';return}
   const order=Object.keys(draft.layout).filter(k=>k!=='menu').sort((a,b)=>draft.layout[a].y-draft.layout[b].y||draft.layout[a].x-draft.layout[b].x);
   btn.disabled=true;
   try{
    const result=await api('/businesses/'+encodeURIComponent(b.id)+'/menu-widgets','POST',{order,featured,...draft});
    b.menu_widgets=result.menu_widgets;dialog.close();notice('Menú digital actualizado.');
   }catch(err){msg.textContent=err.message}finally{btn.disabled=false}
   return;
  }else return;
  draw();
 });
 q('[data-tone]').textContent=theme==='dark'?'Ver modo claro':'Ver modo oscuro';
 dialog.onclose=()=>{observer.disconnect();cancelAnimationFrame(scheduled);dialog.remove()};draw();dialog.showModal();align();
}
document.addEventListener('click',e=>{
 const btn=e.target.closest('[data-design-menu]');
 if(btn&&business()?.id===btn.dataset.designMenu&&!document.getElementById('km-designer'))designMenu(business());
});
function brandingAssetSettings(){
 const b=business(),editable=can('owner','platform'),cover=validatedCover();
 return '<div class="card panel kt-brand-assets"><h2 class="section-title">Logo y portada</h2>'+
 (b.logo?'<img class="kt-settings-logo-preview" src="'+esc(b.logo)+'" alt="Logo actual del negocio">':'<p class="cloud-head-note">Todavía no has añadido un logo.</p>')+
 (cover?'<img class="kt-settings-hero-preview" src="'+esc(cover)+'" alt="Portada actual del negocio">':'<p class="cloud-head-note">La portada actual utiliza el degradado de KiosTap.</p>')+
 (editable?'<form id="logo-upload-form" class="cloud-form"><label>Actualizar logo (PNG, JPG o WebP · máximo 2 MB)<input class="field" type="file" name="file" accept="image/png,image/jpeg,image/webp" required></label><button type="submit" class="btn btn-light">Guardar logo</button></form>'+
 '<form id="hero-upload-form" class="cloud-form"><label>Portada del negocio (PNG, JPG o WebP · máximo 4 MB)<input class="field" type="file" name="file" accept="image/png,image/jpeg,image/webp" required></label><button type="submit" class="btn">Guardar portada</button></form>'+
 (cover?'<button type="button" class="btn btn-light" data-op="remove-hero">Quitar portada y usar degradado</button>':''):'<p class="cloud-head-note">Solo el dueño puede cambiar las imágenes.</p>')+
 '</div>';
}
async function uploadBrandAsset(form,kind){
 if(!can('owner','platform'))throw Error('No tienes permisos para cambiar la identidad del negocio.');
 const file=form.elements.file?.files?.[0];
 if(!file)throw Error('Selecciona una imagen.');
 const limit=kind==='hero'?4:2;
 if(file.size>limit*1024*1024)throw Error('La imagen supera '+limit+' MB.');
 if(!['image/png','image/jpeg','image/webp'].includes(file.type))throw Error('Selecciona PNG, JPG o WebP.');
 const bid=state.bid,body=new FormData();body.append('file',file);
 const res=await fetch('/api/businesses/'+encodeURIComponent(bid)+'/'+kind,{method:'POST',body,cache:'no-store'});
 const data=await res.json().catch(()=>({}));
 if(!res.ok)throw Error(data.detail||'No se pudo guardar la imagen.');
 if(state.bid!==bid)return;
 const b=business();if(kind==='hero')b.hero_image=data.url;else b.logo=data.url;
 render();notice(kind==='hero'?'Portada del negocio actualizada.':'Logo del negocio actualizado.');
}
async function compressProductPhoto(file){
 if(!file)return null;
 if(!['image/png','image/jpeg','image/webp'].includes(file.type))throw Error('Selecciona una imagen JPG, PNG o WebP.');
 if(file.size>15*1024*1024)throw Error('La foto supera 15 MB; elige una imagen más ligera.');
 const url=URL.createObjectURL(file);
 try{
  const image=new Image();
  await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=()=>reject(Error('No se pudo abrir la foto seleccionada.'));image.src=url;});
  const ratio=Math.min(1,900/Math.max(image.naturalWidth,image.naturalHeight));
  const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(image.naturalWidth*ratio));canvas.height=Math.max(1,Math.round(image.naturalHeight*ratio));
  const context=canvas.getContext('2d');if(!context)throw Error('No se pudo preparar la foto.');
  context.drawImage(image,0,0,canvas.width,canvas.height);
  let blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/webp',.82));
  if(!blob)throw Error('No se pudo comprimir la foto.');
  if(blob.size>3*1024*1024)blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/webp',.68));
  if(!blob||blob.size>3*1024*1024)throw Error('La foto sigue superando 3 MB después de comprimirla.');
  return new File([blob],'foto-producto.webp',{type:blob.type||'image/webp'});
 }finally{URL.revokeObjectURL(url)}
}
async function uploadProductPhoto(bid,pid,file){
 const body=new FormData();body.append('file',file);
 const response=await fetch('/api/businesses/'+encodeURIComponent(bid)+'/products/'+encodeURIComponent(pid)+'/photo',{method:'POST',body,cache:'no-store'});
 const data=await response.json().catch(()=>({}));
 if(!response.ok)throw Error(data.detail||'No se pudo guardar la foto del producto.');
 return data.url;
}
async function removeBusinessHero(){
 if(!can('owner','platform'))throw Error('Solo el dueño puede cambiar la portada.');
 const bid=state.bid;
 await api('/businesses/'+encodeURIComponent(bid)+'/hero','DELETE');
 if(state.bid!==bid)return;
 business().hero_image=null;render();notice('Se restauró el degradado original.');
}


/* NFC gift cards: saved server-side, released to production after a KiosTap license. */
async function loadNfcOrder(){
 if(!state.bid||!can('owner','platform')){state.nfcOrder=null;return null;}
 const result=await api('/businesses/'+encodeURIComponent(state.bid)+'/nfc-order');
 state.nfcOrder=result.order||null;state.nfcMenuUrl=result.menu_url||'';
 return state.nfcOrder;
}
function nfcOrderStatus(status){
 return ({pending_subscription:'Pendiente de suscripción',queued:'Lista para producción',in_production:'En producción',shipped:'Enviada',delivered:'Entregada',cancelled:'Cancelada'})[status]||'Aún no configurada';
}

function nfcCardPanel(){
  const order=state.nfcOrder||{},cards=Array.isArray(order.cards)?order.cards:[];
  const one=cards[0]||{title:'Mi menú',subtitle:'Consulta nuestro menú digital',finish:'verde'};
  const two=cards[1]||{title:'Conócenos',subtitle:'Descubre nuestro negocio',finish:'prisma'};
  const status=order.status||'',statusText=nfcOrderStatus(status);
  const statusDetail=status==='pending_subscription'?'Tu configuración quedó guardada. Al activar una suscripción KiosTap válida, el pedido pasará automáticamente a producción.':
   status==='queued'?'Tu licencia está activa. El equipo de KiosTap ya puede preparar tus dos tarjetas.':
   status==='in_production'?'Tus tarjetas están en preparación. Te avisaremos cuando sean enviadas.':status==='shipped'?'Tus tarjetas fueron enviadas.':
   status==='delivered'?'Tus tarjetas aparecen como entregadas.':'Configura tus dos tarjetas gratuitas. Ambas abrirán el menú digital de tu negocio.';
  const finishes=[['verde','Verde'],['negro','Negro'],['crema','Crema'],['prisma','Prismático']];
  const opts=selected=>finishes.map(([v,l])=>'<option value="'+v+'" '+(selected===v?'selected':'')+'>'+l+'</option>').join('');
  const menuUrl=esc(state.nfcMenuUrl||order.menu_url||('/pedido/'+(business().slug||'')));
  const disabled=['in_production','shipped','delivered'].includes(status);
  const qr='/api/public/'+encodeURIComponent(business().slug||'')+'/qr.png';
  const editor=(number,card)=>{const layout=card.layout||{};const pos=(key,def)=>{const p=layout[key]||def;return 'left:'+p.x+'%;top:'+p.y+'%;width:'+p.w+'%;'};return '<article class="kt-nfc-card-editor"><div class="kt-nfc-preview kt-nfc-'+esc(card.finish||'verde')+' kt-nfc-size-'+esc(card.size||'standard')+'" data-nfc-preview="'+number+'" data-card-canvas="'+number+'"><span class="kt-nfc-moveable" data-nfc-element="brand" style="'+pos('brand',{x:6,y:7,w:55})+'">KiosTap NFC</span><strong class="kt-nfc-moveable" data-nfc-element="title" data-preview-title style="'+pos('title',{x:6,y:25,w:68})+'">'+esc(card.title)+'</strong><small class="kt-nfc-moveable" data-nfc-element="subtitle" data-preview-subtitle style="'+pos('subtitle',{x:6,y:49,w:65})+'">'+esc(card.subtitle||'')+'</small><img class="kt-nfc-preview-qr kt-nfc-moveable" data-nfc-element="qr" style="'+pos('qr',{x:72,y:65,w:22})+'" src="'+qr+'" alt="Código QR del menú de '+esc(business().name)+'"><small class="kt-nfc-preview-url">Escanea para abrir el menú</small>'+(card.image_data?'<img class="kt-nfc-user-image kt-nfc-moveable" data-nfc-element="image" style="'+pos('image',{x:58,y:7,w:28})+'" src="'+esc(card.image_data)+'" alt="Imagen personalizada">':'')+'</div><div class="kt-nfc-editor-toolbar" data-nfc-toolbar><div class="kt-nfc-toolbar-actions"><button type="button" data-nfc-action="duplicate" title="Duplicar" disabled>Duplicar</button><button type="button" data-nfc-action="lock" title="Bloquear o desbloquear" disabled>Bloquear</button><button type="button" data-nfc-action="delete" title="Eliminar" disabled>Eliminar</button><button type="button" data-nfc-action="rotate" title="Rotar 15°" disabled>↻ 15°</button><button type="button" data-nfc-action="front" title="Traer al frente" disabled>Al frente</button><button type="button" data-nfc-action="back" title="Enviar atrás" disabled>Atrás</button></div><label class="kt-nfc-toolbar-size">Tamaño <input type="range" min="5" max="100" step="1" data-nfc-size-control value="22"><output data-nfc-size-label>22%</output></label><small data-nfc-selection>Selecciona un elemento de la tarjeta</small></div><div class="kt-nfc-card-inputs"><h3>Tarjeta '+number+'</h3><label>Formato físico<select name="card'+number+'_size" '+(disabled?'disabled':'')+'><option value="standard" '+((card.size||'standard')==='standard'?'selected':'')+'>KiosTap Card · 8.6 × 5.4 cm</option><option value="display" '+(card.size==='display'?'selected':'')+'>KiosTap Display · 10 × 15 cm</option></select></label><label>Texto principal<input name="card'+number+'_title" maxlength="40" required value="'+esc(card.title)+'" '+(disabled?'disabled':'')+'></label><label>Texto secundario<input name="card'+number+'_subtitle" maxlength="70" value="'+esc(card.subtitle||'')+'" '+(disabled?'disabled':'')+'></label><label>Acabado<select name="card'+number+'_finish" '+(disabled?'disabled':'')+'>'+opts(card.finish||'verde')+'</select></label><label>Agregar logo o imagen<input type="file" name="card'+number+'_image" accept="image/png,image/jpeg,image/webp" '+(disabled?'disabled':'')+'></label><small class="kt-nfc-image-help">PNG, JPG o WebP · máximo 1 MB. Arrastra los elementos en la vista previa para acomodarlos.</small>'+(card.image_data&&!disabled?'<button type="button" class="kt-nfc-image-remove" data-remove-image="'+number+'">Quitar imagen</button>':'')+'</div></article>';};
  return '<section class="kt-nfc-card-panel" aria-labelledby="kt-nfc-title"><div class="kt-nfc-card-heading"><div><p class="kt43-overline">BENEFICIO DE BIENVENIDA</p><h2 id="kt-nfc-title">Tus 2 tarjetas NFC</h2><p>Personalízalas ahora. Cada tarjeta integra NFC y el QR de tu negocio para abrir el menú digital.</p></div><span class="kt-nfc-count">2 tarjetas</span></div>'+
   '<div class="kt-nfc-menu-link"><span>Destino del menú digital</span><strong>'+menuUrl+'</strong><small>Este enlace es informativo; no es un botón de navegación.</small></div>'+
   '<form id="nfc-card-form" class="kt-nfc-form"><div class="kt-nfc-card-fields">'+editor(1,one)+editor(2,two)+'</div>'+
   (!disabled?'<button type="submit" class="kt-nfc-save">'+(status?'Guardar cambios':'Guardar personalización')+'</button>':'')+
   '</form><div class="kt-nfc-order-status" data-status="'+esc(status||'draft')+'"><strong>'+esc(statusText)+'</strong><p>'+esc(statusDetail)+'</p></div>'+
   '<p class="kt-nfc-footnote">Las tarjetas se incluyen sin costo al contratar una suscripción KiosTap. Guardar la personalización no genera un envío ni un cobro.</p></section>';
 
}

/* V43: first-time onboarding for businesses with no usable license.
   The server-provided module entitlements control access; this is presentation only. */
function licenseOnboardingPage(){
 const mod=state.modules||{};
 const expired=!!mod.plan?.plan||['expired','revoked','suspended'].includes(mod.flowpass?.status);
 const owner=can('owner','platform');
 const name=esc(business().name);
 const plans='/planes?business='+encodeURIComponent(state.bid);
 const title=expired?'Tu negocio necesita renovar su acceso':'¡Bienvenido a KiosTap!';
 const copy=expired?'Tus aplicaciones están desactivadas. Renueva tu licencia para volver a utilizarlas.':
  'Tu espacio para '+name+' está preparado. Activa una licencia para comenzar a utilizar tus herramientas.';
 const pill=expired?'ACCESO PENDIENTE DE RENOVACIÓN':'TU NEGOCIO ESTÁ LISTO';
 const stateLabel=expired?'Acceso inactivo':'Sin activar';
 const nfc=owner?nfcCardPanel():'';
 const redeem=owner?
  '<section class="kt43-activation" aria-labelledby="kt43-activation-title">'+
   '<div class="kt43-activation-head"><div><p class="kt43-overline">ACTIVACIÓN SEGURA</p><h2 id="kt43-activation-title">¿Ya tienes tu código?</h2><p>Activa KiosTap, FlowPass o ambos según el plan contratado.</p></div>'+
   '<a class="kt43-plans-link" href="'+esc(plans)+'">Ver planes y precios <span aria-hidden="true">↗</span></a></div>'+
   '<form id="module-redeem-form" class="kt43-activation-form">'+
   '<label for="module-license-code">Código de licencia de tu empresa</label>'+
   '<div class="kt43-activation-row"><input id="module-license-code" name="code" type="text" maxlength="100" required autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="KT-PLAN-… o KT-FP-…" aria-describedby="kt43-activation-help">'+
   '<button type="submit">Activar mi negocio <span aria-hidden="true">→</span></button></div></form>'+
   '<p id="kt43-activation-help" class="kt43-activation-note">Los códigos se validan en línea, son específicos de este negocio y solo el propietario puede activarlos.</p>'+
  '</section>':
  '<section class="kt43-staff-locked" aria-label="Licencia pendiente">'+
   '<span aria-hidden="true">'+uiIcon("lock-keyhole",20)+'</span><div><strong>La activación corresponde al propietario</strong><p>Pídele que introduzca la licencia de '+name+' para habilitar tus herramientas.</p></div>'+
  '</section>';
 return '<section class="kt43-onboard" aria-label="Bienvenida y activación de KiosTap y FlowPass">'+
  '<div class="kt43-welcome"><div class="kt43-welcome-copy"><span class="kt43-welcome-pill"><span aria-hidden="true">✦</span> '+pill+'</span>'+
   '<h1>'+title+'</h1><p>'+copy+'</p></div>'+
   '<div class="kt43-welcome-mark" aria-hidden="true"><img src="/kiostap-logo-official-64.png?v=40" alt="" width="78" height="78"></div></div>'+
  '<div class="kt43-app-heading"><div><p class="kt43-overline">ELIGE TUS HERRAMIENTAS</p><h2>Dos aplicaciones. Un mismo negocio.</h2></div><span>Se activan según tu licencia</span></div>'+
  '<div class="kt43-app-grid">'+
   '<article class="kt43-app-card"><div class="kt43-app-top"><span class="kt43-app-icon kt43-app-icon-kios"><img src="/kiostap-logo-official-64.png?v=40" alt="" width="37" height="37"></span><span class="kt43-app-state"><span aria-hidden="true">○</span> '+stateLabel+'</span></div>'+
    '<h3>KiosTap</h3><p>Pedidos por QR, cocina, cobros, inventario y reportes.</p><span class="kt43-app-caption">Gestión de restaurantes</span></article>'+
   '<article class="kt43-app-card kt43-app-flow"><div class="kt43-app-top"><span class="kt43-app-icon kt43-app-icon-flow" aria-hidden="true">'+uiIcon("calendar-days",22)+'</span><span class="kt43-app-state"><span aria-hidden="true">○</span> '+stateLabel+'</span></div>'+
    '<h3>FlowPass</h3><p>Turnos, agenda, reservaciones, servicios y atención al cliente.</p><span class="kt43-app-caption">Gestión de servicios</span></article>'+
  '</div>'+nfc+redeem+
  '<p class="kt43-onboard-footnote">Tus herramientas aparecerán automáticamente cuando tu licencia esté activa.</p>'+
 '</section>';
}


/* Business subscriptions: read the current establishment's server-validated modules. */
 function businessLicenseSummary(compact=false){
  if(!can('owner','platform'))return '';
  const mod=state.modules,p=mod?.plan,flow=mod?.flowpass;
  const statuses={active:'Vigente',expired:'Vencida',revoked:'Revocada',suspended:'Suspendida'};
  const active=!!(p?.plan?p.enabled:mod?.orders?.enabled||flow?.enabled);
  const name=p?.name||(mod?(flow?.enabled?'FlowPass · licencia anterior':mod?.orders?.enabled?'KiosTap · acceso anterior':'Sin plan contratado'):'Consultando licencia…');
  const status=p?.plan?(statuses[p.status]||'Sin confirmar'):!mod?'Sin confirmar':active?'Acceso vigente':statuses[flow?.status]||'Sin activar';
  const until=p?.paid_until||(!p?.plan?flow?.paid_until:null);
  const timestamp=until?new Date(until):null;
  const date=timestamp&&Number.isFinite(timestamp.getTime())?timestamp.toLocaleDateString('es-MX',{day:'numeric',month:'long',year:'numeric'}):'Sin fecha registrada';
  const money=v=>Number.isFinite(v)?new Intl.NumberFormat('es-MX',{style:'currency',currency:'MXN'}).format(v):'No registrado';
  const seats=(used,cap)=>Number.isFinite(cap)?(Number.isFinite(used)?used+' de ':'')+cap:'No aplica';
  const period={30:'Mensual · 30 días',90:'Trimestral · 90 días',365:'Anual · 365 días'}[p?.period_days]||'No registrado';
  const website='<a class="btn btn-light" href="/planes?business='+encodeURIComponent(state.bid)+'">Consultar planes y servicios '+uiIcon('arrow-right',18)+'</a>';
  const detail=(label,value)=>'<div class="kt-license-field"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div>';
  return '<section class="card panel kt-business-license" aria-label="Mis licencias"><div class="kt-license-head"><div><p class="eyebrow">TU SUSCRIPCIÓN</p><h2 class="section-title">'+esc(name)+'</h2><p>'+esc(business().name)+'</p></div><span class="kt-license-state" data-active="'+active+'">'+esc(status)+'</span></div>'+
   '<div class="kt-license-grid">'+detail('Vencimiento',date)+(compact?'':detail('Periodo contratado',period)+detail('Total del periodo',money(p?.period_total_mxn??p?.total_mxn))+detail('Lugares KiosTap',seats(p?.kiosk_active_employees,p?.kiosk_employee_limit))+detail('Lugares FlowPass',seats(p?.active_employees,p?.employee_limit))+detail('Servicios incluidos',(mod?.orders?.enabled?'KiosTap':'KiosTap no incluido')+' · '+(flow?.enabled?'FlowPass':'FlowPass no incluido')))+'</div>'+
   (state.offline?'<p class="cloud-head-note">Sin conexión. Los datos visibles pueden no estar actualizados.</p>':'')+
   '<div class="cloud-actionbar">'+(compact?'<button type="button" class="btn" data-op="nav" data-page="licenses">Ver mi licencia</button>':'<button type="button" class="btn btn-light" data-op="license-refresh">Sincronizar licencia</button>')+website+'</div></section>';
 }
 function businessLicensePage(){
  if(!can('owner','platform'))return blank('lock-keyhole','Acceso restringido','Solo el propietario puede consultar las condiciones comerciales.');
  return pageHeader('LICENCIAS','Licencias y suscripción','Consulta tu plan, vigencia, cupos y opciones de activación o renovación.')+businessLicenseSummary()+licenseSettingsSection();
 }
 /* V44: renewal form remains available in settings. */
function licenseSettingsSection(){
 if(!can('owner','platform'))return '';
 const mod=state.modules||{};
 const planName=mod.plan?.name||(mod.flowpass?.enabled?'FlowPass activo':mod.orders?.enabled?'KiosTap activo':'Sin plan activo');
 return '<section class="kt44-settings-license" aria-label="Gestión de licencias">'+
 '<details class="kt41-license" id="kt-license-section">'+
 '<summary class="kt42-license-summary"><span class="kt42-license-glyph" aria-hidden="true">'+uiIcon("shield",22)+'</span>'+
 '<span class="kt42-license-summary-copy"><strong>Licencias y suscripciones</strong><small>'+esc(planName)+' · '+esc(business().name)+'</small></span>'+
 '<span class="kt42-license-summary-action">Gestionar <span aria-hidden="true">⌄</span></span></summary>'+
 '<div class="kt42-license-body"><div class="kt41-license-heading"><div><p class="kt41-eyebrow">LICENCIAS Y RENOVACIONES</p><h2>Activar o renovar una licencia</h2><p>El código se aplica solamente a <strong>'+esc(business().name)+'</strong>.</p></div>'+
 '</div><p class="kt41-license-note">Consulta los planes y servicios en el resumen superior. El código activa el plan contratado para esta empresa.</p>'+
 '<form id="module-redeem-form" class="kt41-license-form"><label for="module-license-code">Código de activación de tu empresa</label>'+
 '<div class="kt41-license-entry"><input id="module-license-code" type="text" name="code" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="100" placeholder="KT-PLAN-… o KT-FP-…" required>'+
 '<button type="submit">Activar licencia</button></div></form>'+
 '<small>Se aceptan códigos KT-PLAN y KT-FP. La activación se verifica con el servidor y solo la puede realizar el propietario.</small></div></details></section>';
}
/* FlowPass-only businesses enter a dedicated services launch screen,
   with no KiosTap menus, order counters or billing actions. */
function flowPassOnlyHomePage(){
 const hasAccess=can('owner','cashier','platform')&&!!state.modules?.flowpass?.enabled;
 const href='/flowpass-panel?business='+encodeURIComponent(state.bid);
 const owner=can('owner','platform');
 return '<section class="kt44-flow-only" aria-label="Inicio de FlowPass">'+
 '<div class="kt44-flow-hero"><span class="kt44-flow-eyebrow">FLOWPASS · SERVICIOS Y RESERVACIONES</span>'+
 '<h1>'+esc(business().name)+'</h1>'+
 '<p>Organiza turnos, agenda, clientes y servicios desde tu espacio FlowPass.</p>'+
 (hasAccess?'<a class="kt44-flow-open" href="'+esc(href)+'">Abrir FlowPass <span aria-hidden="true">›</span></a>':
  '<p class="kt44-flow-restricted">Solicita al propietario acceso a FlowPass para administrar los servicios.</p>')+
 '</div>'+
 '<div class="kt44-flow-details"><div><span aria-hidden="true">'+uiIcon("calendar-days",21)+'</span><strong>FlowPass activo</strong><p>Tu plan incluye el centro de atención y reservaciones. No necesitas contratar KiosTap Pedidos.</p></div>'+
 (owner?'<button type="button" class="kt44-flow-settings" data-op="nav" data-page="settings">Configuración y licencias <span aria-hidden="true">›</span></button>':'')+
 '</div></section>';
}

/* V32 simple start: tasks first, permissions from existing server modules. */
function homeDraftOpen(){
 return SIMPLE_MODE&&state.page==='services'&&state.homeDraft&&state.modules?.orders?.enabled&&allowedPages().includes('orders')&&can('owner','waiter','platform');
}
function homeStage(o){
 if(o.refunded_at||o.split_at||['cancelled','refunded','split','delivered'].includes(o.status))return '';
 if(o.service_managed&&o.kitchen_stage==='delivered')return o.paid_at?'':'unpaid';
 return o.kitchen_stage==='ready'?'ready':o.kitchen_stage==='preparing'?'preparing':
  ({pending:'unpaid',paid:'preparing',ready:'ready'})[o.status]||'';
}
function homeRail(step,label,o){
 const off=state.offline||(step==='checkout'&&(!state.cart.length||state.pendingSubmission));
 return `<div class="kt-run-rail"><button type="button" class="kt-run-slide ${step==='checkout'?'checkout-btn':''}" data-run="${step}" data-bid="${esc(state.bid)}" data-id="${esc(o?.id||'')}" data-rev="${esc(o?.revision)}" data-total="${o?.total_cents??totalCart()}" aria-label="${esc(label)}. Desliza o pulsa para confirmar" ${off?'disabled':''}><span class="kt-run-thumb" aria-hidden="true">→</span><span class="kt-run-text">Desliza para ${label}</span></button></div>`
}
function homeBoard(orders,cash,kitchen,create,service){
 const stages={unpaid:'Por cobrar',preparing:'En cocina',ready:'Listos'};
 const active=orders.filter(o=>homeStage(o)&&(!can('kitchen')||homeStage(o)!=='unpaid'));
 const filter=state.simpleFilter;
 const visible=active.filter(o=>!filter||homeStage(o)===filter);
 const tabs=Object.keys(stages).filter(k=>k!=='unpaid'||!can('kitchen')).map(k=>
  `<button type="button" data-op="simple-filter" aria-controls="kt33-live-list" data-filter="${k}" aria-pressed="${filter===k}">${stages[k]} <b>${active.filter(o=>homeStage(o)===k).length}</b></button>`).join('');
 const item=o=>{
  const stage=homeStage(o),due=stage==='unpaid';
  const balanceDue=due&&o.service_managed;
  const amount=balanceDue?Math.max(0,o.total_cents-(o.settled_cents||0)):o.total_cents;
  const sale=state.shift&&!state.shift.closed_at;
  const desc=[o.table_name,o.customer,o.mode==='takeout'?'Para llevar':'Aquí'].filter(Boolean).join(' · ');
  const lines=(o.items||[]).map(x=>`<li><b>${esc(x.quantity)} × ${esc(x.name)}</b>${x.extras?.length?'<small>'+esc(x.extras.map(y=>y.name).join(', '))+'</small>':''}${x.note?'<small>'+esc(x.note)+'</small>':''}</li>`).join('');
  let control='';
  if(o.service_managed)control=`<a class="kt-run-open" href="${esc(service)}">Continuar en Cuentas y cobros →</a>`;
  else if(due&&cash&&!sale)control='<button type="button" class="kt-run-open" data-op="open-shift">Abrir caja para cobrar</button>';
  else if(due&&cash){
   const saved=state.runCash?.[o.id];
   const value=saved&&saved.rev===o.revision?saved.value:(amount/100).toFixed(2);
   control=`<label class="kt-run-cash">Recibido en efectivo<input type="text" inputmode="decimal" autocomplete="off" aria-label="Efectivo recibido para pedido ${esc(o.folio)}" data-run-cash="${esc(o.id)}" data-rev="${esc(o.revision)}" value="${esc(value)}"></label><div class="kt-run-change" aria-live="polite">${runChange(value,amount)}</div>`+homeRail('paid','cobrar',o);
  }else if(!due&&kitchen&&can('owner','platform','kitchen'))control=stage==='preparing'?homeRail('ready','marcar listo',o):homeRail('delivered','entregar',o);
  else control='<small>'+(due?'Pendiente de Caja':'Pendiente de Cocina')+'</small>';
  return `<article class="kt-run-order" aria-label="Pedido #${esc(o.folio)}" data-ticket="${esc(o.id)}" data-stage="${stage}">
   <div class="kt-run-head"><strong>#${esc(String(o.folio).padStart(3,'0'))}</strong><span>${stage==='ready'?'Listo para entregar':stages[stage]}</span>${can('owner','platform','cashier')?'<b>'+(balanceDue?'Saldo ':'')+mxn(amount)+'</b>':''}</div>
   <small>${esc(desc)} · ${esc(stamp(o.created_at))}</small>
   <div class="kt-run-progress" aria-hidden="true"><i></i><i></i><i></i></div>
   <ul>${lines}</ul>${o.kitchen_note?'<p>'+esc(o.kitchen_note)+'</p>':''}
   <div class="kt-run-next">${control}</div></article>`;
 };
 return `<section class="kt-run" aria-label="Pedidos en curso">
 <div class="kt-run-title"><h2>Pedidos</h2>${create?'<button type="button" data-op="run-new">＋ '+(state.cart.length?'Continuar pedido':'Nuevo pedido')+'</button>':''}</div>
 <div class="kt-run-tabs"><button type="button" data-op="simple-filter" aria-controls="kt33-live-list" data-filter="all" aria-pressed="${!filter}">Todos <b>${active.length}</b></button>${tabs}</div>
 <div id="kt33-live-list" class="kt-run-grid">${visible.map(item).join('')||'<div class="kt-run-empty">'+(filter?'Sin pedidos en esta etapa.':'Aquí aparecerán los pedidos que tomes y los que lleguen por QR.')+'</div>'}</div>
 </section>`;
}
function runCents(value){
 return /^\d+(?:[.,]\d{1,2})?$/.test(value.trim())?pesos(value.trim()):NaN;
}
function runChange(value,total){
 const n=runCents(value);
 return !Number.isSafeInteger(n)?'Escribe un importe válido':n<total?'Faltan '+mxn(total-n):'Cambio '+mxn(n-total);
}
document.addEventListener('input',e=>{
 const input=e.target;if(!input.matches('[data-run-cash]'))return;
 const o=state.orders.find(x=>x.id===input.dataset.runCash);if(!o||String(o.revision??'')!==input.dataset.rev)return;
 state.runCash??=Object.create(null);state.runCash[o.id]={rev:o.revision,value:input.value};
 input.closest('.kt-run-next').querySelector('.kt-run-change').textContent=runChange(input.value,o.total_cents)
});

function clearRunDrag(){
 const d=runDrag;runDrag=null;
 if(d){d.btn.style.removeProperty('--drag');d.btn.classList.remove('is-dragging')}
}
document.addEventListener('pointerdown',e=>{
 const btn=e.target.closest('.kt-run-slide');
 if(!btn||btn.disabled||runDrag||!e.isPrimary||e.button!==0||state.locked)return;
 const rect=btn.getBoundingClientRect();
 runDrag={btn,x:e.clientX,y:e.clientY,id:e.pointerId,width:rect.width,fromLeft:e.clientX-rect.left<=62};
 btn.setPointerCapture(e.pointerId);btn.classList.add('is-dragging')
});
document.addEventListener('pointermove',e=>{
 const d=runDrag;if(!d||d.id!==e.pointerId)return;
 if(Math.abs(e.clientY-d.y)>50||!d.btn.isConnected){clearRunDrag();return}
 if(d.fromLeft)d.btn.style.setProperty('--drag',Math.max(0,Math.min(d.width-52,e.clientX-d.x))+'px')
});
document.addEventListener('pointerup',e=>{
 const d=runDrag;if(!d||e.pointerId!==d.id)return;
 clearRunDrag();
 if(!d.btn.isConnected||Math.abs(e.clientY-d.y)>42)return;
 const dx=e.clientX-d.x;
 if(d.fromLeft&&dx>=Math.max(90,(d.width-52)*.88))runAdvance(d.btn,false);
 else if(Math.abs(dx)<7&&Math.abs(e.clientY-d.y)<7)runAdvance(d.btn,true)
});
for(const name of ['pointercancel','lostpointercapture'])document.addEventListener(name,e=>{if(runDrag?.id===e.pointerId)clearRunDrag()});
window.addEventListener('blur',clearRunDrag);
document.addEventListener('click',e=>{
 const btn=e.target.closest('.kt-run-slide');if(btn&&e.detail===0)runAdvance(btn,true)
});
async function runAdvance(btn,ask){
 if(state.locked||btn.disabled||!btn.isConnected||state.page!=='services'||state.offline||state.bid!==btn.dataset.bid)return;
 const step=btn.dataset.run,bid=state.bid;
 try{
  if(step==='checkout'){
   if(!homeDraftOpen()||!state.cart.length||state.pendingSubmission)return;
   if(ask&&!confirm('¿Confirmar el pedido de '+mxn(totalCart())+'?'))return;
   state.locked=true;btn.disabled=true;
   await checkout();return
  }
  const o=state.orders.find(x=>x.id===btn.dataset.id);
  if(!o||o.service_managed||String(o.revision??'')!==btn.dataset.rev||String(o.total_cents)!==btn.dataset.total||
     ({unpaid:'paid',preparing:'ready',ready:'delivered'})[homeStage(o)]!==step){
    render();throw Error('El pedido cambió. Revisa su estado actualizado.')
  }
  const cash=step==='paid';
  if(!allowedPages().includes(cash?'cashier':'kitchen')||!(cash?can('owner','platform','cashier'):can('owner','platform','kitchen')))throw Error('Tu perfil no puede realizar esta acción.');
  const input=btn.closest('.kt-run-next').querySelector('input');
  const received=cash?runCents(input.value):undefined;
  if(cash&&(!Number.isSafeInteger(received)||received<o.total_cents)){
   input.focus();throw Error('Revisa el efectivo recibido. '+runChange(input.value,o.total_cents))
  }
  const question=cash?'Cobrar '+mxn(o.total_cents)+' en efectivo · Cambio '+mxn(received-o.total_cents):step==='ready'?'Marcar listo':'Entregar';
  if(ask&&!confirm('¿'+question+' · Pedido #'+o.folio+'?'))return;
  state.locked=true;btn.disabled=true;input?.blur();
  btn.querySelector('.kt-run-text').textContent='Procesando…';
  await updateStatus(o.id,step,received);
  if(state.bid!==bid||state.page!=='services'||state.homeDraft)return;
  if(cash&&received>o.total_cents)notice('Cambio del pedido #'+o.folio+' · '+mxn(received-o.total_cents));
  if(state.runCash)delete state.runCash[o.id];
  if(state.simpleFilter)state.simpleFilter=step==='paid'?'preparing':step==='ready'?'ready':null;
  render();
  if(step!=='delivered')focusRun(o.id);
 }catch(err){notice(errText(err),true);if(btn.isConnected&&state.bid===bid)render()}
 finally{state.locked=false}
}
function focusRun(id){
 const card=document.querySelector('[data-ticket="'+CSS.escape(id)+'"]');
 card?.scrollIntoView({block:'nearest',behavior:'instant'})
}

function simpleHomePage(){
 if(homeDraftOpen())return '<div class="kt-run-compose"><button type="button" data-op="run-back">‹ Pedidos en curso</button><strong>Nuevo pedido</strong></div>'+ordersPage();
 const enabled=!!state.modules?.orders?.enabled;
 if(!enabled&&state.modules?.flowpass?.enabled)return flowPassOnlyHomePage();
 const granted=new Set(allowedPages());
 const protectedOrders=enabled&&canWatchOrders();
 const cashAllowed=granted.has('cashier')&&can('owner','cashier','platform');
 const kitchenAllowed=granted.has('kitchen');
 const orderAllowed=granted.has('orders')&&can('owner','waiter','platform');
 const service='/servicio?business='+encodeURIComponent(state.bid)+'&from=simple';
 const movement=(kind,glyph,label,hint)=>
  '<button type="button" class="kt32-action" data-op="quick-finance" data-kind="'+kind+'">'+
  '<span class="kt32-action-icon" aria-hidden="true">'+uiIcon(glyph)+'</span>'+
  '<span class="kt32-action-text"><strong>'+label+'</strong><small>'+hint+'</small></span>'+
  '<span class="kt32-action-arrow" aria-hidden="true">›</span></button>';
 const primary=granted.has('finance')&&can('owner','platform')?
  movement('sale','trending-up','Venta rápida','Registrar un ingreso')+
  movement('expense','trending-down','Gasto rápido','Registrar un gasto'):'';

 // V44: KiosTap is already the current application. FlowPass is the
 // only separate destination. Its access depends on the server license and role.
 const flowActive=!!state.modules?.flowpass?.enabled;
 const flowAllowed=can('owner','cashier','platform');
 const owner=can('owner','platform');
 const flowHref='/flowpass-panel?business='+encodeURIComponent(state.bid);
 const offlineSetup=enabled&&offlineCanTakeOrders()?
  '<div class="kt62-offline" role="status"><span class="kt62-small-dot '+(state.offlineReady?'is-ready':'')+'"></span><span>'+
  (state.offlineReady?'✓ Funciona sin internet':state.offlinePreparing?'Preparando copia local…':state.offlinePreparationError?'Copia local aún no disponible':'Preparando modo sin conexión…')+
  '</span>'+(state.offline?'<button type="button" data-op="offline-open" '+(!state.offlineReady?'disabled':'')+'>Abrir pedidos locales</button>':'')+
  '</div>':'';
 const flowLink=flowActive&&flowAllowed?
  '<section class="kt44-flow-link" aria-label="Abrir aplicación FlowPass"><div class="kt44-flow-brand"><span aria-hidden="true">'+uiIcon("calendar-days",22)+'</span><div><strong>FlowPass</strong><small>Turnos, citas y reservaciones</small></div></div><a href="'+esc(flowHref)+'">Abrir FlowPass <span aria-hidden="true">↗</span></a></section>':'';
 const flowAddon=!flowActive&&owner?
  '<div class="kt44-flow-addon"><div><strong>¿También necesitas gestionar turnos?</strong><span>FlowPass se activa por separado desde Configuración.</span></div><button type="button" data-op="license-open">Ver licencias <span aria-hidden="true">›</span></button></div>':'';
 const activeList=protectedOrders?homeBoard(state.orders,cashAllowed,kitchenAllowed,orderAllowed,service):"";
 // Operation counters belong on Inicio; financial analytics belong only in Finanzas.
 return '<section class="kt32-home kt33-home kt62-home">'+
   '<header class="kt62-home-title"><p>'+esc(business().name)+'</p><h1>Operación</h1></header>'+
   activeList+
   (primary?'<section class="kt62-quick"><h2 class="kt62-section-label">Acciones rápidas</h2><div class="kt32-actions kt33-actions">'+primary+'</div></section>':'')+
   offlineSetup+
   (flowLink?'<div class="kt62-flow-secondary">'+flowLink+'</div>':'')+
   '</section>';
}
function servicesPage(){if(SIMPLE_MODE){
  const mod=state.modules;
  if(mod&&!mod.orders?.enabled&&!mod.flowpass?.enabled)return licenseOnboardingPage();
  return simpleHomePage();
 }const mod=state.modules||{},flow=mod.flowpass||{},orders=mod.orders||{},owner=can('owner','platform');const date=flow.paid_until?new Date(flow.paid_until).toLocaleDateString('es-MX',{day:'2-digit',month:'long',year:'numeric'}):'';
 return `<section class="module-hero">${heroPhoto()}<div class="kt-hero-content">${heroLogo()}<p class="eyebrow">BIENVENIDO A KIOSTAP</p><h1>Tu negocio.<br><em>Tus herramientas.</em></h1><p>Hola, ${esc(state.me?.user?.display_name||'bienvenido')}. Activa y utiliza únicamente los servicios disponibles para ${esc(business().name)}.</p><div class="module-status-line"><span class="module-indicator"></span>${esc(business().name)} · Licencias validadas con el servidor</div></div></section>
 <section class="module-plan-strip"><div><span>PLAN CONTRATADO</span><strong>${esc(mod.plan?.name|| (mod.plan?.plan?'Pendiente de renovación':'Licencia anterior / prueba'))}</strong><small>${mod.plan?.paid_until?'Vence '+esc(new Date(mod.plan.paid_until).toLocaleDateString('es-MX')):''} ${mod.plan?.employee_limit!==null&&mod.plan?.employee_limit!==undefined?' · '+mod.plan.employee_limit+' lugares de FlowPass':''}</small></div><a href="/planes?business=${encodeURIComponent(state.bid)}" class="btn btn-light" target="_self">Planes y servicios ↗</a></section>
 <div class="module-section-title"><h2>Tu espacio de trabajo</h2><p>Selecciona la herramienta que necesitas.</p></div><div class="module-grid">
 ${serviceCard(orders.enabled&&(owner||allowedPages().some(k=>staffModuleChoices.includes(k))),'▦','KiosTap Pedidos','Menú QR, comandas, cocina, caja y reportes.',orders.enabled?'open-orders':'','Entrar a pedidos',orders.subscription==='trial'?'Acceso de prueba del sistema original':'')}
 ${serviceCard(flow.enabled,'◉','FlowPass','Turnos por QR, filas virtuales y control de atención.',flow.enabled?'flowpass-open':'','Abrir FlowPass',flow.enabled?'Vigente hasta '+date:flow.status==='expired'?'Tu licencia venció':'Requiere código de activación')}

 </div>${owner?`<section class="module-redeem"><div><span class="eyebrow">LICENCIAS Y RENOVACIONES</span><h2>¿Tienes un código de activación?</h2><p>Introduce el código que te entregó KiosTap para activar o renovar el plan completo de tu empresa. El código indica si contrataste FlowPass, KiosTap o ambos.</p></div><form id="module-redeem-form" class="module-redeem-form"><label for="module-license-code">Código de licencia</label><input id="module-license-code" name="code" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="100" placeholder="KT-PLAN-XXXXXX-XXXXXX-XXXXXX-XXXXXX" required><button class="btn" type="submit">Activar licencia →</button></form><small>Los códigos son de un solo uso, están vinculados a esta empresa y se verifican online.</small></section>`:`<div class="module-redeem module-for-staff"><strong>¿Necesitas activar FlowPass?</strong><p>Solicita al propietario de tu empresa que introduzca el código de licencia.</p></div>`}`;
}

/* V25: Safari positions fixed elements against transformed ancestors during
   animation. Keep the mobile cart OUTSIDE #app, in a viewport-level portal.
   The actual cart DOM and existing data-op actions are preserved. */
function syncMobileCartPortal(){
 document.getElementById('kt-mobile-cart-portal-v25')?.remove();
 document.body.classList.remove('kt-mobile-cart-open-v25');
 if((state.page!=='orders'&&!homeDraftOpen())||!can('owner','platform','waiter')||!window.matchMedia('(max-width: 760px)').matches)return;
 const cart=document.getElementById('quick-order-cart');
 const backdrop=document.querySelector('.quick-order-backdrop');
 const toggle=document.querySelector('.quick-order-bar');
 if(!cart||!backdrop||!toggle)return;
 const root=document.createElement('div');
 root.id='kt-mobile-cart-portal-v25';
 root.className='quick-order kt-mobile-cart-portal-v25';
 root.append(backdrop,cart,toggle);
 document.body.appendChild(root);
 const opened=!!state.cartOpen;
 document.body.classList.toggle('kt-mobile-cart-open-v25',opened);
 cart.setAttribute('role','dialog');
 cart.setAttribute('aria-modal',String(opened));
 cart.setAttribute('aria-hidden',String(!opened));
 cart.tabIndex=-1;
 toggle.setAttribute('aria-label','Ver carrito: '+state.cart.reduce((n,l)=>n+l.quantity,0)+' artículos, '+mxn(totalCart()));
}
function updateCartVisibility(open){
 state.cartOpen=!!open;
 const cart=document.getElementById('quick-order-cart');
 const backdrop=document.querySelector('.quick-order-backdrop');
 const toggle=document.querySelector('.quick-order-bar');
 cart?.classList.toggle('is-open',state.cartOpen);
 backdrop?.classList.toggle('is-open',state.cartOpen);
 toggle?.setAttribute('aria-expanded',String(state.cartOpen));
 cart?.setAttribute('aria-modal',String(state.cartOpen));
 cart?.setAttribute('aria-hidden',String(!state.cartOpen));
 document.body.classList.toggle('kt-mobile-cart-open-v25',state.cartOpen&&!!document.getElementById('kt-mobile-cart-portal-v25'));
 if(state.cartOpen){
  requestAnimationFrame(()=>cart?.querySelector('.quick-cart-close')?.focus({preventScroll:true}));
 }else if(toggle&&document.getElementById('kt-mobile-cart-portal-v25')){
  toggle.focus({preventScroll:true});
 }
}
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&state.cartOpen&&document.getElementById('kt-mobile-cart-portal-v25')){
  e.preventDefault();updateCartVisibility(false);
 }
});
const mobileCartBreakpoint=window.matchMedia('(max-width: 760px)');
if(mobileCartBreakpoint.addEventListener)mobileCartBreakpoint.addEventListener('change',()=>{if(state.token&&(state.page==='orders'||homeDraftOpen()))render()});
else if(mobileCartBreakpoint.addListener)mobileCartBreakpoint.addListener(()=>{if(state.token&&(state.page==='orders'||homeDraftOpen()))render()});
function orderLanes(orders){
 const pending=[],preparing=[],ready=[];
 for(const o of orders){
  if(o.refunded_at||o.split_at||['cancelled','refunded','split','delivered'].includes(o.status))continue;
  if(o.status==='pending'&&!o.paid_at)pending.push(o);
  const stage=o.kitchen_stage||(o.status==='paid'?'preparing':o.status);
  if(stage==='preparing')preparing.push(o);
  if(stage==='ready')ready.push(o);
 }
 return {pending,preparing,ready}
}
function updateOrderCounts(){
 const host=document.getElementById('kt-business-sidebar');
 if(!host)return;
 const {pending,preparing,ready}=orderLanes(state.orders);
 const cash=host.querySelector('.nav-item[data-page="cashier"]'),kitchen=host.querySelector('.nav-item[data-page="kitchen"]');
 function paint(btn,n,detail){
  if(!btn)return;
  paintOne(btn,n,detail);
  const quick=document.querySelector('.mobile-bottom button[data-page="'+btn.dataset.page+'"]');
  if(quick){
   paintOne(quick,n,detail);
   const name=quick.querySelector('.kt-dock-label')?.textContent;
   if(name)quick.setAttribute('aria-label',n?name+', '+detail:name)
  }
 }
 function paintOne(btn,n,detail){
  if(!btn)return;
  let badge=btn.querySelector('.kt-order-count');
  if(!n){badge?.remove();return}
  if(!badge){badge=document.createElement('span');badge.className='nav-count kt-order-count';btn.append(badge)}
  if(badge.textContent!==String(n))badge.textContent=String(n);
  badge.title=detail;badge.setAttribute('aria-label',detail)
 }
 const pickup=ready.filter(o=>!pending.includes(o));
 paint(cash,pending.length+pickup.length,pending.length+' por cobrar · '+pickup.length+' para entregar');
 paint(kitchen,preparing.length+(cash?0:ready.length),preparing.length+' en preparación'+(cash?'':' · '+ready.length+' para entregar'))
}
function render(){clearRunDrag();document.body.classList.toggle('kt-simple-v32',SIMPLE_MODE);if(SIMPLE_MODE)document.body.dataset.ktTheme=readOperatorTheme();document.body.classList.toggle('kt-drawer-visible',state.mobile);
 const rolesOpen=state.page==='staff'&&!!document.querySelector('.kh-roles[open]');
 const simpleLicenseOpen=SIMPLE_MODE&&state.page==='settings'&&!!document.querySelector('#kt-license-section[open]');
 const simpleSettingsOpen=SIMPLE_MODE&&!!document.querySelector('.kt33-settings[open]');
 if(!state.token){document.getElementById('kt-mobile-cart-portal-v25')?.remove();document.body.classList.remove('kt-mobile-cart-open-v25');displayAuth();return;}const orderScroll=$('#app')?.dataset.page==='orders'&&(state.page==='orders'||homeDraftOpen())?window.scrollY:null;const sidebarScroll=$('#kt-business-sidebar')?.scrollTop??0;const b=business();const selectedBrand=/^#[0-9a-fA-F]{6}$/.test(b.color||'')?b.color:'#177b62';document.documentElement.style.setProperty('--brand',selectedBrand);if(SIMPLE_MODE){document.documentElement.style.setProperty('--kt62-operator-accent',readableOperatorAccent(selectedBrand));const meta=document.querySelector('meta[name="theme-color"]');if(meta)meta.content=readOperatorTheme()==='dark'?'#121316':'#f2f2f7';}globalThis.KiosTapBrand?.apply(selectedBrand);document.body.dataset.role=state.role;
  if(!allowedPages().includes(state.page))state.page='services';const ns=nav();const desktopSidebar=SIMPLE_MODE&&window.matchMedia('(min-width:1024px)').matches;
  $('#app').innerHTML=`<div class="app kt-integrated-shell"><div class="backdrop ${state.mobile?'show':''}" data-op="hide-menu" aria-hidden="true"></div><aside id="kt-business-sidebar" class="sidebar ${state.mobile?'open':''}" aria-label="Menú de navegación de KiosTap" aria-hidden="${!(state.mobile||desktopSidebar)}" ${state.mobile||desktopSidebar?'':'inert'}>
    <div class="logo"><img class="logo-mark" src="/kiostap-logo-official-64.png?v=2" alt="Logo oficial de KiosTap" width="42" height="42" style="object-fit:cover;border-radius:13px"><div><div class="logo-title">KiosTap</div><div class="logo-sub">${SIMPLE_MODE?'Operación':'Business Studio · Clásico'}</div></div><button type="button" class="kt-drawer-close" data-op="hide-menu" aria-label="Cerrar menú" title="Cerrar menú">×</button></div>
    <div class="sb-cap">${can('platform')?'CONTROL GLOBAL':'ESTABLECIMIENTO'}</div>
    <button class="business-select" data-op="business-picker"><span class="biz-avatar">${uiIcon('store',22)}</span><span style="min-width:0;flex:1"><strong>${esc(b.name)}</strong><small>${esc(can('platform')?'Todos tus establecimientos':'Espacio seguro')}</small></span>${state.businesses.length>1?'⌄':''}</button>
    <div class="sb-cap" style="margin-top:24px">Tu espacio</div><nav class="nav">${ns.map(([id,icon,name])=>`<button class="nav-item ${state.page===id?'active':''}" data-op="nav" data-page="${id}"><span class="ico">${simpleIcon(id)}</span><span>${esc(name)}</span>${id==='messages'&&state.messagesUnread?`<span class="nav-count">${state.messagesUnread}</span>`:''}</button>`).join('')}${SIMPLE_MODE?'<button type="button" class="nav-item kh-more-button" data-op="operator-more"><span class="ico">'+uiIcon('settings')+'</span><span>Más</span></button>':''}</nav>
    ${!SIMPLE_MODE&&state.modules?.orders?.enabled&&(can('owner','platform')||allowedPages().includes('orders')||allowedPages().includes('cashier'))?`<a class="nav-item" href="/mesas?business=${encodeURIComponent(state.bid)}" style="margin:10px 8px;display:flex;gap:9px;text-decoration:none"><span class="ico">▦</span><span>Mesas y cuentas ↗</span></a><a class="nav-item" href="/instalar">Instalar aplicación ↗</a>${state.role==='owner'?`<button class="nav-item" data-op="offline-prepare">Preparar este dispositivo</button>`:''}`:''}
    ${!SIMPLE_MODE&&state.modules?.orders?.enabled&&canWatchOrders()?`<a class="nav-item" href="/servicio?business=${encodeURIComponent(state.bid)}" style="margin:10px 8px;display:flex;text-decoration:none">Cuentas y cobros ↗</a>`:''}
    ${!SIMPLE_MODE&&state.modules?.orders?.enabled&&can('owner','platform')?`<a class="nav-item" href="/inventario?business=${encodeURIComponent(state.bid)}" style="margin:10px 8px;display:flex;align-items:center;gap:9px;text-decoration:none"><span class="ico">▤</span><span>Inventario y costos ↗</span></a>`:''}
    ${SIMPLE_MODE&&!!state.modules?.flowpass?.enabled&&can('owner','cashier','platform')?'<a class="nav-item kt-flowpass-side '+(location.pathname==='/flowpass-panel'?'active':'')+'" href="/flowpass-panel?business='+encodeURIComponent(state.bid)+'" style="margin:8px 8px;display:flex;align-items:center;gap:9px;text-decoration:none"><span class="ico">'+uiIcon('calendar-days')+'</span><span>FlowPass</span><span style="margin-left:auto;font-size:10px;opacity:.7">↗</span></a>':''}${SIMPLE_MODE&&allowedPages().includes('products')?`<button type="button" class="nav-item ${state.page==='products'?'active':''}" data-op="nav" data-page="products"><span class="ico">${uiIcon("book-text")}</span><span>Editar menú</span></button>`:''}${SIMPLE_MODE&&allowedPages().includes('licenses')?'<button type="button" class="nav-item '+(state.page==='licenses'?'active':'')+'" data-op="nav" data-page="licenses"><span class="ico">'+uiIcon('shield')+'</span><span>Licencias</span></button>':''}${SIMPLE_MODE&&allowedPages().includes('settings')?`<button type="button" class="nav-item kt44-settings-side" data-op="nav" data-page="settings"><span class="ico">${uiIcon("settings")}</span><span>Configuración</span></button>`:''}${!SIMPLE_MODE&&state.modules?.flowpass?.enabled&&can('owner','cashier','platform')?`<button class="nav-item" data-op="flowpass-open" style="margin:16px 8px 0;border:1px solid #b8e4c64d;border-radius:12px"><span class="ico">${uiIcon("calendar-days")}</span><span>FlowPass · Turnos</span><span style="font-size:9px;opacity:.7">↗</span></button>`:''}<button type="button" class="nav-item kt-v23-mobile-alerts" data-op="enable-alerts" ${state.alertsEnabled?'disabled':''}><span class="ico">${uiIcon("bell-ring")}</span><span>${state.alertsEnabled?'Avisos activos':'Activar avisos de pedidos'}</span></button><button type="button" class="nav-item kt-v23-mobile-logout" data-op="logout"><span class="ico">${uiIcon("log-out")}</span><span>Salir de mi cuenta</span></button><div class="sb-bottom"><div class="local-badge ${state.offline?'offline':''}"><span class="dot"></span>${state.offline?'Sin conexión':state.connected?'Conectado':'Actualizando…'}</div><p>La sesión y los permisos se verifican en el servidor, no en este navegador. Guarda tus contraseñas en un lugar seguro.</p></div>
    </aside><div class="main"><header class="topbar"><div style="display:flex;align-items:center;gap:12px">${SIMPLE_MODE?operatorHeaderNav():''}${desktopSidebar?'':'<button class="icon-btn mobile-toggle" data-op="show-menu" aria-label="Abrir menú" aria-expanded="'+state.mobile+'" aria-controls="kt-business-sidebar">'+uiIcon("menu")+'</button>'}<div><span class="crumb">${SIMPLE_MODE?esc(b.name):'KiosTap Clásico / '+esc(b.name)}</span><div class="topbar-title">${esc(SIMPLE_MODE&&state.page==='services'?(state.modules?.orders?.enabled?'Operación':'Inicio'):titles[state.page])}</div></div></div>
    <div class="topbar-actions">${SIMPLE_MODE?`<div class="kt39-sound-slot" aria-label="Sonidos de la interfaz"></div><details class="kt33-settings"><summary aria-label="Ajustes, avisos y sesión" title="Ajustes rápidos">${uiIcon("settings")}</summary><div class="kt33-settings-panel"><strong>Ajustes rápidos</strong><a class="kt33-setting-row" href="/seguridad" style="text-decoration:none">Seguridad de la cuenta</a>${operatorLive.setting('kt33-setting-row')}<span id="connection" class="cloud-status">● Conectando…</span><button type="button" class="kt33-setting-row" data-op="enable-alerts" ${state.alertsEnabled?'disabled':''}>${state.alertsEnabled?'✓ Avisos de pedidos activos':'♫ Activar avisos de pedidos'}</button><p class="kt39-sound-help">Activa o silencia los sonidos desde el botón de bocina del encabezado.</p><button type="button" class="kt33-setting-row kt33-logout" data-op="logout">Cerrar sesión</button></div></details>`:`<span id="connection" class="cloud-status">● Conectando…</span><span id="online-peers" class="cloud-peers" title="Sesiones conectadas a este establecimiento">—</span><button class="btn btn-light btn-small cloud-alert-toggle" data-op="enable-alerts" ${state.alertsEnabled?'disabled':''} title="Activar notificaciones sonoras en esta pantalla">${state.alertsEnabled?'♫ Avisos activos':'♫ Activar avisos'}</button><span class="premium-role" title="${esc(roles[state.role])}">${esc(state.me?.user?.display_name||'Usuario')} · ${esc(roles[state.role])}</span><button class="btn btn-light btn-small" data-op="logout">Salir</button>`}</div></header>
    <main class="container" id="page-content">${state.offline?'<div class="cloud-alert" role="alert">${uiIcon("alert-triangle",18)} Se perdió la conexión con el servidor. Puedes consultar los últimos datos visibles, pero los cambios no se enviarán. Conserva esta pestaña abierta.</div>':''}${location.protocol==='http:'&&!['localhost','127.0.0.1'].includes(location.hostname)?'<div class="cloud-alert" role="alert">${uiIcon("alert-triangle",18)} Modo LAN de pruebas sin cifrar: usa cuentas y datos ficticios. No introduzcas contraseñas reales. Para uso comercial necesitas HTTPS.</div>':''}${!state.draftPersisted?'<div class="cloud-alert" role="alert">${uiIcon("alert-triangle",18)} El navegador no pudo guardar el borrador en este dispositivo. No cierres esta pestaña con pedidos pendientes.</div>':''}${content()}</main></div></div>
    <nav class="mobile-bottom ${state.mobile?'is-drawer-open':''}" aria-label="Navegación rápida" aria-hidden="${state.mobile}" ${state.mobile?'inert':''} style="--kt-dock-items:${SIMPLE_MODE?Math.min(5,ns.length+1):Math.max(1,Math.min(ns.length,5))}">${ns.slice(0,SIMPLE_MODE?4:5).map(([id,icon,name])=>`<button type="button" data-op="nav" data-page="${id}" class="${state.page===id?'active':''}" aria-label="${esc(name)}" ${state.page===id?'aria-current="page"':''}><span class="ico" aria-hidden="true">${simpleIcon(id)}</span><span class="kt-dock-label">${esc(name)}</span></button>`).join('')}${SIMPLE_MODE?`<button type="button" data-op="operator-more" class="${ns.slice(0,4).some(([id])=>id===state.page)?'':'active'}" aria-label="Más herramientas" aria-haspopup="dialog"><span class="ico" aria-hidden="true">${simpleIcon('more')}</span><span class="kt-dock-label">Más</span></button>`:''}</nav>`;
  // Rebuilding a desktop page must not jump the independent sidebar back to the top.
  const nextSidebar=$('#kt-business-sidebar');if(nextSidebar)nextSidebar.scrollTop=sidebarScroll;
  $('#app').dataset.page=homeDraftOpen()?'orders':state.page;
  if(rolesOpen)document.querySelector('.kh-roles')?.setAttribute('open','');
  if(simpleLicenseOpen)document.getElementById('kt-license-section')?.setAttribute('open','');
  if(simpleSettingsOpen)document.querySelector('.kt33-settings')?.setAttribute('open','');
  updateOrderCounts();
  syncMobileCartPortal();
  if(orderScroll!==null)window.scrollTo(0,orderScroll);
  connectionIndicator();
}
const homeCards={sales:'Ventas',activity:'Actividad',attention:'Requiere tu atención',notes:'Notas y pendientes',ranking:'Más vendidos hoy'};
const roleLabels={owner:'Propietario',cashier:'Caja',waiter:'Mesero',kitchen:'Cocina'};
const dockLabels={overview:'Inicio',services:'Operación',cashier:'Caja',finance:'Finanzas',kitchen:'Cocina',orders:'Pedidos',history:'Historial',messages:'Mensajes',catalog:'Menú',nfc:'NFC'};
let homeData=null,homeRequest=0,homePeriod=1,homeUpdated=0,roleConfig=null;
function homeScope(){return 'kt-layout-v1:'+state.me?.user?.id+':'+state.bid}
function initialSection(){
 if(!SIMPLE_MODE||!state.modules?.orders?.enabled)return 'services';
 const granted=allowedPages();
 const target=state.modules.dock?.[0]||({owner:'overview',kitchen:'kitchen',cashier:'cashier'})[state.role];
 return granted.includes(target)?target:'services'
}
async function loadHome(force=false){
 if(state.page!=='overview'||!allowedPages().includes('overview'))return;
 if(!force&&Date.now()-homeUpdated<30000)return;
 const seq=++homeRequest,scope=homeScope(),path='/businesses/'+encodeURIComponent(state.bid);
 homeUpdated=Date.now();
 try{
  const [data,summary]=await Promise.all([api(path+'/overview?days='+Math.max(7,homePeriod)),
    can('owner','platform')?api(path+'/finance/summary').catch(()=>null):null]);
  if(seq!==homeRequest||scope!==homeScope())return;
  homeData={...data,summary};
 }catch(e){
  if(seq!==homeRequest||scope!==homeScope())return;
  homeData={error:errText(e)};
  if(e.httpStatus===403)await loadModules().catch(()=>{});
 }
 if(scope===homeScope()&&state.page==='overview'&&!state.modal&&!state.mobile)render()
}
function homeLayout(){
 try{const saved=JSON.parse(localStorage.getItem(homeScope()));if(Array.isArray(saved))return saved.filter(k=>Object.hasOwn(homeCards,k))}catch{}
 return Object.keys(homeCards)
}
function salesCard(data){
 const series=data.sales,rows=series.slice(-homePeriod),sum=rows.reduce((n,x)=>n+x.net,0);
 const bars=homePeriod===1?series:rows;
 const groups=[],step=Math.ceil(bars.length/31);
 const dayLabel=date=>date.slice(5).split('-').reverse().join('/');
 for(let i=0;i<bars.length;i+=step){
  const chunk=bars.slice(i,i+step);
  groups.push({label:dayLabel(chunk[0].date)+(chunk.length>1?' – '+dayLabel(chunk.at(-1).date):''),value:chunk.reduce((n,x)=>n+x.net,0)})
 }
 const max=Math.max(1,...groups.map(g=>Math.abs(g.value)));
 const diff=sum-(series.at(-2)?.net||0);
 const expense=data.expenses?.slice(-homePeriod).reduce((a,b)=>a+b,0);
 return '<div class="kh-flex"><h2>'+(homePeriod===1?'Ventas de hoy':'Ventas netas')+'</h2><select aria-label="Periodo de ventas" id="kh-period">'+[1,7,30,90,365].map(n=>'<option value="'+n+'" '+(homePeriod===n?'selected':'')+'>'+(n===1?'Hoy':'Últimos '+n+' días')+'</option>').join('')+'</select></div>'+
 '<strong class="kh-total">'+mxn(sum)+'</strong><small>'+(homePeriod===1?(diff>0?'+':'')+mxn(diff)+' frente a ayer':rows[0].date+' — '+rows.at(-1).date)+'</small>'+
 '<div class="kh-bars">'+groups.map((g,i)=>'<button type="button" data-op="kh-bar" aria-label="'+g.label+' · '+mxn(g.value)+'" title="'+g.label+' · '+mxn(g.value)+'" style="height:'+Math.max(3,Math.abs(g.value)/max*100)+'%;background:'+(g.value<0?'#c35b43':i===groups.length-1?'#17845e':'#77bba4')+'!important"></button>').join('')+'</div>'+
 '<div class="kh-axis">'+(groups.length<=7?groups.map(g=>'<small>'+g.label+'</small>').join(''):'<small>'+dayLabel(bars[0].date)+'</small><small>'+dayLabel(bars.at(-1).date)+'</small>')+'</div>'+
 '<small id="kh-caption" aria-live="polite">'+(homePeriod===1?'Últimos 7 días':step>1?'Por bloques de '+step+' días':'Por día')+' · Selecciona una barra</small>'+
 (expense!=null?'<div class="kh-flex kh-line"><span>Gastos <b>'+mxn(expense)+'</b></span><span>Flujo tras gastos <b>'+mxn(sum-expense)+'</b></span></div>':'')
}
function homeView(){
 const data=homeData||{},parts={},owner=can('owner','platform');
 if(data.sales?.length)parts.sales=salesCard(data);
 const active=state.orders.filter(o=>homeStage(o)&&(!can('kitchen')||homeStage(o)!=='unpaid'));
 const open=(label,page='services',filter='')=>'<button type="button" class="kh-row" data-filter="'+filter+'" data-op="nav" data-page="'+page+'">'+label+' <span>›</span></button>';
 if(canWatchOrders()){
  parts.activity='<h2>Actividad</h2>'+open(active.length+' pedidos activos')+open(active.filter(o=>homeStage(o)==='ready').length+' listos para entregar','services','ready');
  if(allowedPages().includes('cashier')&&can('owner','cashier','platform'))parts.activity+=open(state.shift&&!state.shift.closed_at?'Caja abierta':'Caja cerrada','cashier');
 }
 const due=active.filter(o=>homeStage(o)==='unpaid').length;
 const delayed=active.filter(o=>homeStage(o)==='preparing'&&Date.now()-Date.parse(o.created_at)>1200000).length;
 const alerts=(due?open(due+' por cobrar','services','unpaid'):'')+(delayed?open(delayed+' en cocina · recibidos hace más de 20 min','services','preparing'):'')+
 (data.low?.length?'<a class="kh-row" href="/inventario?business='+encodeURIComponent(state.bid)+'">Existencias bajas · '+esc(data.low.slice(0,3).join(', '))+' ›</a>':'');
 if(data.today){
  const t=data.today;
  parts.activity=(parts.activity||'<h2>Actividad</h2>')+'<div class="kh-flex kh-line"><span>Cobrados hoy <b>'+t.count+'</b></span><span>Ticket promedio <b>'+(t.count?mxn(t.average):'—')+'</b></span></div>';
  if(t.profit!=null&&homePeriod===1&&parts.sales)parts.sales+='<div class="kh-line">Ganancia estimada <b>'+mxn(t.profit)+'</b></div><small>Después de insumos y gastos registrados. Antes de impuestos.</small>';
 }
 const difference=data.summary?.cash_reconciliation?.difference_cents;
 if(difference)parts.attention='<h2>Requiere tu atención</h2>'+open('Diferencia de caja · '+mxn(difference),'finance');
 if(alerts)parts.attention=(parts.attention||'<h2>Requiere tu atención</h2>')+alerts;

 if(data.notes)parts.notes='<div class="kh-flex"><h2>Notas y pendientes</h2><button data-op="kh-note">＋ Nota</button></div>'+
 (data.notes.map(n=>'<div class="kh-note"><button data-op="kh-done" data-id="'+n.id+'" aria-label="Cambiar estado" aria-pressed="'+!!n.done+'">'+(n.done?'✓':'○')+'</button><span '+(n.done?'style="text-decoration:line-through"':'')+'>'+esc(n.body)+'<small>'+(n.shared?'Equipo':'Personal')+(n.pinned?' · Fijada':'')+'</small></span>'+(n.mine||owner?'<button data-op="kh-pin" data-id="'+n.id+'">'+(n.pinned?'Soltar':'Fijar')+'</button><button data-op="kh-remove" aria-label="Eliminar nota" data-id="'+n.id+'">×</button>':'')+'</div>').join('')||'<small>Añade una nota personal o para el equipo.</small>');
 if(data.summary?.top_products?.length)parts.ranking='<h2>Más vendidos hoy</h2>'+data.summary.top_products.slice(0,5).map(x=>'<div class="kh-flex kh-line"><span>'+esc(x.name)+'</span><b>'+x.quantity+' uds.</b></div>').join('')+open('Ver Finanzas','finance');
 const cards=homeLayout().filter(k=>parts[k]).map(k=>'<section class="kh-card kh-'+k+'">'+parts[k]+'</section>').join('');
 return '<div class="kh"><header class="kh-flex"><div><h1>Inicio</h1></div><button data-op="kh-layout">Personalizar</button><button class="kh-primary" data-op="nav" data-page="services">Operación ›</button></header>'+
 (data.error?'<p role="alert">'+esc(data.error)+' <button data-op="kh-refresh">Reintentar</button></p>':'')+
 '<div class="kh-grid">'+(cards||(!homeData?'Cargando…':'Sin tarjetas visibles. Revisa Personalizar o los permisos de tu perfil.'))+'</div></div>'
}
function roleButtons(){
 return '<details class="kh-roles"><summary>Secciones y barra por rol</summary><p>Las excepciones individuales se conservan. Los cambios aplican al volver a entrar.</p>'+Object.entries(roleLabels).map(([k,v])=>'<button class="btn btn-light" data-op="kh-role" data-id="'+k+'">'+v+'</button>').join(' ')+'</details>'
}
async function homeAction(node,op,id){
 const bid=encodeURIComponent(state.bid);
 if(op==='kh-bar'){document.getElementById('kh-caption').textContent=node.title;return}
 if(op==='kh-refresh')return loadHome(true);
 if(op==='kh-layout'){
  state.modal='home-layout';
  const shown=homeLayout(),keys=[...new Set([...shown,...Object.keys(homeCards)])];
  modalForm('Personalizar Inicio','Elige las tarjetas y su orden en este dispositivo. Solo aparecen con datos y permisos.',keys.map(k=>'<div class="kh-flex"><label><input type="checkbox" name="cards" value="'+k+'" '+(shown.includes(k)?'checked':'')+'> '+homeCards[k]+'</label><button class="btn btn-light" type="button" data-op="kh-up" aria-label="Subir '+homeCards[k]+'">↑</button></div>').join(''));return
 }
 if(op==='kh-up'){const row=node.parentElement,prev=row.previousElementSibling;if(prev?.classList.contains('kh-flex'))row.parentNode.insertBefore(row,prev);return}
 if(op==='kh-role'){
  const cfg=await api('/businesses/'+bid+'/role-layout');
  if(bid!==encodeURIComponent(state.bid)||state.page!=='staff')return;
  roleConfig=cfg;state.editing=id;state.modal='role-layout';
  const current=cfg[id];
  modalForm(roleLabels[id],'El primer acceso abre al entrar. Deja los cuatro en automático para usar el orden recomendado. Inicio es necesario para ver ventas o notas. Las acciones siguen limitadas por el perfil.',
   (id==='owner'?'':moduleCheckboxes(current.modules))+
   [0,1,2,3].map(i=>'<label>Acceso '+(i+1)+'<select class="field" name="dock"><option value="">Automático</option>'+Object.entries(dockLabels).filter(([k])=>id==='owner'||!['finance','nfc'].includes(k)).map(([k,v])=>'<option value="'+k+'" '+(current.dock[i]===k?'selected':'')+'>'+v+'</option>').join('')+'</select></label>').join(''));return
 }
 if(op==='kh-note'){
  state.modal='home-note';modalForm('Nueva nota','Solo tú puedes ver las notas personales.','<textarea class="field" name="body" required maxlength="500" placeholder="Escribe aquí"></textarea><label><input type="checkbox" name="shared"> Compartir con el equipo autorizado</label><label><input type="checkbox" name="pinned"> Fijar arriba</label>');return
 }
 if(op==='kh-remove'&&!confirm('¿Eliminar esta nota?'))return;
 await api('/businesses/'+bid+'/overview/notes/'+encodeURIComponent(id)+'/'+op.slice(3),'POST',{});
 await loadHome(true)
}

function content(){switch(state.page){case 'overview':return homeView();case 'services':return servicesPage();case 'licenses':return businessLicensePage();case 'nfc':return nfcCardsSection();case 'platform':return platformPage();case 'messages':return messagesPage();case 'dashboard':return dashboardPage();case 'orders':return ordersPage();case 'catalog':return catalogPage();case 'cashier':return cashierPage();case 'finance':return financePage();case 'kitchen':return kitchenPage();case 'history':return historyPage();case 'products':return productsPage();case 'staff':return staffPage();case 'settings':return settingsPage();case 'audit':return auditPage();default:return dashboardPage()}}
function messagesPage(){
 const rows=state.messages||[];
 return pageHeader('CENTRO DE COMUNICACIÓN','Mensajes','Comunícate directamente con el equipo de KiosTap. Aquí recibirás avisos y podrás responder.')+
 `<section class="card panel kt-business-messages"><div class="kt-message-thread-head"><div><h2 class="section-title">Conversación con KiosTap</h2><p class="cloud-head-note">Pueden leer y responder el dueño, los empleados autorizados y el equipo de KiosTap.</p></div><button class="btn btn-light btn-small" data-op="messages-refresh">Actualizar</button></div><div class="kt-message-thread">${rows.map(m=>`<article class="kt-message-bubble ${m.sender_role==='platform'?'received':'sent'}"><div class="kt-message-bubble-meta"><strong>${m.sender_role==='platform'?'Equipo KiosTap': 'Tú · '+esc(state.me?.user?.display_name||'Usuario')}</strong><time>${esc(new Date(m.created_at).toLocaleString('es-MX'))}</time></div><p>${esc(m.body)}</p></article>`).join('')||blank('message-square','Tu bandeja está vacía','Cuando KiosTap te envíe un mensaje, aparecerá aquí.')}</div><form id="kt-business-message-form" class="kt-message-compose"><label>Escribe una respuesta<textarea name="body" class="field" rows="3" maxlength="4000" placeholder="Escribe tu mensaje..." required></textarea></label><button class="btn" type="button" data-op="business-message-send">Enviar mensaje</button></form></section>`;
}
function dashboardPage(){const day=new Date().toLocaleDateString('en-CA');const today=state.orders.filter(x=>x.business_day===day),sold=today.filter(x=>['paid','ready','delivered'].includes(x.status));
 const total=sold.reduce((s,o)=>s+o.total_cents,0),pending=today.filter(x=>x.status==='pending').length,ready=today.filter(x=>x.status==='ready').length;
 return dashboardHero()+pageHeader('OPERACIÓN EN VIVO','Tu negocio en un vistazo','Datos del establecimiento seleccionado, actualizados desde el servidor.',can('owner','platform')?'<button class="btn" data-op="nav" data-page="orders">＋ Nuevo pedido</button>':'')+
 `<div class="cloud-grid cloud-stats"><div class="card cloud-stat"><span>Ventas cobradas hoy</span><strong>${mxn(total)}</strong><small>Solo órdenes pagadas</small></div><div class="card cloud-stat"><span>Por cobrar</span><strong>${pending}</strong><small>Pedidos en espera</small></div><div class="card cloud-stat"><span>Listos para entregar</span><strong>${ready}</strong><small>Órdenes preparadas</small></div></div><div class="card panel"><h2 class="section-title">Actividad reciente</h2>${state.orders.slice(0,6).map(o=>compactOrder(o)).join('')||blank('receipt','Sin órdenes','Los pedidos del QR y del dueño aparecerán aquí.')}</div>`;}
function compactOrder(o){return `<div class="compact-row"><div class="mini-icon">${uiIcon("receipt",24)}</div><div style="flex:1"><strong>Pedido #${String(o.folio).padStart(3,'0')}</strong><small>${stamp(o.created_at)} · ${(o.items||[]).length} productos</small></div><div class="right"><strong class="num">${mxn(o.total_cents)}</strong><div style="margin-top:5px">${status(o.status)}</div></div></div>`}
function catalogPage(){return pageHeader('MENÚ DEL NEGOCIO','Productos y precios','Consulta todo el catálogo. Este perfil no puede crear ni modificar pedidos.')+`<div class="product-grid">${state.products.map(p=>productCard(p,false)).join('')||blank('utensils','Sin productos','El dueño aún no agrega artículos.')}</div>`;}
function productCard(p,allow){const open=allow&&state.expanded===p.id;const total=p.price_cents+(p.extras||[]).filter(x=>state.extraIds.has(x.id)).reduce((s,e)=>s+e.price_cents,0);return `<article class="product cloud-product ${open?'selected':''}" data-id="${esc(p.id)}">
  <div class="product-main" ${allow&&p.available?'data-op="expand"':''} data-id="${esc(p.id)}"><div class="product-photo">${p.photo?`<img src="${esc(p.photo)}" alt="">`:'<span class="emoji">'+uiIcon('utensils',27)+'</span>'}</div><div class="product-info"><div class="cat-label">${esc(p.category)}</div><strong class="product-name">${esc(p.name)}</strong><p class="product-desc">${esc(p.description)}</p><div class="product-bottom"><strong class="price num">${mxn(p.price_cents)}</strong>${allow?`<div class="quick-product-actions"><button class="btn btn-small" data-op="expand" data-id="${esc(p.id)}" ${!p.available?'disabled':''}>${open?'Cerrar':p.available?'Opciones':'Agotado'}</button>${allow&&p.available?'<button class="quick-add" type="button" data-op="quick-add" data-id="'+esc(p.id)+'" aria-label="Agregar '+esc(p.name)+' al pedido">＋</button>':''}</div>`:`<span class="tiny">${p.available?'Disponible':'Agotado'}</span>`}</div></div></div>
 ${open?`<div class="product-options"><div class="option-top"><div><span class="eyebrow">PERSONALIZAR</span><h3>${esc(p.name)}</h3></div><button class="option-close" data-op="expand" data-id="${esc(p.id)}">✕</button></div><div class="option-cols"><div class="option-settings"><div class="quantity-line"><strong>Cantidad</strong><div class="cloud-qty"><button data-op="qty-down">−</button><strong>${state.quantity}</strong><button data-op="qty-up">+</button></div></div>${(p.extras||[]).length?`<div class="extras-head"><strong>Extras</strong><small>Personaliza tu pedido</small></div><div class="extra-list">${p.extras.map(e=>`<label class="extra-line"><input type="checkbox" data-extra="${esc(e.id)}" ${state.extraIds.has(e.id)?'checked':''}> ${esc(e.name)} <span class="extra-price">+${mxn(e.price_cents)}</span></label>`).join('')}</div>`:''}</div><div class="option-notes"><label class="opt-label" for="cloud-note">Indicaciones</label><textarea class="field" rows="3" id="cloud-note" placeholder="Sin cebolla, poco hielo..." maxlength="200">${esc(state.note)}</textarea><div class="option-totals"><span>Subtotal</span><strong>${mxn(total*state.quantity)}</strong></div><button class="btn option-add" data-op="cart-add" data-id="${esc(p.id)}">＋ Agregar al carrito</button></div></div></div>`:''}</article>`}
function foldOrderText(value){return String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('es-MX')}
function orderCategories(){return ['',...new Set(state.products.map(p=>String(p.category||'Otros').trim()).filter(Boolean))]}
function orderProductsMarkup(){
 const query=foldOrderText(state.search).trim();
 const products=state.products.filter(p=>(!state.orderCategory||String(p.category||'Otros').trim()===state.orderCategory)&&(!query||foldOrderText(p.name+' '+p.category+' '+(p.description||'')).includes(query)));
 return products.map(p=>productCard(p,true)).join('')||blank('utensils','Sin resultados','Prueba otra categoría o búsqueda.');
}
function refreshOrderCatalog(){
 const grid=$('#quick-order-products');if(grid)grid.innerHTML=orderProductsMarkup();
 const row=$('#order-category-row');row?.querySelectorAll('button[data-op="order-category"]').forEach(btn=>{const selected=btn.dataset.category===state.orderCategory;btn.classList.toggle('selected',selected);btn.setAttribute('aria-pressed',String(selected));});
}
/* Fast cart updates in /simple: preserve search focus, scroll and product cards.
   No API writes, no order side effects. A missing DOM falls back to full render. */
function cartLinesHTML(){return state.cart.length?state.cart.map((l,i)=>`<div class="cloud-cart-line"><div class="cart-line-body"><strong>${esc(l.name)}</strong><div class="quick-cart-qty"><button type="button" data-op="cart-qty" data-index="${i}" data-delta="-1" aria-label="Restar uno de ${esc(l.name)}" ${state.pendingSubmission||l.quantity===1?'disabled':''}>−</button><span aria-label="${l.quantity} unidades">${l.quantity}</span><button type="button" data-op="cart-qty" data-index="${i}" data-delta="1" aria-label="Agregar uno de ${esc(l.name)}" ${state.pendingSubmission||l.quantity>=99?'disabled':''}>＋</button></div><small style="display:block;color:#839786">${esc(l.extras.map(x=>x.name).join(' · '))}${l.note?' · '+esc(l.note):''}</small></div><div class="cart-line-right"><strong>${mxn(l.subtotal)}</strong><button class="link-btn red" data-op="remove" data-index="${i}" ${state.pendingSubmission?'disabled':''}>Quitar</button></div></div>`).join(''):blank('shopping-cart','Carrito vacío','Elige tus productos favoritos.');}
function refreshCartUI(){
 if(!SIMPLE_MODE||(state.page!=='orders'&&!homeDraftOpen()))return render();
 const cart=document.getElementById('quick-order-cart');
 const bar=document.querySelector('.quick-order-bar');
 const lines=cart?.querySelector('.cart-lines');
 if(!cart||!bar||!lines)return render();
 lines.innerHTML=cartLinesHTML();
 const total=cart.querySelector('.cart-total .total-row strong');
 if(total)total.textContent=mxn(totalCart());
 const checkout=cart.querySelector('.checkout-btn');
 if(checkout)checkout.disabled=!(state.cart.length&&!state.offline&&!state.pendingSubmission);
 const count=state.cart.reduce((sum,item)=>sum+item.quantity,0);
 const bubble=bar.querySelector('span'),amount=bar.querySelector('strong');
 if(bubble)bubble.innerHTML=uiIcon('shopping-cart',18)+' '+count;
 if(amount)amount.textContent=mxn(totalCart())+' · Ver carrito ↑';
 bar.setAttribute('aria-label','Ver carrito: '+count+' artículos, '+mxn(totalCart()));
}
function ordersPage(){if(!can('owner','platform','waiter'))return pageHeader('PEDIDOS · CONSULTA','Tomar pedidos','Este empleado puede consultar órdenes; solo el dueño crea pedidos desde este módulo.')+'<div class="cloud-card-list">'+(state.orders.map(o=>orderCard(o,'read')).join('')||blank('◌','Sin pedidos','No hay pedidos para consultar.'))+'</div>';
 const b=business();return (homeDraftOpen()?'':pageHeader('TOMA DE PEDIDOS','Nuevo pedido','Agrega con un toque o entra a Opciones para personalizar. El servidor verifica los precios.',`<button class="btn btn-light" data-op="guest">♢ Abrir menú QR</button>${offlineCanTakeOrders()?'<button class="btn btn-light" data-op="offline-review">Pedidos offline</button>':''}${SIMPLE_MODE?`<a class="btn btn-light" href="/mesas?business=${encodeURIComponent(state.bid)}">Mesas</a><a class="btn btn-light" title="Pagos parciales, propinas, cocina y devoluciones" href="/servicio?business=${encodeURIComponent(state.bid)}&view=active&from=simple">Cuentas y cobros</a>`:''}`))+
 `${pendingNotice()}`+
 `${state.offline?'<div class="cloud-alert">${uiIcon("alert-triangle",18)} Sin conexión. No se enviará ninguna orden.'+(state.offlineReady?'<button type="button" class="btn btn-light" data-op="offline-open">Continuar con pedidos locales</button>':'<span>Este dispositivo aún no tenía una copia local confirmada.</span>')+'</div>':''}`+
 `<div class="cloud-menu-grid quick-order" id="quick-order"><section class="quick-order-catalog"><div class="quick-order-heading"><strong>Productos</strong><span>Pulsa ＋ para agregar</span></div><div class="order-tools"><div class="search"><span class="search-icon">${uiIcon("search",19)}</span><input id="product-search" type="search" placeholder="Buscar producto o categoría..." autocomplete="off" value="${esc(state.search)}"></div></div><div class="quick-category-row" id="order-category-row">${orderCategories().map(c=>`<button type="button" class="quick-category-chip ${state.orderCategory===c?'selected':''}" data-op="order-category" data-category="${esc(c)}" aria-pressed="${state.orderCategory===c}">${esc(c||'Todos')}</button>`).join('')}</div><div class="product-grid" id="quick-order-products">${orderProductsMarkup()}</div></section>
 <aside class="card cart quick-order-cart ${state.cartOpen?'is-open':''}" id="quick-order-cart" aria-label="Resumen del pedido"><div class="cart-title"><div><h3>${uiIcon("shopping-cart",20)} Pedido actual</h3><p>Guardado automáticamente hasta confirmar.</p></div><button class="quick-cart-close" type="button" data-op="cart-close">Cerrar ✕</button></div><div class="cart-lines">${cartLinesHTML()}</div>
 <button class="btn btn-light" data-op="cart-reprice" ${state.pendingSubmission||state.offline?'disabled':''}>Actualizar precios del carrito</button><div class="cart-service"><div class="cart-label"><strong>Tipo de servicio</strong></div><div class="service-switch"><button class="${state.mode==='here'?'selected':''}" data-op="mode" data-mode="here" ${state.pendingSubmission?'disabled':''}>${uiIcon("utensils",18)} Comer aquí</button><button class="${state.mode==='takeout'?'selected':''}" data-op="mode" data-mode="takeout" ${state.pendingSubmission?'disabled':''}>${uiIcon("package",18)} Para llevar</button></div><label class="customer-label" for="order-table">Mesa</label><select class="customer-input" id="order-table" ${state.mode!=='here'||state.pendingSubmission?'disabled':''}><option value="">Sin mesa</option>${state.tables.filter(t=>t.active).map(t=>`<option value="${esc(t.id)}" ${state.tableId===t.id?'selected':''}>${esc(t.name)}</option>`).join('')}</select><label class="customer-label">Referencia del pedido</label><input class="customer-input" id="order-customer" maxlength="70" ${state.pendingSubmission?'disabled':''} placeholder="Nombre o mesa (opcional)" value="${esc(state.customer)}"><label class="customer-label" for="order-kitchen-note">Indicaciones para cocina</label><textarea class="customer-input kt-kitchen-note" id="order-kitchen-note" rows="3" maxlength="500" ${state.pendingSubmission?'disabled':''} placeholder="Ej. Sin cebolla, salsa aparte, alergias…">${esc(state.kitchenNote)}</textarea><small class="kt-kitchen-note-help">Estas indicaciones se mostrarán en cocina para todo el pedido.</small></div>
 <div class="cart-total"><div class="total-row" style="display:flex;justify-content:space-between;align-items:center"><span>Total</span><strong>${mxn(totalCart())}</strong></div>${homeDraftOpen()?homeRail('checkout','confirmar pedido'):`<button class="btn checkout-btn" style="width:100%" data-op="checkout" ${state.cart.length&&!state.offline&&!state.pendingSubmission?'':'disabled'}>Confirmar pedido →</button>`}</div></aside></div><div class="quick-order-backdrop ${state.cartOpen?'is-open':''}" data-op="cart-close"></div><button class="quick-order-bar" type="button" data-op="cart-toggle" aria-controls="quick-order-cart" aria-expanded="${state.cartOpen}"><span>${uiIcon("shopping-cart",18)} ${state.cart.reduce((n,l)=>n+l.quantity,0)}</span><strong>${mxn(totalCart())} · Ver carrito ↑</strong></button>`}
function cashShift(){const s=state.shift;return `<div class="cash-shift-banner ${!s||s.closed_at?'closed':''}"><span class="cash-shift-avatar">${uiIcon("credit-card",22)}</span><div class="cash-shift-details"><span class="cash-eyebrow">TURNO DE CAJA</span><strong>${s&&!s.closed_at?'Turno abierto':'No hay turno activo'}</strong><small>${s&&!s.closed_at?'Efectivo inicial: '+mxn(s.opening_cents):'Abre un turno para registrar cobros.'}</small></div><div class="cash-shift-balance"><span>Esperado ${s&&!s.closed_at?'ahora':'en caja'}</span><strong>${mxn(s&&!s.closed_at?s.expected_cents:0)}</strong></div>${s&&!s.closed_at?`<button class="btn btn-light" data-op="close-shift">Cerrar caja</button>`:`<button class="btn btn-light" data-op="open-shift">Abrir caja</button>`}</div>`}

async function loadFinance(){
 if(!state.bid)return;
 const bid=encodeURIComponent(state.bid);
 const rawBid=state.bid,date=state.financeDate,days=state.financeTrendDays;
 const [summary,settings,trends,insights]=await Promise.all([
  api('/businesses/'+bid+'/finance/summary'+(date?'?day='+encodeURIComponent(date):'')),
  api('/businesses/'+bid+'/finance/settings'),
  api('/businesses/'+bid+'/finance/trends?days='+days+(date?'&until='+encodeURIComponent(date):'')),
  api('/businesses/'+bid+'/finance/insights?days='+days+(date?'&until='+encodeURIComponent(date):''))
 ]);
 if(state.bid!==rawBid||state.financeDate!==date||state.financeTrendDays!==days)return;
 state.financeSummary=summary;state.financeSettings=settings;state.financeTrends=trends;state.financeInsights=insights;
}

/* V56: the analytics below only display audited business-scoped ledger values. */
function financeTrendChart(report){
 const trend=state.financeTrends;
 const toggles=[7,30,90].map(days=>'<button type="button" class="kt56-range'+(state.financeTrendDays===days?' is-active':'')+'" data-op="finance-range" data-days="'+days+'" aria-pressed="'+(state.financeTrendDays===days)+'">'+days+' días</button>').join('');
 const head='<div class="kt56-chart-head"><div><h2>Ventas y gastos</h2><p class="cloud-head-note">Evolución hasta '+esc(report.date)+' · MXN</p></div><div class="kt56-range-group" role="group" aria-label="Periodo de las gráficas">'+toggles+'</div></div>';
 if(!trend?.series?.length)return '<section class="card cloud-pane kt56-chart-panel">'+head+'<p class="kt56-empty">Actualiza Finanzas para cargar las gráficas.</p></section>';
 const rows=trend.series,hasData=rows.some(p=>p.gross_cents||p.refunded_cents||p.expenses_cents);
 const w=760,h=270,left=86,right=20,top=18,bottom=46,plotW=w-left-right,plotH=h-top-bottom;
 const vals=rows.flatMap(p=>[Number(p.net_sales_cents)||0,Number(p.expenses_cents)||0,0]);
 let lo=Math.min(...vals),hi=Math.max(...vals);
 if(lo===hi){hi+=100;lo-=100}
 const yy=value=>top+(hi-value)/(hi-lo)*plotH;
 const xx=i=>left+(rows.length===1?plotW/2:i*plotW/(rows.length-1));
 const line=field=>rows.map((p,i)=>(i?'L':'M')+xx(i).toFixed(1)+' '+yy(p[field]).toFixed(1)).join(' ');
 const grid=[0,.25,.5,.75,1].map(fr=>{const y=top+plotH*fr,v=Math.round(hi-(hi-lo)*fr);return '<line x1="'+left+'" y1="'+y+'" x2="'+(w-right)+'" y2="'+y+'" stroke="currentColor" stroke-opacity=".13"/><text x="'+(left-10)+'" y="'+(y+4)+'" font-size="11" text-anchor="end" fill="currentColor" opacity=".7">'+esc(mxn(v))+'</text>'}).join('');
 const labels=rows.map((p,i)=>i===0||i===rows.length-1||i%Math.max(1,Math.ceil(rows.length/6))===0?'<text x="'+xx(i)+'" y="'+(h-16)+'" font-size="11" text-anchor="middle" fill="currentColor" opacity=".75">'+esc(p.date.slice(5))+'</text>':'').join('');
 const dots=rows.map((p,i)=>'<circle cx="'+xx(i)+'" cy="'+yy(p.net_sales_cents)+'" r="3.7" fill="#147c68" stroke="#ffffff" stroke-width="1.5"><title>'+esc(p.date+': ventas netas '+mxn(p.net_sales_cents)+'; gastos '+mxn(p.expenses_cents))+'</title></circle>').join('');
 const svg='<div class="kt56-chart-scroll"><svg class="kt56-chart-svg" viewBox="0 0 '+w+' '+h+'" role="img" aria-label="Evolución financiera del '+esc(trend.from)+' al '+esc(trend.until)+'">'+grid+'<line x1="'+left+'" y1="'+yy(0)+'" x2="'+(w-right)+'" y2="'+yy(0)+'" stroke="currentColor" stroke-opacity=".38" stroke-dasharray="4 5"/><path d="'+line('net_sales_cents')+'" fill="none" stroke="#147c68" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/><path d="'+line('expenses_cents')+'" fill="none" stroke="#d39b4e" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>'+dots+labels+'</svg></div>';
 const legend='<div class="kt56-chart-legend"><span><i class="kt56-dot kt56-dot-net"></i>Ventas netas</span><span><i class="kt56-dot kt56-dot-expenses"></i>Gastos registrados</span></div>';
 const totals=trend.totals||{};
 return '<section class="card cloud-pane kt56-chart-panel">'+head+(hasData?svg+legend:'<div class="kt56-empty">Aún no hay ventas ni gastos registrados durante este periodo.</div>')+
 '<div class="kt56-chart-totals"><div><span>Ventas netas</span><strong>'+mxn(totals.net_sales_cents)+'</strong></div><div><span>Gastos</span><strong>'+mxn(totals.expenses_cents)+'</strong></div><div><span>Flujo tras gastos</span><strong>'+mxn(totals.cashflow_after_expenses_cents)+'</strong></div></div><p class="cloud-head-note">Solo movimientos registrados; el flujo no representa utilidad contable.</p></section>';
}
function financePaymentChart(summary){
 const labels={cash:'Efectivo',card:'Tarjeta',transfer:'Transferencia'};
 const rows=(summary.by_method||[]).map(m=>({...m,gross_cents:Math.max(0,Number(m.gross_cents)||0)}));
 const total=rows.reduce((n,m)=>n+m.gross_cents,0);
 const bars=rows.map(m=>'<div class="kt56-method"><div class="kt56-method-label"><strong>'+esc(labels[m.method]||m.method)+'</strong><span>'+mxn(m.gross_cents)+' · '+(total?(m.gross_cents/total*100).toFixed(0):0)+'%</span></div><div class="kt56-method-track"><div class="kt56-method-fill kt56-method-'+esc(m.method)+'" style="width:'+(total?(m.gross_cents/total*100).toFixed(2):0)+'%"></div></div></div>').join('');
 return '<section class="card cloud-pane kt56-method-panel"><h2>Formas de pago</h2><p class="cloud-head-note">Cobros brutos del '+esc(summary.date)+'</p>'+(total?bars:'<div class="kt56-empty">Sin cobros registrados en la fecha seleccionada.</div>')+'</section>';
}

/* V58: owner-only analytical views. Monetary figures originate in the server
 * ledgers; partial-payment events are NOT treated as whole-order tickets. */
function financeAdvancedDashboard(){
 const ins=state.financeInsights;
 if(!ins)return '<section class="card cloud-pane kt58-loading"><p>El análisis avanzado estará disponible al actualizar Finanzas.</p></section>';
 const cur=ins.current||{},prev=ins.previous||{},changes=ins.changes_pct||{},cost=ins.cost_coverage||{};
 const money=(x)=>mxn(Number(x)||0),number=x=>String(Number(x)||0);
 const metrics=[
  ['Ventas netas','net_sales_cents',true],
  ['Pedidos cobrados','paid_order_count',false],
  ['Ticket promedio','average_order_ticket_cents',true],
  ['Cobros realizados','collection_count',false],
  ['Gastos registrados','expenses_cents',true],
  ['Flujo tras gastos','cashflow_after_expenses_cents',true]
 ];
 const kpis=metrics.map(([label,field,currency])=>{
  const current=currency?money(cur[field]):number(cur[field]);
  const previous=currency?money(prev[field]):number(prev[field]);
  const change=changes[field];
  const delta=change===null||change===undefined?'Sin referencia anterior':(change>0?'+':'')+Number(change).toFixed(1)+'% frente al anterior';
  return '<div class="kt58-compare-card"><span>'+esc(label)+'</span><strong>'+esc(current)+'</strong><small>'+esc(delta)+'</small><em>Anterior: '+esc(previous)+'</em></div>';
 }).join('');
 const hours=ins.hourly||[],maxHour=Math.max(1,...hours.map(x=>Number(x.gross_cents)||0));
 const peak=hours.filter(x=>x.gross_cents>0).sort((a,b)=>b.gross_cents-a.gross_cents)[0];
 const orderPeak=hours.filter(x=>Number(x.paid_order_count)>0).sort((a,b)=>Number(b.paid_order_count)-Number(a.paid_order_count))[0];
 const hourly=hours.map(x=>{
   const amount=Number(x.gross_cents)||0,high=Math.max(0,Math.round(amount/maxHour*100));
   const hour=String(x.hour).padStart(2,'0');
   return '<div class="kt58-hour-item" title="'+esc(hour+':00 · '+money(amount)+' · '+x.collection_count+' cobros')+'"><div class="kt58-hour-track"><span style="height:'+(amount?Math.max(5,high):0)+'%"></span></div><small>'+(x.hour%3===0?hour:'')+'</small></div>';
 }).join('');
 const labels=['Lun','Mar','Mié','Jue','Vie','Sáb','Dom'];
 const weekdays=ins.weekdays||[],maxWeek=Math.max(1,...weekdays.map(x=>Number(x.average_per_day_cents)||0));
 const week=weekdays.map(x=>{
   const avg=Number(x.average_per_day_cents)||0,pct=Math.max(0,Math.min(100,avg/maxWeek*100));
   return '<div class="kt58-week-row"><span>'+esc(labels[x.weekday]||'—')+'</span><div class="kt58-week-track"><i style="width:'+pct.toFixed(2)+'%"></i></div><strong>'+esc(money(avg))+'</strong></div>';
 }).join('');
 const staff=(ins.staff_activity||[]).map(x=>{
  const collectionActions=(Number(x.restaurant_payment)||0)+(Number(x.manual_sale)||0);
  return '<tr><td>'+esc(x.display_name)+'</td><td>'+number(x.order_created)+'</td><td>'+number(collectionActions)+'</td><td>'+number(x.kitchen_stage)+'</td><td><strong>'+number(x.total_actions)+'</strong></td></tr>';
 }).join('');
 const coverage=Number(cost.orders_with_snapshot)||0;
 const known=Number(cost.orders_with_complete_cost)||0;
 const pct=coverage?Math.round(known/coverage*100):0;
 const unavailable='<p class="kt58-no-cost">Todavía no hay pedidos con costos históricos completos. Configura ingredientes, costos y recetas para empezar a medirlos.</p>';
 const costBlock='<div class="kt58-cost-stats"><div><span>Pedidos con costo registrado</span><strong>'+number(coverage)+'</strong></div><div><span>Costos completos</span><strong>'+number(known)+' / '+number(coverage)+'</strong></div><div><span>Cobertura</span><strong>'+pct+'%</strong></div></div>'+
  '<div class="kt58-coverage-track" role="progressbar" aria-label="Cobertura de costos" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+pct+'"><span style="width:'+pct+'%"></span></div>'+
  (Number(cost.eligible_orders)?'<div class="kt58-contribution"><span>Contribución estimada de '+number(cost.eligible_orders)+' pedidos completamente cobrados, con costo completo y sin devoluciones</span><strong>'+money(cost.estimated_contribution_cents)+'</strong><small>Costo de ingredientes de esos pedidos: '+money(cost.known_ingredient_cost_cents)+'</small></div>':unavailable)+
  '<p class="cloud-head-note">Es una estimación parcial basada en costos históricos de ingredientes, no utilidad neta. No incluye todos los gastos, impuestos ni pedidos sin receta completa.</p>';
 const activityTable=staff?'<div class="table-wrap"><table class="cloud-table"><thead><tr><th>Usuario</th><th>Pedidos creados</th><th>Acciones de cobro</th><th>Cocina</th><th>Acciones totales</th></tr></thead><tbody>'+staff+'</tbody></table></div>':'<p class="kt58-empty">No hay actividad de empleados registrada en este periodo.</p>';
 const gross=Number(cur.gross_cents)||0,collections=Number(cur.collection_count)||0;
 const avg=collections?money(Math.round(gross/collections)):'—';
 return '<section class="kt58-dashboard" aria-label="Centro de análisis empresarial">'+
  '<div class="kt58-dashboard-head"><div><span class="kt58-eyebrow">INTELIGENCIA DEL NEGOCIO</span><h2>Panorama de '+ins.days+' días</h2><p>Comparación con el periodo anterior ('+esc(ins.previous_from)+' al '+esc(ins.previous_until)+').</p></div>'+
  '<button type="button" class="kt58-export" data-op="finance-export">↧ Exportar CSV</button></div>'+
  '<div class="kt58-compare-grid">'+kpis+'</div>'+
  '<div class="kt58-data-note">Se cuentan <strong>'+number(cur.paid_order_count)+' pedidos cobrados</strong> por '+esc(money(cur.order_value_cents))+' en valor de tickets. Ticket promedio: <strong>'+esc(money(cur.average_order_ticket_cents))+'</strong>. Los '+number(collections)+' cobros son movimientos de pago y pueden incluir varios abonos del mismo pedido.</div>'+
  '<div class="kt58-operations-grid">'+
  '<section class="card cloud-pane kt58-op-card"><h3>Actividad por hora</h3><p>Ventas brutas y pedidos cobrados por hora local del negocio.</p>'+
  '<div class="kt58-hour-chart" role="img" aria-label="Gráfico de los cobros en las 24 horas del día">'+hourly+'</div>'+
  '<div class="kt58-highlight">'+(peak?'Hora de mayor cobro: <strong>'+String(peak.hour).padStart(2,'0')+':00 · '+esc(money(peak.gross_cents))+'</strong>':'Aún no hay cobros registrados en este periodo.')+(orderPeak?'<br>Hora con más pedidos cobrados: <strong>'+String(orderPeak.hour).padStart(2,'0')+':00 · '+number(orderPeak.paid_order_count)+' pedidos</strong>':'')+'</div></section>'+
  '<section class="card cloud-pane kt58-op-card"><h3>Días más fuertes</h3><p>Promedio diario de cobros brutos por día de la semana.</p>'+
  '<div class="kt58-week-list">'+week+'</div></section></div>'+
  '<div class="kt58-operations-grid">'+
  '<section class="card cloud-pane kt58-op-card"><h3>Actividad del equipo</h3><p>Acciones registradas por persona. No significa ventas o comisiones generadas.</p>'+activityTable+'</section>'+
  '<section class="card cloud-pane kt58-op-card"><h3>Costos y contribución</h3><p>Cobertura real de los costos históricos de recetas.</p>'+costBlock+'</section></div>'+
  '<p class="kt58-disclaimer">Los importes de cobros dependen de lo que el negocio haya registrado. Las acciones del equipo no se usan para atribuir dinero a empleados. Los datos históricos de ingredientes no se recalculan a precios actuales.</p></section>';
}
function downloadFinanceCsv(){
 const trend=state.financeTrends;
 if(!trend?.series?.length)throw Error('Actualiza Finanzas para exportar el reporte');
 const columns=['date','gross_cents','refunded_cents','net_sales_cents','expenses_cents','cashflow_after_expenses_cents'];
 const names=['Fecha','Ventas brutas (MXN)','Devoluciones (MXN)','Ventas netas (MXN)','Gastos (MXN)','Flujo tras gastos (MXN)'];
 const quote=value=>'"'+String(value??'').replace(/"/g,'""')+'"';
 const lines=[names.map(quote).join(',')];
 for(const row of trend.series){
  lines.push(columns.map((key,i)=>quote(i===0?row[key]:(Number(row[key])||0)/100)).join(','));
 }
 const blob=new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'});
 const objectUrl=URL.createObjectURL(blob);
 const link=document.createElement('a');
 link.href=objectUrl;link.download='KiosTap_Finanzas_'+trend.from+'_'+trend.until+'.csv';
 document.body.appendChild(link);link.click();link.remove();
 setTimeout(()=>URL.revokeObjectURL(objectUrl),1000);
}
function quickFinanceModal(kind){
 if(!['sale','expense'].includes(kind))throw Error('Tipo de movimiento no válido.');
 const sale=kind==='sale',shiftReady=!!state.shift&&!state.shift.closed_at;
 const current=state.financeSummary?.date===state.financeSummary?.current_date;
 const title=sale?'Venta rápida':'Gasto rápido';
 state.modal='quick-finance';
 showModal('<header><h3>'+title+'</h3><button type="button" class="icon-btn" data-op="close-modal" aria-label="Cerrar">✕</button></header>'+
 '<div class="modal-body"><p class="cloud-head-note">Registra el movimiento sin salir de Operación. Se guardará en la caja del turno abierto.</p>'+
 '<form id="kt-finance-entry" class="cloud-form kt-quick-finance-form">'+
 '<input type="hidden" name="kind" value="'+kind+'">'+
 '<label>Importe en MXN<input required name="amount" type="number" min=".01" step=".01" class="field" placeholder="250.00" inputmode="decimal"></label>'+
 '<label>Concepto<input required name="concept" minlength="3" maxlength="120" class="field" placeholder="'+(sale?'Venta general':'Gasto operativo')+'"></label>'+
 '<label>Método<select name="method" class="field"><option value="cash">Efectivo</option><option value="card">Tarjeta</option><option value="transfer">Transferencia</option></select></label>'+
 '<button class="btn" type="submit" '+(!shiftReady||!current?'disabled':'')+'>Registrar '+(sale?'venta':'gasto')+'</button></form>'+
 (!shiftReady?'<p class="cloud-alert">Abre un turno en Caja antes de registrar un movimiento.</p>':'')+
 (!current?'<p class="cloud-alert">Selecciona el día actual en Finanzas para registrar movimientos.</p>':'')+
 '</div>');
 document.querySelector('#overlay input[name="amount"]')?.focus({preventScroll:true});
}
function financePage(){
 const r=state.financeSummary;
 let unresolved=null;
 try{unresolved=JSON.parse(sessionStorage.getItem('kt-finance-pending-'+state.bid)||'null')}catch{}
 const pendingAlert=unresolved?.payload?.client_key?'<div class="cloud-alert" role="alert">Hay un movimiento sin respuesta confirmada. No registres otro movimiento hasta comprobarlo. <button class="btn btn-light" data-op="finance-verify">Comprobar movimiento</button></div>':'';

 if(!r)return pageHeader('ADMINISTRACIÓN','Finanzas y análisis','Selecciona actualizar para cargar el resumen.','<button class="btn" data-op="finance-refresh">Actualizar</button>');
 const viewingPast=r.date!==r.current_date;
 const historicalNotice=viewingPast&&SIMPLE_MODE?'<div class="cloud-alert" role="status">Estás consultando '+esc(r.date)+'. Los movimientos nuevos se registran en Operación con la fecha de hoy.</div>':viewingPast?'<div class="cloud-alert" role="status">Estás consultando '+esc(r.date)+'. Para registrar una nueva venta o gasto, selecciona el día de hoy ('+esc(r.current_date)+'). Los registros no se pueden introducir con fecha anterior.</div>':'';
 const tile=(label,value,note='')=>'<div class="card cloud-stat"><span>'+esc(label)+'</span><strong>'+mxn(value)+'</strong><small>'+esc(note)+'</small></div>';
 const top=(r.top_products||[]).map(p=>'<tr><td>'+esc(p.name)+'</td><td>'+p.quantity+'</td><td>'+mxn(p.sales_cents)+'</td></tr>').join('');
 const least=(r.least_products||[]).map(p=>'<tr><td>'+esc(p.name)+'</td><td>'+p.quantity+'</td></tr>').join('');
 const shifts=r.cash_reconciliations||[];
 const cashRows=shifts.map((sh,i)=>'<tr><td>'+esc('Turno '+(shifts.length-i))+'<small style="display:block">'+esc(sh.opened_at||'')+'</small></td><td>'+mxn(sh.opening_cents)+'</td><td>'+mxn(sh.expected_cents)+'</td><td>'+(sh.counted_cents===null?'Pendiente':mxn(sh.counted_cents))+'</td><td>'+(sh.difference_cents===null?'—':mxn(sh.difference_cents))+'</td></tr>').join('');
 const cashPanel=shifts.length?'<section class="card cloud-pane" style="margin-top:18px"><h2>Conciliación de caja · '+esc(r.date)+'</h2><p class="cloud-head-note">Cada turno se presenta por separado. Los importes esperados incluyen entradas, salidas y propinas en efectivo, y corresponden al turno completo.</p><div class="table-wrap"><table class="cloud-table"><thead><tr><th>Turno</th><th>Fondo</th><th>Esperado</th><th>Contado</th><th>Diferencia</th></tr></thead><tbody>'+cashRows+'</tbody></table></div></section>':'';
 const methodNames={cash:'Efectivo',card:'Tarjeta',transfer:'Transferencia'};
 const byMethod=(r.by_method||[]).map(m=>'<tr><td>'+esc(methodNames[m.method]||m.method)+'</td><td>'+mxn(m.gross_cents)+'</td><td>'+mxn(m.refunded_cents)+'</td><td>'+mxn(m.net_cents)+'</td><td>'+mxn(m.expenses_cents)+'</td></tr>').join('');
 const most=Math.max(1,...(r.top_products||[]).map(p=>p.quantity));
 const bars=(r.top_products||[]).slice(0,6).map(p=>'<div style="display:grid;grid-template-columns:minmax(90px,1fr) 2fr auto;align-items:center;gap:12px;margin:12px 0;font-size:13px"><span>'+esc(p.name)+'</span><div role="img" aria-label="'+esc(p.quantity+' unidades de '+p.name)+'" style="height:12px;border-radius:20px;overflow:hidden;background:rgba(99,130,115,.15)"><div style="height:100%;width:'+Math.max(2,Math.round(p.quantity/most*100))+'%;border-radius:20px;background:linear-gradient(90deg,#27ac8e,#70d3bc)"></div></div><strong>'+p.quantity+'</strong></div>').join('');

 return pageHeader('ADMINISTRACIÓN','Finanzas y análisis','Análisis del '+esc(r.date)+' · MXN','<label style="display:flex;align-items:center;gap:7px">Fecha <input id="kt-finance-date" type="date" value="'+esc(r.date)+'" class="field"></label><button class="btn btn-light" data-op="finance-refresh">↻ Actualizar</button>')+
 pendingAlert+historicalNotice+'<div class="cloud-grid cloud-stats">'+tile('Ventas cobradas',r.gross_cents,'Incluye ventas rápidas')+
 tile('Devoluciones',r.refunded_cents)+tile('Ventas netas',r.net_sales_cents)+
 tile('Gastos anotados',r.expenses_cents)+tile('Flujo tras gastos',r.cashflow_after_expenses_cents,'No equivale a utilidad')+
 tile('Ventas rápidas',r.manual_sales_cents,'Sin desglose de productos')+tile('Propinas netas',r.net_tips_cents,'Separadas de los ingresos por ventas')+'</div>'+
 '<div class="kt56-analytics-grid">'+financeTrendChart(r)+financePaymentChart(r)+'</div>'+
 financeAdvancedDashboard()+
 '<div class="two-cols cloud-cash-panel">'+
 (SIMPLE_MODE?'': '<section class="card cloud-pane"><h2>Movimiento rápido</h2><p class="cloud-head-note">Registra importes sin agregar todos los productos al catálogo. Debe existir un turno abierto.</p>'+
 '<form id="kt-finance-entry" class="cloud-form"><label>Operación<select name="kind" class="field"><option value="sale">Venta rápida</option><option value="expense">Gasto rápido</option></select></label>'+
 '<label>Importe en MXN<input required name="amount" type="number" min=".01" step=".01" class="field" placeholder="250.00"></label>'+
 '<label>Concepto<input required name="concept" minlength="3" maxlength="120" class="field" placeholder="Venta general"></label>'+
 '<label>Método<select name="method" class="field"><option value="cash">Efectivo</option><option value="card">Tarjeta</option><option value="transfer">Transferencia</option></select></label>'+
 '<button class="btn" type="submit" '+(!state.shift||state.shift.closed_at||viewingPast?'disabled':'')+'>Registrar movimiento</button></form>'+
 (!state.shift||state.shift.closed_at?'<p class="cloud-alert">Abre un turno en Caja antes de registrar.</p>':'')+'</section>')+
 '<section class="card cloud-pane"><h2>Modalidad de cobro</h2><p class="cloud-head-note">Los clientes con mesa identificada pueden elegir cuándo pagar cuando activas el modo flexible. Los pedidos para llevar se pagan antes; el personal autoriza la preparación posterior.</p>'+
 '<form class="cloud-form" id="kt-finance-settings"><label>Cuándo cobrar<select class="field" name="payment_mode">'+
 [['before','Antes de preparar'],['after','Después del consumo'],['flexible','A elección del cliente']].map(([id,label])=>'<option value="'+id+'" '+(state.financeSettings?.payment_mode===id?'selected':'')+'>'+label+'</option>').join('')+
 '</select></label><button class="btn" type="submit">Guardar preferencia</button></form>'+
 (SIMPLE_MODE?'</section><section class="card cloud-pane">':'')+'<h3 style="margin-top:22px">Productos menos vendidos</h3><div class="table-wrap"><table class="cloud-table"><thead><tr><th>Producto</th><th>Unidades</th></tr></thead><tbody>'+least+'</tbody></table></div></section></div>'+
 cashPanel+'<section class="card cloud-pane" style="margin-top:18px"><h2>Detalle por forma de pago</h2><p class="cloud-head-note">Las propinas y sus devoluciones se contabilizan aparte de las ventas, aunque sí se reflejan en el efectivo de Caja.</p><div class="table-wrap"><table class="cloud-table"><thead><tr><th>Método</th><th>Cobros</th><th>Devoluciones</th><th>Neto</th><th>Gastos</th></tr></thead><tbody>'+byMethod+'</tbody></table></div><p class="cloud-head-note">Los importes de tarjeta y transferencia son movimientos registrados, no confirmaciones bancarias hechas por KiosTap.</p></section>'+
 '<section class="card cloud-pane" style="margin-top:18px"><h2>Productos más vendidos</h2>'+bars+'<div class="table-wrap"><table class="cloud-table"><thead><tr><th>Producto</th><th>Unidades</th><th>Venta</th></tr></thead><tbody>'+top+'</tbody></table></div><p class="cloud-head-note">Clasificación de pedidos cobrados en el día seleccionado, sin ventas rápidas anónimas. Las ventas netas no descuentan costos de inventario.</p></section>';
}

function cashierPage(){if(!can('owner','cashier','platform'))return pageHeader('CAJA · CONSULTA','Control de caja','Consulta los pedidos sin permisos para realizar cobros.')+'<div class="cloud-card-list">'+state.orders.filter(o=>o.status==='pending').map(o=>orderCard(o,'read')).join('')+'</div>';const {pending,ready}=orderLanes(state.orders);return pageHeader('COBRO Y ENTREGA','Control de caja','Puedes enviar a cocina antes del pago desde Cuentas y cobros.','<button class="btn btn-light" data-op="refresh">↻ Actualizar</button>')+
 cashShift()+`<div class="cloud-grid cloud-stats"><div class="card cloud-stat"><span>Pedidos sin pagar</span><strong>${pending.length}</strong></div><div class="card cloud-stat"><span>Listos para entregar</span><strong>${ready.length}</strong></div><div class="card cloud-stat"><span>Pedidos del día</span><strong>${state.orders.length}</strong></div></div>
 <div class="two-cols cloud-cash-panel"><section><h2 class="section-title">Pendientes de cobro</h2><div class="cloud-card-list">${pending.map(o=>orderCard(o,'cash')).join('')||blank('✓','Caja al día','No hay órdenes pendientes de pago.')}</div></section><section><h2 class="section-title">Listos para entregar</h2><div class="cloud-card-list">${ready.map(o=>orderCard(o,'pickup')).join('')||blank('chef-hat','Sin pedidos listos','Cocina aún no ha marcado pedidos listos.')}</div></section></div>`}
function printLinks(o){
 const root='/imprimir?business='+encodeURIComponent(state.bid)+'&order='+encodeURIComponent(o.id);
 const kitchen=can('owner','platform','waiter','kitchen')?
  '<a class="btn btn-light btn-small" target="_blank" rel="noopener" href="'+root+'&kind=kitchen">Imprimir comanda</a>':'';
 const receipt=can('owner','platform','cashier')?
  '<a class="btn btn-light btn-small" target="_blank" rel="noopener" href="'+root+'&kind=receipt">'+(o.paid_at?'Comprobante no fiscal':'Precuenta')+'</a>':'';
 return (kitchen||receipt)?'<div class="cloud-actions kt52-print-links">'+kitchen+receipt+'</div>':'';
}
function orderCard(o,kind){if(o.service_managed)return `<article class="cloud-card"><h3>Orden #${o.folio} · ${esc(o.table_name||o.customer||'')}</h3><p>${esc(({preparing:'En preparación',ready:'Listo',delivered:'Entregado'})[o.kitchen_stage]||'Por preparar')} · ${o.paid_at?'Liquidado':'Por cobrar '+mxn(o.total_cents-o.settled_cents)}</p><div class="cloud-lines">${o.items.map(i=>`<p>${i.quantity} × ${esc(i.name)} ${esc((i.extras||[]).map(x=>x.name).join(', '))} ${esc(i.note||'')}</p>`).join('')}</div>${o.kitchen_note?`<p class="cloud-note kt-order-kitchen-note">Indicaciones para cocina: ${esc(o.kitchen_note)}</p>`:''}<a class="btn" href="/servicio?business=${encodeURIComponent(state.bid)}">Continuar en Cuentas y cobros</a>${printLinks(o)}</article>`;const actionable=kind==='cash'&&can('owner','cashier','platform')||kind==='kitchen'&&can('owner','kitchen','platform')||kind==='pickup'&&can('owner','kitchen','platform');
  const isCash=kind==='cash';const isReady=kind==='pickup';const action=isCash?'paid':isReady?'delivered':'ready';const title=isCash?'Confirmar cobro':isReady?'Entregar pedido':'Marcar listo';
  return `<article class="cloud-card"><div class="cloud-card-top"><div><h3>Orden #${String(o.folio).padStart(3,'0')}</h3><div class="cloud-card-meta">${stamp(o.created_at)} · ${esc(o.mode==='takeout'?'Para llevar':'Comer aquí')}${o.table_name?' · '+esc(o.table_name):''}${o.customer?' · '+esc(o.customer):''}</div></div><div style="text-align:right">${status(o.status)}<div style="font-weight:900;margin-top:8px;font-size:16px">${mxn(o.total_cents)}</div></div></div>
    <div class="cloud-lines">${(o.items||[]).map(item=>`<div><strong>${item.quantity} × ${esc(item.name)}</strong>${item.extras?.length?' · '+esc(item.extras.map(x=>x.name).join(', ')):''}${item.note?`<p class="cloud-note">✎ ${esc(item.note)}</p>`:''}</div>`).join('')}</div>${o.kitchen_note?`<p class="cloud-note kt-order-kitchen-note">Indicaciones para cocina: ${esc(o.kitchen_note)}</p>`:''}
    ${isCash&&actionable?`<div class="cloud-pay-row"><label>Efectivo recibido (MXN)<input type="number" min="0" step="0.01" inputmode="decimal" data-cash-input="${esc(o.id)}" value="${(o.total_cents/100).toFixed(2)}"></label><button class="btn" data-op="paid" data-id="${esc(o.id)}" ${!state.shift||state.shift.closed_at?'disabled':''}>Cobrar</button></div><small class="cloud-card-meta" id="change-${esc(o.id)}">Cambio: ${mxn(0)}</small>`:''}
    ${!isCash&&actionable?`<div class="cloud-actions"><button class="btn" data-op="status" data-id="${esc(o.id)}" data-status="${action}">${title}</button></div>`:''}
    ${isCash&&can('owner','platform')?`<div class="kt-cancel-row"><button type="button" class="kt-cancel-pending" data-op="status" data-id="${esc(o.id)}" data-status="cancelled">Cancelar pendiente</button></div>`:''}
    ${!actionable?'<div class="cloud-card-meta">Solo lectura: este perfil no puede cambiar el estado.</div>':''}${printLinks(o)}</article>`}
function kitchenPage(){const {preparing,ready}=orderLanes(state.orders);return pageHeader('OPERACIÓN DE COCINA','Tablero de preparación','Pedidos enviados a cocina, con pago confirmado o saldo pendiente.',`<button class="btn btn-light" data-op="refresh">↻ Actualizar</button>`)+
 `<div class="cloud-grid cloud-stats"><div class="card cloud-stat"><span>Por preparar</span><strong>${preparing.length}</strong></div><div class="card cloud-stat"><span>Listos</span><strong>${ready.length}</strong></div><div class="card cloud-stat"><span>Entregados</span><strong>${state.orders.filter(o=>o.status==='delivered').length}</strong></div></div>
 <div class="two-cols cloud-cash-panel"><section><h2 class="section-title">${uiIcon("chef-hat",19)} En preparación</h2><div class="cloud-card-list">${preparing.map(o=>orderCard(o,'kitchen')).join('')||blank('chef-hat','Cocina al día','Los pedidos enviados a cocina aparecerán automáticamente.')}</div></section><section><h2 class="section-title">✓ Pedidos listos</h2><div class="cloud-card-list">${ready.map(o=>orderCard(o,'pickup')).join('')||blank('package','Todo entregado','Todavía no hay órdenes listas.')}</div></section></div>`}
function openRefund(id){
 if(!can('owner','platform'))throw Error('Solo la persona dueña puede devolver dinero.');
 const order=state.orders.find(x=>x.id===id);
 if(!order || !['paid','ready','delivered'].includes(order.status))throw Error('Esta orden no admite devolución.');
 state.editing=id;state.modal='refund';
 modalForm('Devolución completa · Pedido #'+String(order.folio).padStart(3,'0'),
 'Esta operación devuelve '+mxn(order.total_cents)+' en efectivo, la registra en el turno abierto y descuenta las ventas netas. No puede deshacerse.',
 `<div class="cloud-alert">Debes contar con efectivo suficiente en el turno actual. Solo se admiten devoluciones completas.</div><label>Motivo de la devolución (obligatorio)<textarea class="field" name="reason" minlength="8" maxlength="200" rows="3" required placeholder="Ej. Cliente recibió un producto incorrecto"></textarea></label><label class="extra-line"><input type="checkbox" name="confirmed" value="yes" required> Confirmo que entregaré el efectivo al cliente.</label>`,'Confirmar devolución');
}
function historyPage(){
 const ord=state.orders.filter(o=>[o.folio,o.customer,...o.items.map(i=>i.name)].join(' ').toLowerCase().includes(state.search.toLowerCase()));
 const pageSize=25,totalPages=Math.max(1,Math.ceil(ord.length/pageSize));
 state.historyPageIndex=Math.max(0,Math.min(state.historyPageIndex||0,totalPages-1));
 const start=state.historyPageIndex*pageSize,visible=ord.slice(start,start+pageSize);
 const rows=visible.map(o=>`<tr><td><strong>#${String(o.folio).padStart(3,'0')}</strong></td><td>${stamp(o.created_at)}</td><td>${esc(o.items.map(x=>x.name).join(' · '))}</td><td>${status(o.status)}</td><td><strong>${mxn(o.total_cents)}</strong>${can('owner','platform')&&!o.settled_cents&&['paid','ready','delivered'].includes(o.status)?`<div style="margin-top:8px"><button class="btn btn-small btn-danger" data-op="refund" data-id="${esc(o.id)}" ${!state.shift||state.shift.closed_at?'disabled':''}>↩ Devolver efectivo</button></div>`:''}${printLinks(o)}</td></tr>`).join('');
 return pageHeader('TRAZABILIDAD','Historial de pedidos','Consulta órdenes y ventas sin alterar su información.',can('owner','platform')?'<button class="btn btn-light" data-op="export">⇩ Exportar Excel</button>':'')+
 `<div class="cloud-actionbar"><div class="search"><span class="search-icon">${uiIcon("search",19)}</span><input id="order-search" type="search" placeholder="Buscar folio, cliente o producto…" value="${esc(state.search)}"></div><span class="kt-history-count">${ord.length?start+1:0}–${Math.min(start+pageSize,ord.length)} de ${ord.length} pedidos</span></div><div class="table-wrap kt-history-table"><table class="cloud-table"><thead><tr><th>Orden</th><th>Hora</th><th>Artículos</th><th>Estado</th><th>Total</th></tr></thead><tbody>${rows||'<tr><td colspan="5">No hay pedidos con esa búsqueda.</td></tr>'}</tbody></table></div><nav class="kt-history-pagination" aria-label="Paginación del historial"><button type="button" data-op="history-page" data-page="${Math.max(0,state.historyPageIndex-1)}" ${state.historyPageIndex===0?'disabled':''}>← Anterior</button><span>Página ${state.historyPageIndex+1} de ${totalPages}</span><button type="button" data-op="history-page" data-page="${Math.min(totalPages-1,state.historyPageIndex+1)}" ${state.historyPageIndex>=totalPages-1?'disabled':''}>Siguiente →</button></nav>`;
}
async function loadAutoPhotoSettings(){state.autoProductPhotosEnabled=false;if(!can('owner','platform')||!state.bid)return;try{const result=await api('/businesses/'+encodeURIComponent(state.bid)+'/menu-photo-settings');state.autoProductPhotosEnabled=!!result.auto_enabled;}catch{state.autoProductPhotosEnabled=false;}}
async function saveAutoPhotoSettings(enabled){const result=await api('/businesses/'+encodeURIComponent(state.bid)+'/menu-photo-settings','PUT',{auto_enabled:!!enabled});state.autoProductPhotosEnabled=!!result.auto_enabled;render();notice(enabled?'Fotos automáticas activadas':'Fotos automáticas desactivadas');}
async function autoFillMissingProductPhotos(confirmRun=true){
 if(!can('owner','platform'))throw Error('Solo el propietario puede agregar fotos automáticamente');
 if(!state.autoProductPhotosEnabled)throw Error('Activa las fotos automáticas primero');
 const targetBid=state.bid,missing=state.products.filter(p=>!p.photo).slice(0,20);
 if(!missing.length){notice('Todos los productos ya tienen foto');return;}
 if(confirmRun&&!confirm('Buscar fotos para '+missing.length+' productos sin imagen? Solo se usarán imágenes CC0 o de dominio público.'))return;
 const progress={done:0,total:missing.length,added:0,notFound:0,errors:0,stopped:false};if(state.bid===targetBid)state.autoPhotoProgress=progress;render();
 let consecutiveErrors=0;
 for(let index=0;index<missing.length;index++){
  const product=missing[index];
  // Commons applies upstream request limits; keep the batch deliberately gentle.
  if(index>0)await new Promise(resolve=>setTimeout(resolve,1400));
  try{
   const result=await api('/businesses/'+encodeURIComponent(targetBid)+'/products/'+encodeURIComponent(product.id)+'/auto-photo','POST');
   if(result.found&&!result.skipped)progress.added++;else progress.notFound++;
   consecutiveErrors=0;
  }catch(error){
   progress.errors++;progress.lastError=errText(error);consecutiveErrors++;
  }
  progress.done++;if(state.bid===targetBid){state.autoPhotoProgress=progress;render();}
  // Stop rather than hammering Commons if the upstream service is repeatedly failing.
  if(consecutiveErrors>=3){progress.stopped=true;break;}
 }
 if(state.bid!==targetBid)return;
 state.autoPhotoProgress=null;await refresh(true);
 const remaining=state.products.filter(p=>!p.photo).length;
 const paused=progress.stopped?' Wikimedia no respondió tras varios intentos; pausé el lote para evitar más solicitudes. Puedes reintentarlo más tarde.':'';
 notice('Fotos añadidas: '+progress.added+'. Sin coincidencia: '+progress.notFound+'. Errores: '+progress.errors+(remaining>0?'. Pendientes: '+remaining:'')+'.'+paused,progress.stopped||(progress.errors>0&&progress.added===0));
}
async function toggleAutoProductPhotos(){
 const next=!state.autoProductPhotosEnabled;const missing=state.products.filter(p=>!p.photo).length;
 if(next&&missing>0&&!confirm('Activar fotos automáticas y buscar imágenes para los primeros '+Math.min(missing,20)+' de '+missing+' productos sin foto? Se procesan hasta 20 por tanda y solo se guardan imágenes CC0 o de dominio público.'))return;
 await saveAutoPhotoSettings(next);
 if(next&&missing>0)await autoFillMissingProductPhotos(false);
}
function productsPage(){
 const editable=can('owner','platform');
 const mobileCards='<div class="kt-v23-catalog-cards">'+state.products.map(p=>
 '<article class="kt-v23-product-card"><div class="kt-v23-product-head"><div class="mini-icon">'+
 (p.photo?'<img src="'+esc(p.photo)+'" alt="" loading="lazy">':uiIcon('utensils',23))+'</div>'+
 '<div class="kt-v23-product-copy"><strong>'+esc(p.name)+'</strong><small>'+esc(p.description||'Sin descripción')+'</small></div>'+
 '<strong class="kt-v23-product-price">'+mxn(p.price_cents)+'</strong></div>'+
 '<div class="kt-v23-product-foot"><span class="kt-v23-product-category">'+esc(p.category)+'</span>'+
 (editable?'<div class="kt-v23-product-controls"><button type="button" class="toggle '+(p.available?'on':'off')+'" data-op="availability" data-id="'+esc(p.id)+'" role="switch" aria-checked="'+(p.available?'true':'false')+'" aria-label="'+(p.available?'Disponible: desactivar producto':'No disponible: activar producto')+'"></button><span class="kt-stock-state '+(p.available?'is-active':'is-inactive')+'">'+(p.available?'Disponible':'No disponible')+'</span><button type="button" class="btn btn-light btn-small" data-op="edit-product" data-id="'+esc(p.id)+'">Editar</button></div>':'<strong>'+(p.available?'Disponible':'Agotado')+'</strong>')+'</div></article>'
 ).join('')+'</div>';
 const missingPhotos=state.products.filter(p=>!p.photo).length,progress=state.autoPhotoProgress;
 const photoPanel=editable?`<section class="kt-auto-photo-panel"><div class="kt-auto-photo-panel-main"><div class="kt-auto-photo-copy"><strong>Fotos automáticas</strong><small>Busca fotos en Wikimedia Commons (hasta 20 por tanda) y guarda solo imágenes CC0 o de dominio público. Nunca reemplaza fotos que ya subiste.</small></div><button type="button" class="kt-auto-photo-switch ${state.autoProductPhotosEnabled?'on':'off'}" data-op="auto-photo-toggle" role="switch" aria-checked="${state.autoProductPhotosEnabled?'true':'false'}" aria-label="${state.autoProductPhotosEnabled?'Desactivar':'Activar'} fotos automáticas"><span></span></button></div><div class="kt-auto-photo-actions"><span>${progress?`Buscando ${progress.done} de ${progress.total} · ${progress.added} agregadas`:state.autoProductPhotosEnabled?`${missingPhotos} productos sin foto`:'Desactivadas'}</span>${state.autoProductPhotosEnabled?`<button class="btn btn-light btn-small" data-op="auto-photo-fill" ${progress||!missingPhotos?'disabled':''}>${progress?'Buscando fotos…':'Completar fotos faltantes'}</button>`:''}</div></section>`:'';
 return pageHeader('MENÚ E INVENTARIO','Editar menú','Organiza productos, precios y disponibilidad.',can('owner','platform')?`<button class="btn" data-op="new-product">${uiIcon("plus",19)} Añadir producto</button><button class="btn btn-light kt-menu-import-launch" data-op="menu-import-open">${uiIcon("arrow-up",18)} Importar menú</button>`:'')+photoPanel+
 '<div class="kt-v23-layout-toolbar" role="group" aria-label="Vista del catálogo"><span>Vista</span>'+
 [['list','Lista'],['grid2','Columnas'],['grid3','Cuadrícula 3'],['grid4','Cuadrícula 4']].map(([key,label])=>'<button type="button" data-op="product-layout" data-layout="'+key+'" class="'+(state.productLayout===key?'selected':'')+'" aria-pressed="'+(state.productLayout===key)+'">'+label+'</button>').join('')+
 '</div><div class="kt-v23-catalog-cards kt-v23-layout kt-v23-layout-'+(state.productLayout||'grid3')+'">'+
 state.products.map(p=>'<article class="kt-v23-product-card"><div class="kt-v23-product-head"><div class="mini-icon">'+
 (p.photo?'<img src="'+esc(p.photo)+'" alt="" loading="lazy">':uiIcon('utensils',23))+'</div>'+
 '<div class="kt-v23-product-copy"><strong>'+esc(p.name)+'</strong><small>'+esc(p.description||'Sin descripción')+'</small></div>'+
 '<strong class="kt-v23-product-price">'+mxn(p.price_cents)+'</strong></div>'+
 '<div class="kt-v23-product-foot"><span class="kt-v23-product-category">'+esc(p.category)+'</span>'+
 (editable?'<div class="kt-v23-product-controls"><button type="button" class="toggle '+(p.available?'on':'off')+'" data-op="availability" data-id="'+esc(p.id)+'" role="switch" aria-checked="'+(p.available?'true':'false')+'" aria-label="'+(p.available?'Disponible: desactivar producto':'No disponible: activar producto')+'"></button><span class="kt-stock-state '+(p.available?'is-active':'is-inactive')+'">'+(p.available?'Disponible':'No disponible')+'</span><button type="button" class="btn btn-light btn-small" data-op="edit-product" data-id="'+esc(p.id)+'">Editar</button></div>':'<strong>'+(p.available?'Disponible':'Agotado')+'</strong>')+'</div></article>').join('')+
 (state.products.length?'':'<div class="cloud-empty">Aún no hay productos. Añade el primero para comenzar.</div>')+'</div>';}

function staffPage(){
 if(!can('owner','platform'))return blank('lock-keyhole','Acceso denegado','No tienes acceso al personal.');
 const cap=state.modules?.plan?.kiosk_employee_limit;
 const used=state.modules?.plan?.kiosk_active_employees??0;
 const full=Number.isInteger(cap)&&used>=cap;
 const regular=state.staff.filter(x=>!x.archived);
 const archived=state.staff.filter(x=>x.archived);
 const list=state.showArchivedStaff?archived:regular;
 const button=(op,id,title,kind='btn-light',attr='')=>`<button class="btn ${kind} btn-small" data-op="${op}" data-id="${esc(id)}" ${attr}>${title}</button>`;
 const rows=list.map(x=>{
  const active=!!x.active,hasSeat=!!x.kiosk_seat_enabled,retired=!!x.archived;
  const statusText=retired?'Retirado':!active?'Desactivado':hasSeat?'Acceso KiosTap habilitado':'Sin lugar KiosTap';
  const controls=x.role==='owner'?'<small>Cuenta propietaria</small>':retired?
    button('staff-restore',x.id,'Restaurar a inactivos'):
    `${button('staff-permissions',x.id,'Secciones')}
     ${button('staff-reset',x.id,'Nueva clave')}
     ${active?(hasSeat?button('kiosk-seat-disable',x.id,'Quitar acceso KiosTap'):button('kiosk-seat-enable',x.id,'Dar acceso KiosTap',full?'btn-light':'btn-light',full?'disabled title="Cupo completo"':'')) :''}
     ${button('staff-active',x.id,active?'Desactivar cuenta':'Activar cuenta','btn-light',`data-active="${active?'0':'1'}"`)}
     ${button('staff-archive',x.id,'Retirar del negocio','btn-light')}`;
  return `<div class="access-row"><div class="access-avatar">${esc(x.display_name?.charAt(0).toUpperCase()||'U')}</div>
  <div class="access-row-content"><strong>${esc(x.display_name)}</strong><small>${esc(x.email)} · ${esc(roles[x.role]||x.role)}</small><small>${statusText}</small>${x.role!=='owner'?'<small>Secciones: '+(x.modules||[]).map(k=>titles[k]||k).join(' · ')+'</small>':''}</div>
  <span class="access-badge ${hasSeat&&active&&!retired?'':'off'}">${statusText}</span>
  <div class="access-actions" style="flex-wrap:wrap;gap:6px">${controls}</div></div>`;
 }).join('');
 return pageHeader('PERSONAL Y SEGURIDAD','Equipo y accesos',
   `${used} / ${cap??'sin licencia'} lugares KiosTap ocupados · ${regular.filter(x=>x.role!=='owner'&&x.active).length} empleados activos. El dueño no consume cupo. FlowPass tiene cupos independientes.`,
   !full?'<button class="btn" data-op="staff-add">＋ Añadir empleado</button>':'<span class="cloud-alert">Cupo KiosTap completo. Puedes retirar o quitar acceso a un empleado para liberar un lugar.</span>')+
 `${roleButtons()}<div class="cloud-alert">No borres las ventas: «Retirar del negocio» quita el acceso y oculta a la persona de la lista normal, pero conserva su historial de operaciones.</div>
 <div class="cloud-actionbar" style="gap:8px;flex-wrap:wrap">
 <button class="btn ${state.showArchivedStaff?'btn-light':''}" data-op="staff-tab-active">Personal (${regular.length})</button>
 <button class="btn ${state.showArchivedStaff?'':'btn-light'}" data-op="staff-tab-archived">Retirados (${archived.length})</button></div>
 <div class="card panel"><div class="cloud-card-list">${rows||blank('♙',state.showArchivedStaff?'Sin cuentas retiradas':'Sin empleados','Aquí aparecerán las cuentas de este establecimiento.')}</div></div>`;
}
function operatorMoreSheet(){
 if(!SIMPLE_MODE)return;
 const granted=new Set(allowedPages());
 const entries=nav();
 const pinned=new Set(entries.slice(0,4).map(([page])=>page));
 const options=[
  ...entries.slice(4).filter(([key])=>!['finance','history','catalog'].includes(key)).map(([k,icon,label])=>[k,label,'']),
  ['finance','Finanzas','Análisis de ventas'],
  ['history','Historial','Pedidos anteriores'],
  ['products','Editar menú','Productos y precios'],
  ['catalog','Consultar menú','Menú del negocio'],
  ['dashboard','Vista clásica','Resumen del negocio'],
  ['staff','Equipo','Empleados y permisos'],
  ['licenses','Mis licencias','Plan, vencimiento y renovaciones'],
   ['settings','Configuración','Apariencia, marca y QR'],
  ['audit','Auditoría','Cambios del negocio'],
  ['platform','Administración','Panel general']
 ].filter(([page])=>granted.has(page)&&!pinned.has(page)&&(page!=='dashboard'||!can('owner','platform')));
 const groups={'Operación':['services','orders','cashier','kitchen','history','overview','dashboard'],'Mi negocio':['catalog','products','nfc','finance'],'Equipo':['staff','messages','audit'],'Sistema':['settings','licenses','platform']};
 const base=encodeURIComponent(state.bid);
 const external=(granted.has('orders')?'<a class="kt62-more-item" href="/mesas?business='+base+'"><span><strong>Mesas y cuentas</strong><small>Mesas, QR y pedidos compartidos</small></span><span aria-hidden="true">›</span></a>':'')+
 (can('owner','platform')&&granted.has('products')?'<a class="kt62-more-item" href="/inventario?business='+base+'"><span><strong>Inventario</strong><small>Ingredientes y costos</small></span><span aria-hidden="true">›</span></a>':'');
 const links=Object.entries(groups).map(([name,keys])=>{
 const items=options.filter(([key])=>keys.includes(key));
 const tools=name==='Mi negocio'?external+(can('owner')?'<a class="kt62-more-item" href="/mi-local?negocio='+base+'#marketing"><span><strong>Marketing</strong><small>Mapa, horarios y promociones</small></span><span aria-hidden="true">›</span></a>':''):'';
 return !items.length&&!tools?'':'<h3 class="kh-group">'+name+'</h3>'+items.map(([page,title,desc])=>'<button type="button" data-op="nav" data-page="'+page+'" class="kt62-more-item"><span><strong>'+esc(title)+'</strong>'+(desc?'<small>'+esc(desc)+'</small>':'')+'</span><span aria-hidden="true">›</span></button>').join('')+tools;
 }).join('');
 const gestureAccess=window.matchMedia('(min-width:1024px)').matches?'':'<button type="button" class="kt62-more-item" data-op="show-menu"><span><strong>Menú lateral</strong><small>Desliza hacia la derecha para abrirlo</small></span>'+uiIcon('menu',21)+'</button>';
 const account='<h3 class="kh-group">Cuenta y preferencias</h3>'+operatorLive.setting('kt62-more-item')+(state.businesses.length>1?
   '<button type="button" data-op="business-picker" class="kt62-more-item"><span><strong>Cambiar negocio</strong><small>Seleccionar establecimiento</small></span><span aria-hidden="true">›</span></button>':'')+
   '<button type="button" data-op="set-theme" data-theme="'+(readOperatorTheme()==='dark'?'light':'dark')+'" class="kt62-more-item"><span><strong>Apariencia</strong><small>'+ (readOperatorTheme()==='dark'?'Cambiar a modo claro':'Cambiar a modo oscuro') +'</small></span><span aria-hidden="true">›</span></button>'+
   '<button type="button" data-op="logout" class="kt62-more-item"><span><strong>Cerrar sesión</strong><small>Salir de KiosTap</small></span><span aria-hidden="true">›</span></button>';
 state.modal='operator-more';
 showModal('<div class="kt62-more-sheet"><header><h2 id="kt62-more-heading">Más</h2><button type="button" data-op="close-modal" aria-label="Cerrar Más">✕</button></header><div class="kt62-more-links">'+
  (gestureAccess+links+(offlineCanTakeOrders()?'<button type="button" class="kt62-more-item" data-op="offline-status"><span><strong>Pedidos sin conexión</strong><small>Preparación y pedidos de este dispositivo</small></span><span aria-hidden="true">›</span></button>':'')+account)+
  '</div></div>');
 const dialog=document.querySelector('#overlay .cloud-modal');
 dialog?.setAttribute('aria-labelledby','kt62-more-heading');
}
function simpleAppearanceSettings(){
 const dark=readOperatorTheme()==='dark';
 return '<section class="card panel kt62-appearance" aria-label="Apariencia">'+
 '<h2 class="section-title">Apariencia</h2><p>Modo claro para el día. Oscuro para trabajar de noche.</p>'+
 '<div class="kt62-theme-options" role="group" aria-label="Tema de KiosTap">'+
 '<button type="button" data-op="set-theme" data-theme="light" aria-pressed="'+(!dark)+'">'+uiIcon('sun',19)+' Claro</button>'+
 '<button type="button" data-op="set-theme" data-theme="dark" aria-pressed="'+dark+'">'+uiIcon('moon',19)+' Oscuro</button></div>'+
 '<p class="kt62-effect-label">Efectos de navegación</p><div class="kt62-theme-options" role="group" aria-label="Intensidad de los efectos visuales">'+
 '<button type="button" data-op="set-effects" data-quality="light" aria-pressed="'+(document.documentElement.dataset.glassQuality!=='full')+'">Reducidos</button>'+
 '<button type="button" data-op="set-effects" data-quality="full" aria-pressed="'+(document.documentElement.dataset.glassQuality==='full')+'">Altos</button></div>'+
 '<small>Interfaz V67 · Configuración de este dispositivo.</small></section>';
}
function nfcCardsSection(){
 if(!can('owner','platform'))return '';
 const order=state.nfcOrder||{},cards=Array.isArray(order.cards)?order.cards:[];
 const card=cards[0]||{title:business().name||'Mi negocio',subtitle:'Consulta nuestro menú digital',finish:'negro'};
 const layout=card.layout||{},status=order.status||'',statusText=nfcOrderStatus(status);
 const detail=status==='pending_subscription'?'Tu diseño quedó guardado. Al activar una suscripción KiosTap, las tarjetas pasarán automáticamente a producción.':status==='queued'?'Tu licencia está activa. Las tarjetas ya están en cola de producción; no necesitas solicitar otro pedido.':status==='in_production'?'Tus tarjetas están en preparación.':status==='shipped'?'Tus tarjetas fueron enviadas.':status==='delivered'?'Tus tarjetas aparecen como entregadas.':'Configura y revisa el diseño de tus dos tarjetas de bienvenida.';
 const finishes=[['verde','Verde'],['negro','Negro'],['crema','Crema'],['prisma','Prismático']];
 const finishLabels={verde:'Botánica',negro:'Nocturna',crema:'Minimal',prisma:'Prismático'};
 const opts=selected=>finishes.map(([v,l])=>'<option value="'+v+'" '+(selected===v?'selected':'')+'>'+l+'</option>').join('');
 const url=esc(state.nfcMenuUrl||order.menu_url||('/pedido/'+(business().slug||'')));
 const disabled=['in_production','shipped','delivered'].includes(status);
 const qr='/api/public/'+encodeURIComponent(business().slug||'')+'/qr.png';
 const pos=(key,def)=>{
  const p=layout[key]||def,color=/^#[0-9a-f]{6}$/i.test(String(p.color||''))?p.color:'';
  return 'left:'+p.x+'%;top:'+p.y+'%;width:'+p.w+'%;'+(color?'color:'+color+';':'')+(p.fontSize?'font-size:'+Number(p.fontSize)+'px;':'')+(p.align?'text-align:'+p.align+';':'')+(p.rotation?'transform:rotate('+Number(p.rotation)+'deg);':'');
 };
 const activeTemplate=card.finish==='verde'?'botanical':card.finish==='crema'?'minimal':card.finish==='negro'?'night':'night';
 const front=
  '<div class="kt-nfc-preview kt-nfc-'+esc(card.finish||'negro')+' kt-nfc-size-standard" data-nfc-preview="1" data-card-canvas="1">'+
   '<div class="kt-nfc-card-orbit" aria-hidden="true"></div>'+
   '<span class="kt-nfc-moveable kt-nfc-ref-brand" data-nfc-element="brand" style="'+pos('brand',{x:6,y:8,w:55})+'">KIOSTAP NFC</span>'+
   '<strong class="kt-nfc-moveable kt-nfc-ref-title" data-nfc-element="title" data-preview-title style="'+pos('title',{x:6,y:25,w:68})+'">'+esc(card.title||'Mi menú')+'</strong>'+
   '<small class="kt-nfc-moveable kt-nfc-ref-subtitle" data-nfc-element="subtitle" data-preview-subtitle style="'+pos('subtitle',{x:6,y:58,w:48})+'">'+esc(card.subtitle||'Consulta nuestro menú digital')+'</small>'+
   '<span class="kt-nfc-moveable kt-nfc-symbol kt-nfc-hand-mark" data-nfc-element="nfc" aria-label="Símbolo NFC" style="'+pos('nfc',{x:6,y:81,w:9})+'"><svg viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="25" y="5" width="21" height="38" rx="4.5"/><path d="M32 11h7M34 37h3"/><path d="M25 29h-5.5a4 4 0 0 0-4 4v5.5c0 2.2 1.8 4 4 4H25M25 33l-5 0M20 42l-5 4.5a5 5 0 0 0-1 6.2l1.8 3.1c1.4 2.3 4.2 3.4 6.8 2.6l9.2-2.8c2.4-.7 4-2.9 4-5.4V43"/><path d="M50 15c3 3 3 8 0 11M54 11c5 5 5 13 0 18"/></svg></span>'+
   '<img class="kt-nfc-preview-qr kt-nfc-moveable" data-nfc-element="qr" style="'+pos('qr',{x:73,y:11,w:20})+'" src="'+qr+'" alt="Código QR del menú de '+esc(business().name)+'">'+
   (Array.isArray(layout.items)?layout.items.map(item=>'<div class="kt-nfc-moveable kt-nfc-extra" data-nfc-element="'+esc(item.id)+'" data-nfc-extra="1" style="left:'+Number(item.x||8)+'%;top:'+Number(item.y||8)+'%;width:'+Number(item.w||18)+'%;transform:rotate('+Number(item.rotation||0)+'deg);z-index:'+Number(item.z||3)+';color:'+esc(item.color||'inherit')+';text-align:'+esc(item.align||'left')+'">'+esc(item.text||'Elemento')+'</div>').join(''):'')+
   '<span class="kt-nfc-safe-area" aria-hidden="true"></span><span class="kt-nfc-guide kt-nfc-guide-v" aria-hidden="true"></span><span class="kt-nfc-guide kt-nfc-guide-h" aria-hidden="true"></span><span class="kt-nfc-guide kt-nfc-guide-peer-v" aria-hidden="true"></span><span class="kt-nfc-guide kt-nfc-guide-peer-h" aria-hidden="true"></span><span class="kt-nfc-guide kt-nfc-guide-edge-v" aria-hidden="true"></span><span class="kt-nfc-guide kt-nfc-guide-edge-h" aria-hidden="true"></span><output class="kt-nfc-measure" aria-live="off"></output>'+
  '</div>';
 const back=
  '<div class="kt-nfc-preview kt-nfc-'+esc(card.finish||'negro')+' kt-nfc-size-standard kt-nfc-back-face" data-nfc-face="back" hidden>'+
   '<span class="kt-nfc-back-brand">KIOSTAP NFC</span><strong data-preview-back-title>'+esc(card.back?.title||'Gracias por tu preferencia')+'</strong><small data-preview-back-subtitle>'+esc(card.back?.subtitle||'Vuelve pronto · Escanea el QR del frente')+'</small>'+
   '<span class="kt-nfc-back-mark" aria-hidden="true"><svg viewBox="0 0 32 32" width="48" height="48" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M6 11a8 8 0 0 1 0 10M11 7a14 14 0 0 1 0 18M16 3a20 20 0 0 1 0 26"/></svg></span>'+
  '</div>';
 return '<section class="kt-nfc-reference" aria-labelledby="kt-nfc-title">'+
  '<header class="kt-nfc-ref-header"><button type="button" class="kt-nfc-ref-back" data-op="nav" data-page="services">‹ Volver</button><div><div class="kt-nfc-ref-business">'+esc(business().name)+'</div><h1 id="kt-nfc-title">Tarjetas NFC</h1></div></header>'+
  '<nav class="kt-nfc-ref-steps" aria-label="Progreso de personalización">'+
   '<button type="button" data-nfc-step="style" aria-current="step"><span>1</span><b>Elige un estilo</b></button><i></i>'+
   '<button type="button" data-nfc-step="customize"><span>2</span><b>Personaliza</b></button><i></i>'+
   '<button type="button" data-nfc-step="review"><span>3</span><b>Revisa y guarda</b></button>'+
  '</nav>'+
  '<form id="nfc-card-form" class="kt-nfc-ref-form" data-nfc-step-current="style"><input type="hidden" name="card_title" value="'+esc(card.title||business().name||'Mi negocio')+'"><input type="hidden" name="card_subtitle" value="'+esc(card.subtitle||'Consulta nuestro menú digital')+'"><input type="hidden" name="back_title" value="'+esc(card.back?.title||'Gracias por tu preferencia')+'"><input type="hidden" name="back_subtitle" value="'+esc(card.back?.subtitle||'Vuelve pronto · Escanea el QR del frente')+'"><select name="card_finish" hidden>'+opts(card.finish||'negro')+'</select>'+
   '<div class="nfc-row">'+
    '<section class="nfc-left kt-nfc-ref-card" aria-label="Vista previa de la tarjeta">'+
     '<div class="kt-nfc-editor-toolbar" data-nfc-toolbar data-nfc-panel="customize">'+
      '<div class="kt-nfc-toolbar-actions">'+
       '<button type="button" data-nfc-history="undo" disabled>↶ Deshacer</button><button type="button" data-nfc-history="redo" disabled>↷ Rehacer</button><span class="kt-nfc-toolbar-divider"></span>'+
       '<button type="button" data-nfc-action="add-text" disabled>＋ Texto</button><button type="button" data-nfc-action="duplicate" disabled>Duplicar</button><button type="button" data-nfc-action="lock" disabled>Bloquear</button><button type="button" data-nfc-action="delete" disabled>Eliminar</button>'+
      '</div>'+
     '</div>'+
     '<div class="kt-nfc-ref-stage">'+
      '<div class="kt-nfc-main-canvas">'+front+back+'</div>'+
     '</div>'+
     '<div class="kt-nfc-ref-canvas-note" data-nfc-panel="customize">Arrastra un elemento para moverlo · Tarjeta 8.6 × 5.4 cm</div>'+
     '<div class="kt-nfc-ref-canvas-controls" data-nfc-panel="style">'+
      '<div class="kt-nfc-ref-segment" role="group" aria-label="Cara de la tarjeta" data-nfc-card-only><button type="button" data-nfc-side="front" aria-pressed="true">Frente</button><button type="button" data-nfc-side="back" aria-pressed="false">Reverso</button></div>'+
      '<div class="kt-nfc-ref-segment" role="group" aria-label="Formato físico"><button type="button" data-nfc-size="standard" aria-pressed="true">Tarjeta 8.6 × 5.4 cm</button><button type="button" data-nfc-size="display" aria-pressed="false">Display 10 × 15 cm</button></div>'+
     '</div>'+
     '<div class="kt-nfc-ref-review-heading" data-nfc-panel="review">Así quedará tu tarjeta</div>'+
     '<div class="kt-nfc-ref-review-stage" data-nfc-panel="review">'+
      '<div class="kt-nfc-ref-review-card"><div data-nfc-review-front></div><small>Frente</small></div>'+
      '<div class="kt-nfc-ref-review-card" data-nfc-review-back-container><div data-nfc-review-back></div><small>Reverso</small></div>'+
     '</div>'+
    '</section>'+
    '<aside class="nfc-right kt-nfc-ref-side">'+
     '<section class="kt-nfc-ref-panel kt-nfc-template-panel" data-nfc-panel="style">'+
      '<h2>Plantillas</h2><p>Elige una base. Después podrás personalizar cada elemento.</p>'+
      '<div class="kt-nfc-ref-templates">'+
       '<button type="button" data-nfc-template="minimal" class="'+(activeTemplate==='minimal'?'is-active':'')+'"><span class="kt-nfc-template-swatch kt-nfc-swatch-minimal"></span><b>Minimal</b></button>'+
       '<button type="button" data-nfc-template="botanical" class="'+(activeTemplate==='botanical'?'is-active':'')+'"><span class="kt-nfc-template-swatch kt-nfc-swatch-botanical"></span><b>Botánica</b></button>'+
       '<button type="button" data-nfc-template="night" class="'+(activeTemplate==='night'?'is-active':'')+'"><span class="kt-nfc-template-swatch kt-nfc-swatch-night"></span><b>Nocturna</b></button>'+
      '</div>'+
     '</section>'+
     '<section class="kt-nfc-ref-panel kt-nfc-link-panel" data-nfc-panel="style">'+
      '<h2>Enlace permanente</h2><div class="kt-nfc-ref-url">'+url+'</div>'+
      '<div class="kt-nfc-ref-link-actions"><button type="button" data-nfc-link="copy">Copiar</button><button type="button" data-nfc-link="open">Abrir</button><a href="'+qr+'" download="kiostap-menu-qr.png">Descargar QR</a></div>'+
      '<p>Este enlace queda grabado en tus tarjetas. Evita cambiarlo después de imprimirlas.</p>'+
     '</section>'+
     '<section class="kt-nfc-ref-panel kt-nfc-inspector" data-nfc-panel="customize" data-nfc-toolbar>'+
      '<h2>Título</h2><p class="kt-nfc-inspector-subtitle">Elemento seleccionado</p>'+
      '<label class="kt-nfc-inspector-field">Texto<input type="text" maxlength="70" data-nfc-inspector-text value="'+esc(card.title||business().name||'Mi negocio')+'"></label>'+
      '<div class="kt-nfc-inspector-field"><div class="kt-nfc-inspector-label"><span>Tamaño</span><output data-nfc-size-label>22%</output></div><input type="range" min="5" max="100" step="1" data-nfc-size-control value="22"></div>'+
      '<div class="kt-nfc-inspector-field"><span class="kt-nfc-inspector-label">Color</span><div class="kt-nfc-ref-color-row">'+
       '<button type="button" class="kt-nfc-color-dot is-active" data-nfc-color-pick="#ffffff" style="--swatch:#ffffff" aria-label="Blanco"></button>'+
       '<button type="button" class="kt-nfc-color-dot" data-nfc-color-pick="#1c1c1e" style="--swatch:#1c1c1e" aria-label="Negro"></button>'+
       '<button type="button" class="kt-nfc-color-dot" data-nfc-color-pick="#c9a27d" style="--swatch:#c9a27d" aria-label="Arena"></button>'+
       '<button type="button" class="kt-nfc-color-dot" data-nfc-color-pick="#58a67f" style="--swatch:#58a67f" aria-label="Verde"></button>'+
       '<button type="button" class="kt-nfc-color-dot" data-nfc-color-pick="#7c5fc2" style="--swatch:#7c5fc2" aria-label="Violeta"></button>'+
       '<input type="color" data-nfc-color value="#ffffff" aria-label="Elegir otro color" hidden>'+
      '</div></div>'+
      '<div class="kt-nfc-inspector-field"><span class="kt-nfc-inspector-label">Alineación</span><div class="kt-nfc-ref-align"><button type="button" data-nfc-align="left" aria-pressed="true">Izquierda</button><button type="button" data-nfc-align="center" aria-pressed="false">Centro</button><button type="button" data-nfc-align="right" aria-pressed="false">Derecha</button></div></div>'+
      '<div class="kt-nfc-inspector-field"><span class="kt-nfc-inspector-label">Posición</span><div class="kt-nfc-ref-position">'+
       '<button type="button" data-nfc-action="center-x" disabled>Centrar ↔</button><button type="button" data-nfc-action="center-y" disabled>Centrar ↕</button><button type="button" data-nfc-action="front" disabled>Al frente</button><button type="button" data-nfc-action="back" disabled>Atrás</button><button type="button" data-nfc-action="rotate" disabled>⟳ 15°</button>'+
      '</div></div>'+

     '</section>'+
     '<section class="kt-nfc-ref-panel kt-nfc-review-summary-panel" data-nfc-panel="review">'+
      '<h2>Resumen</h2>'+
      '<div class="kt-nfc-ref-summary-row"><span>Plantilla</span><strong data-nfc-review-finish>'+esc(finishLabels[card.finish||'negro']||'Nocturna')+'</strong></div>'+
      '<div class="kt-nfc-ref-summary-row"><span>Tamaño</span><strong data-nfc-review-size>8.6 × 5.4 cm</strong></div>'+
      '<div class="kt-nfc-ref-summary-row"><span>Negocio</span><strong>'+esc(business().name)+'</strong></div>'+
      '<div class="kt-nfc-ref-check-title">Antes de guardar</div>'+
      '<div class="kt-nfc-ref-check"><span>✓</span><p>El nombre del negocio está bien escrito</p></div>'+
      '<div class="kt-nfc-ref-check"><span>✓</span><p>El QR abre tu menú (prueba el enlace)</p></div>'+
      '<div class="kt-nfc-ref-check"><span>✓</span><p>Los textos quedan dentro del margen seguro</p></div>'+
      '<div class="kt-nfc-ref-warning">El enlace queda grabado en las tarjetas. Si lo cambias después de imprimir, tendrás que volver a grabarlas.</div>'+
     '</section>'+
    '</aside>'+
   '</div>'+
   '<div class="kt-nfc-ref-footer">'+
    '<button type="button" class="kt-nfc-ref-secondary" data-nfc-go-step="style" data-nfc-panel="customize">‹ Atrás</button>'+
    '<button type="button" class="kt-nfc-ref-secondary" data-nfc-go-step="customize" data-nfc-panel="review">‹ Atrás</button>'+
    '<button type="button" class="kt-nfc-ref-primary" data-nfc-go-step="customize" data-nfc-panel="style">Continuar a Personaliza ›</button>'+
    '<button type="button" class="kt-nfc-ref-primary" data-nfc-go-step="review" data-nfc-panel="customize">Continuar a Revisa ›</button>'+
    (!disabled?'<div class="kt-nfc-ref-review-actions" data-nfc-panel="review"><button type="button" class="kt-nfc-ref-download" data-nfc-download-pdf>Descargar PDF</button><button type="submit" class="kt-nfc-ref-primary">Guardar tarjeta</button></div>':'')+
   '</div>'+
  '</form>'+
  '<section class="kt-nfc-order-status" data-status="'+esc(status||'draft')+'">'+
   '<div class="kt-nfc-order-status-head"><div><span class="kt43-overline">ESTADO DE TUS TARJETAS</span><strong>'+esc(statusText)+'</strong><p>'+esc(detail)+'</p></div>'+
   (order.updated_at?'<small>Actualizado: '+esc(new Date(order.updated_at).toLocaleString('es-MX'))+'</small>':'')+'</div>'+
   (cards.length?'<div class="kt-nfc-saved-cards">'+cards.map((saved,i)=>'<article><span>'+(i===0?'KiosTap Card':'KiosTap Display')+' · '+(i===0?'8.6 × 5.4 cm':'10 × 15 cm')+'</span><strong>'+esc(saved.title||business().name)+'</strong><small>'+esc(saved.subtitle||'')+'</small><small>Acabado: '+esc(finishLabels[saved.finish||'negro']||'Nocturno')+'</small></article>').join('')+'</div>':'')+
  '</section>'+
 '</section>';
}
function settingsPage(){const b=business();const edit=can('owner','platform');return pageHeader('IDENTIDAD DEL NEGOCIO','Configuración','Identidad del negocio, apariencia y menú QR.')+ (SIMPLE_MODE?simpleAppearanceSettings()+licenseSettingsSection():'')+ (offlineCanTakeOrders()?'<section class="card panel"><h2 class="section-title">Pedidos sin conexión</h2><p>Consulta la preparación y los pedidos guardados en este dispositivo.</p><button class="btn btn-light" data-op="offline-status">Ver estado del dispositivo</button></section>':'')+
 `<div class="settings-grid"><div class="card panel"><h2 class="section-title">${esc(b.name)}</h2>${edit?`<form id="brand-form" class="cloud-form"><label>Nombre del negocio<input name="name" class="field" maxlength="100" minlength="2" required value="${esc(b.name)}"></label><label>Color principal<input type="color" name="color" value="${esc(b.color||'#177b62')}"></label><button class="btn" type="submit">Guardar cambios</button></form>`:'<p class="cloud-head-note">Consulta de la configuración sin permisos de edición.</p>'}
 <div class="cloud-actionbar"><a class="btn btn-light" href="/seguridad">Seguridad de la cuenta</a><button class="btn btn-light" data-op="change-password">${uiIcon("lock-keyhole",19)} Cambiar mi contraseña</button></div></div>${brandingAssetSettings()}${edit?menuWidgetSettings():""}${edit?`<div class="card panel"><h2 class="section-title">Programa de lealtad</h2><p>Personaliza sellos, puntos y descuentos por nivel. Valida los premios de tus clientes.</p><a class="btn btn-light" href="/lealtad?negocio=${encodeURIComponent(state.bid)}">Gestionar lealtad y canjes</a></div>`:''}${state.modules?.orders?.enabled?`<div class="card panel"><h2 class="section-title">Menú público por QR</h2><img class="cloud-qr" alt="QR del negocio" src="/api/public/${encodeURIComponent(b.slug)}/qr.png"><p class="cloud-head-note">Comparte el enlace para que el cliente haga su pedido sin registrarse.</p><p><a href="/pedido/${encodeURIComponent(b.slug)}" target="_blank" rel="noopener">Abrir menú del cliente ↗</a></p><p><a href="/espera/${encodeURIComponent(b.slug)}" target="_blank" rel="noopener">Abrir pantalla de espera ↗</a></p></div>`:`<div class="card panel"><h2 class="section-title">Turnos FlowPass</h2><p class="cloud-head-note">El negocio usa FlowPass de forma independiente. Sus clientes se registran desde el QR de FlowPass, no desde el menú de pedidos.</p><p><a href="/flowpass-panel?business=${encodeURIComponent(state.bid)}">Abrir FlowPass ↗</a></p></div>`}</div>`}
function auditPage(){if(!can('owner','platform'))return blank('lock-keyhole','Acceso restringido','No tienes acceso al registro.');return pageHeader('SEGURIDAD INTERNA','Registro de movimientos','Historial de cambios de precios, cobros, empleados y cancelaciones.')+
 `<div class="table-wrap"><table class="cloud-table"><thead><tr><th>Fecha</th><th>Evento</th><th>Detalles</th></tr></thead><tbody>${state.audit.map(e=>`<tr><td>${esc(new Date(e.created_at).toLocaleString('es-MX'))}</td><td>${esc(e.action)}</td><td>${esc(e.details)}</td></tr>`).join('')||'<tr><td colspan="3">No hay movimientos registrados.</td></tr>'}</tbody></table></div>`}
function platformPage(){if(!can('platform'))return blank('lock-keyhole','Acceso restringido','Solo el administrador general.');const nfc=state.platformNfcOrders||[];const nfcStatus={pending_subscription:'Pendiente de licencia',queued:'En cola',in_production:'En producción',shipped:'Enviado',delivered:'Entregado',cancelled:'Cancelado'};return pageHeader('CONTROL CENTRAL','Administrador general','Gestiona negocios, solicitudes NFC y operación de KiosTap desde un solo lugar.',`<button class="btn" data-op="platform-nfc-refresh">Actualizar solicitudes</button> <a class="btn" href="/platform" target="_blank" rel="noopener">Administrar licencias ↗</a> <button class="btn" data-op="platform-new">＋ Nuevo negocio</button>`)+
 `<div class="cloud-grid cloud-stats"><div class="card cloud-stat"><span>Negocios registrados</span><strong>${state.platformBusinesses.length}</strong></div><div class="card cloud-stat"><span>Activos</span><strong>${state.platformBusinesses.filter(x=>x.active).length}</strong></div><div class="card cloud-stat"><span>Solicitudes NFC</span><strong>${nfc.length}</strong><small>${nfc.filter(x=>['queued','in_production'].includes(x.status)).length} por procesar</small></div></div>
 <section class="card panel kt-platform-nfc"><div class="kt-platform-nfc-head"><div><h2 class="section-title">Solicitudes de tarjetas NFC</h2><p class="cloud-head-note">Los diseños guardados por los negocios llegan aquí automáticamente. No requiere correo ni un proveedor externo.</p></div><span class="role-chip">${nfc.length} solicitudes</span></div>
 ${nfc.map(o=>{const cards=o.cards||[];const date=o.requested_at?new Date(o.requested_at).toLocaleString('es-MX'):'—';return `<article class="kt-platform-nfc-order"><div class="kt-platform-nfc-order-head"><div><strong>${esc(o.business_name||'Negocio')}</strong><small>Folio ${esc(o.id)} · ${esc(date)}</small></div><span class="cloud-pill ${o.status==='pending_subscription'?'pending':o.status==='cancelled'?'cancelled':'ready'}">${esc(nfcStatus[o.status]||o.status)}</span></div><div class="kt-platform-nfc-cards">${cards.map((c,index)=>`<div class="kt-platform-nfc-card"><div class="kt-platform-nfc-card-preview kt-nfc-${esc(c.finish||'verde')}">${c.image_data?`<img src="${esc(c.image_data)}" alt="Imagen cargada para la tarjeta">`:''}<strong>${esc(c.title||'Tarjeta KiosTap')}</strong><span>${esc(c.subtitle||'')}</span><small>${index===0?'KiosTap Card · 8.6 × 5.4 cm':'KiosTap Display · 10 × 15 cm'}</small></div><div class="kt-platform-nfc-card-meta"><strong>${index===0?'KiosTap Card':'KiosTap Display'}</strong><small>Acabado: ${esc(c.finish||'—')}</small>${index===0&&c.back?`<small>Reverso: ${esc(c.back.title||'')} · ${esc(c.back.subtitle||'')}</small>`:''}</div></div>`).join('')}</div><div class="kt-platform-nfc-footer"><a href="${esc(o.menu_url||'#')}" target="_blank" rel="noopener">Abrir menú QR ↗</a><div class="kt-platform-nfc-actions">${o.status==='pending_subscription'?'<span class="cloud-card-meta">Se libera al activar una licencia KiosTap.</span>':''}${o.status==='queued'? `<button class="btn btn-small" data-op="nfc-order-status" data-id="${esc(o.id)}" data-status="in_production">Iniciar producción</button>`:''}${o.status==='in_production'? `<button class="btn btn-small" data-op="nfc-order-ship" data-id="${esc(o.id)}">Registrar envío</button>`:''}${o.status==='shipped'? `<button class="btn btn-small" data-op="nfc-order-status" data-id="${esc(o.id)}" data-status="delivered">Marcar entregado</button>`:''}${!['shipped','delivered','cancelled'].includes(o.status)&&o.status!=='pending_subscription'? `<button class="btn btn-light btn-small" data-op="nfc-order-status" data-id="${esc(o.id)}" data-status="cancelled">Cancelar</button>`:''}</div></div>${o.carrier||o.tracking_number||o.note?`<p class="cloud-card-meta">Envío: ${esc(o.carrier||'—')} · Guía: ${esc(o.tracking_number||'—')} · ${esc(o.note||'')}</p>`:''}</article>`}).join('')||blank('clipboard-list','Aún no hay solicitudes NFC','Cuando un negocio guarde sus tarjetas, aparecerán aquí para que puedas revisarlas y darles seguimiento.')}</section>
 <section class="card panel kt-message-admin"><div class="kt-platform-nfc-head"><div><h2 class="section-title">Centro de mensajes</h2><p class="cloud-head-note">Envía avisos a un negocio o comunicados a todos los establecimientos activos. Las respuestas aparecerán aquí.</p></div></div>
 <form id="kt-admin-message-form" class="kt-message-compose"><label>Destinatario<select name="business_id" class="field"><option value="">Todos los negocios activos</option>${state.platformBusinesses.filter(x=>x.active).map(x=>`<option value="${esc(x.id)}">${esc(x.name)}</option>`).join('')}</select></label><label>Mensaje<textarea name="body" class="field" rows="3" maxlength="4000" placeholder="Escribe un aviso, actualización o respuesta..." required></textarea></label><button class="btn" type="button" data-op="platform-message-send">Enviar mensaje</button></form>
 <div class="kt-message-list"><h3>Actividad reciente</h3>${(state.platformMessages||[]).slice(0,80).map(m=>`<article class="kt-message-row ${m.sender_role==='platform'?'from-platform':'from-business'}"><div><strong>${esc(m.business_name||'Negocio')}</strong><small>${m.sender_role==='platform'?'Administrador':'Respuesta del negocio'} · ${esc(new Date(m.created_at).toLocaleString('es-MX'))}</small></div><p>${esc(m.body)}</p></article>`).join('')||blank('message-square','Sin mensajes todavía','Los mensajes y respuestas aparecerán aquí.')}</div></section>
 <div class="card panel" style="margin-top:18px"><h2 class="section-title">Establecimientos</h2>${state.platformBusinesses.map(x=>`<div class="platform-row"><span class="biz-avatar">${uiIcon("store",21)}</span><div class="platform-name"><strong>${esc(x.name)}</strong><small>${esc(x.slug)}</small></div><span class="role-chip ${x.active?'':'warn'}">${x.active?'Activo':'Suspendido'}</span><button class="btn btn-light btn-small" data-op="business-switch" data-id="${esc(x.id)}">Entrar</button><button class="btn btn-small ${x.active?'btn-danger':'btn-light'}" data-op="platform-toggle" data-id="${esc(x.id)}" data-active="${x.active?'0':'1'}" data-subscription="${esc(x.subscription)}">${x.active?'Suspender':'Activar'}</button></div>`).join('')||blank('store','Aún no hay negocios','Crea el primero desde el panel.')}</div>
 <div class="card panel" style="margin-top:18px"><h2 class="section-title">Protección de datos · respaldos</h2><p class="cloud-head-note">Solo tú puedes administrar los respaldos. Son copias locales verificadas, no sustituyen una copia remota cifrada.</p><p><strong>Estado:</strong> ${esc(state.backupStatus?.status||'Sin datos')}</p><p class="cloud-card-meta">${state.backupStatus?.created_at?'Último respaldo: '+esc(new Date(state.backupStatus.created_at).toLocaleString('es-MX')):'Todavía no hay un respaldo validado.'}</p><p class="cloud-card-meta">${state.backupStatus?.mirror==='verificado'?'Espejo adicional comprobado.':'No hay espejo externo verificado.'}</p><button class="btn btn-light" data-op="backup-now">Crear y comprobar respaldo ahora</button></div>`}
function openMenuImporter(){
 if(!can('owner','platform'))throw Error('Solo el propietario puede importar productos');
 menuImportPreview=null;state.modal='menu-import';
 showModal(`<header><h3>Importar menú de una vez</h3><button class="icon-btn" data-op="close-modal" aria-label="Cerrar importador">✕</button></header>
 <div class="modal-body kt-menu-import">
 <p class="cloud-head-note">Pega una lista o selecciona CSV / Excel (.xlsx). Revisa todos los precios antes de confirmar. Nada se agrega hasta pulsar Importar productos.</p>
 <div class="kt-menu-import-tip"><strong>Formato rápido</strong><code>Café | Bebidas | 50 | Café americano</code><code>Torta | Comidas | 85 | Especial de la casa</code><small>También puedes pegar solo Nombre | Precio (categoría General). Máximo 200 productos por importación.</small></div>
 <form id="menu-import-form" class="cloud-form" enctype="multipart/form-data">
 <label>Archivo Excel o CSV<input class="field" type="file" name="file" accept=".xlsx,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"></label>
 <p class="kt-menu-import-or">O pega tu lista aquí</p>
 <label>Productos (uno por línea)<textarea class="field" rows="6" name="text" maxlength="60000" placeholder="Nombre | Categoría | Precio | Descripción"></textarea></label>
 <div class="kt-menu-import-actions"><button class="btn" type="submit">Revisar productos</button><button class="btn btn-light" type="button" data-op="menu-import-template">↓ Descargar plantilla CSV</button></div>
 </form>
 <div class="kt-menu-visual-divider"><strong>O convierte una foto o PDF en productos</strong><p>El reconocimiento gratuito se hace en tu teléfono o computadora. No se cobra por foto y el documento nunca se sube para leerlo.</p></div>
 <form id="menu-free-ocr-form" class="cloud-form kt-menu-free-ocr" enctype="multipart/form-data">
  <div class="kt-menu-free-banner"><span aria-hidden="true">✦</span><div><strong>OCR gratis en tu dispositivo</strong><small>Fotos y PDF de hasta 6 MB y 6 páginas. Necesita internet la primera vez para descargar el motor OCR; después podría usar los archivos en caché del navegador.</small></div></div>
  <label>Foto o PDF del menú
  <input class="field" type="file" name="file" accept="image/jpeg,image/png,image/webp,image/heic,image/heif,application/pdf,.jpg,.jpeg,.png,.webp,.heic,.heif,.pdf" required></label>
  <label>Distribución del menú
   <select class="field kt-menu-ocr-layout" name="layout" aria-label="Número de columnas del menú">
    <option value="auto">Detectar automáticamente</option>
    <option value="single">Una columna</option>
    <option value="two">Dos columnas</option>
   </select>
  </label>
  <button class="btn" type="submit">${uiIcon("camera",19)} Reconocer gratis</button>
  <p id="menu-free-status" class="cloud-head-note" aria-live="polite">El OCR puede equivocarse en nombres y precios: revisa cada producto antes de guardarlo.</p>
 </form>
 <details class="kt-menu-paid-advanced"><summary>IA avanzada (opcional, con costo por uso)</summary>
 <p class="cloud-head-note">Solo esta opción envía el documento a una API externa cuando el negocio lo autoriza. No se activa automáticamente.</p>
 <form id="menu-visual-form" class="cloud-form" enctype="multipart/form-data">
 <label>Foto del menú o PDF (máx. 6 MB y 6 páginas)
 <input class="field" type="file" name="file" accept="image/jpeg,image/png,image/webp,image/heic,image/heif,application/pdf,.jpg,.jpeg,.png,.webp,.heic,.heif,.pdf" required></label>
 <label class="kt-menu-ai-consent"><input type="checkbox" name="consent" required><span>Acepto analizar este archivo. Cuando la IA esté activada, la imagen o PDF se enviará a un proveedor externo para reconocer los productos. La vista previa no se guardará automáticamente.</span></label>
 <button class="btn" type="submit">✦ Analizar foto o PDF</button>
 </form>
 <p id="menu-visual-status" class="cloud-head-note" aria-live="polite">Consultando opciones de IA avanzada…</p></details>
 <div id="menu-import-preview" aria-live="polite"></div></div>`);
 checkMenuVisionCapabilities().catch(()=>{});
}
function showMenuImportPreview(preview){
 const root=document.getElementById('menu-import-preview');if(!root)return;
 const bid=state.bid;
 menuImportPreview={bid,products:preview.products};
 const safeStatus={ready:'Listo',duplicate:'Duplicado',error:'Revisar'};
 const list=(preview.rows||[]).map(row=>`<tr><td>${Number(row.line)||0}</td><td><strong>${esc(row.name||'—')}</strong></td><td>${esc(row.category||'—')}</td><td>${row.price_cents===undefined?'—':mxn(row.price_cents)}</td><td><span class="kt-import-status is-${esc(row.status)}">${safeStatus[row.status]||'Revisar'}</span>${row.message?'<small>'+esc(row.message)+'</small>':''}</td></tr>`).join('');
 root.innerHTML=`<div class="kt-menu-import-summary"><strong>${preview.ready_count} para importar</strong><span>${preview.duplicate_count} duplicados omitidos</span><span>${preview.error_count} filas para revisar</span></div>
 <div class="kt-menu-import-preview-table"><table class="cloud-table"><thead><tr><th>Fila</th><th>Producto</th><th>Categoría</th><th>Precio</th><th>Estado</th></tr></thead><tbody>${list}</tbody></table></div>
 <p class="cloud-head-note">No se reemplazan ni cambian los productos existentes. Corrige el archivo y vuelve a revisar las filas marcadas si quieres incluirlas.</p>
 <button type="button" class="btn kt-menu-import-confirm" data-op="menu-import-commit" ${preview.ready_count?'':'disabled'}>Importar ${preview.ready_count} productos</button>`;
}
async function previewMenuImport(form){
 if(!can('owner','platform'))throw Error('No autorizado');
 const bid=state.bid;
 const file=form.elements.namedItem('file')?.files?.[0];
 const pasted=form.elements.namedItem('text')?.value||'';
 if(!file&&!pasted.trim())throw Error('Elige un archivo o pega al menos un producto');
 if(file&&pasted.trim())throw Error('Utiliza archivo o texto, no ambos');
 const fd=new FormData();
 if(file)fd.append('file',file,file.name);
 else fd.append('text',pasted);
 const btn=form.querySelector('button[type="submit"]');
 if(btn){btn.disabled=true;btn.textContent='Revisando…'}
 menuImportPreview=null;
 const root=document.getElementById('menu-import-preview');
 if(root)root.textContent='Validando productos y buscando duplicados…';
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),20000);
 try{
  const response=await fetch('/api/businesses/'+encodeURIComponent(bid)+'/products/import-preview',{method:'POST',body:fd,signal:ctrl.signal,cache:'no-store'});
  const data=await response.json().catch(()=>({}));
  if(!response.ok)throw Error(data.detail||'No se pudo analizar el menú');
  if(bid!==state.bid||state.modal!=='menu-import')return;
  showMenuImportPreview(data);
 }finally{
  clearTimeout(timer);
  if(btn&&btn.isConnected){btn.disabled=false;btn.textContent='Revisar productos'}
 }
}
async function commitMenuImport(){
 if(!can('owner','platform'))throw Error('Solo el propietario puede importar');
 const data=menuImportPreview;
 if(!data||data.bid!==state.bid||(!data.visual&&!data.products?.length))throw Error('Primero revisa el menú para importar');
 const bid=state.bid;
 const products=data.visual?collectVisualMenuRows():data.products;
 const result=await api('/businesses/'+encodeURIComponent(bid)+'/products/import','POST',{products});
 menuImportPreview=null;
 closeModal();
 if(state.bid===bid)await refresh(true);
 notice('Menú importado: '+result.created+' productos nuevos'+(result.skipped_duplicate?' · '+result.skipped_duplicate+' repetidos omitidos':'')+'.');
 if(state.autoProductPhotosEnabled&&state.bid===bid)await autoFillMissingProductPhotos(false);
}
function downloadMenuImportTemplate(){
 const csv='\uFEFFNombre,Categoría,Precio,Descripción,Disponible\r\nCafé americano,Bebidas,50.00,Café recién hecho,Sí\r\nTorta especial,Comidas,85.00,Con ingredientes de la casa,Sí\r\n';
 const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
 const a=document.createElement('a');a.href=url;a.download='Plantilla_Menu_KiosTap.csv';document.body.appendChild(a);a.click();a.remove();
 setTimeout(()=>URL.revokeObjectURL(url),2000);
}

async function checkMenuVisionCapabilities(){
 const el=document.getElementById('menu-visual-status');
 if(!el||!state.bid)return;
 try{
  const cap=await api('/businesses/'+encodeURIComponent(state.bid)+'/products/visual-capabilities');
  if(!el.isConnected)return;
  el.textContent=cap.visual_enabled
   ?'Reconocimiento visual activo. Las fotos y los PDF se pueden analizar (servicio externo con costo por uso).'
   :'PDF con texto: disponible sin IA. Para fotos y PDF escaneados, configura OPENAI_API_KEY en Render.';
 }catch{if(el.isConnected)el.textContent='No se pudo consultar la disponibilidad del reconocimiento.'}
}
async function prepareVisualMenuFile(file){
 if(!file)throw Error('Selecciona una foto o PDF');
 if(file.name.toLowerCase().endsWith('.pdf')||file.type==='application/pdf')return file;
 const suffix=(file.name.split('.').pop()||'').toLowerCase();
 if(file.size<=5*1024*1024&&['jpeg','jpg','png','webp'].includes(suffix))return file;
 if(!file.type.startsWith('image/')&&!['heic','heif'].includes(suffix))throw Error('Solo se admiten JPG, PNG, WebP y PDF');
 const src=URL.createObjectURL(file);
 try{
  const photo=new Image();
  await new Promise((resolve,reject)=>{
   photo.onload=resolve;photo.onerror=()=>reject(Error('Safari no puede leer esa foto; expórtala como JPG'));
   photo.src=src;
  });
  const ratio=Math.min(1,1800/Math.max(photo.naturalWidth,photo.naturalHeight));
  const canvas=document.createElement('canvas');
  canvas.width=Math.max(1,Math.round(photo.naturalWidth*ratio));
  canvas.height=Math.max(1,Math.round(photo.naturalHeight*ratio));
  canvas.getContext('2d').drawImage(photo,0,0,canvas.width,canvas.height);
  const jpeg=await new Promise((resolve,reject)=>canvas.toBlob(
   result=>result?resolve(result):reject(Error('No se pudo convertir la foto')),
   'image/jpeg',.84));
  return new File([jpeg],'menu-foto.jpg',{type:'image/jpeg'});
 }finally{URL.revokeObjectURL(src)}
}
function showVisualMenuPreview(data){
 const root=document.getElementById('menu-import-preview');if(!root)return;
 const bid=state.bid;
 menuImportPreview={bid,visual:true};
 const box=data.rows.map((row,i)=>visualMenuRowMarkup(row,i)).join('');
 const warnings=(data.warnings||[]).map(v=>'<li>'+esc(v)+'</li>').join('');
 const sourceDetails=data.engine==='ocr_local'&&data.raw_text?
  '<details class="kt-ocr-source"><summary>Ver texto detectado por el OCR</summary><pre>'+esc(String(data.raw_text).slice(0,9000))+'</pre></details>':'';
 root.innerHTML='<div class="kt-menu-ai-results">'+
 '<h4>Productos detectados · edición rápida</h4>'+
 '<p class="cloud-head-note">Corrige cualquier dato que esté mal. Solo se guardarán los productos con «Incluir» marcado. Las lecturas dudosas y los duplicados empiezan desmarcados.</p>'+
 '<div class="kt-menu-import-summary"><strong>'+data.total+' detectados</strong><span id="kt-menu-visual-selection-count">'+data.ready_count+' seleccionados</span><span>'+data.review_count+' necesitan revisión</span><span>'+data.duplicate_count+' posibles duplicados</span></div>'+
 (warnings?'<ul class="kt-menu-ai-warnings">'+warnings+'</ul>':'')+
 sourceDetails+
 '<div id="kt-menu-visual-rows" class="kt-menu-ai-rows">'+box+'</div>'+
 '<div class="kt-menu-import-actions"><button class="btn btn-light" type="button" data-op="menu-visual-add">＋ Añadir fila</button>'+
  '<button class="btn btn-light" type="button" data-op="menu-visual-mark-reviewed">✓ Marcar datos completos</button>'+
 '<button class="btn kt-menu-import-confirm" type="button" data-op="menu-import-commit">Guardar productos incluidos</button></div>'+
 '<p class="cloud-head-note">No se reemplazan productos existentes. El sistema revisará duplicados de nuevo al guardar.</p></div>';
}
function visualMenuRowMarkup(row,i){
 const id=Number.isFinite(Number(row.line))?Number(row.line):i+1;
 const status={ready:'Listo',review:'Revisar',duplicate:'Duplicado'}[row.status]||'Revisar';
 const value=(v,max)=>esc(String(v??'').slice(0,max));
 const price=row.price_cents==null?'':(Number(row.price_cents)/100).toFixed(2);
 return '<article class="kt-menu-ai-product" data-ai-row="'+id+'" data-ai-status="'+value(row.status||'review',20)+'">'+
 '<div class="kt-menu-ai-product-head"><span>Producto '+(i+1)+'</span>'+
 '<span class="kt-import-status is-'+(row.status==='duplicate'?'duplicate':row.status==='ready'?'ready':'error')+'">'+status+'</span></div>'+
 (row.message?'<p class="kt-menu-ai-row-warning">'+esc(row.message)+'</p>':'')+
 '<div class="kt-menu-ai-fields">'+
 '<label>Nombre<input class="field" data-ai-field="name" maxlength="100" required value="'+value(row.name,100)+'"></label>'+
 '<label>Categoría<input class="field" data-ai-field="category" maxlength="60" required value="'+value(row.category||'General',60)+'"></label>'+
 '<label>Precio MXN<input class="field" data-ai-field="price" type="number" min="0" max="100000" step="0.01" inputmode="decimal" placeholder="Precio pendiente" value="'+price+'"></label>'+
 '<label>Descripción<input class="field" data-ai-field="description" maxlength="200" value="'+value(row.description,200)+'"></label></div>'+
 '<div class="kt-menu-ai-product-foot"><label><input type="checkbox" data-ai-field="available" '+(row.available===false?'':'checked')+'> Disponible</label>'+
 '<label><input type="checkbox" data-ai-field="include" '+(row.include?'checked':'')+'> Incluir</label></div></article>';
}
function updateVisualMenuSelectionCount(){
 const counter=document.getElementById('kt-menu-visual-selection-count');
 if(counter)counter.textContent=document.querySelectorAll('#kt-menu-visual-rows [data-ai-field="include"]:checked').length+' seleccionados';
}
function markReviewedMenuRows(){
 if(!menuImportPreview?.visual||menuImportPreview.bid!==state.bid||state.modal!=='menu-import')return;
 const cards=[...document.querySelectorAll('#kt-menu-visual-rows .kt-menu-ai-product')];
 if(!cards.length)return;
 if(!confirm('Confirma que ya comparaste nombres, categorías y precios con el menú original. Solo se marcarán productos completos, nunca duplicados. ¿Continuar?'))return;
 const field=(card,name)=>card.querySelector('[data-ai-field="'+name+'"]');
 const key=(name,category)=>[name,category].map(s=>String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('es').trim().replace(/\s+/g,' ')).join('|');
 const known=new Set((state.products||[]).map(p=>key(p.name,p.category||'General')));
 for(const card of cards){
  if(field(card,'include')?.checked)known.add(key(field(card,'name')?.value,field(card,'category')?.value));
 }
 let marked=0;
 for(const card of cards){
  const checkbox=field(card,'include');
  if(!checkbox||checkbox.checked||card.dataset.aiStatus==='duplicate')continue;
  const name=field(card,'name')?.value.trim()||'';
  const category=field(card,'category')?.value.trim()||'';
  const price=field(card,'price')?.value.trim()||'';
  const k=key(name,category);
  if(name.length<3||name.length>100||!category||category.length>60||
     category.toLocaleLowerCase('es')==='general'||!/^\d{1,6}(?:[.,]\d{1,2})?$/.test(price)||
     Number(price.replace(',','.'))>100000||known.has(k))continue;
  checkbox.checked=true;known.add(k);marked++;
 }
 updateVisualMenuSelectionCount();
 notice(marked?'Se marcaron '+marked+' productos completos. Revisa la lista antes de guardar.':'No hay más productos completos para marcar. Revisa los campos pendientes.');
}
function collectVisualMenuRows(){
 const cards=[...document.querySelectorAll('#kt-menu-visual-rows .kt-menu-ai-product')];
 const selected=[];
 for(const row of cards){
  const field=name=>row.querySelector('[data-ai-field="'+name+'"]');
  if(!field('include')?.checked)continue;
  const name=field('name')?.value.trim()||'';
  const category=field('category')?.value.trim()||'General';
  const description=field('description')?.value.trim()||'';
  const price=field('price')?.value.trim()||'';
  if(!name||name.length>100||!category||category.length>60||description.length>200)throw Error('Corrige el nombre, categoría o descripción de los productos incluidos');
  if(!/^\d{1,6}(?:[.,]\d{1,2})?$/.test(price))throw Error('Revisa el precio de «'+name+'» (MXN, máximo dos decimales)');
  const cents=pesos(price);
  if(!Number.isInteger(cents)||cents<0||cents>10000000)throw Error('El precio de «'+name+'» no es válido');
  selected.push({name,category,description,price_cents:cents,available:!!field('available')?.checked});
 }
 if(!selected.length)throw Error('Marca «Incluir» en al menos un producto');
 if(selected.length>200)throw Error('Máximo 200 productos por lote');
 return selected;
}
async function analyzeFreeMenu(form){
 if(!can('owner','platform'))throw Error('Solo el propietario puede importar productos');
 const engine=window.KiosTapMenuOCR;
 if(!engine?.scanFile)throw Error('No se pudo cargar el reconocimiento gratuito. Recarga la página.');
 const bid=state.bid;
 const button=form.querySelector('button[type="submit"]');
 const progress=document.getElementById('menu-free-status');
 const output=document.getElementById('menu-import-preview');
 let file=form.elements.namedItem('file')?.files?.[0];
 if(!file)throw Error('Selecciona una foto o PDF');
 if(file.size>6*1024*1024)throw Error('Máximo 6 MB por archivo');
 if(menuOCRAbortController)menuOCRAbortController.abort();
 const controller=new AbortController();menuOCRAbortController=controller;
 menuImportPreview=null;
 if(output)output.textContent='Preparando OCR sin subir el archivo…';
 if(button){button.disabled=true;button.textContent='Reconociendo…'}
 try{
  // Safari/HEIC can be converted locally; PDFs are always read on the device.
  if(!/\.pdf$/i.test(file.name)&&file.type!=='application/pdf')file=await prepareVisualMenuFile(file);
  if(file.size>6*1024*1024)throw Error('La imagen convertida supera 6 MB');
  const preview=await engine.scanFile(file,{
   signal:controller.signal,
   existing:state.products||[],
   layout:form.elements.namedItem('layout')?.value||'auto',
   onProgress:message=>{
    if(!controller.signal.aborted&&progress?.isConnected)progress.textContent=message;
   }
  });
  if(controller.signal.aborted||bid!==state.bid||state.modal!=='menu-import')return;
  showVisualMenuPreview(preview);
  if(progress?.isConnected)progress.textContent=preview.multi_column_detected
   ?'✓ Menú de dos columnas detectado. Revisa y marca manualmente los productos correctos.'
   :'✓ Reconocimiento gratuito completado. Revisa cada precio y elige qué importar.';
 }catch(error){
  if(controller.signal.aborted)return;
  if(output?.isConnected)output.textContent='';
  if(progress?.isConnected)progress.textContent='No se completó el análisis gratuito. Puedes intentarlo con otra foto.';
  throw error;
 }finally{
  if(menuOCRAbortController===controller)menuOCRAbortController=null;
  if(button?.isConnected){button.disabled=false;button.innerHTML=uiIcon('camera',19)+' Reconocer gratis'}
 }
}
async function analyzeVisualMenu(form){
 if(!can('owner','platform'))throw Error('Solo el propietario puede usar el reconocimiento');
 const bid=state.bid;
 const btn=form.querySelector('button[type="submit"]');
 if(!form.elements.namedItem('consent')?.checked)throw Error('Acepta el aviso de análisis antes de continuar');
 let file=await prepareVisualMenuFile(form.elements.namedItem('file')?.files?.[0]);
 if(file.size>6*1024*1024)throw Error('El archivo supera 6 MB');
 const body=new FormData();
 body.append('file',file,file.name);body.append('consent','true');
 const root=document.getElementById('menu-import-preview');
 if(root)root.textContent='Analizando el documento… No cierres esta ventana.';
 menuImportPreview=null;
 if(btn){btn.disabled=true;btn.textContent='Analizando menú…'}
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),65000);
 try{
  const response=await fetch('/api/businesses/'+encodeURIComponent(bid)+'/products/visual-preview',{
   method:'POST',body,signal:ctrl.signal,cache:'no-store'});
  const data=await response.json().catch(()=>({}));
  if(!response.ok)throw Error(data.detail||'No fue posible reconocer el menú');
  if(state.modal!=='menu-import'||state.bid!==bid)return;
  showVisualMenuPreview(data);
 }finally{
  clearTimeout(timer);
  if(btn?.isConnected){btn.disabled=false;btn.textContent='✦ Analizar foto o PDF'}
 }
}
function addVisualMenuRow(){
 if(!menuImportPreview?.visual||menuImportPreview.bid!==state.bid)return;
 const holder=document.getElementById('kt-menu-visual-rows');if(!holder)return;
 const idx=holder.children.length;
 holder.insertAdjacentHTML('beforeend',visualMenuRowMarkup({
  line:idx+1,name:'',category:'General',price_cents:null,
  description:'',available:true,include:false,status:'review',message:'Completa los datos y marca Incluir'
 },idx));
 holder.lastElementChild?.querySelector('[data-ai-field="name"]')?.focus();
}

function productPhotoEditorMarkup(p){
 const photo=p?.photo||'';
 const source=p?.photo_source_url||'';
 const provenance=p?.photo_license&&source.startsWith('https://commons.wikimedia.org/')?'<small class="kt-product-photo-provenance">Foto automática · '+esc(p.photo_license)+' · <a href="'+esc(source)+'" target="_blank" rel="noopener noreferrer">Fuente</a></small>':'';
 return '<section class="kt-product-photo-upload"><div class="kt-product-photo-preview" data-kt-product-photo-preview>'+(photo?'<img src="'+esc(photo)+'" alt="Foto actual del producto" loading="lazy">':'<span>Sin foto</span>')+'</div><div class="kt-product-photo-controls"><label>Foto del producto<input class="field" type="file" name="photo_file" accept="image/png,image/jpeg,image/webp"></label><small>Opcional · JPG, PNG o WebP. Se ajusta automáticamente. Si no eliges otra, conserva la actual.</small>'+provenance+'</div></section>';
}
function updateProductPhotoPreview(file){
 const preview=$('[data-kt-product-photo-preview]');if(!preview)return;
 if(state.productPhotoPreviewUrl){URL.revokeObjectURL(state.productPhotoPreviewUrl);state.productPhotoPreviewUrl='';}
 preview.replaceChildren();
 const product=state.products.find(x=>x.id===state.editing);
 const source=file?(state.productPhotoPreviewUrl=URL.createObjectURL(file),state.productPhotoPreviewUrl):(product?.photo||'');
 if(source){
  const img=document.createElement('img');img.src=source;img.alt=file?'Vista previa de la nueva foto':'Foto actual del producto';img.loading='lazy';
  img.onerror=()=>{preview.replaceChildren();const empty=document.createElement('span');empty.textContent='Sin foto';preview.append(empty)};
  preview.append(img);
 }else{const empty=document.createElement('span');empty.textContent='Sin foto';preview.append(empty)}
}
function productEditor(p=null){
 state.editing=p?.id||null;
 const extras=(p?.extras||[]).map(x=>x.name+' | '+(x.price_cents/100).toFixed(2)).join('\n');
 const draft=loadProductDraft(state.editing);
 const val=(field,fallback)=>esc(draft&&draft[field]!==undefined?String(draft[field]):fallback);
 const available=draft?!!draft.available:p?.available!==false;
 modalForm(p?'Editar producto':'Agregar producto','Los precios se guardan en el servidor y se validan al crear cada pedido.',`<label>Nombre del producto<input class="field" name="name" required maxlength="100" value="${val('name',p?.name||'')}"></label><label>Categoría<input class="field" name="category" required maxlength="60" value="${val('category',p?.category||'Comidas')}"></label><label>Descripción<input class="field" name="description" maxlength="200" value="${val('description',p?.description||'')}"></label>${productPhotoEditorMarkup(p)}<label>Precio (MXN)<input class="field" name="price" type="number" min="0" max="100000" step="0.01" required value="${val('price',p?(p.price_cents/100).toFixed(2):'')}"></label><label>Extras (uno por línea: nombre | precio)<textarea class="field" name="extras" rows="4" maxlength="1500" placeholder="Queso extra | 12.00">${val('extras',extras)}</textarea></label><label class="extra-line"><input type="checkbox" name="available" ${available?'checked':''}> Disponible para clientes</label>`,p?'Guardar cambios':'Crear producto');
 state.modal='product';
 updateProductPhotoPreview(null);
 if(draft)notice('Recuperamos los datos que estabas escribiendo en el producto.');
}
async function staffEditor(){
 const bid=state.bid;
 const cfg=await api('/businesses/'+encodeURIComponent(bid)+'/role-layout');
 if(state.bid!==bid||state.page!=='staff')return;
 roleConfig=cfg;
 state.modal='staff-add';
 modalForm('Nuevo empleado','Elige el rol operativo y marca las secciones que podrá ver. Contraseña de 12 caracteres como mínimo.',
 `<label>Nombre completo<input class="field" name="name" required maxlength="100"></label><label>Correo para iniciar sesión<input class="field" type="email" name="email" required maxlength="254"></label><label>Rol<select class="field" name="role"><option value="cashier">Cajero · puede cobrar</option><option value="kitchen">Cocina · puede preparar</option><option value="waiter">Mesero · pedidos y servicio</option></select></label><label>Contraseña inicial<input class="field" type="password" name="password" minlength="12" required autocomplete="new-password"></label>`+'<label><input type="checkbox" name="inherit" checked> Usar permisos del rol</label>'+moduleCheckboxes(roleConfig.cashier?.modules||staffModuleDefaults.cashier),'Crear cuenta');
}
function staffPermissions(id){
 const employee=state.staff.find(x=>x.id===id);
 if(!employee||employee.role==='owner')return notice('No se pueden modificar los permisos del propietario.',true);
 state.editing=id;state.modal='staff-permissions';
 modalForm('Secciones de '+employee.display_name,'Selecciona los módulos visibles; las operaciones siguen protegidas por el rol.',
 '<label><input type="checkbox" name="inherit" '+(!employee.custom?'checked':'')+'> Usar permisos del rol</label>'+moduleCheckboxes(employee.modules||staffModuleDefaults[employee.role]||[]),'Guardar secciones');
}
function changePassword(){state.modal='change-password';modalForm('Cambiar mi contraseña','Tu nueva contraseña tendrá al menos 12 caracteres. Las demás sesiones de esta cuenta se cerrarán.',`<label>Contraseña actual<input type="password" name="current_password" class="field" required></label><label>Nueva contraseña<input type="password" name="new_password" class="field" minlength="12" required autocomplete="new-password"></label>`,'Actualizar contraseña')}
function staffReset(id){state.editing=id;state.modal='staff-reset';modalForm('Restablecer contraseña','El empleado deberá usar la nueva clave y sus sesiones anteriores se cerrarán.',`<label>Nueva contraseña<input type="password" class="field" name="new_password" minlength="12" required autocomplete="new-password"></label>`,'Cambiar contraseña')}
function shiftOpen(){state.modal='shift-open';modalForm('Abrir turno','Registra cuánto efectivo hay al empezar.',`<label>Efectivo inicial (MXN)<input class="field" type="number" name="opening" min="0" step="0.01" required placeholder="500.00"></label>`,'Abrir caja')}
function shiftClose(){state.modal='shift-close';modalForm('Cerrar turno','Cuenta el efectivo físico al terminar. Se compara con el esperado.',`<div class="cloud-alert">Efectivo esperado: <strong>${mxn(state.shift?.expected_cents||0)}</strong></div><label>Efectivo contado (MXN)<input class="field" type="number" name="counted" min="0" step="0.01" required placeholder="500.00"></label>`,'Cerrar turno')}
function platformNew(){state.modal='platform-new';modalForm('Registrar establecimiento','Crearás un dueño con su cuenta y negocio independiente. Puedes entregarle estas credenciales de forma privada.',`<label>Nombre del negocio<input class="field" name="business_name" required maxlength="100"></label><label>Identificador del QR (sin espacios)<input class="field" name="slug" pattern="[a-z0-9][a-z0-9-]{2,50}" required></label><label>Nombre del dueño<input class="field" name="name" minlength="2" required></label><label>Correo del dueño<input class="field" type="email" name="email" required></label><label>Contraseña del dueño<input class="field" type="password" name="password" minlength="12" required autocomplete="new-password"></label><label>Plantilla inicial<select class="field" name="template"><option value="blank">Menú vacío</option><option value="cafe">Cafetería</option><option value="tacos">Taquería</option></select></label>`,'Crear negocio')}
function businessPicker(){if(state.businesses.length===1)return notice('Solo tienes acceso a un negocio.');showModal(`<header><h3>Elegir establecimiento</h3><button class="icon-btn" data-op="close-modal">✕</button></header><div class="modal-body"><div class="cloud-card-list">${state.businesses.map(b=>`<button class="business-select" style="background:${b.id===state.bid?'#e4f2e7':'white'}" data-op="business-switch" data-id="${esc(b.id)}"><span class="biz-avatar">${uiIcon("store",21)}</span><span style="flex:1;text-align:left"><strong>${esc(b.name)}</strong><small>${esc(b.slug)}</small></span>${b.id===state.bid?'✓':''}</button>`).join('')}</div></div>`)}
async function saveForm(form){const f=Object.fromEntries(new FormData(form));const bid=encodeURIComponent(state.bid);let productPhotoSaved=false,productPhotoAuto=false,productPhotoAutoFailed=false;switch(state.modal){
 case 'product':{saveProductDraft(form);const photoFile=form.elements.photo_file?.files?.[0]||null;const previousPhoto=state.products.find(x=>x.id===state.editing)?.photo||'';const price=pesos(f.price);if(!Number.isInteger(price)||price<0)throw Error('Precio no válido');const extras=String(f.extras||'').split(/\r?\n/).map(x=>x.trim()).filter(Boolean).map(x=>{const [name,...rest]=x.split('|');const amount=pesos(rest.join('|').trim());if(!name?.trim()||!Number.isInteger(amount)||amount<0)throw Error('Extras: escribe nombre | precio');return {name:name.trim(),price_cents:amount}});const payload={name:f.name.trim(),category:f.category.trim(),description:f.description?.trim()||'',price_cents:price,available:!!f.available,extras};let productId=state.editing;if(productId)await api('/businesses/'+bid+'/products/'+encodeURIComponent(productId),'PUT',payload);else{const created=await api('/businesses/'+bid+'/products','POST',payload);productId=created.id;if(!productId)throw Error('El producto se creó, pero no recibimos su identificador.');state.editing=productId;const title=$('#overlay .cloud-modal header h3');if(title)title.textContent='Editar producto';const submit=form.querySelector('button[type=submit]');if(submit)submit.textContent='Guardar cambios';saveProductDraft(form);}if(photoFile){const prepared=await compressProductPhoto(photoFile);await uploadProductPhoto(bid,productId,prepared);productPhotoSaved=true;}else if(state.autoProductPhotosEnabled&&!previousPhoto){try{const result=await api('/businesses/'+bid+'/products/'+encodeURIComponent(productId)+'/auto-photo','POST');productPhotoAuto=!!result.found;productPhotoSaved=productPhotoAuto;productPhotoAutoFailed=!result.found;}catch{productPhotoAutoFailed=true;}}clearProductDraft();break;}
 case 'home-layout':{
  const cards=new FormData(form).getAll('cards');
  if(!cards.length)throw Error('Elige al menos una tarjeta');
  localStorage.setItem(homeScope(),JSON.stringify(cards));closeModal();render();return
 }
 case 'role-layout':{
  const values=new FormData(form);
  await api('/businesses/'+bid+'/role-layout/'+state.editing,'PUT',{modules:values.getAll('modules'),dock:values.getAll('dock').filter(Boolean)});
  await loadModules();roleConfig=null;break
 }
 case 'home-note':
  await api('/businesses/'+bid+'/overview/notes','POST',{body:f.body,shared:!!f.shared,pinned:!!f.pinned});
  closeModal();await loadHome(true);return;
 case 'staff-add':await api('/businesses/'+bid+'/staff','POST',{...f,modules:f.inherit?null:Array.from(form.querySelectorAll('input[name="modules"]:checked'),x=>x.value)});break;
 case 'staff-permissions':await api('/businesses/'+bid+'/staff/'+encodeURIComponent(state.editing)+'/modules','PUT',{inherit:!!f.inherit,modules:Array.from(form.querySelectorAll('input[name="modules"]:checked'),x=>x.value)});break;
 case 'staff-reset':await api('/businesses/'+bid+'/staff/'+encodeURIComponent(state.editing)+'/reset-password','POST',{new_password:f.new_password});break;
 case 'change-password':await api('/account/change-password','POST',f);break;
 case 'shift-open':{const amount=pesos(f.opening);if(!Number.isInteger(amount)||amount<0)throw Error('Monto no válido');await api('/businesses/'+bid+'/shift/open','POST',{opening_cents:amount});break;}
 case 'refund':{
  if(f.confirmed!=='yes')throw Error('Confirma la entrega de efectivo.');
  const response=await api('/businesses/'+bid+'/orders/'+encodeURIComponent(state.editing)+'/refund','POST',{reason:String(f.reason||'').trim()});
  notice('Devolución registrada: '+mxn(response.refund_cents));break;
 }
 case 'shift-close':{const amount=pesos(f.counted);if(!Number.isInteger(amount)||amount<0)throw Error('Monto no válido');const result=await api('/businesses/'+bid+'/shift/close','POST',{counted_cents:amount});notice('Corte realizado. Diferencia: '+mxn(result.difference_cents));break;}
 case 'platform-new':await api('/platform/businesses','POST',f);await authenticate();break;
 default:throw Error('Acción desconocida');
 }
 closeModal();await refresh(true);notice(productPhotoAuto?'Producto guardado y foto automática añadida':productPhotoAutoFailed?'Producto guardado, pero no se pudo agregar una foto automática':productPhotoSaved?'Producto y foto guardados correctamente':'Cambios guardados correctamente');}
async function staffActivate(id,activate){if(!can('owner','platform'))throw Error('No autorizado');await api('/businesses/'+encodeURIComponent(state.bid)+'/staff/'+encodeURIComponent(id)+(activate?'/reactivate':'/deactivate'),'POST');await loadModules();await refresh(true);notice(activate?'Empleado reactivado':'Empleado desactivado')}
async function platformToggle(id,active,subscription){if(!can('platform'))throw Error('No autorizado');await api('/platform/businesses/'+encodeURIComponent(id),'PUT',{active,subscription});await authenticate();notice('Negocio '+(active?'activado':'suspendido'))}
async function saveBrand(form){if(!can('owner','platform'))throw Error('No tienes permisos para editar el negocio');const data=Object.fromEntries(new FormData(form));await api('/businesses/'+encodeURIComponent(state.bid)+'/branding','PUT',{name:data.name,color:data.color});const b=business();b.name=data.name;b.color=data.color;render();notice('Cambios guardados')}
async function updateStatus(id,to,received){const body={status:to,expected_revision:state.orders.find(o=>o.id===id)?.revision};if(to==='paid'){if(!can('owner','cashier','platform'))throw Error('No puedes cobrar');if(!state.shift||state.shift.closed_at)throw Error('Abre la caja antes de cobrar.');if(!Number.isInteger(received)||received<0)throw Error('Escribe el importe recibido');body.received_cents=received;}
 await api('/businesses/'+encodeURIComponent(state.bid)+'/orders/'+encodeURIComponent(id)+'/status','POST',body);window.KiosTapSound?.emit(to==='paid'?'charge':to==='ready'?'ready':'',id+':'+to);await refresh(true);notice(to==='paid'?'Cobro confirmado · En cocina':to==='ready'?'Pedido listo':to==='delivered'?'Pedido entregado':'Estado actualizado');}
/* V54: after a crash between queueing in IndexedDB and mirroring localStorage,
 * the legacy cart may still show exactly the same unconfirmed offline order.
 * Refuse a second online POST until the owner reviews that original operation.
 * Only pending local entries are checked; a previously confirmed identical meal
 * remains valid as a new sale once the pending queue is cleared. */
async function guardOfflineDraftDuplicate(){
 if(state.role!=='owner'||!state.me?.user?.id||!state.bid||
    !window.KiosTapOfflineStore||!window.indexedDB)return;
 const ctx={userId:state.me.user.id,bid:state.bid};
 let rows;
 try{rows=await window.KiosTapOfflineStore.list(ctx)}
 catch(error){
  if(!window.confirm('No es posible consultar los pedidos offline guardados en este dispositivo. Si hubo una orden local sin sincronizar, podrías duplicarla. ¿Continuar con un pedido NUEVO después de revisar manualmente?'))
   throw Error('Pedido cancelado: primero revisa los pedidos offline de este dispositivo.');
  return;
 }
 const current=JSON.stringify([state.mode,state.mode==='here'?(state.tableId||null):null,
  state.customer||'',totalCart(),state.kitchenNote||'',
  state.cart.map(x=>[x.product_id,x.quantity,(x.extra_ids||[]).join('|'),x.note||''])]);
 const duplicate=rows.some(x=>!['confirmed','discarded'].includes(x.status)&&
  JSON.stringify([x.payload.mode,x.payload.table_id||null,x.payload.customer||'',
   x.payload.expected_total_cents,x.payload.kitchen_note||'',
   x.payload.lines.map(line=>[line.product_id,line.quantity,(line.extra_ids||[]).join('|'),line.note||''])])===current);
 if(duplicate)throw Error('Este carrito coincide con un pedido offline pendiente. Abre Pedidos offline y revisa su sincronización antes de volver a enviarlo.');
}
async function checkout(){
 if(!can('owner','platform','waiter'))throw Error('No tienes permiso para crear pedidos.');
 if(!state.cart.length)throw Error('Agrega productos');
 if(state.offline)throw Error('No hay conexión. Conservaremos el carrito.');
 if(state.pendingSubmission)throw Error('Primero verifica tu envío pendiente.');
 const startingBid=state.bid,startingUser=state.me?.user?.id;
 await guardOfflineDraftDuplicate();
 if(state.bid!==startingBid||state.me?.user?.id!==startingUser)throw Error('Cambió el negocio o el usuario mientras se verificaban los pedidos offline. Vuelve a revisar tu carrito.');
 if(!state.orderKey)state.orderKey=serial();
 const payload={client_key:state.orderKey,
  lines:state.cart.map(x=>({product_id:x.product_id,quantity:x.quantity,extra_ids:x.extra_ids,note:x.note})),
  customer:state.customer,kitchen_note:state.kitchenNote||'',mode:state.mode,expected_total_cents:totalCart(),table_id:state.mode==='here'?(state.tableId||null):null};
 state.pendingSubmission={client_key:state.orderKey,payload,createdAt:new Date().toISOString()};
 draftSave();render();
 if(!state.draftPersisted){state.pendingSubmission=null;state.orderKey=null;render();throw Error('No se pudo guardar la clave del envío. Libera espacio o usa otro dispositivo antes de enviar.');}
 let confirmedOrder;
 try{
  const r=await api('/businesses/'+encodeURIComponent(state.bid)+'/orders','POST',payload);
  if(!r.order?.id)throw Error('El servidor no confirmó un identificador de pedido.');
  confirmedOrder=r.order;
 }catch(e){
  if([400,422].includes(e.httpStatus)){
    // Rechazo confirmado: el servidor no creó el pedido. Permitir corregir borrador.
    state.pendingSubmission=null;state.orderKey=null;
    draftSave();render();throw Error('Pedido rechazado por el servidor. Corrige el carrito: '+errText(e));
  }
  draftSave();render();notice('Envío incierto. Comprueba el pedido antes de intentarlo de nuevo.',true);throw e;
 }
 completeCheckout(confirmedOrder);
 await refreshAfterConfirmedOrder();
}
async function retryPending(){
 if(!state.pendingSubmission)return;
 if(await reconcilePending()){await refreshAfterConfirmedOrder();return;}
 const payload=state.pendingSubmission.payload;
 let confirmedOrder;
 try{
  const r=await api('/businesses/'+encodeURIComponent(state.bid)+'/orders','POST',payload);
  if(!r.order?.id)throw Error('El servidor no confirmó un identificador de pedido.');
  confirmedOrder=r.order;
 }catch(e){
  if([400,422].includes(e.httpStatus)){state.pendingSubmission=null;state.orderKey=null;draftSave();render();}
  throw e;
 }
 completeCheckout(confirmedOrder);
 await refreshAfterConfirmedOrder();
}
async function exportExcel(){if(!can('owner','platform'))throw Error('No tienes permiso para exportar');const bid=encodeURIComponent(state.bid);const res=await fetch('/api/businesses/'+bid+'/reports.xlsx',{headers:{Authorization:'Bearer '+state.token}});if(!res.ok)throw Error('No se pudo descargar el reporte');if(navigator.userAgent.includes('KiosTapAndroid')){location.assign('/api/businesses/'+bid+'/reports.xlsx');return;}const blob=await res.blob();const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='Mesa_Lista_Reporte.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);}
function setMenuOpen(open){
 // Same disclosure across desktop and mobile; no expensive full render.
 const drawer=document.querySelector('#kt-business-sidebar');
 const veil=document.querySelector('#app .backdrop');
 const toggle=document.querySelector('#app .mobile-toggle');
 const restoreFocus=!open&&!!drawer?.contains(document.activeElement);
 if(SIMPLE_MODE&&window.matchMedia('(min-width:1024px)').matches)return;
 state.mobile=!!open;
 document.body.classList.toggle('kt-drawer-visible',state.mobile);
 const dock=document.querySelector('#app .mobile-bottom');
 dock?.classList.toggle('is-drawer-open',state.mobile);
 dock?.setAttribute('aria-hidden',String(state.mobile));
 if(dock)dock.inert=state.mobile;
 drawer?.classList.toggle('open',state.mobile);
 drawer?.setAttribute('aria-hidden',String(!state.mobile));
 if(drawer)drawer.inert=!state.mobile;
 veil?.classList.toggle('show',state.mobile);
 toggle?.setAttribute('aria-expanded',String(state.mobile));
 toggle?.setAttribute('aria-label',state.mobile?'Cerrar menú':'Abrir menú');
 if(state.mobile)drawer?.querySelector('.kt-drawer-close,.nav-item')?.focus({preventScroll:true});
 else if(restoreFocus)(document.querySelector('#app .mobile-bottom [data-op="operator-more"]')||toggle)?.focus({preventScroll:true});
}

/* V65: swipe from 32-96px inwards to avoid Safari native back gesture.
   Swipe left inside the open drawer to close. Do not hijack scrolling/forms/cart. */
let drawerTouch=null;
document.addEventListener('touchstart',e=>{
 if(!SIMPLE_MODE||!state.token||window.matchMedia('(min-width:1024px)').matches||
    state.cartOpen||state.modal||e.touches.length!==1){drawerTouch=null;return;}
 const target=e.target,touch=e.touches[0];
 if(target.closest('input,textarea,select,[contenteditable="true"],#overlay,.kt-mobile-cart-portal-v25')){drawerTouch=null;return;}
 if(!state.mobile){
  if(touch.clientX<32||touch.clientX>96){drawerTouch=null;return;}
 }else if(!target.closest('#kt-business-sidebar')){drawerTouch=null;return;}
 drawerTouch={x:touch.clientX,y:touch.clientY,t:Date.now(),open:state.mobile};
},{passive:true,capture:true});
document.addEventListener('touchend',e=>{
 if(!drawerTouch)return;
 const start=drawerTouch;drawerTouch=null;
 if(!SIMPLE_MODE||!state.token||e.changedTouches.length!==1||
    state.modal||state.cartOpen||Date.now()-start.t>850)return;
 const dx=e.changedTouches[0].clientX-start.x;
 const dy=e.changedTouches[0].clientY-start.y;
 if(Math.abs(dx)<85||Math.abs(dx)<Math.abs(dy)*1.55)return;
 if(!start.open&&dx>0)setMenuOpen(true);
 else if(start.open&&dx<0)setMenuOpen(false);
},{passive:true,capture:true});
document.addEventListener('touchcancel',()=>{drawerTouch=null},{passive:true});

document.addEventListener('change',async event=>{
 if(event.target?.id!=='kt-finance-date')return;
 const date=event.target.value;
 if(!/^\d{4}-\d{2}-\d{2}$/.test(date))return;
 state.financeDate=date;
 try{await loadFinance();if(state.page==='finance')render()}catch(e){notice(errText(e),true)}
});

document.addEventListener('submit',async event=>{
 const form=event.target;if(!['kt-finance-entry','kt-finance-settings'].includes(form?.id))return;
 event.preventDefault();const submit=form.querySelector('[type=submit]');if(submit.disabled)return;
 submit.disabled=true;let recorded=false;
 try{
  const bid=encodeURIComponent(state.bid);
  if(form.id==='kt-finance-settings'){
    await api('/businesses/'+bid+'/finance/settings','PUT',{payment_mode:form.elements.payment_mode.value});
  }else{
    if(state.financeSummary?.date!==state.financeSummary?.current_date)throw Error('Selecciona el día actual para registrar un movimiento');
    if(!state.shift||state.shift.closed_at)throw Error('Abre un turno antes de registrar');
    const amount=Number(form.elements.amount.value);
    if(!Number.isFinite(amount)||amount<=0||!Number.isSafeInteger(Math.round(amount*100)))throw Error('Importe inválido');
    const key='kt-finance-pending-'+state.bid;
    let pending=JSON.parse(sessionStorage.getItem(key)||'null');
    const payload={amount_cents:Math.round(amount*100),concept:form.elements.concept.value,
      method:form.elements.method.value,shift_id:state.shift.id};
    const kind=form.elements.kind.value;
    if(pending&&(JSON.stringify({...pending.payload,client_key:undefined})!==JSON.stringify(payload)||pending.kind!==kind)){
      throw Error('Hay una operación anterior sin verificar. Usa Comprobar movimiento antes de cambiar los datos.');
    }
    if(!pending){pending={kind,payload:{...payload,client_key:serial()}};sessionStorage.setItem(key,JSON.stringify(pending));}
    await api('/businesses/'+bid+'/finance/'+kind,'POST',pending.payload);
    recorded=true;
    sessionStorage.removeItem(key);
  }
  notice(recorded?'Movimiento registrado en el servidor':'Preferencia de pago guardada');
  if(recorded&&state.modal==='quick-finance')closeModal();
  try{await refresh(false);await loadFinance();render()}
  catch(e){notice('El registro se guardó, pero el resumen no se actualizó: '+errText(e),true);submit.disabled=false}
 }catch(e){notice(errText(e)+' · Verifica antes de volver a registrar.',true);submit.disabled=false;if(form.id==='kt-finance-entry')render()}
},true);

document.addEventListener('keydown',event=>{
 if(event.key==='Escape'&&state.mobile&&!document.querySelector('#overlay [role="dialog"]')){
  event.preventDefault();setMenuOpen(false);
 }
});
async function handler(node){const op=node.dataset.op,id=node.dataset.id;
 if(op.startsWith('kh-'))return homeAction(node,op,id);
 if(op==='quick-finance'){
  if(!can('owner','platform')||!allowedPages().includes('finance'))throw Error('No tienes permiso para registrar movimientos financieros.');
  const bid=state.bid;
  if(state.page!=='services')return;
  const summary=await api('/businesses/'+encodeURIComponent(bid)+'/finance/summary');
  if(state.bid!==bid||state.page!=='services'||state.modal)return;
  state.financeDate='';state.financeSummary=summary;
  quickFinanceModal(node.dataset.kind==='expense'?'expense':'sale');
  return;
 }
 if(op==='finance-export'){downloadFinanceCsv();return;}
 if(op==='finance-refresh'){await loadFinance();render();return;}
 if(op==='finance-range'){const days=Number(node.dataset.days);if(![7,30,90].includes(days)||days===state.financeTrendDays)return;state.financeTrendDays=days;await loadFinance();render();return;}
 if(op==='finance-verify'){
   const key='kt-finance-pending-'+state.bid;
   let pending;try{pending=JSON.parse(sessionStorage.getItem(key)||'null')}catch{}
   if(!pending?.payload?.client_key){notice('No hay movimientos pendientes de comprobación');return;}
   const result=await api('/businesses/'+encodeURIComponent(state.bid)+'/finance/entry/by-client-key/'+encodeURIComponent(pending.payload.client_key));
   if(result.found){
     sessionStorage.removeItem(key);
     notice('Movimiento confirmado en el servidor. No se duplicó.');
     await loadFinance();render();
   }else if(window.confirm('El servidor no encontró este movimiento. ¿Descartar el intento anterior? Si continuas, podrás crear uno nuevo.')){
     sessionStorage.removeItem(key);notice('Intento descartado tras comprobación.');render();
   }else notice('Se conservó el intento. Puedes reintentarlo con los mismos datos.');
   return;
 }
 if(op==='close-modal'||op==='dismiss'){closeModal();return}
 if(op==='auth-toggle'){state.registration=!state.registration;displayAuth();return}
 if(op==='auth-password-toggle'){
  const input=document.querySelector('#login-form input[name="password"]');
  if(input){const visible=input.type==='password';input.type=visible?'text':'password';node.setAttribute('aria-pressed',String(visible));node.setAttribute('aria-label',visible?'Ocultar contraseña':'Mostrar contraseña');node.title=visible?'Ocultar contraseña':'Mostrar contraseña';}
  return;
 }
 if(op==='auth-guest'){location.assign('/explorar');return}
 if(op==='offline-status'){await showOfflineDeviceStatus();return;}
 if(op==='offline-review'){await showOfflineOutbox();return;}
 if(op==='offline-sync'){await syncOfflineOrder(id);return;}
 if(op==='offline-discard'){await discardOfflineOrder(id);return;}
 if(op==='offline-prepare'){
 if(offlineAutoJob)await offlineAutoJob;
 const status=await prepareOfflineDevice();
 render();
 if(status.pendingActivation)notice('Catálogo y archivos guardados ('+status.products+' productos). Para activar la nueva versión de Safari: cierra KiosTap, vuelve a abrirla CON internet y comprueba que Inicio diga "Dispositivo preparado". No actives modo avión hasta verlo.',true);
 else notice('Modo offline LISTO en esta instalación · '+status.products+' productos. Acceso válido hasta '+status.validUntil.toLocaleString('es-MX')+'. Abre Pedidos locales y prueba modo avión.');
 return;
}
if(op==='offline-open'){window.location.assign('/sin-conexion');return;}
 if(op==='cart-reprice'){
 ensureNoPending();await refresh(true);
 const updated=state.cart.map(line=>{const p=state.products.find(p=>p.id===line.product_id&&p.available);if(!p)throw Error('Retira del carrito los productos no disponibles.');const extras=(line.extra_ids||[]).map(id=>{const e=(p.extras||[]).find(e=>e.id===id);if(!e)throw Error('Retira los artículos cuyos extras ya no están disponibles.');return e});return {...line,name:p.name,extras:extras.map(e=>({name:e.name,price_cents:e.price_cents})),subtotal:(p.price_cents+extras.reduce((sum,e)=>sum+e.price_cents,0))*line.quantity}});
 state.cart=updated;state.orderKey=null;draftSave();render();notice('Precios actualizados. Revisa el total antes de enviar.');return;
 }
 if(op==='run-new'||op==='run-back'){
  if(state.page!=='services'||state.locked)return;
  state.homeDraft=op==='run-new';state.search='';state.orderCategory='';state.cartOpen=false;
  render();window.scrollTo(0,0);return
 }
 if(op==='simple-filter'&&SIMPLE_MODE){
  const filter=node.dataset.filter;
  if(!['all','unpaid','preparing','ready'].includes(filter))return;
  state.simpleFilter=filter==="all"||state.simpleFilter===filter?null:filter;
  render();
  if(state.simpleFilter)document.getElementById('kt33-live-list')?.scrollIntoView({block:'nearest'});
  return;
 }
 if(op==='order-category'){state.orderCategory=node.dataset.category||'';refreshOrderCatalog();return}
 if(op==='cart-toggle'||op==='cart-close'){
  updateCartVisibility(op==='cart-toggle'?!state.cartOpen:false);
  return;
 }
 if(op==='quick-add'){
  ensureNoPending();const p=state.products.find(x=>x.id===id);
  if(!p||!p.available)throw Error('Producto agotado');
  const matching=state.cart.find(l=>l.product_id===id&&!(l.extra_ids||[]).length&&!l.note);
  if(matching){if(matching.quantity>=99)throw Error('Máximo 99 unidades por producto.');matching.quantity++;matching.subtotal+=p.price_cents;}
  else state.cart.push({product_id:p.id,name:p.name,quantity:1,extra_ids:[],extras:[],note:'',subtotal:p.price_cents});
  state.orderKey=null;draftSave();refreshCartUI();window.KiosTapSound?.emit('cart');return;
 }
 if(op==='cart-qty'){
  ensureNoPending();const line=state.cart[Number(node.dataset.index)],delta=Number(node.dataset.delta);
  if(!line||![1,-1].includes(delta))throw Error('Artículo no disponible.');
  const next=line.quantity+delta;if(next<1||next>99)return;
  const unit=line.subtotal/line.quantity;if(!Number.isInteger(unit))throw Error('Actualiza los precios del carrito.');
  line.quantity=next;line.subtotal=unit*next;state.orderKey=null;draftSave();refreshCartUI();return;
 }
 if(op==='remove-hero'){await removeBusinessHero();return}
 if(op==='set-theme'&&SIMPLE_MODE){const theme=node.dataset.theme;if(!['light','dark'].includes(theme))return;if(window.KiosTapTheme)window.KiosTapTheme.set(theme);else{try{localStorage.setItem('kiostap-operator-theme',theme)}catch{}}if(state.modal==='operator-more')closeModal();render();return}
  if(op==='set-effects'&&SIMPLE_MODE){const quality=node.dataset.quality;if(!['light','full'].includes(quality))return;document.documentElement.dataset.glassQuality=quality;try{localStorage.setItem('kt_prismatic_quality_operator_v62',quality)}catch{}render();return}
  if(op==='operator-more'&&SIMPLE_MODE){if(state.mobile)setMenuOpen(false);operatorMoreSheet();return}
  if(op==='logout'){if(state.modal==='operator-more')closeModal();await logout();return}
 if(op==='toggle-live'){operatorLive.toggle();return}
 if(op==='enable-alerts'){await activateAlerts();return}
 if(op==='nav'){if(state.page==='overview'&&node.dataset.page==='services')state.simpleFilter=node.dataset.filter||null;if(state.modal==='operator-more')closeModal();await navigate(node.dataset.page);return}
 if(op==='operator-back'&&SIMPLE_MODE){await operatorBack();return}
 if(op==='license-refresh'){
   if(!can('owner','platform'))throw Error('Solo el propietario puede consultar la licencia');
   await loadModules();render();notice('Licencia sincronizada con el servidor');return;
  }
  if(op==='license-open'){
  if(!can('owner','platform'))throw Error('Solo el propietario puede gestionar licencias');
  if(!allowedPages().includes('settings'))throw Error('Tu cuenta no puede abrir la configuración');
  if(state.page!=='settings'){state.page='settings';state.mobile=false;render()}
  const panel=document.getElementById('kt-license-section');
  if(panel){panel.open=true;panel.scrollIntoView({block:'start',behavior:'smooth'});requestAnimationFrame(()=>panel.querySelector('#module-license-code')?.focus({preventScroll:true}))}
  return;
 }
 if(op==='show-menu'||op==='hide-menu'){
   if(state.modal==='operator-more')closeModal();
   setMenuOpen(op==='show-menu'?!state.mobile:false);
   return;
 }
 if(op==='business-picker'){if(state.modal==='operator-more')closeModal();businessPicker();return}
 if(op==='business-switch'){closeModal();await setBusiness(id);return}
 if(op==='refresh'){await refresh(true);notice('Datos actualizados');return}
 if(op==='flowpass-open'){if(!state.modules?.flowpass?.enabled)throw Error('Primero activa tu licencia de FlowPass');window.location.href='/flowpass-panel?business='+encodeURIComponent(state.bid);return}
 if(op==='open-orders'){if(!state.modules?.orders?.enabled)throw Error('Pedidos no está habilitado para este negocio');const first=['dashboard','orders','catalog','cashier','kitchen','history','products','settings'].find(k=>allowedPages().includes(k));if(!first)throw Error('El propietario todavía no te ha asignado secciones de KiosTap.');await navigate(first);return}
 if(op==='guest'){window.open('/pedido/'+encodeURIComponent(business().slug),'_blank','noopener');return}
 if(op==='expand'){state.expanded=state.expanded===id?'':id;state.quantity=1;state.extraIds.clear();state.note='';render();return}
 if(op==='qty-up'){state.quantity=Math.min(99,state.quantity+1);render();return}
 if(op==='qty-down'){state.quantity=Math.max(1,state.quantity-1);render();return}
 if(op==='cart-add'){ensureNoPending();const p=state.products.find(x=>x.id===id);if(!p||!p.available)throw Error('Producto agotado');const extra=(p.extras||[]).filter(x=>state.extraIds.has(x.id));const line={product_id:id,name:p.name,quantity:state.quantity,extra_ids:extra.map(x=>x.id),extras:extra.map(x=>({name:x.name,price_cents:x.price_cents})),note:state.note,subtotal:(p.price_cents+extra.reduce((s,x)=>s+x.price_cents,0))*state.quantity};state.cart.push(line);state.orderKey=null;state.expanded='';draftSave();render();notice('Producto añadido');window.KiosTapSound?.emit('cart');return}
 if(op==='remove'){ensureNoPending();state.cart.splice(Number(node.dataset.index),1);state.orderKey=null;draftSave();refreshCartUI();return}
 if(op==='mode'){ensureNoPending();state.mode=node.dataset.mode;if(state.mode==='takeout')state.tableId='';draftSave();render();return}
 if(op==='pending-check'){if(await reconcilePending())await refreshAfterConfirmedOrder();else notice('No consta en el servidor. Puedes reintentar usando la misma clave.');return}
 if(op==='pending-retry'){await retryPending();return}
 if(op==='checkout'){await checkout();return}
 if(op==='open-shift'){shiftOpen();return}
 if(op==='close-shift'){shiftClose();return}
 if(op==='refund'){openRefund(id);return}
 if(op==='paid'){const val=document.querySelector('[data-cash-input="'+CSS.escape(id)+'"]')?.value;const received=pesos(val);await updateStatus(id,'paid',received);return}
 if(op==='status'){await updateStatus(id,node.dataset.status);return}
 if(op==='menu-import-open'){openMenuImporter();return}
 if(op==='menu-import-template'){downloadMenuImportTemplate();return}
 if(op==='menu-visual-add'){addVisualMenuRow();return}
 if(op==='menu-visual-mark-reviewed'){markReviewedMenuRows();return}
 if(op==='menu-import-commit'){await commitMenuImport();return}
 if(op==='history-page'){const page=Number(node.dataset.page);if(!Number.isInteger(page)||page<0)return;state.historyPageIndex=page;render();return;}
 if(op==='product-layout'){const layout=node.dataset.layout;if(!['list','grid2','grid3','grid4'].includes(layout))return;state.productLayout=layout;render();return;}
 if(op==='new-product'){productEditor();return}
 if(op==='auto-photo-toggle'){await toggleAutoProductPhotos();return}
 if(op==='auto-photo-fill'){await autoFillMissingProductPhotos();return}
 if(op==='edit-product'){productEditor(state.products.find(x=>x.id===id));return}
 if(op==='availability'){const p=state.products.find(x=>x.id===id);if(!p||!can('owner','platform'))throw Error('No autorizado');await api('/businesses/'+encodeURIComponent(state.bid)+'/products/'+encodeURIComponent(id),'PUT',{name:p.name,category:p.category,description:p.description,price_cents:p.price_cents,available:!p.available,extras:p.extras||[]});await refresh(true);return}
 if(op==='staff-tab-active'){state.showArchivedStaff=false;render();return}
 if(op==='staff-tab-archived'){state.showArchivedStaff=true;render();return}
 if(op==='staff-archive'){
  if(!confirm('¿Retirar esta cuenta del negocio? Perderá acceso, se liberarán sus lugares, pero se conservarán ventas y auditoría.'))return;
  await api('/businesses/'+encodeURIComponent(state.bid)+'/staff/'+encodeURIComponent(id)+'/archive','POST');
  await loadModules();await refresh(true);notice('Cuenta retirada. Conservamos su historial.');return;
 }
 if(op==='staff-restore'){
  await api('/businesses/'+encodeURIComponent(state.bid)+'/staff/'+encodeURIComponent(id)+'/restore','POST');
  state.showArchivedStaff=false;await refresh(true);notice('Cuenta restaurada como inactiva. Puedes activarla cuando tengas cupo.');return;
 }
 if(op==='kiosk-seat-enable'||op==='kiosk-seat-disable'){
  await api('/businesses/'+encodeURIComponent(state.bid)+'/kiosk-seats/'+encodeURIComponent(id)+'/'+(op==='kiosk-seat-enable'?'enable':'disable'),'POST');
  await loadModules();await refresh(true);notice(op==='kiosk-seat-enable'?'Acceso KiosTap habilitado':'Acceso KiosTap retirado');return;
 }
 if(op==='staff-add'){await staffEditor();return}
 if(op==='staff-permissions'){staffPermissions(id);return}
 if(op==='staff-reset'){staffReset(id);return}
 if(op==='staff-active'){await staffActivate(id,node.dataset.active==='1');return}
 if(op==='change-password'){changePassword();return}
 if(op==='backup-now'){
  if(!can('platform'))throw Error('Solo el administrador general puede crear respaldos.');
  notice('Se está creando un respaldo verificable…');
  const result=await api('/platform/backups/run','POST',{});
  state.backupStatus={status:result.status,created_at:result.created_at,mirror:result.mirror};
  render();notice('Copia verificada correctamente.');return;
 }
 if(op==='messages-refresh'){state.messages=(await api('/businesses/'+encodeURIComponent(state.bid)+'/messages')).messages||[];state.messagesUnread=0;render();return}
 if(op==='business-message-send'){
  const form=document.getElementById('kt-business-message-form'),body=form?.elements.body?.value?.trim();
  if(!body)throw Error('Escribe un mensaje antes de enviarlo.');
  await api('/businesses/'+encodeURIComponent(state.bid)+'/messages','POST',{body});
  state.messages=(await api('/businesses/'+encodeURIComponent(state.bid)+'/messages')).messages||[];state.messagesUnread=0;render();notice('Mensaje enviado a KiosTap.');return
 }
 if(op==='platform-message-send'){
  const form=document.getElementById('kt-admin-message-form'),body=form?.elements.body?.value?.trim(),business_id=form?.elements.business_id?.value||null;
  if(!body)throw Error('Escribe un mensaje antes de enviarlo.');
  const result=await api('/platform/messages','POST',{business_id,body});
  state.platformMessages=(await api('/platform/messages')).messages||[];render();notice('Mensaje enviado a '+result.sent_to+' negocio(s).');return
 }
 if(op==='platform-nfc-refresh'){state.platformNfcOrders=(await api('/platform/nfc-orders')).orders||[];render();notice('Solicitudes NFC actualizadas.');return}
 if(op==='nfc-order-status'){await api('/platform/nfc-orders/'+encodeURIComponent(id),'PUT',{status:node.dataset.status,carrier:'',tracking_number:'',note:''});state.platformNfcOrders=(await api('/platform/nfc-orders')).orders||[];render();notice('Estado de la solicitud actualizado.');return}
 if(op==='nfc-order-ship'){const carrier=window.prompt('Paquetería o empresa de envío:');if(carrier===null)return;const tracking=window.prompt('Número de guía:');if(tracking===null)return;if(!tracking.trim())throw Error('El número de guía es obligatorio.');await api('/platform/nfc-orders/'+encodeURIComponent(id),'PUT',{status:'shipped',carrier:carrier.trim(),tracking_number:tracking.trim(),note:''});state.platformNfcOrders=(await api('/platform/nfc-orders')).orders||[];render();notice('Envío registrado.');return}
 if(op==='platform-new'){platformNew();return}
 if(op==='platform-toggle'){await platformToggle(id,node.dataset.active==='1',node.dataset.subscription);return}
 if(op==='export'){await exportExcel();return}
}
/* Local UI interactions must stay responsive even while a different request
   is pending. Server mutations and checkout remain serialized. */
const instantOps=new Set([
 'nav','operator-back','operator-more','set-theme','set-effects','show-menu','hide-menu','close-modal','dismiss','business-picker',
 'run-new','run-back', 'order-category','simple-filter','cart-toggle','cart-close','expand','qty-up','qty-down',
 'auth-toggle','auth-password-toggle','auth-guest','guest','flowpass-open','open-orders','license-open',
 'staff-tab-active','staff-tab-archived','new-product','edit-product','menu-import-open','menu-import-template','menu-visual-add','menu-visual-mark-reviewed',
 'staff-add','staff-permissions','staff-reset','change-password',
 'open-shift','close-shift','refund','platform-new'
]);
document.addEventListener('click',async e=>{
 const node=e.target.closest('[data-op]');if(!node)return;
 if(node.dataset.op==='dismiss'&&node!==e.target)return;
 e.preventDefault();
 if(node.disabled)return;
 const instant=instantOps.has(node.dataset.op);
 if(state.locked&&!instant){notice('Finalizando una operación anterior. No repitas un cobro mientras se procesa.',true);return;}
 if(!instant){state.locked=true;node.setAttribute('aria-busy','true');}
 try{await handler(node)}catch(error){notice(errText(error),true)}
 finally{
  if(!instant){state.locked=false;if(node.isConnected)node.removeAttribute('aria-busy');}
 }
});
document.addEventListener('change',e=>{const input=e.target;
 if(input.id==='kh-period'){homePeriod=Number(input.value);loadHome(true);return}
 if(input.name==='modules'){
  if(input.form?.elements.inherit)input.form.elements.inherit.checked=false;
  const check=k=>input.form?.querySelector('input[name="modules"][value="'+k+'"]');
  if(input.checked&&['home_sales','home_notes'].includes(input.value)&&check('overview'))check('overview').checked=true;
  if(!input.checked&&input.value==='overview')for(const k of ['home_sales','home_notes'])if(check(k))check(k).checked=false;
 }

 if(state.modal==='product'&&input.matches('#cloud-form input[name="photo_file"]')){updateProductPhotoPreview(input.files?.[0]||null);saveProductDraft(input.closest('#cloud-form'));return;}
 if(input.matches('#kt-menu-visual-rows [data-ai-field="include"]'))updateVisualMenuSelectionCount();
 if(state.modal==='menu-import'&&input.matches('#menu-free-ocr-form input[name="file"],#menu-visual-form input[name="file"]')){
  menuImportPreview=null;const preview=document.getElementById('menu-import-preview');
  if(preview)preview.textContent='';
  if(menuOCRAbortController){menuOCRAbortController.abort();menuOCRAbortController=null;}
 }
 if(state.modal==='menu-import'&&input.matches('#menu-import-form input[name="file"]')&&input.files?.length){const pasted=document.querySelector('#menu-import-form textarea[name="text"]');if(pasted)pasted.value='';menuImportPreview=null;const preview=document.getElementById('menu-import-preview');if(preview)preview.textContent='';return;}if(state.modal==='product'&&input.closest('#cloud-form'))saveProductDraft(input.closest('#cloud-form'));
 if(input.name==='role'&&state.modal==='staff-add'){
  const defaults=new Set(roleConfig?.[input.value]?.modules||staffModuleDefaults[input.value]||[]);
  document.querySelectorAll('.kt-staff-module-list input[name="modules"]').forEach(el=>{el.checked=defaults.has(el.value)});
  return;
 }
 if(input.id==='order-table'){ensureNoPending();state.tableId=input.value;state.orderKey=null;draftSave();return;}if(input.hasAttribute('data-extra')){if(input.checked)state.extraIds.add(input.dataset.extra);else state.extraIds.delete(input.dataset.extra);state.note=$('#cloud-note')?.value||'';render();return}});
document.addEventListener('input',e=>{const input=e.target;if(state.modal==='menu-import'&&input.matches('#menu-import-form textarea[name="text"]')){const upload=document.querySelector('#menu-import-form input[name="file"]');if(upload&&input.value.trim())upload.value='';menuImportPreview=null;const preview=document.getElementById('menu-import-preview');if(preview)preview.textContent='';return;}if(state.modal==='product'&&input.closest('#cloud-form'))saveProductDraft(input.closest('#cloud-form'));if(input.id==='cloud-note'){state.note=input.value;return}if(input.id==='order-customer'){if(state.pendingSubmission)return;state.customer=input.value.slice(0,70);state.orderKey=null;draftSave();return}if(input.id==='order-kitchen-note'){if(state.pendingSubmission)return;state.kitchenNote=input.value.slice(0,500);state.orderKey=null;draftSave();return}if(input.id==='product-search'){state.search=input.value;refreshOrderCatalog();return}if(input.id==='order-search'){state.search=input.value;state.historyPageIndex=0;const start=input.selectionStart;render();const n=$('#'+input.id);n?.focus();try{n?.setSelectionRange(start,start)}catch{}return}if(input.matches('[data-cash-input]')){const o=state.orders.find(x=>x.id===input.dataset.cashInput);const label=$('#change-'+CSS.escape(input.dataset.cashInput));if(o&&label){const paid=pesos(input.value);label.textContent=Number.isFinite(paid)?'Cambio: '+mxn(Math.max(0,paid-o.total_cents)):'Importe no válido';}}});
function updateNfcLivePreview(target){
 const form=target?.closest?.('#nfc-card-form');if(!form)return;
 const preview=form.querySelector('[data-nfc-preview="1"]');
 if(target.name==='card_finish'){const back=form.querySelector('[data-nfc-face=back]');[preview,back].forEach(face=>{face?.classList.remove('kt-nfc-verde','kt-nfc-negro','kt-nfc-crema','kt-nfc-prisma');face?.classList.add('kt-nfc-'+target.value);});return;}
 if(target.name==='card_title'||target.name==='card_subtitle'){const el=preview?.querySelector(target.name==='card_title'?'[data-preview-title]':'[data-preview-subtitle]');if(el)el.textContent=target.value;return;}if(target.name==='back_title'||target.name==='back_subtitle'){const el=form.querySelector(target.name==='back_title'?'[data-preview-back-title]':'[data-preview-back-subtitle]');if(el)el.textContent=target.value;}
}document.addEventListener('change',e=>{const input=e.target;
if(!(input instanceof Element)||!input.matches('#nfc-card-form input[type="file"][name="card_image"]')){updateNfcLivePreview(input);return;}const m=input.name.match(/^card_image$/);if(!m||!input.files?.[0])return;const file=input.files[0];if(!/^image\/(png|jpeg|webp)$/.test(file.type)||file.size>1048576){notice('Elige una imagen PNG, JPG o WebP de máximo 1 MB.',true);input.value='';return;}const editor=input.closest('.kt-nfc-ref-card')||input.closest('.kt-nfc-card-editor')||document.querySelector('#nfc-card-form .kt-nfc-ref-card'),preview=editor?.querySelector('[data-card-canvas="1"]');if(!preview)return;const reader=new FileReader();reader.onload=()=>{let img=preview.querySelector('[data-nfc-element="image"]');if(!img){img=document.createElement('img');img.className='kt-nfc-user-image kt-nfc-moveable';img.dataset.nfcElement='image';img.style.cssText='left:58%;top:7%;width:28%';preview.appendChild(img);}img.src=String(reader.result);const uploadName=(input.closest('.kt-nfc-inspector-extra')||input.closest('.kt-nfc-card-inputs'))?.querySelector('[data-nfc-upload-name]');if(uploadName)uploadName.textContent=file.name+' · imagen cargada';const zone=input.closest('[data-nfc-drop]');zone?.classList.remove('is-dragover');const box=input.closest('.kt-nfc-inspector-extra')||input.closest('.kt-nfc-card-inputs')||input.closest('#nfc-card-form');if(!box.querySelector('[data-remove-image]')){const b=document.createElement('button');b.type='button';b.className='kt-nfc-image-remove';b.dataset.removeImage='1';b.textContent='Quitar imagen';box.appendChild(b);}};reader.readAsDataURL(file);},true);
document.addEventListener('input',e=>updateNfcLivePreview(e.target),true);
document.addEventListener('click',e=>{const b=e.target instanceof Element?e.target.closest('[data-remove-image]'):null;if(!b)return;const form=b.closest('#nfc-card-form'),editor=form?.querySelector('.kt-nfc-ref-card');if(editor)editor.querySelector('[data-nfc-element="image"]')?.remove();const file=form?.querySelector('input[type="file"]');if(file)file.value='';b.remove();},true);
let nfcUndoStack=[],nfcRedoStack=[],nfcLastSnapshot='';function nfcSnapshot(){const f=document.querySelector('#nfc-card-form'),p=f?.querySelector('[data-card-canvas]');if(!f||!p)return null;return JSON.stringify({html:p.innerHTML,className:p.className,title:f.elements.card_title?.value||'',subtitle:f.elements.card_subtitle?.value||'',backTitle:f.elements.back_title?.value||'',backSubtitle:f.elements.back_subtitle?.value||'',finish:f.elements.card_finish?.value||'verde'});}function nfcPushHistory(){const s=nfcSnapshot();if(!s||s===nfcLastSnapshot)return;nfcUndoStack.push(s);if(nfcUndoStack.length>40)nfcUndoStack.shift();nfcRedoStack=[];nfcLastSnapshot=s;nfcUpdateHistoryButtons();}function nfcUpdateHistoryButtons(){const f=document.querySelector('#nfc-card-form');if(!f)return;const u=f.querySelector('[data-nfc-history=undo]'),r=f.querySelector('[data-nfc-history=redo]');if(u)u.disabled=!nfcUndoStack.length;if(r)r.disabled=!nfcRedoStack.length;}function nfcRestoreSnapshot(s){const d=JSON.parse(s),f=document.querySelector('#nfc-card-form'),p=f?.querySelector('[data-card-canvas]');if(!f||!p)return;p.innerHTML=d.html;p.className=d.className;f.elements.card_title.value=d.title;f.elements.card_subtitle.value=d.subtitle;if(f.elements.back_title)f.elements.back_title.value=d.backTitle||'';if(f.elements.back_subtitle)f.elements.back_subtitle.value=d.backSubtitle||'';f.elements.card_finish.value=d.finish;updateNfcLivePreview(f.elements.card_title);if(f.elements.back_title)updateNfcLivePreview(f.elements.back_title);if(f.elements.back_subtitle)updateNfcLivePreview(f.elements.back_subtitle);nfcSelected=null;nfcLastSnapshot=nfcSnapshot();const dirty=f.querySelector('[data-nfc-dirty]');if(dirty)dirty.textContent='Tienes cambios sin guardar';const save=f.querySelector('[data-nfc-save]');if(save)save.textContent='Guardar cambios';nfcUpdateHistoryButtons();}document.addEventListener('pointerdown',e=>{if(e.target instanceof Element&&e.target.closest('#nfc-card-form')&&!e.target.closest('[data-nfc-history],[data-nfc-template]'))nfcPushHistory();},true);document.addEventListener('keydown',e=>{if(e.target instanceof Element&&e.target.closest('#nfc-card-form')&&['INPUT','TEXTAREA'].includes(e.target.tagName)&&!['Shift','Control','Meta','Alt','Tab'].includes(e.key))nfcPushHistory();},true);let nfcDrag=null;
let nfcSelected=null;function nfcSelect(el){if(!el)return;nfcSelected=el;const canvas=el.closest('[data-card-canvas]');canvas?.querySelectorAll('[data-nfc-element]').forEach(x=>x.classList.toggle('is-selected',x===el));if(el.tagName!=='IMG'&&!el.querySelector('[data-nfc-resize]')){const h=document.createElement('span');h.dataset.nfcResize='1';h.setAttribute('aria-label','Redimensionar elemento');el.appendChild(h);}const form=el.closest('#nfc-card-form'),toolbar=form?.querySelector('.kt-nfc-inspector'),text=toolbar?.querySelector('[data-nfc-inspector-text]');if(form){form.querySelectorAll('.kt-nfc-editor-toolbar [data-nfc-action]').forEach(b=>b.disabled=false);form.querySelectorAll('.kt-nfc-inspector [data-nfc-action]').forEach(b=>b.disabled=false);const selection=form.querySelector('[data-nfc-selection]');if(selection)selection.textContent='Seleccionado: '+(el.dataset.nfcElement||'elemento')+(el.dataset.locked==='true'?' · bloqueado':'');const slider=toolbar?.querySelector('[data-nfc-size-control]'),out=toolbar?.querySelector('[data-nfc-size-label]');if(slider){slider.value=Math.round(parseFloat(el.style.width)||22);if(out)out.textContent=slider.value+'%';}const color=toolbar?.querySelector('[data-nfc-color]');if(color){const current=el.style.color;color.value=/^#[0-9a-f]{6}$/i.test(current)?current:'#ffffff';}if(text){text.value=el.textContent||'';text.disabled=!['title','subtitle'].includes(el.dataset.nfcElement)&&el.dataset.nfcExtra!=='1';}const lock=form.querySelector('[data-nfc-action="lock"]');if(lock)lock.textContent=el.dataset.locked==='true'?'Desbloquear':'Bloquear';form.querySelectorAll('[data-nfc-align]').forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.nfcAlign===(el.style.textAlign||'left'))));}}
/* NFC editor controls: delegated listeners remain active after step changes. */
function nfcApplySize(value){
 const el=nfcSelected,form=document.querySelector('#nfc-card-form');
 if(!el||!form||!el.closest('#nfc-card-form'))return;
 const n=Math.max(5,Math.min(100,Number(value)||22));
 const canvas=el.closest('[data-card-canvas]');
 if(!canvas)return;
 el.style.setProperty('width',n+'%','important');
 if(el.dataset.nfcElement==='title'||el.dataset.nfcElement==='subtitle'||el.dataset.nfcExtra==='1'){
  const base=el.dataset.nfcElement==='subtitle'?16:28;
  el.style.setProperty('font-size',Math.max(8,base*n/22)+'px','important');
 }
 form.querySelectorAll('[data-nfc-size-control]').forEach(x=>{x.value=String(n)});
 form.querySelectorAll('[data-nfc-size-label]').forEach(x=>{x.textContent=n+'%'});
}
document.addEventListener('input',e=>{
 const input=e.target;
 if(!(input instanceof HTMLInputElement)||!input.matches('#nfc-card-form [data-nfc-size-control]'))return;
 nfcPushHistory();nfcApplySize(input.value);
},true);
document.addEventListener('click',e=>{
 const colorButton=e.target instanceof Element?e.target.closest('#nfc-card-form [data-nfc-color-pick]'):null;
 if(colorButton){
  if(!nfcSelected||!nfcSelected.closest('#nfc-card-form'))return;
  nfcPushHistory();
  const color=colorButton.dataset.nfcColorPick;
  nfcSelected.style.setProperty('color',color,'important');
  const picker=document.querySelector('#nfc-card-form [data-nfc-color]');
  if(picker)picker.value=color;
  colorButton.closest('.kt-nfc-ref-color-row')?.querySelectorAll('[data-nfc-color-pick]').forEach(b=>b.classList.toggle('is-active',b===colorButton));
  return;
 }
 const step=e.target instanceof Element?e.target.closest('#nfc-card-form [data-nfc-go-step]'):null;
 if(step){
  const form=step.closest('#nfc-card-form'),next=step.dataset.nfcGoStep;
  if(!form||!['style','customize','review'].includes(next))return;
  form.dataset.nfcStepCurrent=next;
  const shell=form.closest('.kt-nfc-reference');
  shell?.querySelectorAll('.kt-nfc-ref-steps [data-nfc-step]').forEach((b,i)=>{
   const active=['style','customize','review'].indexOf(b.dataset.nfcStep);
   const current=['style','customize','review'].indexOf(next);
   if(active<=current)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current');
  });
  return;
 }
},true);
document.addEventListener('input',e=>{
 const input=e.target;
 if(!(input instanceof HTMLInputElement)||!input.matches('#nfc-card-form [data-nfc-color]')||!nfcSelected||!nfcSelected.closest('#nfc-card-form'))return;
 nfcPushHistory();nfcSelected.style.setProperty('color',input.value,'important');
 document.querySelectorAll('#nfc-card-form [data-nfc-color-pick]').forEach(b=>b.classList.toggle('is-active',b.dataset.nfcColorPick.toLowerCase()===input.value.toLowerCase()));
},true);
document.addEventListener('pointerdown',e=>{const target=e.target instanceof Element?e.target:null;const el=target?.closest('#nfc-card-form [data-nfc-element]');if(!el)return;const canvas=el.closest('[data-card-canvas]');if(!canvas)return;nfcSelect(el);if(el.dataset.locked==='true')return;e.preventDefault();const resize=target?.closest('[data-nfc-resize]');nfcDrag={el,canvas,pointerId:e.pointerId,mode:resize?'resize':'move',startX:e.clientX,startY:e.clientY,left:parseFloat(el.style.left)||0,top:parseFloat(el.style.top)||0,width:parseFloat(el.style.width)||22};el.classList.add('is-dragging');try{el.setPointerCapture(e.pointerId);}catch{}},true);
document.addEventListener('pointermove',e=>{if(!nfcDrag||e.pointerId!==nfcDrag.pointerId)return;const canvas=nfcDrag.canvas,r=canvas.getBoundingClientRect();if(!r.width||!r.height)return;const el=nfcDrag.el.getBoundingClientRect(),w=el.width/r.width*100,h=el.height/r.height*100,maxX=Math.max(0,100-w),maxY=Math.max(0,100-h);let x=Math.max(0,Math.min(maxX,nfcDrag.left+(e.clientX-nfcDrag.startX)/r.width*100)),y=Math.max(0,Math.min(maxY,nfcDrag.top+(e.clientY-nfcDrag.startY)/r.height*100));if(nfcDrag.mode==='resize'){const w=Math.max(5,Math.min(100-nfcDrag.left,nfcDrag.width+(e.clientX-nfcDrag.startX)/r.width*100));nfcDrag.el.style.setProperty('width',w+'%','important');const toolbar=nfcDrag.el.closest('#nfc-card-form')?.querySelector('[data-nfc-size-control]');if(toolbar){toolbar.value=Math.round(w);const label=toolbar.closest('[data-nfc-toolbar]')?.querySelector('[data-nfc-size-label]');if(label)label.textContent=Math.round(w)+'%';}return;}const threshold=1.8,gv=canvas.querySelector('.kt-nfc-guide-v'),gh=canvas.querySelector('.kt-nfc-guide-h'),pv=canvas.querySelector('.kt-nfc-guide-peer-v'),ph=canvas.querySelector('.kt-nfc-guide-peer-h'),ev=canvas.querySelector('.kt-nfc-guide-edge-v'),eh=canvas.querySelector('.kt-nfc-guide-edge-h');[gv,gh,pv,ph,ev,eh].forEach(g=>g?.classList.remove('is-visible'));let snapV=null,snapH=null;const centerX=(100-w)/2,centerY=(100-h)/2;if(Math.abs(x-centerX)<threshold){x=centerX;snapV={el:gv,pos:50}}if(Math.abs(y-centerY)<threshold){y=centerY;snapH={el:gh,pos:50}}canvas.querySelectorAll('[data-nfc-element]').forEach(other=>{if(other===nfcDrag.el)return;const q=other.getBoundingClientRect(),ox=(q.left-r.left)/r.width*100,oy=(q.top-r.top)/r.height*100,ow=q.width/r.width*100,oh=q.height/r.height*100;const candidatesX=[{a:x,b:ox,guide:ev,pos:ox},{a:x+w/2,b:ox+ow/2,guide:pv,pos:ox+ow/2},{a:x+w,b:ox+ow,guide:ev,pos:ox+ow}],candidatesY=[{a:y,b:oy,guide:eh,pos:oy},{a:y+h/2,b:oy+oh/2,guide:ph,pos:oy+oh/2},{a:y+h,b:oy+oh,guide:eh,pos:oy+oh}];for(const c of candidatesX){if(Math.abs(c.a-c.b)<threshold){x=Math.max(0,Math.min(maxX,x+c.b-c.a));snapV={el:c.guide,pos:c.pos};break}}for(const c of candidatesY){if(Math.abs(c.a-c.b)<threshold){y=Math.max(0,Math.min(maxY,y+c.b-c.a));snapH={el:c.guide,pos:c.pos};break}}});nfcDrag.el.style.setProperty('left',x+'%','important');nfcDrag.el.style.setProperty('top',y+'%','important');if(snapV){snapV.el?.style.setProperty('left',snapV.pos+'%');snapV.el?.classList.add('is-visible')}if(snapH){snapH.el?.style.setProperty('top',snapH.pos+'%');snapH.el?.classList.add('is-visible')}const measure=canvas.querySelector('.kt-nfc-measure');if(measure){const display=canvas.classList.contains('kt-nfc-size-display'),cmW=display?10:8.6,cmH=display?15:5.4;measure.textContent=(x/100*cmW).toFixed(1)+' cm · '+(y/100*cmH).toFixed(1)+' cm';measure.classList.add('is-visible');}},true);
document.addEventListener('click',e=>{const t=e.target instanceof Element?e.target:null;if(!t)return;const hist=t.closest('#nfc-card-form [data-nfc-history]');if(hist){const from=hist.dataset.nfcHistory==='undo'?nfcUndoStack:nfcRedoStack,to=hist.dataset.nfcHistory==='undo'?nfcRedoStack:nfcUndoStack;if(!from.length)return;const current=nfcSnapshot();if(current)to.push(current);const previous=from.pop();nfcRestoreSnapshot(previous);return;}const step=t.closest('#nfc-card-form ~ .never,[data-nfc-step]');if(step&&step.closest('.kt-nfc-steps')){const f=document.querySelector('#nfc-card-form');if(f){f.dataset.nfcStepCurrent=step.dataset.nfcStep;f.querySelectorAll('[data-nfc-step]').forEach(x=>{if(x.closest('.kt-nfc-steps')){x.toggleAttribute('aria-current',x===step);}});}return;}const template=t.closest('#nfc-card-form [data-nfc-template]');if(template){nfcPushHistory();const f=document.querySelector('#nfc-card-form'),p=f?.querySelector('[data-card-canvas]');if(!p)return;const styles={minimal:{finish:'crema',brand:[7,8,48],title:[7,28,65],subtitle:[7,51,60],nfc:[8,72,12],qr:[72,65,22]},botanical:{finish:'verde',brand:[7,8,52],title:[7,27,70],subtitle:[7,52,65],nfc:[8,72,13],qr:[72,65,22]},night:{finish:'negro',brand:[7,8,52],title:[7,27,70],subtitle:[7,52,65],nfc:[8,72,13],qr:[72,65,22]}}[template.dataset.nfcTemplate];if(styles){f.elements.card_finish.value=styles.finish;updateNfcLivePreview(f.elements.card_finish);for(const [key,v] of Object.entries(styles)){if(key==='finish')continue;const el=p.querySelector('[data-nfc-element="'+key+'"]');if(el){el.style.left=v[0]+'%';el.style.top=v[1]+'%';el.style.width=v[2]+'%';}}f.querySelectorAll('[data-nfc-template]').forEach(x=>x.classList.toggle('is-active',x===template));const d=f.querySelector('[data-nfc-dirty]');if(d)d.textContent='Plantilla aplicada · cambios sin guardar';f.dataset.nfcStepCurrent='style';f.querySelectorAll('.kt-nfc-ref-steps [data-nfc-step]').forEach(x=>{if(x.dataset.nfcStep==='style')x.setAttribute('aria-current','step');else x.removeAttribute('aria-current');});}return;}const size=t.closest('#nfc-card-form [data-nfc-size]');if(size){const canvas=document.querySelector('#nfc-card-form [data-card-canvas]');const v=size.dataset.nfcSize;canvas?.classList.toggle('kt-nfc-size-display',v==='display');canvas?.classList.toggle('kt-nfc-size-standard',v==='standard');document.querySelectorAll('[data-nfc-size]').forEach(x=>x.setAttribute('aria-pressed',String(x===size)));const front=document.querySelector('#nfc-card-form [data-card-canvas]'),back=document.querySelector('#nfc-card-form [data-nfc-face=back]'),faces=document.querySelectorAll('#nfc-card-form [data-nfc-card-only]');if(front)front.hidden=false;if(back)back.hidden=true;if(v==='display'){faces.forEach(x=>x.hidden=true);document.querySelectorAll('#nfc-card-form [data-nfc-side]').forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.nfcSide==='front')));}else faces.forEach(x=>x.hidden=false);return;}const side=t.closest('#nfc-card-form [data-nfc-side]');if(side){const back=document.querySelector('#nfc-card-form [data-nfc-face=back]'),front=document.querySelector('#nfc-card-form [data-card-canvas]'),display=front?.classList.contains('kt-nfc-size-display'),showBack=side.dataset.nfcSide==='back'&&!display;if(back)back.hidden=!showBack;if(front)front.hidden=showBack;document.querySelectorAll('#nfc-card-form [data-nfc-side]').forEach(x=>x.setAttribute('aria-pressed',String(x===side&&showBack||x.dataset.nfcSide==='front'&&!showBack)));return;}const finish=t.closest('#nfc-card-form [data-nfc-finish]');if(finish){const sel=document.querySelector('#nfc-card-form [name=card_finish]');if(sel){sel.value=finish.dataset.nfcFinish;sel.dispatchEvent(new Event('change',{bubbles:true}));}document.querySelectorAll('[data-nfc-finish]').forEach(x=>x.classList.toggle('is-active',x===finish));return;}const link=t.closest('#nfc-card-form [data-nfc-link]');if(link){const url=document.querySelector('#nfc-card-form .kt-nfc-ref-url')?.textContent?.trim()||document.querySelector('.kt-nfc-menu-link strong')?.textContent||'';if(link.dataset.nfcLink==='copy'){navigator.clipboard?.writeText(url).then(()=>notice('Enlace copiado.')).catch(()=>notice('No se pudo copiar el enlace.',true));}else window.open(url,'_blank','noopener');return;}} ,true);document.addEventListener('input',e=>{if(e.target?.closest?.('#nfc-card-form')&&e.target.matches('input:not([type=file]),select')){const d=document.querySelector('[data-nfc-dirty]');if(d)d.textContent='Tienes cambios sin guardar';const b=document.querySelector('[data-nfc-save]');if(b)b.textContent='Guardar cambios';}},true);document.addEventListener('input',e=>{const input=e.target;if(!(input instanceof HTMLInputElement)||!input.matches('#nfc-card-form [data-nfc-color]')||!nfcSelected)return;const canvas=nfcSelected.closest('[data-card-canvas]');if(!canvas?.closest('#nfc-card-form'))return;nfcSelected.style.color=input.value;},true);function stopNfcDrag(){if(nfcDrag){nfcDrag.el.classList.remove('is-dragging');nfcDrag.canvas.querySelectorAll('.kt-nfc-guide').forEach(g=>g.classList.remove('is-visible'));nfcDrag.canvas.querySelector('.kt-nfc-measure')?.classList.remove('is-visible');nfcDrag=null;}}function checkNfcQr(){const canvas=document.querySelector('#nfc-card-form [data-card-canvas]'),qr=canvas?.querySelector('[data-nfc-element="qr"]'),warn=document.querySelector('[data-nfc-qr-warning]');if(!canvas||!qr||!warn)return;const widthPercent=parseFloat(qr.style.width),physicalWidth=canvas.classList.contains('kt-nfc-size-display')?10:8.6,cm=Number.isFinite(widthPercent)?widthPercent*physicalWidth/100:0;warn.hidden=!cm||cm>=1.8;}
document.addEventListener('dragover',e=>{const zone=e.target instanceof Element?e.target.closest('#nfc-card-form [data-nfc-drop]'):null;if(zone){e.preventDefault();zone.classList.add('is-dragover');}},true);document.addEventListener('dragleave',e=>{const zone=e.target instanceof Element?e.target.closest('#nfc-card-form [data-nfc-drop]'):null;if(zone&&!zone.contains(e.relatedTarget))zone.classList.remove('is-dragover');},true);document.addEventListener('drop',e=>{const zone=e.target instanceof Element?e.target.closest('#nfc-card-form [data-nfc-drop]'):null;if(!zone)return;zone.classList.remove('is-dragover');e.preventDefault();const file=e.dataTransfer?.files?.[0],input=zone.querySelector('input[type=file]');if(!file||!input)return;try{const dt=new DataTransfer();dt.items.add(file);input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));zone.querySelector('[data-nfc-upload-name]').textContent=file.name;}catch{notice('No se pudo cargar el archivo. Selecciónalo desde tu dispositivo.',true);}},true);document.addEventListener('pointerup',()=>{stopNfcDrag();checkNfcQr();const s=nfcSnapshot();if(s&&s!==nfcLastSnapshot){nfcLastSnapshot=s;nfcRedoStack=[];nfcUpdateHistoryButtons();}},true);document.addEventListener('pointercancel',()=>{stopNfcDrag();checkNfcQr();},true);document.addEventListener('click',e=>{const b=e.target instanceof Element?e.target.closest('#nfc-card-form [data-nfc-action]'):null;if(!b)return;const form=b.closest('#nfc-card-form'),card=form?.querySelector('.kt-nfc-ref-card'),canvas=card?.querySelector('[data-card-canvas]'),el=nfcSelected?.closest('[data-card-canvas]')===canvas?nfcSelected:canvas?.querySelector('[data-nfc-element]');if(!el)return;nfcSelect(el);const act=b.dataset.nfcAction;if(act==='lock'){el.dataset.locked=el.dataset.locked==='true'?'false':'true';nfcSelect(el);el.classList.toggle('is-locked',el.dataset.locked==='true');}else if(act==='delete'){el.remove();nfcSelected=null;form.querySelector('[data-nfc-selection]').textContent='Elemento eliminado';}else if(act==='duplicate'){if(el.tagName==='IMG'||el.querySelector('svg')){notice('Por ahora duplica textos y elementos de texto; QR, imagen y símbolo NFC se mantienen únicos.',true);return;}const clone=el.cloneNode(true),id='extra-'+Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,5);clone.dataset.nfcElement=id;clone.dataset.nfcExtra='1';clone.dataset.locked='false';clone.contentEditable=el.dataset.nfcExtra==='1'?'true':'false';clone.querySelector('[data-nfc-resize]')?.remove();clone.style.left=Math.min(82,(parseFloat(el.style.left)||6)+4)+'%';clone.style.top=Math.min(82,(parseFloat(el.style.top)||6)+4)+'%';clone.style.zIndex=Number(el.style.zIndex||2)+1;clone.textContent=(el.textContent||'Elemento')+' copia';canvas.appendChild(clone);nfcSelect(clone);}else if(act==='rotate'){const r=(Number(el.dataset.rotation||0)+15)%360;el.dataset.rotation=r;el.style.transform='rotate('+r+'deg)';}else if(act==='front'){el.style.zIndex=99;}else if(act==='back'){el.style.zIndex=1;}else if(act==='center-x'){const w=parseFloat(el.style.width)||22;el.style.left=Math.max(0,(100-w)/2)+'%';}else if(act==='center-y'){const h=el.getBoundingClientRect().height/canvas.getBoundingClientRect().height*100;el.style.top=Math.max(0,(100-h)/2)+'%';}else if(act==='add-text'){const clone=document.createElement('span');clone.dataset.nfcElement='extra-'+Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,5);clone.dataset.nfcExtra='1';clone.dataset.locked='false';clone.contentEditable='true';clone.textContent='Nuevo texto';clone.style.cssText='left:20%;top:65%;width:35%;z-index:5;font-size:14px;';canvas.appendChild(clone);nfcSelect(clone);}},true);document.addEventListener('input',e=>{const slider=e.target.closest?.('[data-nfc-size-control]');if(!slider)return;const form=slider.closest('#nfc-card-form'),canvas=form?.querySelector('[data-card-canvas]'),el=nfcSelected?.closest('[data-card-canvas]')===canvas?nfcSelected:null;if(el&&!el.dataset.locked){el.style.width=slider.value+'%';const label=form.querySelector('[data-nfc-size-label]');if(label)label.textContent=slider.value+'%';}},true);document.addEventListener('pointerdown',e=>{const t=e.target instanceof Element?e.target:null;if(t?.closest('[data-nfc-element]')&&!t.closest('[data-nfc-resize]'))return;const selected=nfcSelected;if(selected&&!selected.dataset.locked&&t?.closest('[data-nfc-resize]')){e.preventDefault();}},true);
/* NFC editor interaction repair: connect the customize inspector and step navigation. */
document.addEventListener('click',e=>{
 const t=e.target instanceof Element?e.target:null;if(!t)return;
 const form=t.closest('#nfc-card-form');if(!form)return;
 const go=t.closest('[data-nfc-go-step]');
 if(go){const step=go.dataset.nfcGoStep;if(['style','customize','review'].includes(step)){form.dataset.nfcStepCurrent=step;form.querySelectorAll('.kt-nfc-ref-steps [data-nfc-step],.kt-nfc-steps [data-nfc-step]').forEach(b=>{const active=b.dataset.nfcStep===step;b.toggleAttribute('aria-current',active);b.classList.toggle('is-active',active);});}return;}
 const color=t.closest('[data-nfc-color-pick]');
 if(color&&nfcSelected&&form.contains(nfcSelected)){nfcSelected.style.color=color.dataset.nfcColorPick;form.querySelectorAll('[data-nfc-color-pick]').forEach(b=>b.classList.toggle('is-active',b===color));const picker=form.querySelector('[data-nfc-color]');if(picker)picker.value=color.dataset.nfcColorPick;return;}
 const align=t.closest('[data-nfc-align]');
 if(align&&nfcSelected&&form.contains(nfcSelected)){nfcSelected.style.textAlign=align.dataset.nfcAlign;form.querySelectorAll('[data-nfc-align]').forEach(b=>b.setAttribute('aria-pressed',String(b===align)));return;}
},true);
document.addEventListener('input',e=>{
 const input=e.target;if(!(input instanceof HTMLInputElement)||!input.matches('#nfc-card-form [data-nfc-inspector-text]'))return;
 if(nfcSelected&&input.form?.contains(nfcSelected)){const handle=nfcSelected.querySelector('[data-nfc-resize]');nfcSelected.textContent=input.value;if(handle)nfcSelected.appendChild(handle);}
},true);
document.addEventListener('submit',async e=>{if(['kt-finance-entry','kt-finance-settings'].includes(e.target?.id))return;e.preventDefault();if(state.locked){notice('La operación anterior todavía se está procesando. No repitas el cobro.',true);return;}state.locked=true;const form=e.target;try{if(form.id==='login-form')await login(form);else if(form.id==='nfc-card-form'){
 const preview=form.querySelector('[data-card-canvas="1"]');
 const backFace=form.querySelector('[data-nfc-face="back"]');
 if(!preview)throw Error('No se encontró la vista previa de la tarjeta. Recarga la sección NFC e inténtalo de nuevo.');
 const cleanText=(node,fallback,max)=>{const value=String(node?.textContent||'').replace(/\s+/g,' ').trim().slice(0,max);return value||fallback;};
 const title=cleanText(preview.querySelector('[data-preview-title]'),business().name||'Mi negocio',40);
 const subtitle=cleanText(preview.querySelector('[data-preview-subtitle]'),'Consulta nuestro menú digital',70);
 const backTitle=cleanText(backFace?.querySelector('[data-preview-back-title]'),'Gracias por tu preferencia',40);
 const backSubtitle=cleanText(backFace?.querySelector('[data-preview-back-subtitle]'),'Vuelve pronto · Escanea el QR del frente',70);
 const finish=['verde','negro','crema','prisma'].find(x=>preview.classList.contains('kt-nfc-'+x))||form.elements.card_finish.value||'negro';
 form.elements.card_title.value=title;
 form.elements.card_subtitle.value=subtitle;
 form.elements.back_title.value=backTitle;
 form.elements.back_subtitle.value=backSubtitle;
 form.elements.card_finish.value=finish;
 const layout={},readPct=(value,fallback)=>{const n=parseFloat(value);return Number.isFinite(n)?Math.max(0,Math.min(100,n)):fallback;};
 preview.querySelectorAll('[data-nfc-element]').forEach(el=>{
  layout[el.dataset.nfcElement]={x:readPct(el.style.left,0),y:readPct(el.style.top,0),w:Math.max(5,readPct(el.style.width,22)),rotation:Number(el.dataset.rotation||0),locked:el.dataset.locked==='true',z:Number(el.style.zIndex||2),color:el.style.color||null,fontSize:parseFloat(el.style.fontSize)||null,align:el.style.textAlign||'left'};
 });
 layout.items=[...preview.querySelectorAll('[data-nfc-extra="1"]')].map(el=>({id:el.dataset.nfcElement,x:parseFloat(el.style.left)||0,y:parseFloat(el.style.top)||0,w:parseFloat(el.style.width)||18,text:cleanText(el,'Elemento',70),rotation:Number(el.dataset.rotation||0),z:Number(el.style.zIndex||3),align:el.style.textAlign||'left',color:el.style.color||null}));
 const shared={title,subtitle,finish,size:'standard',layout,image_data:preview.querySelector('[data-nfc-element="image"]')?.src||null};
 const back={title:backTitle,subtitle:backSubtitle,finish};
 const cards=[{...shared,size:'standard',back},{...shared,size:'display'}];
 const result=await api('/businesses/'+encodeURIComponent(state.bid)+'/nfc-order','PUT',{cards});
 if(!result.order||!Array.isArray(result.order.cards)||result.order.cards.length!==2)throw Error('El servidor no confirmó el guardado de las dos tarjetas.');
 await loadNfcOrder();
 if(!state.nfcOrder||!Array.isArray(state.nfcOrder.cards)||state.nfcOrder.cards.length!==2)throw Error('El diseño se envió, pero no pudimos recuperarlo. Actualiza la sección antes de volver a guardar.');
 render();
 notice('Tus dos tarjetas quedaron guardadas correctamente.');
 }else if(form.id==='module-redeem-form'){if(!can('owner','platform'))throw Error('Solo el propietario puede activar licencias');const input=form.elements.code;const code=String(input.value).trim();const legacy=code.toUpperCase().startsWith('KT-FP-');const r=legacy?await api('/flowpass/businesses/'+encodeURIComponent(state.bid)+'/redeem-code','POST',{code}):await api('/businesses/'+encodeURIComponent(state.bid)+'/activate-plan','POST',{code});input.value='';await loadModules();await loadNfcOrder().catch(()=>{});state.page='services';render();await refresh(false);notice(legacy?'FlowPass renovado ('+r.days_added+' días).':'Plan '+r.name+' activado en esta empresa.');}else if(form.id==='menu-import-form')await previewMenuImport(form);else if(form.id==='menu-free-ocr-form')await analyzeFreeMenu(form);else if(form.id==='menu-visual-form')await analyzeVisualMenu(form);else if(form.id==='cloud-form')await saveForm(form);else if(form.id==='brand-form')await saveBrand(form);else if(form.id==='hero-upload-form')await uploadBrandAsset(form,'hero');else if(form.id==='logo-upload-form')await uploadBrandAsset(form,'logo')}catch(error){notice(errText(error),true)}finally{state.locked=false}});
window.addEventListener('visibilitychange',()=>{if(!document.hidden&&state.token){loadModules().then(()=>refresh(true)).catch(()=>refresh(true));if(!state.connected&&navigator.onLine&&state.modules?.orders?.enabled&&canWatchOrders())connect()}});
window.addEventListener('beforeunload',()=>{if(state.token&&state.cart.length)draftSave();if(state.modal==='product')saveProductDraft(document.querySelector('#cloud-form'))});
async function boot(){
 document.body.classList.toggle('kt-simple-v32',SIMPLE_MODE);
 if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});
 try{
  const response=await fetch('/api/health',{cache:'no-store'});
  if(response.ok){const result=await response.json();state.production=result.mode==='production';}
 }catch{}
 if(state.production){const notice=document.querySelector('#pilot-warning');if(notice)notice.remove();state.registration=false;}
 let t;try{t=sessionStorage.getItem('mesa-v093-token')}catch{};
 if(t){state.token=t;try{sessionStorage.setItem('ml-cloud-token',t)}catch{}authenticate().catch(e=>{notice(errText(e),true);logout(false)})}else displayAuth()
}
boot();
/* NFC reference workspace · contextual controls, preview and PDF output. */
function nfcRefSyncReview(){
 const form=document.querySelector('#nfc-card-form');if(!form)return;
 const front=form.querySelector('[data-card-canvas="1"]'),back=form.querySelector('[data-nfc-face="back"]');
 const frontWrap=form.querySelector('[data-nfc-review-front]'),backWrap=form.querySelector('[data-nfc-review-back]');
 const backContainer=form.querySelector('[data-nfc-review-back-container]');
 const selectedSize=form.querySelector('[data-nfc-size][aria-pressed="true"]')?.dataset.nfcSize||'standard';
 const finishLabels={verde:'Botánica',negro:'Nocturna',crema:'Minimal',prisma:'Prismático'};const finishNode=form.querySelector('[data-nfc-review-finish]');if(finishNode)finishNode.textContent=finishLabels[form.elements.card_finish?.value||'negro']||'Nocturna';const sizeNode=form.querySelector('[data-nfc-review-size]');if(sizeNode)sizeNode.textContent=selectedSize==='display'?'10 × 15 cm':'8.6 × 5.4 cm';
 if(front&&frontWrap){
  const clone=front.cloneNode(true);clone.removeAttribute('data-card-canvas');clone.removeAttribute('data-nfc-preview');
  clone.classList.remove('is-selected','is-dragging');
  clone.querySelectorAll('.is-selected,.is-dragging,[data-nfc-resize]').forEach(x=>{x.classList.remove('is-selected','is-dragging');if(x.hasAttribute('data-nfc-resize'))x.remove();});
  clone.classList.toggle('kt-nfc-size-display',selectedSize==='display');clone.classList.toggle('kt-nfc-size-standard',selectedSize!=='display');
  frontWrap.replaceChildren(clone);
 }
 const showBack=selectedSize!=='display';
 if(backContainer)backContainer.hidden=!showBack;
 if(back&&backWrap&&showBack){
  const clone=back.cloneNode(true);clone.hidden=false;clone.classList.remove('is-selected','is-dragging');
  clone.querySelectorAll('.is-selected,.is-dragging,[data-nfc-resize]').forEach(x=>{x.classList.remove('is-selected','is-dragging');if(x.hasAttribute('data-nfc-resize'))x.remove();});
  backWrap.replaceChildren(clone);
 }
}
function nfcRefSyncInspectorText(value){
 const form=document.querySelector('#nfc-card-form');if(!form)return;
 const el=nfcSelected||form.querySelector('[data-nfc-element="title"]');if(!el)return;nfcSelected=el;const kind=el.dataset.nfcElement||'';
 if(!['title','subtitle'].includes(kind)&&el.dataset.nfcExtra!=='1')return;
 const clean=String(value||'').slice(0,kind==='subtitle'?70:40);
 if(kind==='title'&&form.elements.card_title)form.elements.card_title.value=clean;
 if(kind==='subtitle'&&form.elements.card_subtitle)form.elements.card_subtitle.value=clean;
 if(el.dataset.nfcExtra==='1')el.textContent=clean;else el.textContent=clean;
 const preview=form.querySelector('[data-preview-'+(kind==='title'?'title':'subtitle')+']');
 if(preview)preview.textContent=clean;
 const dirty=form.querySelector('[data-nfc-dirty]');if(dirty)dirty.textContent='Tienes cambios sin guardar';
}
document.addEventListener('click',e=>{
 const step=e.target instanceof Element?e.target.closest('.kt-nfc-ref-steps [data-nfc-step]'):null;
 if(step){const form=document.querySelector('#nfc-card-form');if(!form)return;form.dataset.nfcStepCurrent=step.dataset.nfcStep;form.querySelectorAll('.kt-nfc-ref-steps [data-nfc-step]').forEach(x=>{if(x===step)x.setAttribute('aria-current','step');else x.removeAttribute('aria-current');});
  if(step.dataset.nfcStep==='review')nfcRefSyncReview();
  const front=form.querySelector('[data-card-canvas="1"]'),back=form.querySelector('[data-nfc-face="back"]');
  if(front){front.hidden=false;}
  if(back)back.hidden=true;
  const text=form.querySelector('[data-nfc-inspector-text]');
  if(text&&nfcSelected){text.value=nfcSelected.textContent||'';text.disabled=!['title','subtitle'].includes(nfcSelected.dataset.nfcElement)&&nfcSelected.dataset.nfcExtra!=='1';}
 }
 const go=e.target instanceof Element?e.target.closest('#nfc-card-form [data-nfc-go-step]'):null;
 if(go){const target=document.querySelector('.kt-nfc-ref-steps [data-nfc-step="'+go.dataset.nfcGoStep+'"]');target?.click();}
 const pick=e.target instanceof Element?e.target.closest('#nfc-card-form [data-nfc-color-pick]'):null;
 if(pick){const form=pick.closest('#nfc-card-form'),input=form?.querySelector('[data-nfc-color]');if(input){input.value=pick.dataset.nfcColorPick;input.dispatchEvent(new Event('input',{bubbles:true}));form.querySelectorAll('[data-nfc-color-pick]').forEach(x=>x.classList.toggle('is-active',x===pick));}}
 const align=e.target instanceof Element?e.target.closest('#nfc-card-form [data-nfc-align]'):null;
 if(align&&nfcSelected){nfcSelected.style.textAlign=align.dataset.nfcAlign;align.closest('.kt-nfc-ref-align')?.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x===align)));const dirty=document.querySelector('#nfc-card-form [data-nfc-dirty]');if(dirty)dirty.textContent='Tienes cambios sin guardar';}
 const download=e.target instanceof Element?e.target.closest('#nfc-card-form [data-nfc-download-pdf]'):null;
 if(download){const form=download.closest('#nfc-card-form');nfcRefSyncReview();const liveFront=form?.querySelector('[data-card-canvas="1"]'),liveBack=form?.querySelector('[data-nfc-face="back"]');const cloneFront=liveFront?.cloneNode(true),cloneBack=liveBack?.cloneNode(true);[cloneFront,cloneBack].forEach(node=>{if(!node)return;node.removeAttribute('data-card-canvas');node.removeAttribute('data-nfc-preview');node.removeAttribute('hidden');node.classList.remove('is-selected','is-dragging');node.querySelectorAll('.is-selected,.is-dragging,[data-nfc-resize],.kt-nfc-guide,.kt-nfc-measure,.kt-nfc-safe-area').forEach(x=>x.remove());});const front=cloneFront?.outerHTML||'',back=cloneBack?.outerHTML||'';
  const win=window.open('','_blank');if(!win){notice('Permite la ventana emergente para preparar el PDF.',true);return;}win.opener=null;
  const title=esc(business().name+' · Tarjetas NFC');
  win.document.write('<!doctype html><html lang="es"><head><meta charset="utf-8"><title>'+title+'</title><style>@page{size:A4;margin:18mm}body{font-family:-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;color:#1c1c1e;margin:0}.sheet{display:grid;gap:18px}.item{page-break-inside:avoid;text-align:center}.item>div{margin:10px auto;max-width:430px}.item small{display:block;color:#666;margin-top:7px}.kt-nfc-preview{position:relative;display:block;overflow:hidden;width:430px;aspect-ratio:8.6/5.4;border-radius:18px;padding:20px;box-sizing:border-box;color:#fff;background:linear-gradient(135deg,#111c19,#34443d 65%,#6b8176);box-shadow:0 8px 24px #0002;print-color-adjust:exact;-webkit-print-color-adjust:exact}.kt-nfc-verde{background:linear-gradient(135deg,#214c3a,#477d62 58%,#9ab9a2);color:#fff}.kt-nfc-negro{background:linear-gradient(135deg,#111c19,#34443d 65%,#6b8176);color:#fff}.kt-nfc-crema{background:linear-gradient(135deg,#b4a58b,#e6d9c2 65%,#8d9b83);color:#253d30}.kt-nfc-prisma{background:linear-gradient(130deg,#293b55,#68558d 52%,#4c9b91);color:#fff}.kt-nfc-size-display{width:300px;aspect-ratio:10/15}.kt-nfc-preview [data-nfc-element]{position:absolute;box-sizing:border-box}.kt-nfc-preview-qr{width:82px;height:82px;object-fit:contain}.kt-nfc-ref-brand{font-size:11px;letter-spacing:2px;font-weight:650}.kt-nfc-ref-title{font-size:28px;font-weight:750;line-height:1.12;overflow-wrap:anywhere}.kt-nfc-ref-subtitle{font-size:16px;line-height:1.3;overflow-wrap:anywhere}.kt-nfc-card-orbit{position:absolute;right:-60px;top:-80px;width:260px;height:260px;border-radius:50%;background:rgba(255,255,255,.08)}.kt-nfc-symbol,.kt-nfc-back-mark{display:none!important}.kt-nfc-back-face{display:grid;place-content:center;text-align:center}.kt-nfc-back-brand{font-size:11px;letter-spacing:2px}@media print{body{-webkit-print-color-adjust:exact;print-color-adjust:exact}}</style></head><body><main class="sheet"><div class="item"><h2>'+title+'</h2><div>'+front+'</div><small>Frente · KiosTap Card</small></div><div class="item"><div>'+back+'</div><small>Reverso · KiosTap Card</small></div><div class="item"><div>'+front.replace('kt-nfc-size-standard','kt-nfc-size-display')+'</div><small>Frente · KiosTap Display · 10 × 15 cm</small></div></main><script>window.onload=()=>window.print();<\/script></body></html>');
  win.document.close();
 }
},false);
document.addEventListener('input',e=>{
 const text=e.target instanceof Element?e.target.closest('#nfc-card-form [data-nfc-inspector-text]'):null;
 if(text){nfcRefSyncInspectorText(text.value);return;}
 const form=e.target instanceof Element?e.target.closest('#nfc-card-form'):null;
 if(form){const dirty=form.querySelector('[data-nfc-dirty]');if(dirty)dirty.textContent='Tienes cambios sin guardar';}
},true);
document.addEventListener('change',e=>{
 const form=e.target instanceof Element?e.target.closest('#nfc-card-form'):null;
 if(form&&e.target.matches('[name=card_finish]')){const preview=form.querySelector('[data-card-canvas="1"]'),back=form.querySelector('[data-nfc-face=back]');[preview,back].forEach(x=>{if(!x)return;x.classList.remove('kt-nfc-verde','kt-nfc-negro','kt-nfc-crema','kt-nfc-prisma');x.classList.add('kt-nfc-'+e.target.value);});}
 if(form)nfcRefSyncReview();
},true);

})();



