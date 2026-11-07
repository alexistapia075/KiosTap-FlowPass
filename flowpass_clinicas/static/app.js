(()=>{
'use strict';
const $=id=>document.getElementById(id);
const state={user:null,csrf:'',services:[],staff:[],bookings:[],tab:'agenda'};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=c=>new Intl.NumberFormat('es-MX',{style:'currency',currency:'MXN'}).format(Number(c||0)/100);
const today=()=>{const now=new Date();return [now.getFullYear(),String(now.getMonth()+1).padStart(2,'0'),String(now.getDate()).padStart(2,'0')].join('-');};
let banner;
function notice(message,error=false){
  const n=$('notice');n.textContent=message;n.classList.toggle('error',error);n.classList.remove('hidden');
  clearTimeout(banner);banner=setTimeout(()=>n.classList.add('hidden'),6000);
}
async function api(path,method='GET',body){
  const res=await fetch('/api/'+path,{
    method,credentials:'same-origin',cache:'no-store',
    headers:{...(method==='GET'?{}:{'X-CSRF-Token':state.csrf,'Content-Type':'application/json'})},
    body:body===undefined?undefined:JSON.stringify(body)
  });
  let data={};
  try{data=await res.json()}catch{}
  if(!res.ok){
    if(res.status===401&&state.user)showLogin();
    throw Error(typeof data.detail==='string'?data.detail:('Error de solicitud: '+res.status));
  }
  return data;
}
function showLogin(){
  state.user=null;state.csrf='';state.bookings=[];state.staff=[];state.services=[];
  $('application').classList.add('hidden');$('account').classList.add('hidden');$('login-panel').classList.remove('hidden');
}
function showApp(user,csrf){
  state.user=user;state.csrf=csrf;$('who').textContent=user.name+' · '+({admin:'Administración',reception:'Recepción',professional:'Profesional'}[user.role]||user.role);
  $('account').classList.remove('hidden');$('login-panel').classList.add('hidden');$('application').classList.remove('hidden');
  document.querySelectorAll('[data-permit="admin"]').forEach(x=>x.classList.toggle('hidden',user.role!=='admin'));
  document.querySelectorAll('[data-permit="cash"]').forEach(x=>x.classList.toggle('hidden',user.role==='professional'));
  $('new-booking-panel').classList.toggle('hidden',user.role==='professional');
  if(user.role==='professional')selectTab('agenda');
}
function selectTab(tab){
  if(state.user?.role==='professional'&&!['agenda','recepcion'].includes(tab))return;
  if(state.user?.role!=='admin'&&tab==='config')return;
  state.tab=tab;document.querySelectorAll('[data-tab]').forEach(x=>x.classList.toggle('active',x.dataset.tab===tab));
  document.querySelectorAll('.tab-pane').forEach(x=>x.classList.toggle('hidden',x.id!=='tab-'+tab));
}
function empty(text){return '<div class="empty">'+esc(text)+'</div>'}
function selectOptions(){
  const services=state.services.filter(s=>s.active);
  const professionals=state.staff.filter(s=>s.role==='professional'&&s.active);
  $('booking-service').innerHTML=services.map(x=>'<option value="'+esc(x.id)+'">'+esc(x.name)+' · '+money(x.price_cents)+'</option>').join('');
  $('booking-professional').innerHTML=professionals.map(x=>'<option value="'+esc(x.id)+'">'+esc(x.name)+'</option>').join('');
}
function row(b,context){
 const tags={scheduled:'Programada',checked_in:'En recepción',completed:'Completada',cancelled:'Cancelada',no_show:'No asistió'};
 const act=[];
 if(context==='agenda'&&b.status==='scheduled'&&state.user?.role!=='professional'){
   act.push(['remind','Copiar recordatorio']);
 }
 if(context==='reception'){
   if(b.status==='scheduled'){
    act.push(['checked_in','Llegó'],['no_show','No asistió'],['cancelled','Cancelar']);
   }
   if(b.status==='checked_in')act.push(['completed','Completar']);
   if(state.user?.role==='professional'){
     const idx=act.findIndex(x=>x[0]!=='completed');if(idx>=0)act.splice(idx,act.length);
   }
 }
 if(context==='cash'&&b.status==='completed'&&!b.payment_id){
   act.push(['charge-cash','Cobrar efectivo'],['charge-card','Tarjeta'],['charge-transfer','Transferencia']);
 }
 const actions=act.length?'<div class="actions">'+act.map(([v,t])=>'<button class="ghost" data-action="'+v+'" data-booking="'+esc(b.id)+'">'+esc(t)+'</button>').join('')+'</div>':'';
 return '<div class="item"><div><strong>'+esc(b.start_time)+' · '+esc(b.client_alias)+'</strong>'+
 '<small>'+esc(b.service)+' · '+esc(b.professional)+' · '+esc(tags[b.status]||b.status)+'</small>'+
 (b.payment_id?'<small>Pago registrado</small>':'')+'</div>'+actions+'</div>';
}
function render(){
 const all=state.bookings;
 $('count-bookings').textContent=all.length;
 $('count-checkin').textContent=all.filter(b=>b.status==='checked_in').length;
 $('count-complete').textContent=all.filter(b=>b.status==='completed').length;
 $('agenda-list').innerHTML=all.length?all.map(b=>row(b,'agenda')).join(''):empty('No hay citas para esta fecha');
 $('reception-list').innerHTML=all.length?all.map(b=>row(b,'reception')).join(''):empty('No hay turnos para esta fecha');
 $('cash-list').innerHTML=all.length?all.map(b=>row(b,'cash')).join(''):empty('No hay operaciones');
 $('services-list').innerHTML=state.services.length?state.services.map(s=>'<div class="item"><div><strong>'+esc(s.name)+'</strong><small>'+esc(s.minutes)+' minutos · '+money(s.price_cents)+'</small></div></div>').join(''):empty('Aún no hay servicios');
 $('staff-list').innerHTML=state.staff.length?state.staff.map(s=>'<div class="item"><div><strong>'+esc(s.name)+'</strong><small>'+esc(s.role==='professional'?'Profesional':'Recepción')+'</small></div></div>').join(''):empty('Aún no hay personal');
 selectOptions();
}
async function refresh(){
 if(!state.user)return;
 const [ss,team,book]=await Promise.all([api('services'),api('staff'),api('bookings?day='+encodeURIComponent($('day').value))]);
 state.services=ss.services||[];state.staff=team.staff||[];state.bookings=book.bookings||[];render();
 if(state.user.role!=='professional'){
   const rep=await api('report?from_day='+encodeURIComponent($('day').value)+'&to_day='+encodeURIComponent($('day').value));
   $('report-revenue').textContent=money(rep.gross_cents);
   $('report-detail').textContent=money(rep.gross_cents);
   $('report-payments').textContent=rep.payments;
 }else{
   $('report-revenue').textContent='—';
 }
}
async function action(fn){try{await fn()}catch(e){notice(e.message,true)}}
$('day').value=today();
$('login-form').addEventListener('submit',e=>{e.preventDefault();action(async()=>{
 const form=new FormData(e.target);
 const result=await api('login','POST',{username:String(form.get('username')).trim().toLowerCase(),password:String(form.get('password'))});
 e.target.reset();showApp(result.user,result.csrf);await refresh();notice('Sesión iniciada');
});});
$('logout').addEventListener('click',()=>action(async()=>{await api('logout','POST',{});showLogin()}));
$('refresh').addEventListener('click',()=>action(refresh));
$('day').addEventListener('change',()=>action(refresh));
document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>selectTab(b.dataset.tab)));
$('booking-form').addEventListener('submit',e=>{e.preventDefault();action(async()=>{
 const v=Object.fromEntries(new FormData(e.target).entries());
 const response=await api('bookings','POST',{...v,day:$('day').value});
 e.target.elements.client_alias.value='';await refresh();notice('Cita registrada: '+response.id.slice(0,8));
});});
$('service-form').addEventListener('submit',e=>{e.preventDefault();action(async()=>{
 const d=Object.fromEntries(new FormData(e.target).entries());
 await api('services','POST',{name:d.name,minutes:Number(d.minutes),price_cents:Math.round(Number(d.price)*100)});
 e.target.reset();await refresh();notice('Servicio creado');
});});
$('staff-form').addEventListener('submit',e=>{e.preventDefault();action(async()=>{
 const d=Object.fromEntries(new FormData(e.target).entries());
 await api('staff','POST',d);e.target.reset();await refresh();notice('Cuenta creada');
});});
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-action][data-booking]');if(!b)return;
 const id=b.dataset.booking,op=b.dataset.action;
 action(async()=>{
   if(op==='remind'){
     const booking=state.bookings.find(x=>x.id===id);
     if(!booking)throw Error('No se encontró la cita');
     const message='Hola, te recordamos tu cita del '+booking.day+
       ' a las '+booking.start_time+' con '+booking.professional+
       '. Responde a tu consultorio para confirmar tu asistencia.';
     if(!navigator.clipboard)throw Error('No se pudo acceder al portapapeles; copia el recordatorio manualmente');
     await navigator.clipboard.writeText(message);
     notice('Recordatorio copiado. Envíalo manualmente al cliente; no se envía automáticamente.');
     return;
   }
   if(op.startsWith('charge-')){
     await api('bookings/'+encodeURIComponent(id)+'/charge','POST',{method:op.slice(7)});
     notice('Cobro registrado');
   }else{
     await api('bookings/'+encodeURIComponent(id)+'/status','POST',{status:op});
     notice('Estado actualizado');
   }
   await refresh();
 });
});
(async()=>{try{const session=await api('session');showApp(session.user,session.csrf);await refresh();}catch{showLogin()}})();
})();