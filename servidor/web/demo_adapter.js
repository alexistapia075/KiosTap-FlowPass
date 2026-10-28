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
  if(route==='/staff'&&method==='GET'){demoRequire(['owner']);return {staff:data.staff.filter(s=>s.business_id===bid)}};
  if(route==='/audit'&&method==='GET'){demoRequire(['owner']);return {events:data.audit.filter(a=>a.business_id===bid).slice(0,100)}};
  if(route==='/reports'&&method==='GET'){demoRequire(['owner']);return demoReport(data,bid)};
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
