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
 let busy=false;
 async function refresh(){
  if(busy)return;busy=true;
  try{
   const resp=await fetch('/api/public/'+encodeURIComponent(slug)+'/board',{cache:'no-store'});
   if(!resp.ok)throw Error('El servidor no respondió.');
   const data=await resp.json();
   name.textContent=String(data.business||'KiosTap');
   const nr=fill(ready,data.ready,'Sin pedidos listos por ahora.');
   const np=fill(preparing,data.preparing,'No hay pedidos en preparación.');
   simple('kt65-ready-count').textContent=nr+' '+(nr===1?'pedido':'pedidos');
   simple('kt65-preparing-count').textContent=np+' '+(np===1?'pedido':'pedidos');
   connection.textContent='Actualizado · pedidos en tiempo real';
   dot.classList.remove('offline');
  }catch{
   connection.textContent='Sin conexión · conservando los últimos datos mostrados';
   dot.classList.add('offline');
  }finally{busy=false;updateClock();}
 }
 async function checkDemoNotice(){
  try{
   const result=await fetch('/api/health',{cache:'no-store'});
   if(!result.ok)return;
   const status=await result.json();
   simple('kt65-board-demo').hidden=status.mode==='production';
  }catch{simple('kt65-board-demo').hidden=true;}
 }
 updateClock();fill(ready,[],'Cargando pedidos…');fill(preparing,[],'Cargando pedidos…');
 refresh();checkDemoNotice();
 setInterval(()=>{if(!document.hidden)refresh()},4000);
 setInterval(updateClock,15000);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
})();
