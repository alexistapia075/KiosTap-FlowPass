/* V53: Offline local-first workspace. Every pending order stays on THIS device
 * until an authenticated owner reviews and synchronizes it inside KiosTap.
 * Local queue entries never count as kitchen orders or paid sales.
 */
(()=>{'use strict';
const $=s=>document.querySelector(s),money=n=>new Intl.NumberFormat('es-MX',{style:'currency',currency:'MXN'}).format((Number(n)||0)/100);
const store=window.KiosTapOfflineStore;
let ctx,catalog,draft,revision=0,locked=false,busy=false;
const message=s=>{$('#message').textContent=s};
const valid=()=>{
 try{return Boolean(ctx&&ctx.session===localStorage.getItem('kt-offline-session')&&
  Number.isFinite(ctx.savedAt)&&Date.now()>=ctx.savedAt-60000&&
  Date.now()-ctx.savedAt<86400000)}
 catch{return false}
};
const readContext=()=>{
 let active=null;try{active=localStorage.getItem('kt-offline-session')}catch{}
 const sources=['session','local'];
 for(const source of sources){
  try{
   const raw=source==='session'?sessionStorage.getItem('kt-offline-context'):localStorage.getItem('kt-offline-context-v53');
   const found=JSON.parse(raw||'null');
   if(found?.session===active&&typeof found.bid==='string'&&typeof found.userId==='string')return found;
  }catch{}
 }
 return null;
};
function blockedReason(){
 if(!ctx)return 'No hay una preparación válida en esta instalación. Entra con internet, abre Configuración → Pedidos sin conexión y comprueba que diga LISTO.';
 if(!valid())return 'La autorización local caducó o se cerró. Conecta internet y vuelve a preparar este dispositivo. Los pedidos guardados no se borraron.';
 return 'El catálogo local no se pudo abrir. Con internet, revisa el diagnóstico y vuelve a preparar el dispositivo.';
}
async function diagnoseOffline(){
 const output=$('#offline-status');
 if(!output)return;
 const status=[];
 status.push('Versión: KiosTap V66');
 status.push('Conexión: '+(navigator.onLine?'conectado o intentando conectar':'sin internet'));
 const standalone=window.matchMedia?.('(display-mode: standalone)')?.matches||navigator.standalone===true;
 status.push('Entorno: '+(standalone?'aplicación instalada':'navegador Safari/Chrome'));
 status.push('Autorización: '+(valid()?'válida':'NO preparada o caducada'));
 if(valid()){
  const hours=Math.max(0,Math.floor((86400000-(Date.now()-ctx.savedAt))/3600000));
  status.push('Vigencia local: '+hours+' hora(s) restantes');
 }
 if(!store){status.push('Pedidos locales: biblioteca no disponible');}
 else if(ctx&&valid()){
  try{
   const snapshot=await store.snapshot(ctx);
   const count=(await store.list(ctx)).filter(r=>!['confirmed','discarded'].includes(r.status)).length;
   status.push('Catálogo guardado: '+(snapshot?.catalog?.products?.length??'NO disponible')+' productos');
   status.push('Pedidos pendientes locales: '+count);
  }catch(e){status.push('Almacenamiento local: ERROR '+(e?.message||'sin acceso'))}
 }else status.push('Pedidos locales: requieren autenticación y preparación previa');
 try{
  const cache=await caches.open('kiostap-static-v066-reliable');
  const paths=['/sin-conexion','/offline.js','/offline_store_v53.js','/manifest.webmanifest'];
  const found=await Promise.all(paths.map(p=>cache.match(p)));
  status.push('Archivos offline: '+(found.every(Boolean)?'completos':'incompletos; prepara el dispositivo con internet'));
 }catch{status.push('Archivos offline: no se pudo comprobar la caché')}
 status.push('Si usas el icono de inicio, no prepares los datos en Safari: cada aplicación guarda sus propios datos.');
 output.textContent=status.join('\n');
}

function block(text){locked=true;$('#workspace').hidden=true;message(text)}
/* V57: these two recovery controls must work even if IndexedDB, the catalog
 * or local authentication fails during boot. Never erase queued orders. */
function updateRecoveryLinks(){
 const offline=!navigator.onLine;
 const back=$('#return'),sync=$('#sync-shortcut');
 if(back)back.textContent=offline?'Revisar pedidos guardados':'Volver a KiosTap';
 if(sync)sync.textContent=offline?'Ver pedidos locales':'Revisar en KiosTap';
}
function closeLocalAccess(){
 try{
  sessionStorage.removeItem('kt-offline-context');
  localStorage.removeItem('kt-offline-context-v53');
  localStorage.removeItem('kt-offline-session');
 }catch(e){
  return message('No fue posible cerrar el acceso local: '+(e?.message||'almacenamiento bloqueado'));
 }
 block('Acceso local cerrado. Los pedidos y borradores siguen guardados en este dispositivo; para recuperarlos, inicia sesión con internet en KiosTap.');
 ctx=null;
 diagnoseOffline().catch(()=>{});
 const btn=$('#forget');
 if(btn){btn.disabled=true;btn.textContent='Acceso local cerrado'}
}
async function reviewOrReturn(event){
 event.preventDefault();
 if(navigator.onLine){
  // Safari may report online when Wi-Fi is connected without internet.
  // Never navigate to /cloud blindly: the service worker would display this
  // same offline fallback and appear to ignore the user's tap.
  let timeout;
  try{
   const controller=new AbortController();
   timeout=setTimeout(()=>controller.abort(),2500);
   const response=await fetch('/api/health',{cache:'no-store',signal:controller.signal});
   if(response.ok){
    window.location.assign('/cloud'+(ctx?.bid?'?business='+encodeURIComponent(ctx.bid):''));
    return;
   }
  }catch{}
  finally{if(timeout)clearTimeout(timeout)}
 }
 if(!valid()){
  message(blockedReason());
  await diagnoseOffline();
  $('#offline-status')?.scrollIntoView({block:'start',behavior:'auto'});
  return;
 }
 try{
  await refreshList();
  if(locked){
   message('La edición local está bloqueada. Conéctate a KiosTap para revisar el pedido. Los registros de este dispositivo se conservaron.');
  }else{
   $('#sync-status').textContent='Sin conexión: estos pedidos se guardaron aquí y no se han enviado a cocina ni a caja.';
   message('Pedidos locales mostrados abajo. Necesitarás conexión para verificar y sincronizar.');
  }
  $('#workspace').hidden=false;
  // A blocked screen stays read-only; avoid exposing controls that may have
  // been left uninitialized after a storage failure.
  if(locked){
   $('#catalog').replaceChildren();
   $('#cart').replaceChildren();
   for(const id of ['#mode','#customer','#table','#queue-order'])$(id).disabled=true;
  }
  $('#offline-queue').scrollIntoView({block:'start',behavior:'auto'});
 }catch(e){message('No se pudieron consultar los pedidos locales: '+(e?.message||'error'))}
}
$('#forget')?.addEventListener('click',closeLocalAccess);
$('#return')?.addEventListener('click',reviewOrReturn);
$('#sync-shortcut')?.addEventListener('click',reviewOrReturn);
$('#check-status')?.addEventListener('click',()=>diagnoseOffline().catch(e=>message(e.message)));
updateRecoveryLinks();
window.addEventListener('online',()=>{updateRecoveryLinks();if(!locked&&draft&&catalog)draw()});
window.addEventListener('offline',()=>{updateRecoveryLinks();if(!locked&&draft&&catalog)draw()});
const clean=d=>JSON.parse(JSON.stringify(d));
function shadowLegacy(){
 // Keep the connected cart from reopening a checkout already in the local outbox.
 // IndexedDB is authoritative for the queue.
 try{localStorage.setItem(ctx.draftKey,JSON.stringify(draft));return true}catch{return false}
}
async function refreshList(){
 const list=$('#offline-queue'),records=await store.list(ctx);
 const awaiting=records.filter(x=>!['confirmed','discarded'].includes(x.status));
 $('#queued-count').textContent=awaiting.length+' '+(awaiting.length===1?'pedido pendiente de revisión':'pedidos pendientes de revisión');
 list.replaceChildren();
 if(!records.length){const p=document.createElement('p');p.className='muted';p.textContent='Todavía no has guardado pedidos para sincronizar.';list.append(p);return}
 const statusText={pending_review:'Guardado solo en este dispositivo',uncertain:'Envío incierto: verificar antes de repetir',needs_review:'Requiere revisión manual',confirmed:'Confirmado en el servidor',discarded:'Descartado tras revisar en línea'};
 const visible=[...awaiting.slice().reverse(),...records.filter(x=>['confirmed','discarded'].includes(x.status)).slice(-40).reverse()];
 for(const record of visible){
  const item=document.createElement('div');item.className='queue-item';
  const summary=record.summary.map(x=>x.quantity+' × '+x.name).join(' · ');
  const title=document.createElement('strong');title.textContent='Pedido local · '+new Date(record.createdAt).toLocaleString('es-MX');
  const status=document.createElement('span');status.className='queue-status '+(record.status==='confirmed'?'ok':'');status.textContent=statusText[record.status]||'Pendiente';
  const desc=document.createElement('small');desc.textContent=summary+' · '+money(record.payload.expected_total_cents)+(record.folio?' · Folio #'+record.folio:'');
  item.append(title,status,desc);if(record.lastError){const e=document.createElement('small');e.textContent=record.lastError;item.append(e)}list.append(item);
 }
}
function draw(){
 if(!valid())return block('El acceso local caducó. Inicia sesión con internet para preparar este dispositivo de nuevo. Los pedidos guardados siguen disponibles para revisar al volver.');
 $('#return').href='/cloud?business='+encodeURIComponent(ctx.bid);
 $('#sync-shortcut').href=$('#return').href;
 updateRecoveryLinks();
 $('#workspace').hidden=false;$('#business').textContent=ctx.name;
 $('#snapshot').textContent='Catálogo guardado: '+new Date(ctx.savedAt).toLocaleString('es-MX')+' · Los cambios de precios y stock se validarán al sincronizar';
 $('#mode').value=draft.mode;$('#customer').value=draft.customer||'';
 $('#table').replaceChildren(new Option('Sin mesa',''),...catalog.tables.map(t=>new Option(t.name,t.id)));
 $('#table').value=draft.tableId||'';
 const pending=!!draft.pendingSubmission;
 for(const selector of ['#mode','#customer','#table','#queue-order'])$(selector).disabled=pending||busy;
 $('#table').disabled=pending||busy||draft.mode==='takeout';
 $('#catalog').replaceChildren();
 for(const p of catalog.products.filter(p=>p.available)){
  const row=document.createElement('div');row.className='row';const label=document.createElement('span');
  label.textContent=p.name+' · '+money(p.price_cents);
  const add=document.createElement('button');add.type='button';add.textContent='Añadir';add.setAttribute('aria-label','Añadir '+p.name);
  add.disabled=pending||busy||draft.cart.length>=30;
  const options=document.createElement('div'),selected=new Set();
  for(const extra of p.extras||[]){
   const l=document.createElement('label'),box=document.createElement('input');
   box.type='checkbox';box.disabled=pending||busy;
   box.onchange=()=>{if(box.checked)selected.add(extra.id);else selected.delete(extra.id)};
   l.append(box,document.createTextNode(extra.name+' + '+money(extra.price_cents)));options.append(l);
  }
  add.onclick=()=>mutate(v=>{
   const extras=(p.extras||[]).filter(e=>selected.has(e.id));
   v.cart.push({product_id:p.id,name:p.name,quantity:1,extra_ids:extras.map(e=>e.id),extras,
    note:'',subtotal:p.price_cents+extras.reduce((n,e)=>n+e.price_cents,0)});
  });
  row.append(label,options,add);$('#catalog').append(row);
 }
 $('#cart').replaceChildren();
 draft.cart.forEach((line,i)=>{
  const row=document.createElement('div');row.className='row';
  const name=document.createElement('span');name.textContent=line.quantity+' × '+line.name+' · '+(line.extras||[]).map(e=>e.name).join(', ')+' · '+money(line.subtotal);
  const remove=document.createElement('button');remove.type='button';remove.textContent='Quitar';remove.disabled=pending||busy;
  remove.onclick=()=>mutate(v=>v.cart.splice(i,1));
  const qty=document.createElement('input');qty.type='number';qty.min='1';qty.max='99';qty.value=line.quantity;qty.disabled=pending||busy;qty.setAttribute('aria-label','Cantidad de '+line.name);
  qty.onchange=()=>{
   const n=Number(qty.value);
   if(!Number.isInteger(n)||n<1||n>99){qty.value=line.quantity;return message('Usa cantidades de 1 a 99')}
   mutate(v=>{const x=v.cart[i],unit=x.subtotal/x.quantity;if(!Number.isSafeInteger(unit))throw Error('Total no válido: revisa el producto');x.quantity=n;x.subtotal=unit*n});
  };
  const note=document.createElement('input');note.value=line.note||'';note.maxLength=200;note.disabled=pending||busy;note.setAttribute('aria-label','Indicaciones de '+line.name);note.placeholder='Indicaciones';
  note.onchange=()=>mutate(v=>{v.cart[i].note=note.value.slice(0,200)});
  row.append(name,qty,note,remove);$('#cart').append(row);
 });
 $('#total').textContent='Total estimado (sin cobrar): '+money(draft.cart.reduce((sum,line)=>sum+line.subtotal,0));
 $('#queue-order').disabled=pending||busy||!draft.cart.length;
 message(pending?'Existe un envío anterior sin confirmar. Vuelve a KiosTap y resuélvelo antes de guardar otro pedido.':
  'Guardando en este dispositivo. Ningún pedido entra a cocina o caja hasta que se revise y sincronice.');
 $('#sync-status').textContent=navigator.onLine?'Hay conexión: abre KiosTap para revisar y sincronizar pedidos.':'Sin internet: todos los pedidos de esta pantalla permanecen locales.';
}
async function mutate(fn){
 if(busy||locked)return;
 if(!valid())return block('La sesión local ha caducado. Vuelve a iniciar sesión.');
 if(draft.pendingSubmission)return message('Primero verifica el envío anterior en KiosTap.');
 busy=true;
 try{
  const changed=clean(draft);fn(changed);changed.orderKey=null;
  const saved=await store.writeDraft(ctx,changed,revision);
  draft=saved.draft;revision=saved.revision;busy=false;const mirrored=shadowLegacy();draw();if(!mirrored)message('Cambio guardado en IndexedDB; el carrito conectado podría estar desactualizado. Revisa la cola.');
 }catch(e){busy=false;block('No se guardó el cambio: '+e.message+'. No sigas tomando pedidos en este dispositivo.')}
}
async function queueOrder(){
 if(busy||locked||!valid())return;
 if(!draft.cart.length)return message('Selecciona al menos un producto.');
 if(!window.confirm('¿Guardar este pedido SOLO EN ESTE DISPOSITIVO? No llegará a cocina ni a caja hasta sincronizarlo desde KiosTap con una sesión válida.'))return;
 busy=true;$('#queue-order').disabled=true;
 try{
  const entry=await store.enqueue(ctx,revision);
  const saved=await store.readDraft(ctx);
  draft=saved.draft;revision=saved.revision;busy=false;const mirrored=shadowLegacy();draw();await refreshList();
  if(!mirrored)message('Pedido local guardado ('+entry.id.slice(0,8)+') en IndexedDB, pero el carrito conectado no pudo actualizarse. Revisa Pedidos offline antes de confirmar otra orden.');
  else message('Pedido local guardado ('+entry.id.slice(0,8)+'). No está confirmado por el restaurante. Sincronízalo desde Tomar pedidos.');
 }catch(e){busy=false;block('No fue posible guardar el pedido: '+e.message+'. Verifica el almacenamiento antes de continuar.')}
}
async function boot(){
 try{
  if(!store)throw Error('No se pudo cargar IndexedDB de KiosTap. Reabre el modo offline con conexión.');
  ctx=readContext();
  if(!valid()){block(blockedReason());await diagnoseOffline();return;}
  await diagnoseOffline();
  let saved=await store.snapshot(ctx);
  if(!saved){
   const legacy=JSON.parse(localStorage.getItem('kt-offline-catalog-'+ctx.userId+'-'+ctx.bid)||'null');
   if(!legacy)throw Error('No hay un catálogo guardado. Prepara el dispositivo con internet.');
   saved=await store.prepare(ctx,legacy);
  }
  catalog=saved.catalog;
  let local=await store.readDraft(ctx);
  if(!local){
   const legacy=JSON.parse(localStorage.getItem(ctx.draftKey)||'null');
   local=await store.writeDraft(ctx,legacy&&Array.isArray(legacy.cart)?legacy:store.baseDraft(),0);
  }
  draft=local.draft;revision=local.revision;
  // The online cart can have changed after the last snapshot. Reuse it only
  // if the offline draft is empty and there is no uncertain submission.
  // Never overwrite a local draft, previous pending order, or delivery receipt.
  let liveCart=null;
  try{liveCart=JSON.parse(localStorage.getItem(ctx.draftKey)||'null')}catch{}
  if(liveCart&&Array.isArray(liveCart.cart)){
   const signature=v=>JSON.stringify({cart:v.cart||[],mode:v.mode||'here',customer:v.customer||'',tableId:v.tableId||''});
   if(liveCart.cart.length&&signature(liveCart)!==signature(draft)){
    if(!draft.cart.length&&!draft.pendingSubmission&&!liveCart.pendingSubmission){
     const candidate={cart:liveCart.cart,mode:liveCart.mode==='takeout'?'takeout':'here',
       customer:String(liveCart.customer||'').slice(0,70),tableId:String(liveCart.tableId||''),
       orderKey:null,pendingSubmission:null};
     try{
      const migrated=await store.writeDraft(ctx,candidate,revision);
      draft=migrated.draft;revision=migrated.revision;
      message('Recuperamos el carrito que estabas preparando cuando se perdió la conexión. Revisa productos y precios antes de guardar.');
     }catch(e){
      message('Hay un carrito conectado pendiente, pero no se pudo importar. Los pedidos locales siguen intactos: '+(e?.message||'error'));
     }
    }else{
     message(liveCart.pendingSubmission?
      'Existe un envío conectado sin confirmar. No se duplicará ni se importará automáticamente; revisa al recuperar internet.':
      'Hay un carrito diferente guardado en KiosTap. Se conserva separado para no sobrescribir el pedido local que estás preparando.');
    }
   }
  }
  $('#mode').onchange=()=>mutate(v=>{v.mode=$('#mode').value;if(v.mode==='takeout')v.tableId=''});
  $('#table').onchange=()=>mutate(v=>{v.tableId=$('#table').value});
  $('#customer').onchange=()=>mutate(v=>{v.customer=$('#customer').value.slice(0,70)});
  $('#queue-order').onclick=queueOrder;
  window.addEventListener('storage',event=>{if(!valid())block('Acceso local cerrado en otra pestaña.');else if(event.key===ctx.draftKey&&event.newValue!==JSON.stringify(draft))block('El carrito cambió desde otra pestaña. Recarga y revisa los pedidos guardados antes de continuar.')});
  setInterval(()=>{if(!valid()&&!locked)block('La sesión local ha caducado. Los pedidos locales permanecen guardados para la próxima sesión.')},30000);
  draw();await refreshList();await diagnoseOffline();
 }catch(e){block('Modo offline no disponible: '+(e?.message||'error de almacenamiento'));await diagnoseOffline().catch(()=>{})}
}
boot();
})();