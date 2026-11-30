/* FlowPass 2.0 — guided actions over the existing permission-aware navigation. */
(()=>{'use strict';
function start(){
 const body=document.body;
 if(body?.dataset.ktSurface!=='flowpass-operator'||!body.classList.contains('fp-ui-v34'))return;
 body.classList.add('fp2-experience');
 const topActions=document.querySelector('.fp22-topbar-actions');
 if(topActions&&!topActions.querySelector('.fp34-new-appointment')){
  const add=document.createElement('button');
  add.type='button';add.className='fp34-new-appointment';add.textContent='+ Nueva cita';
  add.setAttribute('aria-label','Crear una nueva cita');
  add.addEventListener('click',()=>openAgenda(true));
  topActions.insertBefore(add,topActions.firstChild);
 }
 const dashboard=document.getElementById('fp34-dashboard');
 const actionGrid=dashboard?.querySelector('.fp34-action-grid');
 const metrics=dashboard?.querySelector('.fp34-metrics');
 if(actionGrid&&metrics){
  // Quick actions first, live queue counters second. Move existing nodes; never clone.
  actionGrid.before(metrics);
  metrics.after(actionGrid);
 }
 if(actionGrid&&!actionGrid.querySelector('[data-fp2-clients]')){
  const clients=document.createElement('button');
  clients.type='button';clients.className='fp34-action fp34-action-clients';clients.dataset.fp34Tab='clientes';clients.dataset.fp2Clients='1';
  clients.innerHTML='<span class="fp34-action-symbol" aria-hidden="true">◎</span><span><strong>Clientes</strong><small>Historial y seguimiento</small></span><span aria-hidden="true" class="fp34-chevron">›</span>';
  actionGrid.append(clients);
 }
 function activate(key){
  const source=document.querySelector('.fp-fin-tabs button[data-fin-tab="'+key+'"]');
  if(!source||source.disabled||source.hidden)return false;
  document.body.classList.remove('fp34-home-mode');document.body.classList.add('fp34-workspace-mode');
  source.click();
  window.scrollTo({top:0,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});
  return true;
 }
 function openAgenda(focusForm){
  if(!activate('agenda'))return;
  if(!focusForm)return;
  let tries=0;
  const seek=()=>{
   const form=document.getElementById('fp-agenda-new');
   if(form){form.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'center'});const first=form.querySelector('input:not([type=hidden]),select,button');first?.focus({preventScroll:true});return;}
   if(++tries<12)requestAnimationFrame(seek);
  };
  requestAnimationFrame(seek);
 }
 // Give the agenda shortcut a predictable first action without duplicating its API.
 document.addEventListener('click',event=>{
  const action=event.target.closest('[data-fp34-tab]');
  if(action?.dataset.fp34Tab==='agenda'&&action.dataset.fp2New!=='1')return;
  if(action?.dataset.fp2New==='1'){event.preventDefault();openAgenda(true);}
 });
 // Add a secondary "Nueva cita" action to the dashboard without creating a second form.
 const agendaCard=actionGrid?.querySelector('[data-fp34-tab="agenda"]');
 if(agendaCard&&!agendaCard.querySelector('[data-fp2-new]')){
  const quick=document.createElement('button');quick.type='button';quick.className='fp34-new-appointment fp34-new-appointment-home';quick.dataset.fp2New='1';quick.textContent='Nueva cita';
  quick.addEventListener('click',e=>{e.stopPropagation();openAgenda(true)});
  agendaCard.append(quick);
 }
 // Make the current section title concise and return-to-home behavior consistent.
 const back=document.getElementById('fp34-back');
 back?.addEventListener('click',()=>window.scrollTo({top:0,behavior:'smooth'}));
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();