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
 const originalNav=document.querySelector('.fp-fin-tabs');
 const dashboard=document.getElementById('fp34-dashboard');
 const actionGrid=dashboard?.querySelector('.fp34-action-grid');
 const metrics=dashboard?.querySelector('.fp34-metrics');
 const moreGrid=dashboard?.querySelector('.fp34-more-grid');
 if(actionGrid&&metrics){
  // The user's first choice is an action, not a KPI. Reorder existing live elements.
  actionGrid.after(metrics);
 }
 // Promote the existing Clientes action; move it rather than cloning it so the
 // original delegated navigation and role filtering remain intact.
 const clientShortcut=moreGrid?.querySelector('[data-fp34-tab="clientes"]');
 if(actionGrid&&clientShortcut&&!clientShortcut.dataset.fp2Clients){
  clientShortcut.classList.add('fp34-action','fp34-action-clients');
  clientShortcut.dataset.fp2Clients='1';
  clientShortcut.innerHTML='<span class="fp34-action-symbol" aria-hidden="true">◎</span><span><strong>Clientes</strong><small>Historial y seguimiento</small></span><span aria-hidden="true" class="fp34-chevron">›</span>';
  actionGrid.append(clientShortcut);
 }
 // Group secondary modules by intent so the drawer is a short, understandable list.
 // These groups contain the original role-filtered buttons, never duplicate actions.
 if(moreGrid&&!moreGrid.dataset.fp2Grouped){
  const definitions=[
   {title:'Configuración del negocio',keys:['personal','servicios'],className:'fp2-tool-group-setup'},
   {title:'Finanzas y análisis',keys:['caja','ventas','comisiones','gastos','reportes'],className:'fp2-tool-group-finance'}
  ];
  const buttons=[...moreGrid.querySelectorAll(':scope > button[data-fp34-tab]')];
  for(const definition of definitions){
   const group=document.createElement('section');group.className='fp2-tool-group '+definition.className;
   const heading=document.createElement('h3');heading.className='fp2-tool-group-heading';heading.textContent=definition.title;group.append(heading);
   for(const key of definition.keys){
    const button=buttons.find(item=>item.dataset.fp34Tab===key);
    if(button)group.append(button);
   }
   moreGrid.append(group);
  }
  moreGrid.dataset.fp2Grouped='1';
  const summary=dashboard.querySelector('.fp34-more > summary');
  if(summary?.firstChild)summary.firstChild.textContent='Gestión y análisis ';
 }
 function syncToolGroups(){
  for(const group of moreGrid?.querySelectorAll('.fp2-tool-group')||[]){
   group.hidden=!group.querySelector('button[data-fp34-tab]:not([hidden])');
  }
 }
 syncToolGroups();
 if(dashboard)new MutationObserver(syncToolGroups).observe(dashboard,{subtree:true,attributes:true,attributeFilter:['hidden']});
 function syncPermissionVisibility(){
  const agenda=originalNav?.querySelector('button[data-fin-tab="agenda"]');
  const clients=originalNav?.querySelector('button[data-fin-tab="clientes"]');
  const allowedAgenda=!!agenda&&!agenda.disabled&&!agenda.hidden;
  const allowedClients=!!clients&&!clients.disabled&&!clients.hidden;
  const cta=topActions?.querySelector('.fp34-new-appointment');
  if(cta)cta.hidden=!allowedAgenda;
  if(clientShortcut)clientShortcut.hidden=!allowedClients;
 }
 syncPermissionVisibility();
 if(originalNav)new MutationObserver(syncPermissionVisibility).observe(originalNav,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','hidden']});
 function enhanceAgenda(){
  const workspace=document.getElementById('fp-fin-workspace');
  const form=workspace?.querySelector('#fp-agenda-new');
  if(!workspace||!form||form.dataset.fp2Enhanced==='1')return;
  form.dataset.fp2Enhanced='1';
  // Keep the essential booking fields visible; optional note and reminder consent
  // remain in the same form so the existing submit handler and validation are unchanged.
  const optional=[...form.querySelectorAll('input[name="note"],input[name="contact_phone"],input[name="reminder_consent"]')]
   .map(input=>input.closest('label')).filter(Boolean);
  if(optional.length){
   const details=document.createElement('details');details.className='fp2-appointment-extras';
   const summary=document.createElement('summary');
   summary.innerHTML='<span>Detalles opcionales</span><small>Nota y recordatorios por WhatsApp</small><span aria-hidden="true">⌄</span>';
   details.append(summary);
   const hasValues=optional.some(label=>{
    const input=label.querySelector('input');
    return input?.type==='checkbox'?input.checked:!!input?.value?.trim();
   });
   details.open=hasValues;
   const anchor=form.querySelector('button[type="submit"],button:not([type])');
   form.insertBefore(details,anchor||null);
   optional.forEach(label=>details.append(label));
  }
  // Advanced schedule maintenance is available when needed, but no longer competes
  // visually with the daily appointment list and new-booking form.
  const grid=workspace.querySelector('.fp-fin-grid');
  const aside=grid?.querySelector(':scope > aside');
  if(aside){
   const panels=[...aside.querySelectorAll(':scope > .fp-fin-panel')];
   const wrap=(panel,title,description,kind)=>{
    if(!panel||panel.dataset.fp2Collapsed==='1')return;
    panel.dataset.fp2Collapsed='1';
    const details=document.createElement('details');details.className='fp2-advanced-panel '+kind;
    const summary=document.createElement('summary');
    const heading=document.createElement('span');heading.textContent=title;
    const note=document.createElement('small');note.textContent=description;
    const caret=document.createElement('span');caret.textContent='⌄';caret.setAttribute('aria-hidden','true');
    summary.append(heading,note,caret);details.append(summary,panel);aside.append(details);
   };
   wrap(panels[1],'Descansos y ausencias','Bloquea horarios, vacaciones y días libres','fp2-schedule-settings');
   wrap(panels[2],'Personal y horarios','Gestiona profesionales y disponibilidad','fp2-team-settings');
  }
 }
 // Progressive disclosure preserves the original form elements and delegated handlers.
 function enhanceFinanceViews(){
  enhanceAgenda();
  const workspace=document.getElementById('fp-fin-workspace');
  const page=workspace?.querySelector('.fp-fin-page');
  if(!page)return;
  const disclosure=(node,title,description,kind)=>{
   if(!node||node.dataset.fp2Collapsed==='1')return;
   node.dataset.fp2Collapsed='1';
   const details=document.createElement('details');details.className='fp2-advanced-panel fp2-finance-disclosure '+kind;
   const summary=document.createElement('summary');
   const heading=document.createElement('span');heading.textContent=title;
   const note=document.createElement('small');note.textContent=description;
   const caret=document.createElement('span');caret.textContent='⌄';caret.setAttribute('aria-hidden','true');
   summary.append(heading,note,caret);details.append(summary,node);node.before(details);
  };
  // Customer creation is occasional; keep customer history as the main surface.
  const customerForm=page.querySelector('#fp-fin-new-customer');
  if(customerForm){
   const panel=customerForm.closest('aside.fp-fin-panel');
   disclosure(panel,'Registrar cliente','Crear una ficha para guardar visitas y compras','fp2-customer-create');
  }
  // Keep the cash open/close action prominent; put manual movements and ledgers one level down.
  if(page.querySelector('#fp-fin-open,#fp-fin-close')){
   const grid=page.querySelector('.fp-fin-grid');
   const movementPanel=grid?.querySelector(':scope > aside.fp-fin-panel');
   disclosure(movementPanel,'Entradas y salidas','Registrar movimientos manuales de efectivo','fp2-cash-movements');
   for(const panel of [...page.querySelectorAll(':scope > .fp-fin-panel')]){
    const heading=panel.querySelector('h2')?.textContent?.trim()||'';
    if(heading==='Últimos movimientos de caja')disclosure(panel,'Movimientos recientes','Consulta los últimos movimientos registrados','fp2-cash-history');
    else if(heading.startsWith('Arqueo detallado'))disclosure(panel,'Arqueo detallado','Desglose de efectivo, tarjeta y transferencia','fp2-cash-breakdown');
    else if(heading==='Historial de cortes')disclosure(panel,'Historial de cortes','Consulta cierres anteriores y diferencias','fp2-cash-shifts');
   }
  }
  // Service catalogue is easier to scan as name, price and duration; edit on demand.
  for(const form of page.querySelectorAll('form.fp37-service-item')){
   if(form.dataset.fp2Service==='1')continue;
   form.dataset.fp2Service='1';
   const name=form.querySelector('[name="name"]')?.value?.trim()||'Servicio';
   const price=form.querySelector('[name="price"]')?.value||'0';
   const duration=form.querySelector('[name="minutes"]')?.value||'';
   const details=document.createElement('details');details.className='fp2-advanced-panel fp2-service-disclosure';
   const summary=document.createElement('summary');
   const heading=document.createElement('span');heading.textContent=name;
   const note=document.createElement('small');note.textContent='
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
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();+price+' MXN · '+duration+' min';
   const caret=document.createElement('span');caret.textContent='⌄';caret.setAttribute('aria-hidden','true');
   summary.append(heading,note,caret);details.append(summary,form);form.before(details);
  }
 }
 const financeWorkspace=document.getElementById('fp-fin-workspace');
 if(financeWorkspace)new MutationObserver(enhanceFinanceViews).observe(financeWorkspace,{childList:true});
 enhanceFinanceViews();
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
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();