/* KiosTap V53 — local, business-scoped durable drafts and manual review outbox.
 * IndexedDB records never contain sessions, credentials or authentication tokens.
 * The server stays authoritative for pricing, kitchen, inventory and payments.
 */
(function(root){
 'use strict';
 const NAME='kiostap-operations-v53',VERSION=1;
 const STATUSES=new Set(['pending_review','uncertain','needs_review','confirmed','discarded']);
 const identity=ctx=>{
  if(!ctx||typeof ctx.userId!=='string'||typeof ctx.bid!=='string'||!ctx.userId||!ctx.bid)
   throw Error('Identidad local inválida');
  return JSON.stringify([ctx.userId,ctx.bid]);
 };
 const copy=x=>JSON.parse(JSON.stringify(x));
 const open=()=>new Promise((resolve,reject)=>{
  if(!root.indexedDB)return reject(Error('Este navegador no admite IndexedDB. No es seguro guardar pedidos offline.'));
  const req=root.indexedDB.open(NAME,VERSION);
  req.onupgradeneeded=()=>{
   const db=req.result;
   if(!db.objectStoreNames.contains('snapshots'))db.createObjectStore('snapshots',{keyPath:'scope'});
   if(!db.objectStoreNames.contains('drafts'))db.createObjectStore('drafts',{keyPath:'scope'});
   if(!db.objectStoreNames.contains('outbox')){
    const box=db.createObjectStore('outbox',{keyPath:'id'});
    box.createIndex('scope','scope',{unique:false});
   }
  };
  req.onblocked=()=>reject(Error('Cierra otras pestañas antiguas de KiosTap para actualizar el almacenamiento local.'));
  req.onerror=()=>reject(req.error||Error('No se pudo abrir el almacenamiento local'));
  req.onsuccess=()=>resolve(req.result);
 });
 async function tx(names,mode,work){
  const db=await open();
  return new Promise((resolve,reject)=>{
   let result,customError=null,done=false;
   const t=db.transaction(names,mode);
   const output=x=>{result=x};
   const abort=e=>{customError=e instanceof Error?e:Error(String(e));try{t.abort()}catch{}};
   t.oncomplete=()=>{if(done)return;done=true;db.close();resolve(result)};
   t.onabort=()=>{if(done)return;done=true;db.close();reject(customError||t.error||Error('No se pudo guardar: operación cancelada'))};
   t.onerror=()=>{}; // onabort carries the failure
   try{work(t,output,abort)}catch(e){abort(e)}
  });
 }
 const baseDraft=()=>({cart:[],mode:'here',customer:'',tableId:'',orderKey:null,pendingSubmission:null});
 function validDraft(v){
  if(!v||typeof v!=='object'||!Array.isArray(v.cart)||v.cart.length>30)throw Error('El carrito local no es válido');
  if(!['here','takeout'].includes(v.mode))throw Error('El tipo de servicio no es válido');
  return v;
 }
 function validatePayload(d){
  validDraft(d);
  if(d.pendingSubmission)throw Error('Hay un envío anterior sin comprobar. Revisa ese envío antes de crear otro.');
  if(!d.cart.length)throw Error('Agrega al menos un producto');
  if(d.cart.length>30)throw Error('Máximo 30 productos diferentes por pedido');
  let sum=0;
  const lines=d.cart.map(x=>{
   if(typeof x.product_id!=='string'||!x.product_id||!Number.isInteger(x.quantity)||x.quantity<1||x.quantity>99 ||
      !Array.isArray(x.extra_ids)||x.extra_ids.length>8 ||
      !Number.isSafeInteger(x.subtotal)||x.subtotal<0)throw Error('Corrige las líneas antes de guardar el pedido');
   const note=String(x.note||'').slice(0,200);
   sum+=x.subtotal;
   return {product_id:x.product_id,quantity:x.quantity,extra_ids:x.extra_ids,note};
  });
  if(!Number.isSafeInteger(sum)||sum<0||sum>1000000000)throw Error('Total de pedido fuera de rango');
  return {lines,mode:d.mode,table_id:d.mode==='here'&&d.tableId?d.tableId:null,
   customer:String(d.customer||'').slice(0,70),expected_total_cents:sum};
 }
 async function prepare(ctx,catalog){
  const scope=identity(ctx);
  if(!catalog||!Array.isArray(catalog.products)||!Array.isArray(catalog.tables))throw Error('Catálogo local incompleto');
  const snapshot={scope,userId:ctx.userId,bid:ctx.bid,savedAt:Date.now(),catalog:copy(catalog)};
  await tx(['snapshots'],'readwrite',(t,out)=>{
   t.objectStore('snapshots').put(snapshot);out(snapshot);
  });
  return snapshot;
 }
 async function snapshot(ctx){
  const scope=identity(ctx);
  return tx(['snapshots'],'readonly',(t,out)=>{
   const req=t.objectStore('snapshots').get(scope);
   req.onsuccess=()=>out(req.result||null);
  });
 }
 async function readDraft(ctx){
  const scope=identity(ctx);
  return tx(['drafts'],'readonly',(t,out)=>{
   const req=t.objectStore('drafts').get(scope);
   req.onsuccess=()=>out(req.result||null);
  });
 }
 async function writeDraft(ctx,draft,revision){
  const scope=identity(ctx),value=copy(validDraft(draft));
  return tx(['drafts'],'readwrite',(t,out,abort)=>{
   const store=t.objectStore('drafts'),req=store.get(scope);
   req.onsuccess=()=>{
    const prev=req.result,oldRev=prev?.revision||0;
    if(revision!==undefined&&oldRev!==revision)return abort(Error('Este borrador cambió en otra pestaña. Recarga antes de continuar.'));
    const next={scope,revision:oldRev+1,draft:value,updatedAt:Date.now()};
    store.put(next);out(next);
   };
  });
 }
 async function enqueue(ctx,expectedRevision){
  const scope=identity(ctx);
  if(!root.crypto?.randomUUID)throw Error('Este navegador necesita conexión segura (HTTPS) para generar pedidos únicos');
  const id=root.crypto.randomUUID();
  if(!/^[a-f0-9-]{36}$/i.test(id))throw Error('No se pudo generar un identificador válido');
  return tx(['drafts','outbox'],'readwrite',(t,out,abort)=>{
   const drafts=t.objectStore('drafts'),box=t.objectStore('outbox'),req=drafts.get(scope);
   req.onsuccess=()=>{
    const current=req.result;
    if(!current||current.revision!==expectedRevision)return abort(Error('El borrador cambió en otra pestaña. Recarga antes de continuar.'));
    let payload;
    try{payload=validatePayload(current.draft)}catch(e){return abort(e)}
    payload.client_key=id;
    const record={id,scope,userId:ctx.userId,bid:ctx.bid,
     status:'pending_review',createdAt:Date.now(),updatedAt:Date.now(),
     payload,summary:current.draft.cart.map(x=>({name:String(x.name||'Producto').slice(0,100),
       quantity:x.quantity,subtotal:x.subtotal})),lastError:'',orderId:null,folio:null};
    // Add and clear the draft in one transaction; no duplicate if the tab crashes.
    box.add(record);
    drafts.put({scope,revision:current.revision+1,updatedAt:Date.now(),draft:{
     ...baseDraft(),mode:current.draft.mode,tableId:current.draft.tableId||''
    }});
    out(record);
   };
  });
 }
 async function list(ctx){
  const scope=identity(ctx);
  return tx(['outbox'],'readonly',(t,out)=>{
   const req=t.objectStore('outbox').index('scope').getAll(scope);
   req.onsuccess=()=>out((req.result||[]).sort((a,b)=>a.createdAt-b.createdAt));
  });
 }
 async function mark(ctx,id,status,details={}){
  const scope=identity(ctx);
  if(!STATUSES.has(status))throw Error('Estado de sincronización inválido');
  return tx(['outbox'],'readwrite',(t,out,abort)=>{
   const store=t.objectStore('outbox'),req=store.get(id);
   req.onsuccess=()=>{
    const old=req.result;
    if(!old||old.scope!==scope)return abort(Error('Este pedido no pertenece a tu sesión local'));
    if((old.status==='confirmed'||old.status==='discarded')&&status!==old.status)return abort(Error('Un pedido cerrado no puede volver a enviarse'));
    const update={...old,status,updatedAt:Date.now(),
      lastError:String(details.message||'').slice(0,350),
      orderId:typeof details.orderId==='string'?details.orderId:old.orderId||null,
      folio:Number.isInteger(details.folio)?details.folio:old.folio||null};
    store.put(update);out(update);
   };
  });
 }
 root.KiosTapOfflineStore=Object.freeze({prepare,snapshot,readDraft,writeDraft,enqueue,list,mark,baseDraft,validatePayload});
})(typeof window==='undefined'?globalThis:window);
