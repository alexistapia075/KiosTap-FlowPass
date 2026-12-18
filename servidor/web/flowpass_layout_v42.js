/* FlowPass V42 — reference layout: preserve the existing live queue and finance handlers. */
(()=>{'use strict';
function start(){
 const body=document.body;
 if(body?.dataset.ktSurface!=='flowpass-operator'||!body.classList.contains('fp-ui-v34'))return;
 const board=document.getElementById('board');
 const app=document.getElementById('app');
 const queue=document.getElementById('queue');
 const call=document.getElementById('call');
 if(!board||!app)return;

 /* Put the live queue directly below its metrics. The nodes are moved, never cloned,
    so the original click delegation, form state and refresh cycle remain in place. */
 function arrangeQueue(){
  const workspace=document.getElementById('fp-queue-workspace');
  const metrics=workspace?.querySelector(':scope > .metrics');
  const sourceGrid=workspace?.querySelector('.fp35-queue-grid')||workspace?.querySelector('.grid');
  const live=sourceGrid?.querySelector('.fp35-queue-live')||queue?.closest('section.panel');
  if(!workspace||!metrics||!queue||!sourceGrid||!live)return;
  let overview=workspace.querySelector('#fp42-queue-overview');
  if(!overview){
   overview=document.createElement('div');
   overview.id='fp42-queue-overview';
   overview.setAttribute('aria-label','Estado de la fila');
   metrics.insertAdjacentElement('afterend',overview);
  }
  if(queue.parentElement!==overview)overview.append(queue);
  const action=call||document.getElementById('call');
  if(action){
   const tabs=overview.querySelector('#fp43-fila-tabs');
   const next=tabs?tabs.nextSibling:queue;
   const anchor=next===action?action.nextSibling:next;
   if(action.parentElement!==overview||action.nextSibling!==anchor)overview.insertBefore(action,anchor||queue);
  }
  if(!sourceGrid.classList.contains('fp35-queue-grid'))sourceGrid.classList.add('fp35-queue-grid');
  return true;
 }
 arrangeQueue();
 const observer=new MutationObserver(()=>requestAnimationFrame(arrangeQueue));
 observer.observe(board,{subtree:true,childList:true});

 /* "Más" is a full workspace on phone and desktop, not a second navigation drawer. */
 const mobileNav=document.querySelector('.fp40-mobile-nav');
 const sourceNav=document.querySelector('.fp-fin-tabs');
 const sidebarNav=document.getElementById('fp22-nav');
 let moreView=document.getElementById('fp42-more-view');
 let moreHeading=null;
 if(!moreView){
  moreView=document.createElement('section');
  moreView.id='fp42-more-view';
  moreView.setAttribute('aria-label','Más herramientas de FlowPass');
  moreView.hidden=true;
  moreHeading=document.createElement('header');
  moreHeading.className='fp42-more-heading';
  const eyebrow=document.createElement('small');eyebrow.textContent='FLOWPASS · HERRAMIENTAS';
  const title=document.createElement('h1');title.textContent='Más herramientas';
  const description=document.createElement('p');description.textContent='Gestiona el negocio y consulta sus movimientos desde un mismo espacio.';
  moreHeading.append(eyebrow,title,description);
  moreView.append(moreHeading);
  const topbar=app.querySelector('.fp22-topbar');
  if(topbar)topbar.insertAdjacentElement('afterend',moreView);
  else app.prepend(moreView);
 }else moreHeading=moreView.querySelector('.fp42-more-heading');

 const iconFor={personal:'♙',servicios:'✦',clientes:'◎',caja:'◈',ventas:'▤',gastos:'−',comisiones:'⌁',reportes:'▧',combinado:'⊞'};
 function makeGroup(heading,items){
  const group=document.createElement('section');group.className='fp42-more-group';
  const title=document.createElement('h2');title.textContent=heading;group.append(title);
  for(const item of items){
   const button=document.createElement('button');button.type='button';button.className='fp42-more-item';
   button.dataset.fp42Action=item.action;
   const icon=document.createElement('span');icon.className='fp42-more-icon';icon.setAttribute('aria-hidden','true');icon.textContent=item.icon||'◈';
   const label=document.createElement('span');label.textContent=item.label;
   button.append(icon,label);
   button.addEventListener('click',()=>runMoreAction(item.action));
   group.append(button);
  }
  return group;
 }
 function populateMore(){
  const available=new Map([...(sourceNav?.querySelectorAll('button[data-fin-tab]')||[])]
   .filter(button=>!button.disabled&&!button.hidden)
   .map(button=>[button.dataset.finTab,button]));
  const definitions=[
   {heading:'GESTIÓN DEL NEGOCIO',keys:['personal','servicios','clientes']},
   {heading:'FINANZAS Y CONTROL',keys:['caja','ventas','gastos','comisiones','reportes','combinado']}
  ];
  moreView.replaceChildren(moreHeading);
  for(const section of definitions){
   const items=section.keys.filter(key=>available.has(key)).map(key=>({
    label:available.get(key).textContent.trim(),icon:iconFor[key],action:key
   }));
   if(items.length)moreView.append(makeGroup(section.heading,items));
  }
  const tools=[];
  if(available.has('agenda'))tools.push({label:'Recordatorios de agenda',icon:'◷',action:'reminders'});
  if(available.has('turnos'))tools.push({label:'Configuración de turnos',icon:'⚙',action:'settings'});
  if(tools.length)moreView.append(makeGroup('HERRAMIENTAS',tools));
  if(moreView.childElementCount===1){
   const empty=document.createElement('p');empty.className='fp42-more-empty';empty.textContent='No hay herramientas adicionales disponibles para esta cuenta.';
   moreView.append(empty);
  }
 }
 populateMore();
 if(sourceNav){
  const moreObserver=new MutationObserver(populateMore);
  moreObserver.observe(sourceNav,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','hidden']});
 }
 function setMoreActive(active){
  if(!mobileNav)return;
  mobileNav.querySelectorAll('[data-fp40-nav="more"]').forEach(button=>{
   if(active)button.setAttribute('aria-current','page');
   else button.removeAttribute('aria-current');
  });
 }
 function syncSectionTitle(){
  const label=document.getElementById('fp22-section-label');
  if(!label)return;
  if(body.classList.contains('fp42-more-mode')){label.textContent='Más herramientas';return;}
  if(body.classList.contains('fp34-home-mode')){label.textContent='Inicio';return;}
  const active=sourceNav?.querySelector('button[data-fin-tab].on');
  if(active)label.textContent=active.textContent.trim();
 }
 function closeMore(){
  if(!body.classList.contains('fp42-more-mode'))return;
  body.classList.remove('fp42-more-mode');
  moreView.hidden=true;
  syncSectionTitle();
 }
 function showMore(){
  body.classList.add('fp42-more-mode');
  moreView.hidden=false;
  populateMore();
  setMoreActive(true);
  syncSectionTitle();
  window.scrollTo(0,0);
 }
 function clickTab(key){
  const source=sourceNav?.querySelector('button[data-fin-tab="'+key+'"]');
  if(!source||source.disabled||source.hidden)return false;
  closeMore();
  source.click();
  setMoreActive(false);
  return true;
 }
 function runMoreAction(action){
  closeMore();
  if(action==='settings'){
   if(!clickTab('turnos'))return;
   requestAnimationFrame(()=>{
    const detail=document.querySelector('.fp35-config');
    if(detail)detail.open=true;
    (detail||document.getElementById('settings-panel'))?.scrollIntoView({behavior:'smooth',block:'start'});
   });
   return;
  }
  const key=action==='reminders'?'agenda':action;
  if(!clickTab(key))return;
  if(action==='reminders'){
   const finance=document.getElementById('fp-fin-workspace');
   const finder=new MutationObserver(()=>{
    const panel=[...(finance?.querySelectorAll('.fp-fin-panel')||[])].find(node=>node.textContent.includes('Recordatorios por etapas'));
    if(panel){finder.disconnect();panel.scrollIntoView({behavior:'smooth',block:'start'});}
   });
   if(finance)finder.observe(finance,{childList:true,subtree:true});
   requestAnimationFrame(()=>{
    const panel=[...(finance?.querySelectorAll('.fp-fin-panel')||[])].find(node=>node.textContent.includes('Recordatorios por etapas'));
    if(panel){finder.disconnect();panel.scrollIntoView({behavior:'smooth',block:'start'});}
   });
  }
 }
 if(mobileNav){
  const oldMore=mobileNav.querySelector('[data-fp40-nav="more"]');
  if(oldMore){
   const newMore=oldMore.cloneNode(true);
   oldMore.replaceWith(newMore);
   newMore.addEventListener('click',showMore);
  }
  mobileNav.addEventListener('click',event=>{
   const item=event.target.closest('[data-fp40-nav]');
   if(!item||item.dataset.fp40Nav==='more')return;
   closeMore();
   setMoreActive(false);
  });
 }
 sidebarNav?.addEventListener('click',event=>{
  if(event.target.closest('.fp34-nav-more>summary')){
   event.preventDefault();
   showMore();
  }
 });
 window.addEventListener('fp34-home',closeMore);
 document.addEventListener('click',event=>{
  if(event.target.closest('.fp-fin-tabs [data-fin-tab], [data-fp34-tab]'))closeMore();
 });
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});
else start();
})();