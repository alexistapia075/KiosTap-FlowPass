/* Mesa Lista 0.9 — simulador local. NO es autenticación ni servidor. */
const demoStoreKey = 'mesa-lista-v09-demo-local';
const demoChannel = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('mesa-lista-v09-demo') : null;
let demoMemory = null;
const nowIso = () => new Date().toISOString();
function demoSample() {
  const b1='demo-cafe', b2='demo-tacos';
  const products = [
    [b1,'Cappuccino','Bebidas',6500,'Café de especialidad','☕',[["Leche de avena",1200],["Shot extra",1500]]],
    [b1,'Latte vainilla','Bebidas',7200,'Vainilla natural','🥛',[["Leche de avena",1200]]],
    [b1,'Croissant','Panadería',5800,'Mantequilla y masa hojaldrada','🥐',[["Jamón y queso",2500]]],
    [b1,'Cheesecake','Postres',8500,'Con frutos rojos','🍰',[]],
    [b2,'Tacos al pastor','Tacos',2800,'Orden individual','🌮',[["Con queso",1000],["Extra piña",500]]],
    [b2,'Quesadilla','Antojitos',5500,'Hecha al momento','🫓',[["Con guacamole",1400]]],
    [b2,'Agua de horchata','Bebidas',3500,'Vaso 500 ml','🥤',[]],
  ].map(([bid,name,category,price_cents,description,emoji,extras])=>({id:uuid(),business_id:bid,name,category,description,price_cents,available:true,emoji,photo:null,extras:extras.map(([name,price_cents])=>({id:uuid(),name,price_cents}))}));
  return {version:1,businesses:[
    {id:b1,name:'Café Aurora',slug:'cafe-aurora-demo',color:'#177b62',logo:null},
    {id:b2,name:'Taquería del Sol',slug:'taqueria-del-sol-demo',color:'#bf673d',logo:null}
  ],products,orders:[],audit:[],shifts:[],staff:[],cashEvents:[]};
}
function demoLoad() {
  if(demoMemory) return demoMemory;
  try { const raw=localStorage.getItem(demoStoreKey);demoMemory=raw ? JSON.parse(raw) : demoSample(); }
  catch {demoMemory=demoSample();window.demoStorageUnavailable=true;}
  return demoMemory;
}
function demoSave() {
  try { localStorage.setItem(demoStoreKey,JSON.stringify(demoMemory)); }
  catch{window.demoStorageUnavailable=true;}
  try{demoChannel?.postMessage({type:'changed'});}catch{}
}
function demoError(message,status=400) {const e=Error(message);e.status=status;throw e;}
function demoActiveShift(data,bid) {return [...data.shifts].reverse().find(s=>s.business_id===bid&&!s.closed_at);}
function demoShiftSummary(data,bid) {
  const shift=[...data.shifts].reverse().find(s=>s.business_id===bid);
  if(!shift) return null;
  const events=data.cashEvents.filter(e=>e.shift_id===shift.id);
  const expected_cents=shift.opening_cents+events.reduce((n,e)=>n+(e.kind==='sale'||e.kind==='in'?e.amount_cents:-e.amount_cents),0);
  return {...shift,events,expected_cents};
}
function demoAudit(data,bid,action,details={},order_id=null){data.audit.unshift({id:uuid(),action,business_id:bid,actor:A.demoRole||'owner (simulado)',details:JSON.stringify(details),order_id,created_at:nowIso()})}
function demoReport(data,bid){
  const sold=data.orders.filter(o=>o.business_id===bid&&['paid','ready','delivered'].includes(o.status));
  const by_day={},by_hour={},by_product={};let total_cents=0;
  for(const o of sold){total_cents+=o.total_cents;const ts=o.paid_at||o.created_at;const day=ts.slice(0,10),hour=ts.slice(0,13);by_day[day]=(by_day[day]||0)+o.total_cents;by_hour[hour]=(by_hour[hour]||0)+o.total_cents;
    for(const item of o.items){const p=by_product[item.name]||(by_product[item.name]={name:item.name,quantity:0,sales_cents:0});p.quantity+=item.quantity;p.sales_cents+=item.subtotal_cents;}}
  return {total_cents,count:sold.length,by_day,by_hour,by_product:Object.values(by_product).sort((a,b)=>b.sales_cents-a.sales_cents)};
}
function demoRequire(role){if(!(role||[]).includes(A.demoRole))demoError('Tu perfil simulado no permite esta acción',403)}
async function demoCall(path,options={}){
  const data=demoLoad(),method=(options.method||'GET').toUpperCase();
  let body={};try{body=typeof options.body==='string'?JSON.parse(options.body):options.body||{}}catch{demoError('Contenido inválido')}
  if(path==='/me')return {businesses:data.businesses.map(b=>({...b,role:A.demoRole||'owner'})),user:{display_name:'Usuario de prueba'}};
  if(path==='/login'||path==='/register')demoError('En modo demostración no se usan cuentas reales');
  const match=path.match(/^\/businesses\/([^/]+)(\/.*)?$/);
  if(!match)demoError('Operación no disponible en la demo',404);
  const bid=match[1], route=match[2]||'';
  const business=data.businesses.find(b=>b.id===bid);if(!business)demoError('Negocio inexistente',404);
  const products=data.products.filter(p=>p.business_id===bid);
  const orders=data.orders.filter(o=>o.business_id===bid).sort((a,b)=>b.created_at.localeCompare(a.created_at));
  let result;
  if(route==='/products'&&method==='GET')return {products};
  if(route==='/orders'&&method==='GET')return {orders};
  if(route==='/staff'&&method==='GET'){demoRequire(['owner','cashier']);return {staff:data.staff.filter(s=>s.business_id===bid)}};
  if(route==='/audit'&&method==='GET'){demoRequire(['owner','cashier']);return {events:data.audit.filter(a=>a.business_id===bid).slice(0,100)}};
  if(route==='/reports'&&method==='GET'){demoRequire(['owner','cashier']);return demoReport(data,bid)};
  if(route==='/shift'&&method==='GET'){demoRequire(['owner','cashier']);return {shift:demoShiftSummary(data,bid)}};
  if(route==='/orders'&&method==='POST'){
    demoRequire(['owner','cashier']);
    if(!Array.isArray(body.lines)||!body.lines.length||body.lines.length>50)demoError('Pedido inválido');
    const old=data.orders.find(o=>o.business_id===bid&&o.client_key===body.client_key);
    if(old)return {order:old};
    const items=[];let total_cents=0;
    for(const line of body.lines){const p=products.find(p=>p.id===line.product_id&&p.available);if(!p)demoError('Producto agotado o de otro negocio');
      const quantity=Number(line.quantity);if(!Number.isInteger(quantity)||quantity<1||quantity>99)demoError('Cantidad inválida');
      const ids=line.extra_ids||[];if(new Set(ids).size!==ids.length)demoError('Extra duplicado');
      const selected=ids.map(id=>p.extras.find(x=>x.id===id));if(selected.some(x=>!x))demoError('Extra no válido');
      const extras=selected.map(x=>({name:x.name,price_cents:x.price_cents}));const subtotal_cents=quantity*(p.price_cents+selected.reduce((n,x)=>n+x.price_cents,0));
      total_cents+=subtotal_cents;items.push({name:p.name,product_id:p.id,photo:p.photo,price_cents:p.price_cents,quantity,extras,note:String(line.note||'').slice(0,200),subtotal_cents});}
    if(total_cents>100000000)demoError('El pedido supera el máximo permitido');
    const day=nowIso().slice(0,10),folio=1+data.orders.filter(o=>o.business_id===bid&&o.business_day===day).reduce((n,o)=>Math.max(n,o.folio),0);
    const ts=nowIso();const order={id:uuid(),business_id:bid,folio,business_day:day,status:'pending',items,total_cents,mode:body.mode||'here',customer:String(body.customer||'').slice(0,70),created_at:ts,updated_at:ts,paid_at:null,client_key:body.client_key};
    data.orders.push(order);demoAudit(data,bid,'order_created',{total_cents},order.id);result={order};
  }else if(route.startsWith('/orders/')&&route.endsWith('/status')&&method==='POST'){
    const oid=route.split('/')[2],o=orders.find(o=>o.id===oid);if(!o)demoError('Orden inexistente',404);
    const allowed={pending:{paid:['owner','cashier'],cancelled:['owner','cashier']},paid:{ready:['owner','kitchen'],cancelled:['owner']},ready:{delivered:['owner','cashier','kitchen'],cancelled:['owner']}};
    if(!(allowed[o.status]?.[body.status]||[]).includes(A.demoRole))demoError('Cambio no permitido para este perfil',409);
    if(body.status==='paid'){
      if(!demoActiveShift(data,bid))demoError('Primero abre un turno de caja',409);
      if(!Number.isInteger(body.received_cents)||body.received_cents<o.total_cents)demoError('Efectivo recibido insuficiente');
      data.cashEvents.push({id:uuid(),business_id:bid,shift_id:demoActiveShift(data,bid).id,kind:'sale',amount_cents:o.total_cents,order_id:oid,created_at:nowIso()});
    }
    const old=o.status;o.status=body.status;o.updated_at=nowIso();if(body.status==='paid')o.paid_at=o.updated_at;
    if(body.status==='ready')o.ready_at=o.updated_at;if(body.status==='delivered')o.delivered_at=o.updated_at;
    demoAudit(data,bid,'status_changed',{from:old,to:body.status},oid);
    result={ok:true,status:o.status,change_cents:body.status==='paid'?body.received_cents-o.total_cents:0};
  }else if(route==='/products'&&method==='POST'||route.match(/^\/products\/[^/]+$/)&&method==='PUT'){
    demoRequire(['owner']);if(!String(body.name||'').trim()||!Number.isInteger(body.price_cents)||body.price_cents<0)demoError('Producto inválido');
    const pid=route.split('/')[2],previous=products.find(p=>p.id===pid);if(method==='PUT'&&!previous)demoError('Producto inexistente',404);
    const extras=(body.extras||[]).map(x=>({id:x.id||uuid(),name:String(x.name||''),price_cents:Number(x.price_cents)||0}));
    const p=previous||{id:uuid(),business_id:bid,photo:null};Object.assign(p,{name:body.name.trim(),category:body.category||'General',description:body.description||'',price_cents:body.price_cents,available:!!body.available,extras});
    if(!previous)data.products.push(p);demoAudit(data,bid,previous?'product_updated':'product_created',{name:p.name,price_cents:p.price_cents});result=previous?{ok:true}:{id:p.id};
  }else if(route==='/staff'&&method==='POST'){
    demoRequire(['owner']);if(!['cashier','kitchen'].includes(body.role))demoError('Permiso inválido');
    const staff={id:uuid(),business_id:bid,display_name:body.name,email:body.email,role:body.role,active:1};data.staff.push(staff);demoAudit(data,bid,'staff_created',{name:body.name,role:body.role});result={ok:true};
  }else if(route.startsWith('/staff/')&&route.endsWith('/deactivate')&&method==='POST'){
    demoRequire(['owner']);const staff=data.staff.find(s=>s.business_id===bid&&s.id===route.split('/')[2]);if(!staff)demoError('Empleado inexistente');staff.active=0;demoAudit(data,bid,'staff_deactivated',{id:staff.id});result={ok:true};
  }else if(route==='/branding'&&method==='PUT'){
    demoRequire(['owner']);business.name=String(body.name||business.name).slice(0,120);business.color=body.color||business.color;demoAudit(data,bid,'branding_updated');result={ok:true};
  }else if(route==='/shift/open'&&method==='POST'){
    demoRequire(['owner','cashier']);if(demoActiveShift(data,bid))demoError('Ya hay turno abierto',409);
    const opening_cents=Number(body.opening_cents);if(!Number.isInteger(opening_cents)||opening_cents<0)demoError('Fondo inválido');
    data.shifts.push({id:uuid(),business_id:bid,opening_cents,opened_by:A.demoRole,opened_at:nowIso(),closed_at:null});demoAudit(data,bid,'shift_open',{opening_cents});result={ok:true};
  }else if(route==='/shift/movement'&&method==='POST'){
    demoRequire(['owner','cashier']);const shift=demoActiveShift(data,bid);if(!shift)demoError('No hay turno abierto',409);
    if(!['in','out'].includes(body.kind)||!Number.isInteger(body.amount_cents)||body.amount_cents<=0)demoError('Movimiento inválido');
    data.cashEvents.push({id:uuid(),business_id:bid,shift_id:shift.id,kind:body.kind,amount_cents:body.amount_cents,note:body.note||'',created_at:nowIso()});demoAudit(data,bid,'cash_movement',{kind:body.kind,amount_cents:body.amount_cents});result={ok:true};
  }else if(route==='/shift/close'&&method==='POST'){
    demoRequire(['owner','cashier']);const shift=demoActiveShift(data,bid);if(!shift)demoError('No hay turno abierto');
    const expected_cents=demoShiftSummary(data,bid).expected_cents;shift.closed_at=nowIso();shift.closing_cents=Number(body.counted_cents);demoAudit(data,bid,'shift_closed',{expected_cents,difference_cents:shift.closing_cents-expected_cents});result={expected_cents,difference_cents:shift.closing_cents-expected_cents};
  }else demoError('Operación disponible únicamente en el servidor conectado',404);
  demoSave();return result;
}
window.addEventListener('storage', e => {
  if (e.key===demoStoreKey && window.MESA_DEMO_MODE) {
    demoMemory=null; if(typeof refresh==='function')refresh(true);
  }
});
if(demoChannel)demoChannel.onmessage=()=>{if(window.MESA_DEMO_MODE){demoMemory=null; if(typeof refresh==='function')refresh(true);}};


'use strict';

const modeQuery=new URLSearchParams(location.search).get('modo');
const demoMode=location.protocol==='file:' || modeQuery==='demo' || (location.pathname!=='/cloud' && modeQuery!=='nube');
window.MESA_DEMO_MODE=demoMode;

const $=s=>document.querySelector(s), esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])), mxn=v=>new Intl.NumberFormat('es-MX',{style:'currency',currency:'MXN'}).format((Number(v)||0)/100), tokenKey='ml-cloud-token';
const uuid=()=>crypto?.randomUUID?.()||'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>{const r=Math.floor(Math.random()*16);return(c==='x'?r:((r&3)|8)).toString(16)});
const A={token:(()=>{try{return sessionStorage.getItem(tokenKey)||''}catch{return ''}})(),businesses:[],bid:'',role:'',title:'',products:[],orders:[],tab:'orders',cart:[],expanded:'',qty:1,checked:new Set(),note:'',customer:'',mode:'here',cashid:'',received:'',shift:null,loading:false,ws:null,online:navigator.onLine,live:false,timer:null,renderPaused:false,lastCreated:null,report:null,audit:[],staff:[],guestLink:'',staffLoaded:false,demoRole:'owner',checkoutKey:null,sourceMode:demoMode?'demo':'nube'};
function toast(msg,bad=false){const e=document.createElement('div');e.className='toast';e.style.background=bad?'#a23238':'#172821';e.textContent=msg;document.body.appendChild(e);setTimeout(()=>e.remove(),4200)}
async function call(path,options={}){
  if(demoMode)return demoCall(path,options);
  const opts={...options,headers:{...(options.body?{'Content-Type':'application/json'}:{}),...(A.token?{Authorization:'Bearer '+A.token}:{}),...(options.headers||{})}};
  const controller=new AbortController();const t=setTimeout(()=>controller.abort(),12000);opts.signal=controller.signal;
  try{const r=await fetch('/api'+path,opts);clearTimeout(t);const d=await r.json().catch(()=>({}));
    if(!r.ok)throw Object.assign(Error(d.detail||('Error '+r.status)),{status:r.status});A.online=true;return d;
  }catch(e){clearTimeout(t);if(e.name==='AbortError'||e instanceof TypeError){A.online=false;connectionBanner()}throw e}
}
function loginView(signup=false){
 $('#root').innerHTML=`<div class="auth"><div class="card"><div class="logo" style="color:#173e2d;margin:0"><span>✳</span> Mesa Lista</div><h1>${signup?'Crea tu negocio':'Bienvenido de nuevo'}</h1><p class="muted">Pedidos conectados en tiempo real, desde cualquier navegador.</p><form id="authform">${signup?'<label>Nombre del negocio</label><input class="field" name="business_name" required minlength="2" placeholder="Café Aurora"><label>Enlace del negocio (solo letras y guiones)</label><input class="field" name="slug" required pattern="[a-z0-9][a-z0-9-]{2,50}" placeholder="cafe-aurora"><label>Tu nombre</label><input class="field" name="name" required minlength="2"><label>Menú inicial</label><select class="field" name="template"><option value="blank">Menú en blanco</option><option value="cafe">Plantilla cafetería</option><option value="tacos">Plantilla taquería</option></select>':''}<label>Correo electrónico</label><input class="field" name="email" type="email" required autocomplete="username"><label>Contraseña</label><input class="field" name="password" type="password" required ${signup?'minlength="12"':''} autocomplete="${signup?'new-password':'current-password'}"><button class="btn" type="submit">${signup?'Crear negocio':'Entrar'}</button></form><div class="auth-footer"><button class="ghost small" id="toggleAuth">${signup?'Ya tengo cuenta':'Crear negocio'}</button><a class="ghost small" href="/?modo=demo">Demo sin servidor</a></div><p class="hint" style="text-align:center">En este modo necesitas un servidor activo con HTTPS. Esta página no comparte datos con la demo local.</p></div></div>`;
 $('#toggleAuth').onclick=()=>loginView(!signup);
 $('#authform').onsubmit=async e=>{e.preventDefault();const f=Object.fromEntries(new FormData(e.target));try{const r=await call(signup?'/register':'/login',{method:'POST',body:JSON.stringify(f)});A.token=r.token;sessionStorage.setItem(tokenKey,A.token);await init();}catch(x){toast(x.message,true)}};
}
const getbiz=()=>A.businesses.find(b=>b.id===A.bid)||{};
function updateNav(){A.role=demoMode?A.demoRole:(A.isPlatformAdmin?'platform':getbiz().role||'');A.title=getbiz().name||'Mesa Lista';A.guestLink=demoMode?'':(A.publicBase||location.origin)+'/pedido/'+getbiz().slug;document.documentElement.style.setProperty('--brand',getbiz().color||'#177b62')}
async function init(){if(demoMode)A.token='demo-sin-servidor';if(!A.token)return loginView();try{
 const m=await call('/me');A.businesses=m.businesses;A.isPlatformAdmin=!!m.user?.is_platform_admin;if(A.isPlatformAdmin&&!demoMode){try{sessionStorage.setItem('kt-platform-token',A.token);sessionStorage.removeItem(tokenKey)}catch{}location.replace('/platform/console');return;}if(!A.businesses.length)throw Error('No tienes negocios activos. Contacta al administrador de la plataforma.');
 if(!demoMode){try{const res=await fetch('/api/flowpass/public-base',{cache:'no-store'});if(res.ok){const pub=await res.json();A.publicBase=pub.base_url||location.origin}}catch{}}
 A.bid=A.businesses.some(b=>b.id===A.bid)?A.bid:A.businesses[0].id;updateNav();restoredraft();await refresh();connectWs();
 A.timer&&clearInterval(A.timer);A.timer=setInterval(()=>{if(!document.hidden&&A.online&&['cashier','kitchen','orders','dashboard','products','staff','audit'].includes(A.tab))refresh(true)},6000);
}catch(e){if(/sesión|401|caduc/i.test(e.message)){logout();return;}toast(e.message,true);loginView();}}
async function logout(){if(demoMode){toast('Esta es la demostración local. Cambia de modo para iniciar una sesión real.');return;}try{await fetch('/api/logout',{method:'POST'})}catch{}A.ws?.close();clearInterval(A.timer);A.token='';sessionStorage.removeItem(tokenKey);A.cart=[];A.bid='';loginView()}
function connectWs(){if(demoMode){A.live=false;connectionBanner();return;}A.ws?.close();if(!A.bid||!A.token)return;try{
 const protocol=location.protocol==='https:'?'wss:':'ws:';
 const socket=new WebSocket(protocol+'//'+location.host+'/api/live/'+A.bid);A.ws=socket;A.live=false;
 socket.onopen=()=>socket.send(JSON.stringify({token:A.token}));
 socket.onmessage=e=>{let msg;try{msg=JSON.parse(e.data)}catch{return}if(socket!==A.ws)return;A.live=true;connectionBanner();if(msg.type!=='connected'){
 if((msg.type==='order_created'&&A.tab==='cashier')||(msg.type==='status_changed'&&msg.payload?.status==='paid'&&A.tab==='kitchen'))beep();
 refresh(true)
 }};
 socket.onclose=()=>{if(socket===A.ws){A.live=false;connectionBanner();setTimeout(()=>{if(A.token&&A.ws===socket)connectWs()},4500)}};
 }catch{} }
function beep(){try{const Audio=window.AudioContext||window.webkitAudioContext;const a=new Audio(),o=a.createOscillator(),g=a.createGain();o.connect(g);g.connect(a.destination);o.frequency.value=830;g.gain.setValueAtTime(.08,a.currentTime);g.gain.exponentialRampToValueAtTime(.001,a.currentTime+.23);o.start();o.stop(a.currentTime+.23);setTimeout(()=>a.close(),400)}catch{}}
function connectionBanner(){if(demoMode){let b=$('#offline');b?.remove();const e=$('#connect-state');if(e){e.className='connection online';e.innerHTML='<span class="dot"></span> Demo local · No sincroniza dispositivos';}return;}const e=$('#connect-state');if(e){e.className='connection '+(A.online&&A.live?'online':'');e.innerHTML=`<span class="dot"></span>${A.online?(A.live?'Conectado en tiempo real':'Conexión parcial · actualizando'): 'Sin internet · no se enviarán pedidos'}`}let b=$('#offline');if(!A.online){if(!b){b=document.createElement('div');b.id='offline';b.className='offline-banner';b.textContent='Sin conexión. El carrito se conserva en este navegador; los pedidos no se envían hasta recuperar internet.';document.body.prepend(b)}}else b?.remove()}
window.addEventListener('offline',()=>{if(demoMode)return;A.online=false;connectionBanner()});window.addEventListener('online',()=>{if(demoMode)return;A.online=true;connectionBanner();refresh(true);connectWs()});
function savedraft(){try{if(A.bid)localStorage.setItem('ml-draft-'+A.bid,JSON.stringify({cart:A.cart,customer:A.customer,mode:A.mode,checkoutKey:A.checkoutKey}))}catch{window.demoStorageUnavailable=true}}
function restoredraft(){try{let d=JSON.parse(localStorage.getItem('ml-draft-'+A.bid)||'{}');A.cart=Array.isArray(d.cart)?d.cart:[];A.customer=d.customer||'';A.mode=d.mode||'here';A.checkoutKey=d.checkoutKey||null;} catch{A.cart=[]}}
async function refresh(quiet=false){if(!A.bid||!A.token||A.loading)return;try{
 const list=await Promise.all([call('/businesses/'+A.bid+'/products'),call('/businesses/'+A.bid+'/orders')]);
 A.products=list[0].products;let previous=A.orders;A.orders=list[1].orders;
 if(!quiet||(['cashier','kitchen','dashboard'].includes(A.tab) && !document.activeElement?.matches('input,textarea,select')))render();
 }catch(e){if(!quiet)toast(e.message,true)}}
const roleTabs=()=>A.role==='platform'?['dashboard','orders','cashier','kitchen','products','staff','audit','settings','platform']:A.role==='owner'?['dashboard','orders','cashier','kitchen','products','staff','audit','settings']:A.role==='cashier'?['cashier']:['kitchen'];
const names={orders:['✚','Pedidos'],cashier:['▣','Caja'],kitchen:['♨','Cocina'],dashboard:['▦','Reportes'],products:['☷','Productos'],staff:['♙','Empleados'],audit:['◷','Movimientos'],settings:['⚙','Configuración'],platform:['⌘','Panel general']};
const stat=o=>({pending:['Pendiente de pago','s-pending'],paid:['En preparación','s-paid'],ready:['Lista','s-ready'],delivered:['Entregada','s-delivered'],cancelled:['Cancelada','s-cancelled']}[o]||[o,'']);
const badge=o=>`<span class="status ${stat(o)[1]}">${stat(o)[0]}</span>`;
function render(){if(!A.bid)return;updateNav();if(!roleTabs().includes(A.tab))A.tab=roleTabs()[0];const b=getbiz();
 $('#root').innerHTML=`<div class="app"><aside class="sidebar"><div class="logo"><span>✳</span>Mesa Lista</div><nav class="nav">${roleTabs().map(x=>`<button data-nav="${x}" class="${A.tab===x?'active':''}"><span class="icon">${names[x][0]}</span>${names[x][1]}</button>`).join('')}</nav><div class="sidefoot"><div>${esc(A.title)}</div><div>Perfil: ${esc(A.role)}</div><p>${demoMode?'Demostración en este navegador · los permisos son simulados':'Piloto conectado al servidor'}</p></div></aside><div class="main"><header class="topbar"><div><small>${esc(A.title)} / ${esc(names[A.tab][1])}</small><h1>${esc(names[A.tab][1])}</h1></div><div class="top-actions"><span class="connection" id="connect-state"></span>${demoMode?`<label class="role-chooser">Perfil de prueba <select class="field" id="demo-role"><option value="owner" ${A.demoRole==='owner'?'selected':''}>Dueño</option><option value="cashier" ${A.demoRole==='cashier'?'selected':''}>Caja</option><option value="kitchen" ${A.demoRole==='kitchen'?'selected':''}>Cocina</option></select></label>`:''}${A.businesses.length>1?`<select class="field" id="bizselect" style="max-width:170px">${A.businesses.map(x=>`<option value="${esc(x.id)}" ${A.bid===x.id?'selected':''}>${esc(x.name)}</option>`).join('')}</select>`:''}${demoMode?(location.protocol==='file:'?'<span class="badge">HTML sin servidor</span>':'<a class="ghost small" href="/?modo=nube">Modo en línea →</a>'):'<a class="ghost small" href="/?modo=demo">← Demo local</a><button class="ghost small" data-action="logout">Salir</button>'}</div></header><main class="content">${demoMode&&window.demoStorageUnavailable?`<div class="notice warning" style="margin-bottom:20px"><b>Almacenamiento restringido</b> · El navegador no conservará la demo al cerrar. Exporta un respaldo desde Configuración.</div>`:''}${page()}</main></div></div>`;
 const select=$('#bizselect');if(select)select.onchange=e=>{A.bid=e.target.value;updateNav();A.tab=roleTabs()[0];restoredraft();connectWs();refresh()};
 const rolesel=$('#demo-role');if(rolesel)rolesel.onchange=e=>{A.demoRole=e.target.value;A.tab=roleTabs()[0];A.cashid='';A.expanded='';A.cart=[];A.checkoutKey=null;updateNav();refresh();};
 connectionBanner();
}
function head(title,subtitle,button=''){return `<div class="pagehead"><div><h2>${title}</h2><p>${subtitle}</p></div>${button}</div>`}
function lines(order){return `<ul class="order-lines">${order.items.map(i=>`<li><b>${i.quantity} × ${esc(i.name)}</b> <span class="muted">· ${mxn(i.subtotal_cents)}</span>${i.extras.length?`<small>+ ${i.extras.map(x=>esc(x.name)).join(' · ')}</small>`:''}${i.note?`<small>📝 ${esc(i.note)}</small>`:''}</li>`).join('')}</ul>`}
const total=()=>A.cart.reduce((s,i)=>s+i.subtotal_cents,0);
const getProduct=id=>A.products.find(p=>p.id===id);
function ordersPage(){return head('Nuevo pedido',demoMode?'Personaliza cada producto. Los datos de esta demo quedan en tu navegador.':'Personaliza cada producto. Los precios se validan en el servidor.')+`<div class="split"><div><div class="card" style="margin-bottom:16px"><input class="field" id="product-search" placeholder="Buscar en el menú..." oninput="document.querySelectorAll('[data-product-card]').forEach(c=>c.style.display=c.dataset.name.includes(this.value.toLocaleLowerCase('es'))?'':'none')"></div>${A.products.filter(p=>p.available).map(p=>{
 const open=A.expanded===p.id,selected=(p.extras||[]).filter(e=>A.checked.has(e.id)),sum=p.price_cents+selected.reduce((s,x)=>s+x.price_cents,0);
 return `<div class="product" data-product-card data-name="${esc((p.name+' '+p.category).toLocaleLowerCase('es'))}"><div class="product-bar" data-action="expand" data-id="${esc(p.id)}">${p.photo?`<img class="product-image" alt="" src="${esc(p.photo)}">`:'<div class="product-image">'+esc(p.emoji||'🍽️')+'</div>'}<div class="product-info"><b>${esc(p.name)}</b><small>${esc(p.category)} · ${esc(p.description)}</small></div><b>${mxn(p.price_cents)}</b><span>${open?'⌃':'⌄'}</span></div>${open?`<div class="product-expand"><div class="space"><b>Cantidad</b><div class="qty"><button data-action="minus">−</button><b>${A.qty}</b><button data-action="plus">＋</button></div></div>${p.extras.length?`<p class="label">Agrega extras</p><div class="chips">${p.extras.map(ex=>`<label class="chip"><input data-extra="${esc(ex.id)}" type="checkbox" ${A.checked.has(ex.id)?'checked':''}>${esc(ex.name)} · ${mxn(ex.price_cents)}</label>`).join('')}</div>`:''}<p class="label">Indicaciones para cocina</p><textarea id="item-note" class="field" rows="2" placeholder="Sin cebolla, poco hielo..." maxlength="200">${esc(A.note)}</textarea><div class="space" style="margin-top:12px"><b>${mxn(sum*A.qty)}</b><button class="btn" data-action="add-item" data-id="${esc(p.id)}">＋ Agregar</button></div></div>`:''}</div>`}).join('')||'<div class="notice">Aún no hay productos disponibles. Agrégalos desde Administración.</div>'}</div><div><div class="card" style="position:sticky;top:110px"><h3>🛒 Tu carrito <span class="badge">${A.cart.length}</span></h3>${A.cart.map((i,n)=>`<div class="space" style="border-bottom:1px solid var(--line);padding:9px 0"><div><b>${i.quantity} × ${esc(i.name)}</b><small class="muted" style="display:block">${esc(i.note)} ${i.extras.map(e=>esc(e.name)).join(' · ')}</small></div><div style="text-align:right"><b>${mxn(i.subtotal_cents)}</b><br><button class="ghost small" data-action="remove-item" data-index="${n}">Quitar</button></div></div>`).join('')||'<p class="muted">Toca un producto para comenzar.</p>'}<div class="space" style="margin:18px 0"><strong>Total</strong><strong style="font-size:22px">${mxn(total())}</strong></div><div class="chips" style="margin-bottom:12px"><label class="chip"><input type="radio" name="mode" value="here" ${A.mode==='here'?'checked':''}>🍽️ Comer aquí</label><label class="chip"><input type="radio" name="mode" value="takeout" ${A.mode==='takeout'?'checked':''}>🥡 Para llevar</label></div><input class="field" id="customer" maxlength="70" value="${esc(A.customer)}" placeholder="Nombre / referencia (opcional)"><button style="width:100%;margin-top:12px" class="btn" data-action="checkout" ${!A.cart.length||(!demoMode&&!A.online)?'disabled':''}>Confirmar pedido · ${mxn(total())}</button><p class="hint">${demoMode?'Este pedido se guardará únicamente en la demo local; ningún dispositivo externo lo recibirá.':'Si se pierde internet, tu carrito permanecerá guardado aquí. El cobro requiere confirmación del servidor.'}</p>${A.lastCreated?`<div class="notice"><b>Orden #${A.lastCreated.folio}</b> confirmada. <br>Ve a Caja para registrar el pago.</div>`:''}</div></div></div>`}
function orderCard(o,actions=''){return `<div class="order-card"><header><div><span class="queue-number">#${String(o.folio).padStart(3,'0')}</span> ${badge(o.status)}</div><b>${mxn(o.total_cents)}</b></header><small class="muted">${esc(o.customer||'Cliente')} · ${o.mode==='takeout'?'Para llevar':'Comer aquí'} · ${new Date(o.created_at).toLocaleTimeString('es-MX',{hour:'2-digit',minute:'2-digit'})}</small>${lines(o)}<div class="buttons">${actions}</div></div>`}
function cashier(){let pending=A.orders.filter(o=>o.status==='pending'),ready=A.orders.filter(o=>o.status==='ready');return head('Caja y cobros','Confirma el efectivo antes de enviar un pedido a la cocina.')+`<div class="grid cols3" style="margin-bottom:20px"><div class="card"><div class="muted">Pendientes</div><div class="stat">${pending.length}</div></div><div class="card"><div class="muted">Listos para entregar</div><div class="stat">${ready.length}</div></div><div class="card"><div class="muted">Importe por cobrar</div><div class="stat">${mxn(pending.reduce((s,i)=>s+i.total_cents,0))}</div></div></div><div class="split"><section>${pending.length?pending.map(o=>orderCard(o, A.cashid===o.id?`<div style="width:100%"><label class="label">Dinero recibido · Total ${mxn(o.total_cents)}</label><input class="field" type="number" min="0" step=".01" id="cash-received" value="${esc(A.received)}" placeholder="Ej. 200"><div class="space" style="margin:10px 0"><b>Te deben entregar ${mxn(o.total_cents)}</b><span id="change-label"></span></div><button class="btn" data-action="charge" data-id="${o.id}">Cobrar y enviar a cocina</button><button class="ghost" data-action="cash-close-panel">Cerrar</button></div>`:`<button class="btn" data-action="cash-open" data-id="${o.id}">Cobrar</button>${A.role==='cashier'?'':`<button class="danger" data-action="cancel" data-id="${o.id}">Cancelar</button>`}`)).join(''):'<div class="card muted">No hay órdenes por cobrar.</div>'}</section><section><div class="card"><h3>Listos para entregar</h3>${ready.map(o=>orderCard(o,`${A.role==='cashier'?'':`<button class="btn" data-action="deliver" data-id="${o.id}">✓ Entregada</button>`}`)).join('')||'<p class="muted">Sin órdenes listas.</p>'}</div><div class="card" style="margin-top:15px"><h3>Control de turno</h3><div id="shift-zone"><p class="muted">Consulta el turno abierto y registra entradas o salidas.</p><button class="ghost" data-action="shift">Abrir control de caja</button></div></div></section></div>`}
function kitchen(){const inprogress=A.orders.filter(o=>o.status==='paid').sort((a,b)=>a.created_at.localeCompare(b.created_at)),ready=A.orders.filter(o=>o.status==='ready');return head('Pantalla de cocina','Aquí aparecen solo órdenes cobradas. Los nuevos pedidos llegan sin recargar.')+`<div class="grid cols3" style="margin-bottom:20px"><div class="card"><span class="muted">En preparación</span><div class="stat">${inprogress.length}</div></div><div class="card"><span class="muted">Listas</span><div class="stat">${ready.length}</div></div><div class="card"><span class="muted">Conexión</span><div class="stat" style="font-size:20px">${A.live?'● En vivo':'Actualizando'}</div></div></div><div class="grid cols2">${inprogress.map(o=>{const mins=Math.max(0,Math.floor((Date.now()-Date.parse(o.paid_at||o.created_at))/60000));return `<div class="queue-card" style="border-left:5px solid ${mins>15?'#c74444':mins>9?'#eda844':'#42966d'}">${orderCard(o,`${A.role==='cashier'?'':`<button class="btn" data-action="ready" data-id="${o.id}">✓ Marcar lista</button>`}`)}<small class="muted">⏱️ ${mins} minutos desde cobro</small></div>`}).join('')||'<div class="card muted">No hay pedidos pagados pendientes de preparar.</div>'}</div>${ready.length?`<h3 style="margin-top:26px">✅ Listas para entregar</h3><div class="grid cols2">${ready.map(o=>orderCard(o,`${A.role==='cashier'?'':`<button class="ghost" data-action="deliver" data-id="${o.id}">Marcar entregada</button>`}`)).join('')}</div>`:''}`}
function dashboard(){const sold=A.orders.filter(o=>['paid','ready','delivered'].includes(o.status)),t=sold.reduce((n,o)=>n+o.total_cents,0);return head('Resumen y reportes','Ventas calculadas desde la base de datos del negocio.')+`<div class="grid cols3" style="margin-bottom:20px"><div class="card"><div class="muted">Ventas cargadas</div><div class="stat">${mxn(t)}</div></div><div class="card"><div class="muted">Órdenes cobradas</div><div class="stat">${sold.length}</div></div><div class="card"><div class="muted">Pendientes de cobrar</div><div class="stat">${A.orders.filter(o=>o.status==='pending').length}</div></div></div><div class="card"><div class="space"><h3>Reporte completo y Excel</h3><button class="btn" data-action="report">Actualizar reporte</button></div>${A.report?`<div class="grid cols2"><div><h3>Por día</h3>${Object.entries(A.report.by_day).slice(-10).map(([k,v])=>`<div class="space"><span>${k}</span><b>${mxn(v)}</b></div>`).join('')}</div><div><h3>Productos más vendidos</h3>${A.report.by_product.slice(0,10).map(p=>`<div class="space"><span>${esc(p.name)} · ${p.quantity} u.</span><b>${mxn(p.sales_cents)}</b></div>`).join('')}</div></div>`:'<p class="muted">Pulsa Actualizar para analizar el total histórico y descargar un reporte en Excel.</p>'}<p><button class="ghost" data-action="export-xlsx">⇩ Descargar Excel (.xlsx)</button></p></div>`}
function productsPage(){const readonly=A.role==='cashier';return head('Productos y menú',demoMode?'En el modo en línea, las fotos se guardarán en el servidor.':'Fotos y precios guardados en el servidor.',(readonly?'':`<button class="btn" data-action="newproduct">＋ Agregar producto</button>`))+`<div class="card scroll"><table class="table"><thead><tr><th>Producto</th><th>Categoría</th><th>Precio</th><th>Disponibilidad</th><th>Foto</th><th>Editar</th></tr></thead><tbody>${A.products.map(p=>`<tr><td><b>${esc(p.name)}</b><small class="muted" style="display:block">${esc(p.description)}</small></td><td>${esc(p.category)}</td><td>${mxn(p.price_cents)}</td><td>${p.available?'✓ Activo':'Agotado'}</td><td>${readonly?'Solo lectura':`<label class="ghost small">📷 Subir<input type="file" accept="image/jpeg,image/png,image/webp" data-upload="${p.id}" hidden></label>`}</td><td>${readonly?'—':`<button class="ghost small" data-action="editproduct" data-id="${p.id}">Editar</button>`}</td></tr>`).join('')}</tbody></table></div>`}
function staffPage(){const readonly=A.role==='cashier';return head('Empleados y permisos','El dueño define quién entra a Caja y quién puede ver Cocina.',(readonly?'':`<button class="btn" data-action="newstaff">＋ Nuevo empleado</button>`))+`<div class="card scroll"><table class="table"><thead><tr><th>Nombre</th><th>Correo</th><th>Rol</th><th>Acceso</th><th></th></tr></thead><tbody>${A.staff.map(s=>`<tr><td>${esc(s.display_name)}</td><td>${esc(s.email)}</td><td>${esc(s.role)}</td><td>${s.active?'Activo':'Desactivado'}</td><td>${!readonly&&s.role!=='owner'&&s.active?`<button class="danger small" data-action="deactivatestaff" data-id="${s.id}">Desactivar</button>`:'—'}</td></tr>`).join('')}</tbody></table></div>`}
function auditPage(){return head('Historial de movimientos','Quién hizo cada cambio y cuándo. Los eventos no se eliminan desde el panel.')+`<div class="card scroll"><table class="table"><thead><tr><th>Fecha</th><th>Persona</th><th>Acción</th><th>Detalle</th></tr></thead><tbody>${A.audit.map(x=>`<tr><td>${new Date(x.created_at).toLocaleString('es-MX')}</td><td>${esc(x.actor||'Sistema / público')}</td><td>${esc(x.action)}</td><td class="pre">${esc(x.details)}</td></tr>`).join('')}</tbody></table></div>`}
function platformPage(){if(!A.isPlatformAdmin && !demoMode)return head('Sin acceso','Este panel es exclusivo del administrador general.');return head('Administrador general','Control de todos los negocios, activaciones y cuentas.',`<a class="btn" href="/platform">Abrir panel general ↗</a>`)+`<div class="grid cols3">${A.businesses.map(b=>`<article class="card"><div class="muted">NEGOCIO</div><h3>${esc(b.name)}</h3><p class="muted">${esc(b.slug||'')} · ${esc(b.role)}</p><button class="ghost small" data-action="platform-select" data-id="${esc(b.id)}">Administrar negocio →</button></article>`).join('')}</div>`}
function settings(){const b=getbiz(),url=A.guestLink;if(A.role==='cashier')return head('Información del negocio','Consulta los datos sin permisos de edición.')+`<div class="grid cols2"><div class="card"><h3>${esc(b.name)}</h3><p class="muted">Enlace: ${esc(b.slug||'demo')}</p><p class="muted">Rol: Solo lectura</p></div><div class="card"><h3>QR público</h3>${demoMode?'<p>El QR requiere servidor.</p>':`<a class="ghost small" target="_blank" href="/pedido/${esc(b.slug)}">Consultar página del cliente ↗</a>`}</div></div>`;if(demoMode)return demoSettings(b);return head('Tu negocio','Personaliza los colores y comparte el menú público con código QR.')+`<div class="grid cols2"><div class="card"><h3>Identidad</h3><div style="margin-bottom:16px">${b.logo?`<img src="${esc(b.logo)}" alt="Logo actual" style="width:66px;height:66px;object-fit:contain;border-radius:14px;border:1px solid var(--line)">`:""}<label class="ghost small" style="margin-left:9px">📷 Cambiar logo<input type="file" accept="image/jpeg,image/png,image/webp" data-business-logo="1" hidden></label></div><form id="brandform"><label class="label">Nombre</label><input class="field" name="name" required minlength="2" value="${esc(b.name)}"><label class="label">Color principal</label><input name="color" type="color" value="${esc(b.color||'#177b62')}" style="height:55px;width:100%;border:0;background:none"><button class="btn" style="margin-top:13px">Guardar cambios</button></form></div><div class="card" style="text-align:center"><h3>QR para pedidos</h3><img class="qr" src="/api/public/${esc(b.slug)}/qr.png" alt="Código QR del menú"><p><a href="${esc(url)}" target="_blank">${esc(url)}</a></p><button class="ghost" data-action="copylink">Copiar enlace</button><p><a class="ghost small" href="/api/public/${esc(b.slug)}/qr.png" target="_blank">Abrir QR para imprimir</a> <a class="ghost small" href="/espera/${esc(b.slug)}" target="_blank">Pantalla de espera</a></p></div></div><div class="notice warning" style="margin-top:18px"><b>Seguridad y pagos:</b> los pedidos del QR no llegan a Cocina hasta que Caja confirme el pago. Este prototipo aún no tiene cobro de mensualidades automático.</div>`}
const page=()=>({orders:ordersPage,cashier,kitchen,dashboard,products:productsPage,staff:staffPage,audit:auditPage,settings,platform:platformPage})[A.tab]();
function modal(title,body,onSubmit){const cover=document.createElement('div');cover.id='modal';cover.style.cssText='position:fixed;inset:0;background:#0007;z-index:40;display:grid;place-items:center;padding:14px;overflow:auto';cover.innerHTML=`<div class="card" style="width:min(540px,100%);max-height:92vh;overflow:auto"><div class="space"><h3>${title}</h3><button class="ghost small" data-close="1">Cerrar ✕</button></div><form id="modalform">${body}<div class="space" style="margin-top:20px"><button type="button" class="ghost" data-close="1">Cancelar</button><button class="btn">Guardar</button></div></form></div>`;document.body.appendChild(cover);cover.querySelectorAll('[data-close]').forEach(x=>x.onclick=()=>cover.remove());cover.querySelector('form').onsubmit=async e=>{e.preventDefault();try{await onSubmit(new FormData(e.target));cover.remove()}catch(x){toast(x.message,true)}}}
function productModal(p){modal(p?'Editar producto':'Nuevo producto',`<label class="label">Nombre</label><input class="field" name="name" required value="${esc(p?.name||'')}"><label class="label">Categoría</label><input class="field" name="category" required value="${esc(p?.category||'Comidas')}"><label class="label">Descripción</label><textarea class="field" name="description">${esc(p?.description||'')}</textarea><label class="label">Precio en pesos</label><input class="field" type="number" min="0" step=".01" name="price" required value="${p?(p.price_cents/100).toFixed(2):''}"><label class="label">Extras (uno por línea, nombre | precio MXN)</label><textarea class="field" name="extras" rows="3">${esc((p?.extras||[]).map(x=>x.name+' | '+(x.price_cents/100).toFixed(2)).join('\n'))}</textarea><label class="chip"><input type="checkbox" name="available" ${!p||p.available?'checked':''}> Disponible</label>`,async f=>{
 const cents=Math.round(Number(f.get('price'))*100);if(!Number.isInteger(cents)||cents<0)throw Error('Precio inválido');
 let extras=String(f.get('extras')||'').split('\n').map(x=>x.trim()).filter(Boolean).map(x=>{let t=x.split('|');let price=Math.round(Number(t.slice(1).join('|').trim())*100);if(!t[0]?.trim()||!Number.isInteger(price)||price<0)throw Error('Formato de extras inválido');const saved=p?.extras.find(z=>z.name===t[0].trim());return{id:saved?.id||uuid(),name:t[0].trim(),price_cents:price}});
 const data={name:String(f.get('name')).trim(),category:String(f.get('category')).trim(),description:String(f.get('description')).trim(),price_cents:cents,extras,available:f.has('available')};
 await call('/businesses/'+A.bid+'/products'+(p?'/'+p.id:''),{method:p?'PUT':'POST',body:JSON.stringify(data)});toast('Producto guardado');await refresh()});}
function staffModal(){modal('Agregar empleado',`<label class="label">Nombre</label><input class="field" name="name" required><label class="label">Correo</label><input class="field" type="email" name="email" required><label class="label">Contraseña temporal (12+ caracteres)</label><input class="field" type="password" name="password" required minlength="12"><label class="label">Permiso</label><select class="field" name="role"><option value="cashier">Caja</option><option value="kitchen">Cocina</option></select>`,async f=>{await call('/businesses/'+A.bid+'/staff',{method:'POST',body:JSON.stringify(Object.fromEntries(f))});toast('Empleado creado');await loadStaff()})}
async function loadStaff(){try{A.staff=(await call('/businesses/'+A.bid+'/staff')).staff;render()}catch(x){toast(x.message,true)}}
async function loadAudit(){try{A.audit=(await call('/businesses/'+A.bid+'/audit')).events;render()}catch(x){toast(x.message,true)}}
async function loadReport(){try{A.report=await call('/businesses/'+A.bid+'/reports');render()}catch(x){toast(x.message,true)}}
async function request(method,path,body){A.loading=true;try{const r=await call(path,{method,body:JSON.stringify(body)});return r}finally{A.loading=false;await refresh()}}
function stayPage(tab){A.tab=tab;render();if(tab==='staff')loadStaff();if(tab==='audit')loadAudit();if(tab==='dashboard')loadReport();}
async function handle(action,e){const el=e.target.closest('[data-action]');const id=el?.dataset.id;
 const limited=['checkout','newproduct','editproduct','newstaff','deactivatestaff','cancel','ready','deliver','demo-reset'];
 const edit=['newproduct','editproduct','newstaff','deactivatestaff','cancel','ready','deliver','demo-reset'];
 if(A.role==='cashier' && limited.includes(action)){toast('Este perfil solo puede consultar y cobrar. No puede crear ni modificar pedidos.',true);return;}
 if(A.role==='kitchen' && !['ready','deliver','logout'].includes(action)){toast('Solo disponible para personal autorizado.',true);return;}
 if(!['owner','platform'].includes(A.role) && edit.includes(action) && A.role!=='kitchen'){toast('Solo el dueño o administrador puede modificar datos.',true);return;}
 
 try{switch(action){
 case 'logout':logout();break;
 case 'expand':A.expanded=A.expanded===id?'':id;A.checked=new Set();A.qty=1;A.note='';render();break;
 case 'minus':A.note=$('#item-note')?.value||'';A.qty=Math.max(1,A.qty-1);render();break;
 case 'plus':A.note=$('#item-note')?.value||'';A.qty=Math.min(99,A.qty+1);render();break;
 case 'add-item':{
 const p=getProduct(id);if(!p)return;const extras=p.extras.filter(x=>A.checked.has(x.id));A.checkoutKey=null;A.cart.push({product_id:p.id,name:p.name,quantity:A.qty,extras,extra_ids:extras.map(x=>x.id),note:$('#item-note')?.value||'',subtotal_cents:A.qty*(p.price_cents+extras.reduce((s,x)=>s+x.price_cents,0))});A.expanded='';A.note='';A.checked=new Set();savedraft();render();break;}
 case 'remove-item':A.checkoutKey=null;A.cart.splice(Number(el.dataset.index),1);savedraft();render();break;
 case 'checkout':{
  if(!A.cart.length)return;A.customer=$('#customer')?.value||'';savedraft();const key=A.checkoutKey||uuid();A.checkoutKey=key;savedraft();
  const result=await request('POST','/businesses/'+A.bid+'/orders',{lines:A.cart.map(i=>({product_id:i.product_id,quantity:i.quantity,extra_ids:i.extra_ids,note:i.note})),customer:A.customer,mode:A.mode,client_key:key});
  A.lastCreated=result.order;A.cart=[];A.customer='';A.checkoutKey=null;savedraft();toast('Pedido #'+result.order.folio+' creado');render();break;}
 case 'cash-open':A.cashid=id;A.received='';render();break;
 case 'cash-close-panel':A.cashid='';render();break;
 case 'charge':{
 const o=A.orders.find(x=>x.id===id);const n=Math.round(Number($('#cash-received')?.value||0)*100);
 if(!o||!Number.isFinite(n)||n<o.total_cents)throw Error('Falta dinero para completar el cobro');
 const result=await request('POST','/businesses/'+A.bid+'/orders/'+id+'/status',{status:'paid',received_cents:n});A.cashid='';toast('Cobrado. Cambio: '+mxn(result.change_cents));render();break;}
 case 'cancel':if(confirm('¿Cancelar esta orden pendiente?'))await request('POST','/businesses/'+A.bid+'/orders/'+id+'/status',{status:'cancelled'});break;
 case 'ready':await request('POST','/businesses/'+A.bid+'/orders/'+id+'/status',{status:'ready'});toast('Orden lista');break;
 case 'deliver':await request('POST','/businesses/'+A.bid+'/orders/'+id+'/status',{status:'delivered'});toast('Orden entregada');break;
 case 'platform-select':A.bid=id;updateNav();A.tab='dashboard';restoredraft();connectWs();await refresh();break;
 case 'newproduct':productModal();break;
 case 'editproduct':productModal(getProduct(id));break;
 case 'newstaff':staffModal();break;
 case 'deactivatestaff':if(confirm('¿Revocar el acceso de este empleado?')){await request('POST','/businesses/'+A.bid+'/staff/'+id+'/deactivate',{});loadStaff()}break;
 case 'report':await loadReport();break;
 case 'export-xlsx':{if(demoMode){const rep=demoReport(demoLoad(),A.bid);const csv=['Sección,Fecha o producto,Valor','Total,,"'+(rep.total_cents/100).toFixed(2)+'"',...Object.entries(rep.by_day).map(([k,v])=>'Día,'+k+','+(v/100).toFixed(2)),...rep.by_product.map(p=>'Producto,"'+p.name.replace(/"/g,'""')+'",'+(p.sales_cents/100).toFixed(2))].join('\n');downloadDemoBlob('Mesa_Lista_Reporte_Demo.csv',new Blob(['\uFEFF'+csv],{type:'text/csv;charset=utf-8'}));break;}let r=await fetch('/api/businesses/'+A.bid+'/reports.xlsx',{headers:{Authorization:'Bearer '+A.token}});if(!r.ok)throw Error('No se pudo generar Excel');let blob=await r.blob();let url=URL.createObjectURL(blob);let a=document.createElement('a');a.href=url;a.download='Mesa_Lista_Reporte.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);break;}
 case 'copylink':if(demoMode)throw Error('El enlace público QR necesita un servidor publicado');await navigator.clipboard.writeText(A.guestLink);toast('Enlace copiado');break;
 case 'shift':await shiftModal();break;
 case 'demo-export':downloadDemoBlob('Mesa_Lista_Datos_Demo_v0.9.json',new Blob([JSON.stringify(demoLoad(),null,2)],{type:'application/json'}));toast('Respaldo de demo exportado');break;
 case 'demo-reset':if(confirm('¿Borrar únicamente los datos de demostración de Mesa Lista v0.9 en este navegador?')){demoMemory=demoSample();demoSave();A.cart=[];A.lastCreated=null;A.tab='orders';A.bid=demoMemory.businesses[0].id;await refresh();toast('Datos de demo restablecidos');}break;
 }}catch(x){toast(x.message,true)} }
async function submitCashMovement(bid,shiftId,kind,amount,note){
 const key='kt-cash-movement:'+bid;
 const values={shift_id:shiftId,kind,amount_cents:amount,note:String(note).trim()};
 const pending=JSON.parse(sessionStorage.getItem(key)||'null');
 if(pending&&JSON.stringify(pending.values)!==JSON.stringify(values))
  throw Error('Hay un movimiento sin confirmar: '+pending.values.kind+' '+mxn(pending.values.amount_cents)+' · '+pending.values.note+'. Reintenta esos mismos datos antes de registrar otro.');
 const operation=pending||{values,client_key:uuid()};
 // Persist before sending: a lost response/reload must reuse the same key.
 sessionStorage.setItem(key,JSON.stringify(operation));
 try{
  const result=await call('/businesses/'+bid+'/shift/movement',{method:'POST',body:JSON.stringify({...values,client_key:operation.client_key})});
  sessionStorage.removeItem(key);
  return result;
 }catch(error){
  // An explicit 4xx rejection did not commit a new movement. Network/5xx stays pending.
  if(error.status>=400&&error.status<500)sessionStorage.removeItem(key);
  throw error;
 }
}
async function shiftModal(){const movementBid=A.bid;
 const pendingMove=JSON.parse(sessionStorage.getItem('kt-cash-movement:'+movementBid)||'null');
 if(pendingMove){const v=pendingMove.values;modal('Confirmar movimiento pendiente',`<p>Se perdió la confirmación de ${v.kind==='out'?'un retiro':'una entrada'} por ${mxn(v.amount_cents)}.</p><p>${esc(v.note)}</p><p>Pulsa Guardar para comprobar el mismo movimiento sin duplicarlo.</p>`,async()=>{await submitCashMovement(movementBid,v.shift_id,v.kind,v.amount_cents,v.note);toast('Movimiento confirmado');await refresh()});return;}
 let data=await call('/businesses/'+movementBid+'/shift'),s=data.shift;if(!s){modal('Abrir turno',`<label class="label">Efectivo inicial MXN</label><input class="field" name="opening" min="0" step=".01" type="number" required value="0">`,async f=>{await request('POST','/businesses/'+A.bid+'/shift/open',{opening_cents:Math.round(Number(f.get('opening'))*100)});toast('Turno abierto')});return}
 if(s.closed_at){toast('El último turno está cerrado. Abre un nuevo turno desde el siguiente menú.');modal('Abrir un nuevo turno',`<p>El anterior terminó el ${new Date(s.closed_at).toLocaleString('es-MX')}</p><label class="label">Efectivo inicial MXN</label><input class="field" name="opening" type="number" step=".01" min="0" required value="0">`,async f=>{await request('POST','/businesses/'+A.bid+'/shift/open',{opening_cents:Math.round(Number(f.get('opening'))*100)});toast('Turno abierto')});return}
 modal('Turno abierto',`<div class="notice">Fondo inicial: <b>${mxn(s.opening_cents)}</b><br>Esperado en caja: <b>${mxn(s.expected_cents)}</b></div><label class="label">Acción</label><select class="field" name="kind"><option value="in">Entrada de efectivo</option><option value="out">Retiro / gasto</option><option value="close">Cerrar turno</option></select><label class="label">Importe (MXN)</label><input class="field" name="amount" type="number" min="0" step=".01" required><label class="label">Motivo (para entradas o retiros)</label><input class="field" name="note" value="Movimiento de efectivo">`,async f=>{const kind=f.get('kind'),v=Math.round(Number(f.get('amount'))*100);if(kind==='close'){const res=await request('POST','/businesses/'+A.bid+'/shift/close',{counted_cents:v});toast('Diferencia de caja: '+mxn(res.difference_cents));}else{await submitCashMovement(movementBid,s.id,kind,v,f.get('note'));toast('Movimiento registrado');await refresh()}});
}
document.addEventListener('click',e=>{const nav=e.target.closest('[data-nav]');if(nav){stayPage(nav.dataset.nav);return}const target=e.target.closest('[data-action]');if(target){e.preventDefault();handle(target.dataset.action,e)}});
document.addEventListener('change',async e=>{if(e.target.matches('[data-extra]')){A.note=$('#item-note')?.value||'';if(e.target.checked)A.checked.add(e.target.dataset.extra);else A.checked.delete(e.target.dataset.extra);render()}if(e.target.matches('[name="mode"]')){A.mode=e.target.value;A.customer=$('#customer')?.value||'';A.checkoutKey=null;savedraft();render()}if(e.target.matches('[data-business-logo]')){if(A.role==='cashier'){toast('Solo lectura',true);return;}if(demoMode){toast('Las fotos requieren un servidor. Esta demo no las sube.',true);e.target.value='';return;}const file=e.target.files?.[0];if(!file)return;try{const fd=new FormData();fd.append('file',file);const r=await fetch('/api/businesses/'+A.bid+'/logo',{method:'POST',headers:{Authorization:'Bearer '+A.token},body:fd});const d=await r.json();if(!r.ok)throw Error(d.detail||'Error al subir el logo');getbiz().logo=d.url;toast('Logo actualizado');render()}catch(x){toast(x.message,true)}}if(e.target.matches('[data-upload]')){if(A.role==='cashier'){toast('Solo lectura',true);return;}if(demoMode){toast('La carga de fotos se prueba en el modo conectado.',true);e.target.value='';return;}const file=e.target.files?.[0];if(!file)return;try{const fd=new FormData();fd.append('file',file);const r=await fetch('/api/businesses/'+A.bid+'/products/'+e.target.dataset.upload+'/photo',{method:'POST',headers:{Authorization:'Bearer '+A.token},body:fd});const d=await r.json();if(!r.ok)throw Error(d.detail||'Error de imagen');toast('Foto guardada en servidor');await refresh()}catch(x){toast(x.message,true)}}});
document.addEventListener('input',e=>{if(e.target.matches('#customer')){A.customer=e.target.value;savedraft()}if(e.target.matches('#cash-received')){A.received=e.target.value;let o=A.orders.find(x=>x.id===A.cashid),n=Math.round(Number(e.target.value)*100),diff=n-(o?.total_cents||0);const t=$('#change-label');if(t)t.textContent=diff>=0?'Cambio: '+mxn(diff):'Faltan: '+mxn(-diff);}if(e.target.matches('#item-note'))A.note=e.target.value});
document.addEventListener('submit',async e=>{if(e.target.id!=='brandform')return;e.preventDefault();if(A.role==='cashier'){toast('Solo lectura',true);return;}const f=new FormData(e.target);try{await request('PUT','/businesses/'+A.bid+'/branding',{name:String(f.get('name')),color:String(f.get('color'))});const x=getbiz();x.name=f.get('name');x.color=f.get('color');render();toast('Identidad actualizada')}catch(x){toast(x.message,true)}});
if('serviceWorker'in navigator&&location.protocol!=='file:')navigator.serviceWorker.register('/sw.js').catch(()=>{});

function downloadDemoBlob(name,blob){const a=document.createElement('a'),url=URL.createObjectURL(blob);a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1500)}
function demoSettings(b){return head('Configuración · Demo local','Aquí personalizas el negocio solo para este navegador.')+`<div class="notice warning" style="margin-bottom:16px"><b>⚠️ No es una cuenta comercial</b><p>Los cambios de esta demostración se guardan en este navegador. No hay QR público ni sincronización con teléfonos de clientes.</p></div><div class="grid cols2"><div class="card"><h3>Identidad de prueba</h3><form id="brandform"><label class="label">Negocio</label><input class="field" name="name" required value="${esc(b.name)}"><label class="label">Color</label><input class="field" type="color" name="color" value="${esc(b.color)}"><button class="btn" style="margin-top:15px" type="submit">Guardar cambios</button></form></div><div class="card"><h3>Datos de demostración</h3><p class="muted">Puedes descargar una copia JSON de esta demo. No contiene datos del servidor ni importa automáticamente datos de v0.8.</p><button class="ghost" data-action="demo-export">⬇ Exportar respaldo</button><p class="muted" style="margin-top:20px">Restablecer solo esta versión de prueba:</p><button class="danger" data-action="demo-reset">Restablecer demo</button></div></div>`}

window.addEventListener('load',()=>{init();});


