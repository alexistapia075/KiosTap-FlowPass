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
  const called=queue.querySelector('.fp40-called-section');
  const action=document.getElementById('call');
  if(called&&action&&action.parentElement!==called)called.append(action);
  if(!sourceGrid.classList.contains('fp35-queue-grid'))sourceGrid.classList.add('fp35-queue-grid');
  return true;
 }
 arrangeQueue();
 const observer=new MutationObserver(()=>requestAnimationFrame(arrangeQueue));
 observer.observe(board,{subtree:true,childList:true});

 /* Mobile "Más" is a proper destination, not an off-canvas drawer. */
 const mobileNav=document.querySelector('.fp40-mobile-nav');
 let moreView=document.getElementById('fp42-more-view');
 if(!moreView){
  moreView=document.createElement('section');
  moreView.id='fp42-more-view';
  moreView.setAttribute('aria-label','Más herramientas de FlowPass');
  moreView.hidden=true;
  const makeGroup=(heading,items)=>{
   const group=document.createElement('section');group.className='fp42-more-group';
   const title=document.createElement('h2');title.textContent=heading;group.append(title);
   for(const item of items){
    const button=document.createElement('button');button.type='button';button.className='fp42-more-item';
    const icon=document.createElement('span');icon.className='fp42-more-icon';icon.setAttribute('aria-hidden','true');icon.textContent=item.icon;
    const label=document.createElement('span');label.textContent=item.label;
    button.append(icon,label);
    button.addEventListener('click',()=>runMoreAction(item.action));
    group.append(button);
   }
   return group;
  };
  moreView.append(
   makeGroup('GESTIÓN DEL NEGOCIO',[
    {label:'Clientes',icon:'○',action:'clientes'},
    {label:'Servicios y precios',icon:'◇',action:'servicios'},
    {label:'Horarios',icon:'◷',action:'personal'},
    {label:'Avisos a clientes',icon:'□',action:'reminders'},
    {label:'Reportes',icon:'▤',action:'reportes'}
   ]),
   makeGroup('ADMINISTRACIÓN',[
    {label:'Pagos y cobros',icon:'▣',action:'caja'},
    {label:'Configuración',icon:'⚙',action:'settings'}
   ])
  );
  const topbar=app.querySelector('.fp22-topbar');
  if(topbar)topbar.insertAdjacentElement('afterend',moreView);
  else app.prepend(moreView);
 }
 function setMoreActive(active){
  mobileNav?.querySelectorAll('[data-fp40-nav]').forEach(button=>{
   const selected=active?button.dataset.fp40Nav==='more':button.dataset.fp40Nav==='home'&&body.classList.contains('fp34-home-mode');
   if(selected)button.setAttribute('aria-current','page');
   else button.removeAttribute('aria-current');
  });
 }
 function closeMore(){
  if(!body.classList.contains('fp42-more-mode'))return;
  body.classList.remove('fp42-more-mode');
  moreView.hidden=true;
 }
 function showMore(){
  body.classList.add('fp42-more-mode');
  moreView.hidden=false;
  setMoreActive(true);
  window.scrollTo(0,0);
 }
 function clickTab(key){
  const source=document.querySelector('.fp-fin-tabs button[data-fin-tab="'+key+'"]');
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
   // Agenda owns these real reminder controls; land at that existing panel.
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
 window.addEventListener('fp34-home',closeMore);
 document.addEventListener('click',event=>{
  if(event.target.closest('.fp-fin-tabs [data-fin-tab], [data-fp34-tab]'))closeMore();
 });
 window.addEventListener('resize',()=>{
  if(matchMedia('(min-width:1001px)').matches)closeMore();
 },{passive:true});
 setMoreActive(false);
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});
else start();
})();