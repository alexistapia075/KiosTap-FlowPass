'use strict';
const $=id=>document.getElementById(id);
let view,mode,setupId,expireTimer,busy=false;
const when=ts=>new Date(ts*1000).toLocaleString('es-MX',{dateStyle:'medium',timeStyle:'short'});
async function request(path='',body){
 const r=await fetch('/api/account/security'+path,{method:body?'POST':'GET',cache:'no-store',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
 if(r.status===401){$('content').hidden=true;$('modal').close();$('email').textContent='Vuelve a KiosTap e inicia sesión.';throw Error('La sesión terminó.')}
 const result=await r.json();
 if(!r.ok)throw Error(typeof result.detail==='string'?result.detail:'Revisa los datos.');
 return result;
}
function line(event,active){
 const item=document.createElement('div'),info=document.createElement('div'),title=document.createElement('strong'),date=document.createElement('small');
 item.className='row item';
 title.textContent=event.device+(event.current?' · Esta sesión':'');
 date.textContent=when(event.started)+(active?' · Vence '+when(event.expires_at):event.expires_at?' · Activa':' · Cerrada');
 info.append(title,date);item.append(info);
 if(active&&!event.current){
  const close=document.createElement('button');close.className='danger';close.textContent='Cerrar sesión';
  close.onclick=()=>revoke(event.public_id,'¿Cerrar la sesión de '+event.device+' iniciada el '+when(event.started)+'?');item.append(close);
 }
 return item;
}
async function load(){
 view=await request();
 $('email').textContent=view.email;$('content').hidden=false;
 const current=view.events.find(e=>e.current);
 const other=view.events.find(e=>current&&e.seq>current.seq&&!e.reviewed);
 $('warning').hidden=!other;
 if(other)$('latest').textContent=other.device+' · '+when(other.started)+'. Revisa tus sesiones antes de confirmar.';
 $('manage').hidden=view.admin||(!view.owner&&!view.enabled);
 $('badge').textContent=view.admin?'Administración':view.enabled?'Activada':view.owner?'Sin activar':'Cuenta de equipo';
 $('explain').textContent=view.admin?'La verificación de administrador se gestiona por separado.':view.enabled?'Necesitas tu contraseña y un código al entrar. Te quedan '+view.remaining+' códigos de recuperación.':view.owner?'Agrega un código temporal de tu app autenticadora al iniciar sesión.':'La activación está disponible para propietarios.';
 $('manage').textContent=view.enabled?'Desactivar verificación':'Activar protección';
 $('manage').className=view.enabled?'danger':'';
 const active=view.events.filter(e=>e.expires_at);
 $('others').hidden=active.length<2;
 $('devices').replaceChildren(...active.map(e=>line(e,true)));
 $('history').replaceChildren(...view.events.slice(0,12).map(e=>line(e,false)));
}
function failure(e){$('error').textContent=e.message}
async function act(path,message){
 if(busy)return;busy=true;$('error').textContent='';
 try{await request(path,{});$('status').textContent=message;await load()}catch(e){failure(e)}finally{busy=false}
}
function revoke(target,question){if(confirm(question))act('/revoke/'+target,'Sesiones actualizadas.')}
$('others').onclick=()=>revoke('others','¿Cerrar todas las sesiones excepto esta?');
$('review').onclick=()=>act('/review/'+view.events[0].seq,'Accesos revisados.');
function reset(){
 clearTimeout(expireTimer);setupId=null;$('form').reset();$('qr').removeAttribute('src');
 $('codes').textContent='';$('secret').textContent='';$('problem').textContent='';
}
function step(next){
 mode=next;const pairing=next==='confirm',disable=next==='disable';
 $('pair').hidden=!pairing;$('pwLabel').hidden=pairing;$('pw').disabled=pairing;$('pw').required=!pairing;
 $('saved').required=pairing;$('saved').disabled=!pairing;
 $('codeLabel').hidden=next==='setup';$('code').required=next!=='setup';$('code').disabled=next==='setup';
 $('code').inputMode=disable?'text':'numeric';$('code').maxLength=disable?16:6;
 $('caption').textContent=disable?'Código nuevo o de recuperación':'Código de seis dígitos';
 $('title').textContent=disable?'Desactivar protección':pairing?'Vincula tu autenticador':'Confirma tu identidad';
 $('hint').textContent=pairing?'Escanea el QR en tu autenticador. Tienes 10 minutos. Al confirmar se cerrarán las otras sesiones.':disable?'Se cerrarán las otras sesiones y se invalidarán tus códigos de recuperación.':'Para configurar tu autenticador, escribe tu contraseña.';
 $('submit').textContent=disable?'Desactivar':pairing?'Confirmar y activar':'Continuar';
 $('modal').scrollTop=0;
}
$('manage').onclick=()=>{reset();step(view.enabled?'disable':'setup');$('modal').showModal()};
$('cancel').onclick=()=>$('modal').close();
$('modal').onclose=reset;
$('modal').oncancel=e=>{if(busy)e.preventDefault()};
$('form').onsubmit=async e=>{
 e.preventDefault();if(busy)return;
 busy=true;$('submit').disabled=true;$('cancel').disabled=true;$('problem').textContent='';
 try{
  const code=$('code').value.trim(),password=$('pw').value;
  const response=await request('/'+mode,mode==='confirm'?{code,setup_id:setupId}:mode==='disable'?{password,code}:{password});
  $('pw').value='';
  if(mode==='setup'){
   setupId=response.setup_id;$('secret').textContent=response.secret;$('qr').src='data:image/png;base64,'+response.qr;
   $('codes').textContent=response.backups.join('\n');step('confirm');
   expireTimer=setTimeout(()=>{$('modal').close();$('error').textContent='La configuración venció. Inicia de nuevo.'},600000);
  }else{
   $('modal').close();$('status').textContent=mode==='confirm'?'Protección activada. Al volver a entrar usa un código nuevo.':'Verificación desactivada.';
   await load();
  }
 }catch(err){if($('modal').open)$('problem').textContent=err.message;else failure(err)}
 finally{busy=false;$('submit').disabled=false;$('cancel').disabled=false}
};
window.addEventListener('pagehide',()=>{reset();$('modal').close();$('content').hidden=true;$('email').textContent=''});
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
load().catch(failure);
