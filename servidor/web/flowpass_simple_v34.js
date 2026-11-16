/* FlowPass Simple V34 — navigation and presentation only.
   Existing finTabs, appointments, queue and payment handlers remain authoritative. */
(()=>{'use strict';
function start(){
 const body=document.body;
 if(!body?.classList.contains('fp-ui-v34'))return;
 const dashboard=document.getElementById('fp34-dashboard');
 const board=document.getElementById('board');
 // The queue toggle originally lived inside the retired hero. Keep it
 // available in the actual Turnos view, still wired to its original API.
 const queueToggle=document.getElementById('queue-toggle');
 const queueHeading=board?.querySelector('#fp-queue-workspace .panel-heading');
 if(queueToggle&&queueHeading)queueHeading.append(queueToggle);

 /* V35: Daily queue actions first. Existing panels are MOVED rather than copied,
    preserving all form state, event listeners and server interactions. */
 function organizeTurnos(){
  const workspace=document.getElementById('fp-queue-workspace');
  const grid=workspace?.querySelector('.grid');
  const live=workspace?.querySelector('#queue')?.closest('section.panel');
  const history=workspace?.querySelector('#recent')?.closest('section.panel');
  const qr=workspace?.querySelector('#qr')?.closest('section.panel');
  const config=workspace?.querySelector('#settings-panel');
  if(!workspace||!grid||!live||!history||!qr||!config||workspace.querySelector('.fp35-secondary'))return false;
  grid.classList.add('fp35-queue-grid');
  live.classList.add('fp35-queue-live');
  const section=document.createElement('section');
  section.className='fp35-secondary';
  section.setAttribute('aria-label','Herramientas adicionales de turnos');
  const header=document.createElement('h2');header.className='fp35-secondary-heading';header.textContent='Herramientas de turnos';
  section.append(header);
  const add=(name,sub,panel,kind)=>{
   const detail=document.createElement('details');detail.className='fp35-detail '+kind;
   const summary=document.createElement('summary');
   const title=document.createElement('span');title.className='fp35-detail-label';title.textContent=name;
   const subtitle=document.createElement('small');subtitle.textContent=sub;
   const caret=document.createElement('span');caret.className='fp35-detail-chevron';caret.textContent='⌄';
   summary.append(title,subtitle,caret);
   detail.append(summary,panel);
   section.append(detail);
  };
  add('Historial reciente','Turnos atendidos y cerrados',history,'fp35-history');
  add('QR para clientes','Enlace público y cartel imprimible',qr,'fp35-qr');
  add('Configuración de turnos','Tipo de negocio, puestos y recepción',config,'fp35-config');
  grid.after(section);
  return true;
 }
 organizeTurnos();
 const originalNav=document.querySelector('.fp-fin-tabs');
 const label=document.getElementById('fp22-section-label');
 if(!dashboard||!board||!originalNav)return;
 const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
 const title={turnos:'Turnos',agenda:'Agenda',cobrar:'Cobrar',personal:'Profesionales',caja:'Caja',ventas:'Ventas',servicios:'Servicios y precios',clientes:'Clientes',comisiones:'Comisiones',gastos:'Gastos',reportes:'Reportes',combinado:'Vista conjunta'};
 const metrics={waiting:'n-waiting',called:'n-called',serving:'n-serving'};
 let queued=false;
 function activeTab(){
  return originalNav.querySelector('button[data-fin-tab].on')?.dataset.finTab||'turnos';
 }
 function update(){
  queued=false;
  const loggedIn=!document.getElementById('auth')?.classList.contains('hidden');
  const license=!document.getElementById('license')?.classList.contains('hidden');
  const ready=!board.classList.contains('hidden')&&!loggedIn&&!license;
  dashboard.hidden=!ready||!body.classList.contains('fp34-home-mode');
  const allowed=new Set([...originalNav.querySelectorAll('button[data-fin-tab]')]
   .filter(b=>!b.disabled&&!b.hidden).map(b=>b.dataset.finTab));
  for(const btn of dashboard.querySelectorAll('[data-fp34-tab]')){
   const target=btn.dataset.fp34Tab;
   btn.hidden=!allowed.has(target);
  }
  for(const [key,src] of Object.entries(metrics)){
   const value=document.getElementById(src)?.textContent?.trim()||'—';
   const el=document.getElementById('fp34-'+key);
   if(el && el.textContent!==value)el.textContent=value;
  }
  const home=body.classList.contains('fp34-home-mode');
  if(label)label.textContent=home?'Inicio':title[activeTab()]||'FlowPass';
  const homeButton=document.querySelector('.fp34-nav-home');
  if(homeButton){
   if(home)homeButton.setAttribute('aria-current','page');
   else homeButton.removeAttribute('aria-current');
  }
 }
 function schedule(){if(queued)return;queued=true;requestAnimationFrame(update);}
 function openTab(key){
  const btn=[...originalNav.querySelectorAll('button[data-fin-tab]')]
   .find(b=>b.dataset.finTab===key&&!b.disabled&&!b.hidden);
  if(!btn)return;
  body.classList.remove('fp34-home-mode');
  body.classList.add('fp34-workspace-mode');
  document.querySelector('.fp34-settings')?.removeAttribute('open');
  btn.click(); // Existing permission-aware, server-backed handler.
  schedule();
  window.scrollTo(0,0);
  requestAnimationFrame(()=>window.scrollTo(0,0));
 }
 function showHome(){
  body.classList.remove('fp34-workspace-mode');
  body.classList.add('fp34-home-mode');
  document.querySelector('.fp34-settings')?.removeAttribute('open');
  schedule();
  window.scrollTo(0,0);
  requestAnimationFrame(()=>window.scrollTo(0,0));
 }
 document.addEventListener('click',e=>{
  const button=e.target.closest('[data-fp34-tab]');
  if(button){e.preventDefault();openTab(button.dataset.fp34Tab);return;}
  const tab=e.target.closest('.fp-fin-tabs [data-fin-tab]');
  if(tab){
   // Sidebar delegates to this exact original button. No duplicate business logic.
   body.classList.remove('fp34-home-mode');
   body.classList.add('fp34-workspace-mode');
   schedule();
  }
 });
 window.addEventListener('fp34-home',showHome);
 document.getElementById('fp34-back')?.addEventListener('click',showHome);
 new MutationObserver(schedule).observe(board,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['class','hidden']});
 new MutationObserver(schedule).observe(originalNav,{childList:true,subtree:true,attributes:true,attributeFilter:['class','hidden','disabled']});
 for(const id of ['auth','license']){const node=document.getElementById(id);if(node)new MutationObserver(schedule).observe(node,{attributes:true,attributeFilter:['class']});}
 const select=document.getElementById('business');
 if(select)select.addEventListener('change',()=>{showHome();schedule();});
 const settings=document.querySelector('.fp34-settings');
 if(settings){
  document.addEventListener('pointerdown',e=>{if(settings.open&&!settings.contains(e.target))settings.open=false;},{passive:true});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&settings.open){settings.open=false;settings.querySelector('summary')?.focus();}});
 }
 schedule();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();