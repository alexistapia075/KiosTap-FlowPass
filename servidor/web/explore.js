'use strict';
// Monday is day zero. Intervals may extend past midnight.
function opening(week,day,minute){
 if(!week?.some(Boolean))return 'unknown';
 const minutes=s=>Number(s.slice(0,2))*60+Number(s.slice(3));
 let soon=false;
 for(const offset of [-1,0,1]){
  const span=week[(day+offset+7)%7];
  if(!span)continue;
  const start=minutes(span.start)+1440*offset;
  let end=minutes(span.end)+1440*offset;
  if(end<=start)end+=1440;
  if(minute>=start&&minute<end)return 'open';
  if(start>minute&&start-minute<=30)soon=true;
 }
 return soon?'soon':'closed';
}
const labels={unknown:'Sin horario',open:'Abierto',closed:'Cerrado',soon:'Abre pronto'};
function localClock(zone){
 const parts=new Intl.DateTimeFormat('en-GB',{timeZone:zone,weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts();
 const get=k=>parts.find(t=>t.type===k).value;
 return [['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].indexOf(get('weekday')),60*Number(get('hour'))+Number(get('minute'))];
}
function benefit(card){
 const p=card?.program;
 if(!p?.active)return null;
 const options=[];
 if(p.stamps)options.push([p.visits-card.stamps,'sello',p.gift]);
 if(p.points)options.push([p.goal-card.points,'punto',p.bonus]);
 if(p.levels&&card.level)options.push([0,'',card.level.name+' · '+card.level.percent+'% de descuento']);
 const best=options.sort((a,b)=>a[0]-b[0])[0];
 if(!best||best[0]>2)return null;
 const [n,unit,prize]=best;
 return {ready:n<=0,text:n<=0?'Recompensa disponible · '+prize:
  (n===1?'Te falta 1 '+unit:'Te faltan 2 '+unit+'s')+' para obtener '+prize};
}
function matchesFilter(p,f){
 if(f==='open')return p.state==='open';
 if(f==='reward')return p.benefit?.ready;
 return f==='all'||p[f];
}
function eligiblePromo(m,member){
 return !!m.active&&(m.audience==='all'||(m.audience==='members'&&member)||(m.audience==='new'&&!member));
}
function badges(box,p){
 tag(box,'span',labels[p.state],'pill '+p.state);
 if(p.benefit?.ready)tag(box,'span','Recompensa disponible','pill reward');
}
function photo(parent,p){
 const img=tag(parent,'img','');
 img.alt='Promoción de '+p.name;img.loading='lazy';
 img.onerror=()=>img.remove();
 img.src='/api/places/'+encodeURIComponent(p.slug)+'/picture';
}
function decorate(box,p){
 const m=p.marketing;
 const row=tag(box,'div','','badges');
 badges(row,p);
 if(m.week?.[p.day]){
  const h=m.week[p.day];
  tag(row,'span',h.start===h.end?'24 horas':h.start+' – '+h.end+(h.end<h.start?' (+1 día)':''),'pill');
 }
 if(p.benefit){
  const a=tag(box,'a',p.benefit.text+' →');a.href='/cliente?negocio='+encodeURIComponent(p.slug);
 }
 if(p.promo){
  const deal=tag(box,'div','','promo');
  tag(deal,'strong','Promoción');
  tag(deal,'p',m.message);
  if(m.hasImage)photo(deal,p);
  if(m.coupon)tag(deal,'div','Muestra en caja · '+m.coupon);
  if(m.expires)tag(deal,'small','Hasta el '+m.expires.split('-').reverse().join('/'));
 }
}
function placeIcon(p,i){
 const node=document.createElement('div');
 badges(tag(node,'div','','kt-label'),p);
 const mode=p.menu?(p.queue||p.booking?'both':'orders'):'flow';
 const face=tag(tag(node,'div','','kt-pin '+mode),'b','');
 const fallback=()=>{face.textContent=p.name.trim().split(/\s+/).slice(0,2).map(w=>w[0]).join('').toUpperCase()||String(i+1)};
 if(p.logo?.startsWith('/uploads/')){
  const logo=tag(face,'img','');logo.alt='';logo.onerror=fallback;logo.src=p.logo;
 }else fallback();
 return L.divIcon({className:'place-icon',html:node,iconSize:[48,48],iconAnchor:[24,55],popupAnchor:[0,-85]});
}
let refreshing=false,lastSync=0;
async function refreshMap(fit){
 if(refreshing)return;
 refreshing=true;
 try{
  const [places,profile]=await Promise.all([api('/api/places'),api('/api/club/me').catch(()=>null)]);
  const cards=new Map((profile?.cards||[]).map(c=>[c.slug,c]));
  const clocks=new Map();
  for(const p of places){
   const m=p.marketing||={};
   if(!clocks.has(m.zone))clocks.set(m.zone,localClock(m.zone));
   const [day,minute]=clocks.get(m.zone);
   p.day=day;p.state=opening(m.week,day,minute);
   p.benefit=benefit(cards.get(p.slug));
   p.promo=eligiblePromo(m,cards.has(p.slug))&&(!!profile||m.audience==='all');
  }
  const changed=JSON.stringify(items)!==JSON.stringify(places);
  items=places;ready=true;lastSync=Date.now();
  if(fit||changed)draw(fit);
 }finally{refreshing=false}
}
function editor(m,slug){
 el('template').onclick=()=>{
  el('message').value=('¡Estás cerca de '+el('name').textContent+'! Ven a conocer la promoción de hoy.').slice(0,145);
  el('message').focus();
 };
 el('tz').textContent='Hora local · '+m.zone+' · Abre pronto se muestra 30 minutos antes.';
 el('week').replaceChildren();
 ['Lun','Mar','Mié','Jue','Vie','Sáb','Dom'].forEach((day,i)=>{
  const row=tag(el('week'),'div','','day'),label=tag(row,'label','');
  const check=tag(label,'input','');check.type='checkbox';check.checked=!!m.week[i];label.append(' '+day);
  for(const key of ['start','end']){
   const input=tag(row,'input','');input.type='time';input.required=true;
   input.setAttribute('aria-label',day+(key==='start'?' apertura':' cierre'));
   input.value=m.week[i]?.[key]||(key==='start'?'09:00':'18:00');
   input.disabled=!check.checked;check.addEventListener('change',()=>input.disabled=!check.checked);
  }
 });
 for(const k of ['active','reminders'])el(k).checked=m[k];
 for(const k of ['message','expires','coupon','radius','audience'])el(k).value=m[k]??'';
 el('picture').value='';el('erase').checked=false;el('eraseWrap').hidden=!m.hasImage;
 el('preview').hidden=!m.hasImage||!m.active;
 el('preview').onerror=()=>el('preview').hidden=true;
 if(!el('preview').hidden)el('preview').src='/api/places/'+encodeURIComponent(slug)+'/picture?t='+Date.now();
 el('picture').onchange=()=>{
  const file=el('picture').files[0];
  if(!file)return;
  el('erase').checked=false;el('preview').hidden=false;
  const url=URL.createObjectURL(file);
  el('preview').onload=()=>URL.revokeObjectURL(url);el('preview').src=url;
 };
}
async function readCampaign(){
 const week=Array.from(el('week').children,row=>{
  const [on,a,b]=row.querySelectorAll('input');
  return on.checked?{start:a.value,end:b.value}:null;
 });
 const file=el('picture').files[0];
 let image=el('erase').checked?'':null;
 if(file&&image===null){
  if(file.size>6000000)throw Error('Elige una imagen menor a 6 MB.');
  const bitmap=await createImageBitmap(file);
  const canvas=document.createElement('canvas'),scale=Math.min(1,960/bitmap.width,720/bitmap.height);
  canvas.width=Math.max(1,Math.round(bitmap.width*scale));canvas.height=Math.max(1,Math.round(bitmap.height*scale));
  canvas.getContext('2d').drawImage(bitmap,0,0,canvas.width,canvas.height);bitmap.close();
  image=canvas.toDataURL('image/jpeg',.8).split(',')[1];
 }
 return {week,image,active:el('active').checked,reminders:el('reminders').checked,message:el('message').value.trim(),
  coupon:el('coupon').value.trim(),expires:el('expires').value||null,audience:el('audience').value,radius:Number(el('radius').value)};
}
let watching=false,watchId=null;
function halt(){
 if(watchId!==null)navigator.geolocation.clearWatch(watchId);
 watchId=null;el('nearAlert').hidden=true;
}
function stopAlerts(message){
 watching=false;halt();el('watch').textContent='Activar avisos';el('watchStatus').textContent=message;
}
function nearby(p){
 if(p.state==='closed'||p.state==='soon')return '';
 if(el('rewards').checked&&p.marketing.reminders&&p.benefit)return p.benefit.text;
 if(el('promos').checked&&p.promo)return p.marketing.message+(p.marketing.coupon?' · '+p.marketing.coupon:'');
 return '';
}
function onPosition(pos){
 if(!watching||document.hidden||!el('nearAlert').hidden||Date.now()-lastSync>120000)return;
 const here=L.latLng(pos.coords.latitude,pos.coords.longitude);
 const now=Date.now(),key='kt-map-alerts-v1';
 let recent;
 try{recent=JSON.parse(localStorage.getItem(key)||'[]').filter(x=>now-x.at<86400000)}catch{return stopAlerts('Activa el almacenamiento local para limitar los avisos.')}
 if(recent.length>=3||recent.some(x=>now-x.at<1800000))return;
 const candidates=items.filter(p=>nearby(p)&&!recent.some(x=>x.slug===p.slug))
  .map(p=>({p,d:here.distanceTo(p)})).filter(({p,d})=>d+pos.coords.accuracy<= (p.marketing.radius||250)).sort((a,b)=>a.d-b.d);
 if(!candidates.length)return;
 const {p}=candidates[0],body=nearby(p);
 try{localStorage.setItem(key,JSON.stringify([...recent,{slug:p.slug,at:now}]))}catch{return stopAlerts('No se pudo guardar el límite de avisos.')}
 const box=el('nearAlert');box.replaceChildren();box.hidden=false;
 tag(box,'strong',p.name);tag(box,'div',body);
 if(p.promo&&p.marketing.hasImage&&body.startsWith(p.marketing.message))photo(box,p);
 tag(box,'button','Ver local').onclick=()=>{
  box.hidden=true;el('query').value=p.name;el('browse').querySelector('[data-filter=all]').click();
  map.setView([p.lat,p.lng],17);el('list').scrollIntoView({block:'nearest'});
 };
 tag(box,'button','Cerrar').onclick=()=>box.hidden=true;
 if(el('system').checked&&window.Notification?.permission==='granted'){
  const opts={body,tag:'kt-near',icon:'/kiostap-icon-192.png'};
  navigator.serviceWorker?.getRegistration().then(reg=>{
   if(reg)return reg.showNotification(p.name,opts);
   new Notification(p.name,opts);
  }).catch(()=>{el('watchStatus').textContent='Avisos activos dentro del mapa.'});
 }
}
function resume(){
 if(!watching||document.hidden||watchId!==null)return;
 watchId=navigator.geolocation.watchPosition(onPosition,e=>{
  if(e.code===1)stopAlerts('Ubicación denegada. Revisa los permisos de tu navegador.');
  else el('watchStatus').textContent='Esperando una ubicación precisa…';
 },{enableHighAccuracy:false,maximumAge:30000,timeout:20000});
}
function startExplore(){
 el('system').onchange=()=>{if(watching)stopAlerts('Vuelve a activar los avisos para aplicar el cambio.')};
 el('watch').onclick=()=>{
  if(watching)return stopAlerts('Avisos desactivados.');
  if(!map||!navigator.geolocation)return stopAlerts('El mapa y la ubicación deben estar disponibles.');
  if(!el('promos').checked&&!el('rewards').checked)return stopAlerts('Selecciona al menos un tipo de aviso.');
  watching=true;el('watch').textContent='Desactivar avisos';
  el('watchStatus').textContent='Avisos activos mientras tengas abierto el mapa.';
  if(el('system').checked&&window.Notification?.requestPermission){
   Notification.requestPermission().then(permission=>{
    if(watching&&permission!=='granted')el('watchStatus').textContent='Avisos activos solo dentro del mapa.';
   }).catch(()=>{el('system').checked=false});
  }else el('system').checked=false;
  resume();
 };
 const refresh=()=>refreshMap(false).catch(()=>{el('watchStatus').textContent='No pudimos actualizar los avisos.'});
 document.addEventListener('visibilitychange',()=>{
  if(document.hidden)halt();else refresh().then(resume);
 });
 window.addEventListener('pagehide',()=>stopAlerts('Avisos desactivados.'));
 setInterval(()=>{if(!document.hidden&&!document.querySelector('.leaflet-popup'))refresh()},60000);
}

// Rebuild markers only during zoom. List buttons also work for identical coordinates.
let currentPoints=[];
function renderPins(points){
 currentPoints=points;layer.clearLayers();
 const groups=[];
 const popupOptions={maxHeight:Math.max(125,map.getSize().y-104),maxWidth:Math.max(170,Math.min(290,map.getSize().x-72))};
 for(const point of points){
  const {p,title,pt,card}=point;
  const screen=map.latLngToLayerPoint(pt);
  let group=groups.find(g=>Math.abs(g.x-screen.x)<(p.benefit?.ready||g.reward?122:75)&&Math.abs(g.y-screen.y)<93);
  if(!group){
   group={x:screen.x,y:screen.y,points:[]};groups.push(group);
  }
  group.points.push(point);group.reward||=p.benefit?.ready;
  const show=()=>{
   selected?.classList.remove('active');selected=card;card.classList.add('active');
   if(innerWidth>780)card.scrollIntoView({block:'nearest'});
   const popup=document.createElement('div');
   tag(popup,'h2',p.name);tag(popup,'p',p.address);decorate(popup,p);links(popup,p);
   L.popup(popupOptions).setLatLng(pt).setContent(popup).openOn(map);
  };
  point.show=show;
  title.onclick=()=>{
   map.setView(pt,17,{animate:false});show();
   if(innerWidth<=780)el('map').scrollIntoView({block:'center'});
  };
 }
 for(const group of groups){
  const first=group.points[0],count=group.points.length;
  if(count===1){
   L.marker(first.pt,{icon:placeIcon(first.p,first.i),title:first.p.name,alt:first.p.name}).addTo(layer).on('click',first.show);
   continue;
  }
  const box=document.createElement('div');
  tag(box,'div',String(count),'cluster');
  if(group.reward)tag(tag(box,'div','','kt-label'),'span','Recompensa disponible','pill reward');
  const icon=L.divIcon({className:'place-icon',html:box,iconSize:[46,46]});
  const picker=document.createElement('div');
  tag(picker,'strong',count+' establecimientos');
  for(const point of group.points)tag(picker,'button',point.p.name+(point.p.benefit?.ready?' · Premio':'')).onclick=point.title.onclick;
  L.marker(L.latLngBounds(group.points.map(point=>point.pt)).getCenter(),{icon,title:count+' establecimientos'}).addTo(layer).bindPopup(picker,popupOptions);
 }
}
