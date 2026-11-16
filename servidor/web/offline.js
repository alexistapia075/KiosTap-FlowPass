(()=>{'use strict';
const $=s=>document.querySelector(s),money=n=>new Intl.NumberFormat('es-MX',{style:'currency',currency:'MXN'}).format(n/100);
let ctx,catalog,draft,raw,locked=false;
const message=s=>$('#message').textContent=s;
function valid(){return ctx&&ctx.session===localStorage.getItem('kt-offline-session')&&Date.now()-ctx.savedAt<86400000;}
function block(text){locked=true;$('#workspace').hidden=true;message(text);}
function save(){
 if(locked||!valid())throw Error('El acceso local terminó. Vuelve a iniciar sesión con conexión.');
 if(localStorage.getItem(ctx.draftKey)!==raw)throw Error('El borrador cambió en otra pestaña. Recarga antes de continuar.');
 const next=JSON.stringify(draft);localStorage.setItem(ctx.draftKey,next);raw=next;
}
function draw(){
 if(!valid())return block('Prepara este dispositivo desde Tomar pedidos con conexión. El acceso local dura hasta 24 horas en esta pestaña.');
 $('#return').href='/cloud?business='+encodeURIComponent(ctx.bid);$('#workspace').hidden=false;$('#business').textContent=ctx.name;$('#snapshot').textContent='Catálogo guardado: '+new Date(ctx.savedAt).toLocaleString();
 $('#mode').value=draft.mode;$('#customer').value=draft.customer||'';$('#table').replaceChildren(new Option('Sin mesa',''),...catalog.tables.map(t=>new Option(t.name,t.id)));$('#table').value=draft.tableId||'';
 const pending=!!draft.pendingSubmission;
 for(const sel of ['#mode','#customer','#table'])$(sel).disabled=pending;
 $('#table').disabled=pending||draft.mode==='takeout';
 $('#catalog').replaceChildren();
 for(const p of catalog.products.filter(p=>p.available)){
  const row=document.createElement('div');row.className='row';const label=document.createElement('span');label.textContent=p.name+' · '+money(p.price_cents);const add=document.createElement('button');add.textContent='Añadir';add.setAttribute('aria-label','Añadir '+p.name);add.disabled=pending||draft.cart.length>=30;
  const options=document.createElement('div'),selected=new Set();for(const extra of p.extras||[]){const l=document.createElement('label'),box=document.createElement('input');box.type='checkbox';box.disabled=pending;box.onchange=()=>box.checked?selected.add(extra.id):selected.delete(extra.id);l.append(box,document.createTextNode(extra.name+' + '+money(extra.price_cents)));options.append(l);}
  add.onclick=()=>mutate(()=>{const extras=(p.extras||[]).filter(e=>selected.has(e.id));draft.cart.push({product_id:p.id,name:p.name,quantity:1,extra_ids:extras.map(e=>e.id),extras,note:'',subtotal:p.price_cents+extras.reduce((n,e)=>n+e.price_cents,0)});});row.append(label,options,add);$('#catalog').append(row);
 }
 $('#cart').replaceChildren();
 draft.cart.forEach((line,i)=>{const row=document.createElement('div');row.className='row';const text=document.createElement('span');text.textContent=line.quantity+' × '+line.name+' · '+(line.extras||[]).map(e=>e.name).join(', ')+' · '+money(line.subtotal);const remove=document.createElement('button');remove.textContent='Quitar';remove.setAttribute('aria-label','Quitar '+line.name);remove.disabled=pending;remove.onclick=()=>mutate(()=>draft.cart.splice(i,1));const qty=document.createElement('input');qty.type='number';qty.min='1';qty.max='99';qty.value=line.quantity;qty.disabled=pending;qty.setAttribute('aria-label','Cantidad de '+line.name);qty.onchange=()=>{const n=Number(qty.value);if(!Number.isInteger(n)||n<1||n>99){qty.value=line.quantity;return message('Usa cantidades de 1 a 99');}mutate(()=>{const unit=line.subtotal/line.quantity;line.quantity=n;line.subtotal=unit*n;});};const note=document.createElement('input');note.value=line.note||'';note.maxLength=200;note.disabled=pending;note.setAttribute('aria-label','Indicaciones de '+line.name);note.placeholder='Indicaciones';note.onchange=()=>mutate(()=>line.note=note.value);row.append(text,qty,note,remove);$('#cart').append(row)});
 $('#total').textContent='Total a revisar: '+money(draft.cart.reduce((sum,line)=>sum+line.subtotal,0));
 message(pending?'Hay un envío sin confirmar. El carrito está bloqueado hasta comprobar su resultado con el servidor.':'Borrador local. No se enviará automáticamente al reconectar.');
}
function mutate(fn){try{if(draft.pendingSubmission)throw Error('Comprueba primero el envío pendiente.');fn();draft.orderKey=null;save();draw()}catch(e){block(e.message)}}
try{
 ctx=JSON.parse(sessionStorage.getItem('kt-offline-context')||'null');
 if(!valid())return block('Prepara este dispositivo desde el menú del negocio mientras tengas conexión.');
 catalog=JSON.parse(localStorage.getItem('kt-offline-catalog-'+ctx.userId+'-'+ctx.bid)||'null');
 if(!catalog)throw Error('No hay catálogo local. Prepara el dispositivo con conexión.');
 raw=localStorage.getItem(ctx.draftKey);draft=JSON.parse(raw||'null')||{cart:[],mode:'here',customer:'',tableId:'',orderKey:null,pendingSubmission:null};
 $('#mode').onchange=()=>mutate(()=>{draft.mode=$('#mode').value;if(draft.mode==='takeout')draft.tableId=''});
 $('#table').onchange=()=>mutate(()=>draft.tableId=$('#table').value);
 $('#customer').onchange=()=>mutate(()=>draft.customer=$('#customer').value.slice(0,70));
 $('#forget').onclick=()=>{sessionStorage.removeItem('kt-offline-context');localStorage.removeItem('kt-offline-session');block('Acceso local cerrado. El borrador se conserva para recuperarlo después de iniciar sesión.');};
 window.addEventListener('storage',()=>{if(!valid())block('La sesión local se cerró en otra pestaña.');else if(localStorage.getItem(ctx.draftKey)!==raw)block('El borrador cambió en otra pestaña. Recarga antes de continuar.');});
 setInterval(()=>{if(!valid())block('El acceso local terminó. Vuelve a iniciar sesión con conexión.');},30000);
 draw();
}catch(e){block('No se pudo abrir el borrador: '+e.message)}
})();

