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

 /* V36: a guided payment workspace. Existing form, controls and payment API are
    moved without cloning or reordering named controls (draft indices remain stable). */
 function enhanceCharge(){
  const finance=document.getElementById('fp-fin-workspace');
  const form=finance?.querySelector('#fp-fin-charge');
  if(!form||form.classList.contains('fp36-enhanced'))return;
  const panel=form.closest('section.fp-fin-panel'),layout=panel?.parentElement;
  if(!panel||!layout||!form.elements.service_id)return;
  form.classList.add('fp36-enhanced');
  layout.classList.add('fp36-charge-layout');

  // The optional fields form one contiguous run before the payment breakdown.
  // Their order must not change: FlowPass saves drafts using control indices.
  const children=[...form.children];
  const first=form.elements.customer?.closest('.fp-fin-fields');
  const last=form.elements.customer_id?.closest('label');
  const firstIndex=children.indexOf(first),lastIndex=children.indexOf(last);
  if(firstIndex>=0&&lastIndex>=firstIndex){
   const extra=document.createElement('details');
   extra.className='fp36-extras';
   const summary=document.createElement('summary');
   summary.innerHTML='<span>Detalles opcionales</span><small>Cliente, turno, extras, descuento, propina y profesional</small><span class="fp36-chevron" aria-hidden="true">⌄</span>';
   extra.append(summary);
   form.insertBefore(extra,first);
   const optionalEdited=!!form.elements.customer?.value?.trim()||
    !!form.elements.ticket_id?.value||
    !!form.elements.professional_id?.value||
    !!form.elements.customer_id?.value||
    Number(form.elements.discount?.value||0)!==0||
    Number(form.elements.tip?.value||0)!==0||
    [...form.querySelectorAll('[name=extra_service_ids]')].some(c=>c.checked);
   extra.open=optionalEdited;
   for(const node of children.slice(firstIndex,lastIndex+1))extra.append(node);
  }
  // Use the existing cash panel instead of a second large column.
  const aside=[...layout.children].find(el=>el.tagName==='ASIDE');
  if(aside){
   const cash=document.createElement('details');cash.className='fp36-cash-more';
   const title=document.createElement('summary');title.textContent='Estado y control de caja';
   cash.append(title,aside);layout.append(cash);
  }
  const checklist=document.createElement('section');
  checklist.className='fp36-ready-state';checklist.setAttribute('aria-label','Preparación del cobro');
  panel.insertBefore(checklist,form);
  const isShiftOpen=form.dataset.shiftOpen==='1';
  // Attribute is rendered from authenticated finance data; no local cash state is invented.
  const option=form.elements.service_id?.selectedOptions?.[0];
  const price=()=>Math.max(0,Number(form.elements.service_id?.selectedOptions?.[0]?.dataset.priceCents)||0);
  const blocked=!isShiftOpen||price()<=0;
  let review=null;
  if(blocked){
   review=document.createElement('details');review.className='fp36-review';
   const summary=document.createElement('summary');summary.textContent='Revisar formulario de cobro';
   review.append(summary);form.before(review);review.append(form);
   if(form.elements.customer?.value?.trim()||form.elements.ticket_id?.value)review.open=true;
  }
  const makeAction=(text,tab)=>{
   const btn=document.createElement('button');
   btn.type='button';btn.dataset.finTab=tab;btn.textContent=text;
   btn.className='fp36-step-action';
   return btn;
  };
  const showState=()=>{
   const amount=price();checklist.replaceChildren();
   if(isShiftOpen&&amount>0){
    checklist.hidden=true;
    if(review)review.open=true;
    return;
   }
   checklist.hidden=false;
   const heading=document.createElement('div');heading.className='fp36-checklist-heading';
   const strong=document.createElement('strong');strong.textContent='Antes de cobrar';heading.append(strong);
   const sub=document.createElement('span');sub.textContent='Completa los pasos pendientes para habilitar el cobro.';heading.append(sub);
   checklist.append(heading);
   if(amount<=0){
    const item=document.createElement('div');item.className='fp36-step';
    const copy=document.createElement('div');const title=document.createElement('strong');title.textContent='1. Configura un precio';
    const desc=document.createElement('small');desc.textContent='El servicio seleccionado vale $0.00. No se pueden registrar cobros sin precio.';
    copy.append(title,desc);item.append(copy,makeAction('Editar precios','servicios'));checklist.append(item);
   }
   if(!isShiftOpen){
    const item=document.createElement('div');item.className='fp36-step';
    const copy=document.createElement('div');const title=document.createElement('strong');title.textContent=(amount<=0?'2. ':'1. ')+'Abre la caja';
    const desc=document.createElement('small');desc.textContent='FlowPass requiere un turno de caja abierto antes de registrar el pago.';
    copy.append(title,desc);item.append(copy,makeAction('Abrir caja','caja'));checklist.append(item);
   }
  };
  form.elements.service_id.addEventListener('change',showState);
  showState();
 }
 function update(){
  queued=false;
  enhanceCharge();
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