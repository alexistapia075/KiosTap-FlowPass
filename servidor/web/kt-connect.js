'use strict';
const $=id=>document.getElementById(id);
let session,tab,editing,sequence=0;
const tell=s=>$('note').textContent=s;
const date=s=>new Date(s).toLocaleString('es-MX',{dateStyle:'medium',timeStyle:'short'});
function add(parent,tag,value,cls=''){
 const el=document.createElement(tag);
 el.textContent=value;el.className=cls;parent.append(el);return el;
}
function clear(){
 session=null;sequence++;tab=null;
 $('entry').hidden=false;$('out').hidden=true;$('app').hidden=true;
 for(const el of document.forms)el.reset();
 for(const el of document.querySelectorAll('dialog[open]'))el.close();
 for(const id of ['thread','invites','business','events','members','assignment','greeting','key','tabs'])$(id).replaceChildren();
}
async function request(path,method='GET',data){
 const r=await fetch('/api/'+path,{method,cache:'no-store',headers:{'Content-Type':'application/json','X-KT-Connect':'1'},body:data?JSON.stringify(data):undefined});
 if(r.status===401||(r.status===403&&session)){clear();$('out').hidden=r.status===401}
 const result=await r.json();
 if(!r.ok)throw Error(typeof result.detail==='string'?result.detail:'Revisa los datos e inténtalo de nuevo.');
 return result;
}
async function run(btn,fn){
 if(btn?.disabled)return;
 if(btn)btn.disabled=true;
 tell('');
 try{await fn()}catch(e){
  if($('editor').open)$('editorError').textContent=e.message;
  else tell(e.message);
 }finally{if(btn)btn.disabled=false}
}
function form(id,fn){
 const f=$(id);
 f.onsubmit=e=>{
  e.preventDefault();
  run(f.querySelector('button'),()=>fn(Object.fromEntries(new FormData(f)),f));
 };
}
function row(host,title,detail){
 const el=add(host,'div','','entry'),span=add(el,'span',title);
 add(span,'small',detail);
 return el;
}
function button(host,label,fn,cls='sub'){
 const btn=add(host,'button',label,cls);
 btn.onclick=()=>run(btn,fn);return btn;
}
const sections={messages:'Mensajes',licenses:'Licencias',accounts:'Alta de negocio',team:'Equipo',pending:'Invitaciones',history:'Actividad',empty:'Inicio'};
function select(id){
 tab=id;sequence++;
 for(const item of Object.keys(sections))$(item).hidden=item!==id;
 for(const btn of $('tabs').children)btn.setAttribute('aria-pressed',String(btn.dataset.page===id));
 if(id==='messages')return thread();
}
const business=()=>$('business').value;
const company=()=>session.businesses.find(b=>b.id===business());
const target=()=>company().name+' · '+company().slug;
const url=()=> 'connect/'+encodeURIComponent(business());
async function thread(){
 const stamp=++sequence;
 $('thread').textContent='Cargando conversación…';
 const list=await request(url()+'/messages');
 if(sequence!==stamp)return;
 $('thread').replaceChildren();
 if(!list.length)add($('thread'),'p','Aún no hay mensajes.');
 for(const msg of list){
  const sent=msg.sender_role==='platform';
  const bubble=add($('thread'),'div','',sent?'bubble sent':'bubble');
  add(bubble,'small',(sent?'KiosTap':company().name)+' · '+date(msg.created_at));
  bubble.append(document.createTextNode(msg.body));
 }
 $('thread').scrollTop=$('thread').scrollHeight;
}
async function refresh(){
 const previous=business();
 const data=await request('connect/me');
 session=data;
 $('app').hidden=false;$('out').hidden=false;$('entry').hidden=true;
 $('greeting').textContent='Hola, '+data.name;
 const g=data.rights,has=data.businesses.length>0;
 $('business').replaceChildren();
 for(const b of data.businesses)add($('business'),'option',b.name+' · '+b.slug).value=b.id;
 if(data.businesses.some(b=>b.id===previous))$('business').value=previous;
 if(previous!==business()){$('send').reset();$('activate').reset()}
 $('business').disabled=!has;
 $('hint').textContent=has?data.businesses.length+' en tu lista':'Sin negocios asignados';
 const visible=[has&&g.message&&'messages',has&&g.activate&&'licenses',g.create&&'accounts',g.admin&&'team',g.create&&'pending',g.admin&&'history'].filter(Boolean);
 if(!visible.length)visible.push('empty');
 $('tabs').replaceChildren();
 for(const id of visible)button($('tabs'),sections[id],()=>select(id),'').dataset.page=id;
 $('invites').replaceChildren();$('members').replaceChildren();$('events').replaceChildren();
 if(!data.pending.length)add($('invites'),'p','No hay invitaciones pendientes.');
 for(const inv of data.pending){
  const el=row($('invites'),inv.email,(inv.kind==='owner'?'Dueño':'Equipo')+' · Vence '+date(inv.expires*1000));
  button(el,'Cancelar',async()=>{
   if(confirm('¿Cancelar la invitación de '+inv.email+'?')){
    await request('connect/invites/'+inv.id,'DELETE');await refresh();
   }
  },'warn');
 }
 for(const m of data.team||[]){
  const el=row($('members'),m.name,m.email+' · '+m.businesses.length+' negocios');
  const actions=add(el,'div','','row');
  button(actions,'Permisos',()=>edit(m));
  button(actions,'Revocar',async()=>{
   if(!confirm('¿Desactivar a '+m.name+' y cerrar sus sesiones? También se cancelarán sus invitaciones.'))return;
   await request('connect/team/'+m.uid,'DELETE');await refresh();
  },'warn');
 }
 const names={invite_owner:'Invitación de negocio',invite_team:'Invitación de equipo',cancel:'Invitación cancelada',enroll_team:'Alta de trabajador',enroll_owner:'Alta de negocio',message:'Mensaje enviado',activate:'Licencia activada',permissions:'Permisos modificados',revoke:'Acceso revocado'};
 for(const e of data.events||[]){
  const name=data.businesses.find(b=>b.id===e.target)?.name||data.team.find(t=>t.uid===e.target)?.name;
  row($('events'),names[e.kind]||e.kind,e.name+' · '+date(e.created)+(name?' · '+name:''));
 }
 await select(visible.includes(tab)?tab:visible[0]);
}
function edit(m){
 editing=m;
 $('worker').reset();$('editorError').textContent='';
 $('editorTitle').textContent=m?m.name:'Invitar al equipo';
 $('contact').hidden=!!m;
 for(const input of $('contact').querySelectorAll('input'))input.disabled=!!m;
 for(const key of ['create','message','activate'])$('worker').elements[key].checked=!!m?.[key];
 $('assignment').replaceChildren();
 for(const b of session.businesses){
  const label=add($('assignment'),'label',b.name+' · '+b.slug);
  const input=document.createElement('input');input.type='checkbox';input.value=b.id;
  input.checked=!!m?.businesses.includes(b.id);label.prepend(input);
 }
 $('editor').showModal();
}
function share(r){
 $('copy').textContent='Copiar instrucciones';$('key').textContent=r.invitation;$('share').showModal();
}
$('share').onclose=()=>$('key').textContent='';
$('done').onclick=()=>$('share').close();
$('copy').onclick=async()=>{
 try{
  await navigator.clipboard.writeText('Abre '+location.origin+'/connect#invitacion y crea tu cuenta con esta clave de un solo uso (24 horas): '+$('key').textContent);
  $('copy').textContent='Copiado';
 }catch{$('copy').textContent='Selecciona y copia la clave'}
};
$('add').onclick=()=>edit(null);
$('cancel').onclick=()=>$('editor').close();
form('worker',async data=>{
 const grants={create:!!data.create,message:!!data.message,activate:!!data.activate,
  businesses:Array.from($('assignment').querySelectorAll('input:checked'),x=>x.value)};
 const r=editing?await request('connect/team/'+editing.uid,'PUT',grants):
  await request('connect/team','POST',{name:data.name,email:data.email,grants});
 $('editor').close();if(!editing)share(r);await refresh();
});
form('owner',async(data,f)=>{
 const r=await request('connect/owners','POST',data);f.reset();share(r);await refresh();
});
form('login',async(data,f)=>{
 await request('login','POST',data);f.reset();$('out').hidden=false;await refresh();
});
form('enroll',async(data,f)=>{
 data.invitation=data.invitation.trim();
 const r=await request('connect/enroll','POST',data);f.reset();$('invite').open=false;
 $('login').elements.email.value=r.email;
 if(r.team)tell('Cuenta lista. Entra con tu correo y contraseña.');
 else{tell('Negocio creado. Inicia sesión con '+r.email+' en KiosTap. ');const link=add($('note'),'a','Abrir KiosTap');link.href='/';link.style.color='white'}
});
form('send',async(data,f)=>{
 if(!data.body.trim()||!confirm('¿Enviar el mensaje a '+target()+'?'))return;
 const id=business();await request(url()+'/messages','POST',data);
 if(id===business()){if(f.elements.body.value===data.body)f.reset();await thread()}
 tell('Mensaje enviado.');
});
form('activate',async(data,f)=>{
 const businessName=target();
 if(!confirm('¿Aplicar este código a '+businessName+'? Puede cambiar el plan vigente.'))return;
 const r=await request(url()+'/activate','POST',data);f.reset();
 tell(businessName+' · '+r.plan+' activo hasta '+date(r.paid_until));
});
$('business').onchange=()=>{
 $('send').reset();$('activate').reset();tell('');
 if(tab==='messages')run(null,thread);
};
$('refresh').onclick=()=>run($('refresh'),refresh);
$('out').onclick=()=>run($('out'),async()=>{await request('logout','POST');clear();location.replace('/connect')});
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
(async()=>{
 if(location.hash==='#invitacion'){$('entry').hidden=false;$('invite').open=true;return}
 try{await refresh()}catch(e){
  $('entry').hidden=false;
  if(e.message!=='Inicia sesión'){$('out').hidden=false;tell(e.message)}
 }
})();
