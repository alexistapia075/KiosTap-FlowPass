/* KiosTap V65 public queue board — no private order data. */
(()=>{'use strict';
 const slug=decodeURIComponent(location.pathname.split('/').filter(Boolean).pop()||'');
 const $=s=>document.querySelector(s);
 const simple=(id)=>document.getElementById(id);
 const name=simple('kt65-business-name'),clock=simple('kt65-clock');
 const ready=simple('kt65-ready-list'),preparing=simple('kt65-preparing-list');
 const connection=simple('kt65-board-connection'),dot=simple('kt65-board-dot');
 const icon=(type)=>window.KiosTapIcons?.svg?.(type,25)||'';
 for(const [id,type] of [['kt65-ready-icon','circle-check'],['kt65-preparing-icon','chef-hat']]){
  const el=simple(id);if(el)el.innerHTML=icon(type);
 }
 // Live shares the public board's single polling loop and sound preference.
 const live=new URLSearchParams(location.search).get('live')==='1';
 const link=document.createElement('a');
 link.className='live-link';
 link.href=live?'?live=0':'?live=1';
 link.textContent=live?'Volver al tablero':'KiosTap Live';
 $('.kt65-board-toolbar').prepend(link);
 let receive=()=>{}, disconnect=()=>{};
 if(live){
  document.title='KiosTap Live';
  document.body.classList.add('live');
  $('.kt65-board-kicker').textContent='KiosTap Live';
  $('.kt65-board-subtitle').textContent='Recoge tu pedido cuando aparezca en verde.';
  $('.kt65-board-header').insertAdjacentHTML('afterend',`
   <div class="live-controls">
    <button id="movie">Reproducir video local</button>
    <input type="file" accept="video/*" id="source" hidden>
    <button id="full">Pantalla completa</button>
    <button id="test">Probar aviso</button>
    <span id="problem" role="status"></span>
   </div>
   <video id="screen" muted loop playsinline hidden></video>
   <button id="return" hidden>Volver a pedidos</button>
   <div id="island" role="status" aria-atomic="true" hidden>
    <span id="signal"></span><div><small id="stage"></small><strong id="ticket"></strong></div>
   </div>
   <div id="lost" role="alert" hidden>Sin conexión · Reconectando…</div>`);
  const video=simple('screen'),source=simple('source'),back=simple('return');
  const island=simple('island'),problem=simple('problem'),lost=simple('lost');
  let previous=null,active=null,timer,url,hideTimer;
  const queue=[];
  function clear(){
   clearTimeout(timer);
   active=null;
   simple('test').disabled=false;
   island.hidden=true;
  }
  function next(){
   if(active||!queue.length||document.hidden)return;
   active=queue.shift();
   simple('test').disabled=true;
   const done=active.state==='ready';
   island.classList.toggle('done',done);
   simple('signal').textContent=done?'✓':'◷';
   simple('stage').textContent=(active.test?'PRUEBA · ':'')+(done?'Listo para recoger':'En preparación');
   simple('ticket').textContent='Pedido #'+active.id;
   island.hidden=false;
   window.KiosTapSound?.play(done?'ready':'order');
   timer=setTimeout(()=>{clear();next()},5500);
  }
  simple('test').onclick=()=>{
   if(!lost.hidden)return;
   if(!active){queue.push({test:true,id:'123',state:'ready'});next()}
  };
  disconnect=()=>{
   lost.hidden=false;
   simple('movie').disabled=true;
   queue.length=0;
   clear();
  };
  receive=data=>{
   const current=new Map();
   for(const state of ['ready','preparing']){
    for(const n of data[state])if(Number.isSafeInteger(n)&&n>0)current.set(n,state);
   }
   lost.hidden=true;
   simple('movie').disabled=false;
   if(active&&!active.test&&current.get(active.id)!==active.state)clear();
   for(let i=queue.length-1;i>=0;i--){
    if(current.get(queue[i].id)!==queue[i].state)queue.splice(i,1);
   }
   if(previous){
    for(const [id,state] of current){
     if(previous.get(id)!==state)queue.push({id,state});
    }
    queue.sort((a,b)=>Number(b.state==='ready')-Number(a.state==='ready'));
   }
   previous=current;
   next();
  };
  const full=simple('full');
  full.hidden=!document.fullscreenEnabled;
  full.onclick=async()=>{
   try{
    if(document.fullscreenElement)await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
   }catch{problem.textContent='Pantalla completa no disponible.'}
  };
  document.addEventListener('fullscreenchange',()=>{
   full.textContent=document.fullscreenElement?'Salir de pantalla completa':'Pantalla completa';
  });
  function stop(){
   clearTimeout(hideTimer);
   document.body.classList.remove('cinema');
   video.hidden=back.hidden=true;
   video.pause();
   video.removeAttribute('src');
   video.load();
   if(url)URL.revokeObjectURL(url);
   url=null;
   simple('movie').focus();
  }
  function controls(){
   if(!url)return;
   back.classList.remove('fade');
   clearTimeout(hideTimer);
   hideTimer=setTimeout(()=>back.classList.add('fade'),3500);
  }
  back.onclick=stop;
  document.addEventListener('keydown',e=>{
   if(!url)return;
   if(e.key==='Escape')stop();
   else{controls();back.focus()}
  });
  video.onclick=controls;
  video.onpointermove=controls;
  simple('movie').onclick=()=>source.click();
  source.onchange=async()=>{
   const file=source.files[0];
   if(!file)return;
   source.value='';
   problem.textContent='';
   const src=url=URL.createObjectURL(file);
   video.src=src;
   video.muted=true;
   video.hidden=back.hidden=false;
   document.body.classList.add('cinema');
   controls();
   try{await video.play()}catch{
    if(url===src){stop();problem.textContent='No se pudo reproducir. Prueba con un MP4.'}
   }
  };
  video.onerror=()=>{
   if(url){stop();problem.textContent='El navegador no pudo leer el video.'}
  };
 }
 function fill(target,numbers,emptyText){
  const list=Array.isArray(numbers)?numbers:[];
  const group=document.createDocumentFragment();
  if(list.length){
   list.slice(0,200).forEach(n=>{
    const el=document.createElement('div');el.className='kt65-board-number';
    el.textContent='#'+String(n??'').slice(0,15);
    group.appendChild(el);
   });
  }else{
   const p=document.createElement('p');p.className='kt65-board-empty';p.textContent=emptyText;
   group.appendChild(p);
  }
  target.replaceChildren(group);
  return list.length;
 }
 function updateClock(){
  clock.textContent=new Intl.DateTimeFormat('es-MX',{hour:'2-digit',minute:'2-digit'}).format(new Date());
 }
 let busy=false,lastSuccess=null;
 const REQUEST_TIMEOUT=8000;
 function freshness(){
  if(lastSuccess===null)return 'Sin datos confirmados todavía';
  return 'Última actualización: '+new Intl.DateTimeFormat('es-MX',{hour:'2-digit',minute:'2-digit',second:'2-digit'}).format(new Date(lastSuccess));
 }
 async function requestJSON(url){
  const controller=new AbortController();
  let timer;
  try{
   return await Promise.race([
    (async()=>{const response=await fetch(url,{cache:'no-store',signal:controller.signal});
     if(!response.ok)throw Error('El servidor no respondió.');
     return response.json();})(),
    new Promise((_,reject)=>{timer=setTimeout(()=>{controller.abort();reject(Error('Tiempo de espera agotado'));},REQUEST_TIMEOUT);})
   ]);
  }finally{clearTimeout(timer)}
 }
 async function refresh(){
  if(busy)return;busy=true;
  try{
   const data=await requestJSON('/api/public/'+encodeURIComponent(slug)+'/board');
   if(!Array.isArray(data.ready)||!Array.isArray(data.preparing))throw Error('Respuesta inválida');
   receive(data);
   name.textContent=String(data.business||'KiosTap');
   const nr=fill(ready,data.ready,'Sin pedidos listos por ahora.');
   const np=fill(preparing,data.preparing,'No hay pedidos en preparación.');
   simple('kt65-ready-count').textContent=nr+' '+(nr===1?'pedido':'pedidos');
   simple('kt65-preparing-count').textContent=np+' '+(np===1?'pedido':'pedidos');
   lastSuccess=Date.now();
   connection.textContent=freshness();
   dot.classList.remove('offline');
  }catch{
   disconnect();
   connection.textContent='Sin conexión · '+freshness();
   dot.classList.add('offline');
  }finally{busy=false;updateClock();}
 }
 async function checkDemoNotice(){
  try{
   const status=await requestJSON('/api/health');
   simple('kt65-board-demo').hidden=status.mode==='production';
  }catch{simple('kt65-board-demo').hidden=true;}
 }
 updateClock();fill(ready,[],'Cargando pedidos…');fill(preparing,[],'Cargando pedidos…');
 refresh();checkDemoNotice();
 setInterval(()=>{if(!document.hidden)refresh()},4000);
 setInterval(updateClock,15000);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
})();
