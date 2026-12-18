/* FlowPass V43 — screenshot-led workspace pass. Keeps the existing API/forms and handlers. */
(()=>{'use strict';
const body=document.body;
if(body?.dataset.ktSurface!=='flowpass-operator'||!body.classList.contains('fp-ui-v34'))return;
document.documentElement.setAttribute('data-kt-theme','light');
const $=(s,r=document)=>r.querySelector(s);
const $$=(s,r=document)=>[...r.querySelectorAll(s)];
const ctx=()=>window.__fp43FlowPass?.getState?.()||{};
const money=v=>new Intl.NumberFormat('es-MX',{style:'currency',currency:'MXN'}).format((Number(v)||0)/100);
const finance=$('#fp-fin-workspace');
const sourceNav=$('.fp-fin-tabs');
const app=$('#app');
const topbar=$('.fp22-topbar');
const mobileNav=$('.fp40-mobile-nav');
const queueWorkspace=$('#fp-queue-workspace');
let filaFilter='waiting';
let filaObserver=null;
let financeObserver=null;
let reminderObserver=null;
let settingsOrigin=null;

function currentTab(){return $('button[data-fin-tab].on',sourceNav||document)?.dataset.finTab||'turnos';}
function sectionTitle(value){
 const el=$('#fp22-section-label');
 if(el&&el.textContent!==value)el.textContent=value;
 const help={
  Agenda:'Citas, horarios y reservas.',
  Cobrar:'Registra el pago de un servicio.',
  Más:'Accesos para gestionar tu negocio.',
  Fila:'Personas en espera y atención.',
  Configuración:'Preferencias del negocio.',
  'Avisos a clientes':'Recordatorios por WhatsApp.'
 }[value]||'';
 let support=$('#fp43-section-support');
 if(!support&&el){
  support=document.createElement('small');support.id='fp43-section-support';support.className='fp43-section-support';
  el.insertAdjacentElement('afterend',support);
 }
 if(support){support.textContent=help;support.hidden=!help;}
}
function openTab(key){
 const button=$('button[data-fin-tab="'+key+'"]',sourceNav||document);
 if(!button||button.disabled||button.hidden)return false;
 restoreSettings();
 // Explicitly leave Inicio before activating a workspace. The home dashboard
 // keeps the last selected finance tab, so relying on the tab's visual state
 // alone can leave the dashboard mode active over the workspace.
 body.classList.remove('fp34-home-mode','fp42-more-mode','fp43-more-mode','fp43-reminders-mode','fp43-settings-mode','fp43-agenda-mode','fp43-charge-mode','fp43-fila-mode');
 body.classList.add('fp34-workspace-mode');
 button.click();
 // Keep the shell mode aligned with the selected finance tab.
 if(key==='turnos'){
  body.classList.remove('fp43-agenda-mode','fp43-charge-mode','fp43-reminders-mode','fp43-settings-mode');
 }
 window.scrollTo(0,0);
 requestAnimationFrame(updateViews);
 return true;
}
const lineIconPaths={
 house:'<path d="m3 10 9-7 9 7"/><path d="M5 9v12h14V9"/><path d="M9 21v-7h6v7"/>',
 list:'<path d="M8 6h13M8 12h13M8 18h13"/><path d="M3 6h.01M3 12h.01M3 18h.01"/>',
 calendar:'<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
 wallet:'<rect x="3" y="5" width="18" height="15" rx="2"/><path d="M3 9h18M16 14h.01"/>',
 more:'<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
 users:'<path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="10" cy="7" r="4"/><path d="M20 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
 scissors:'<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="m8.12 8.12 12.8 12.8M14 6l6-4M8.12 15.88 14 10"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 chart:'<path d="M3 3v18h18"/><path d="m7 14 4-4 3 3 6-7"/>',
 bell:'<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/>',
 'credit-card':'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h3"/>',
 menu:'<path d="M4 6h16M4 12h16M4 18h16"/>'
};
function lineIcon(name,className){
 const icon=document.createElement('span');icon.className=className||'fp43-line-icon';
 icon.setAttribute('aria-hidden','true');
 icon.innerHTML='<svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">'+(lineIconPaths[name]||lineIconPaths.more)+'</svg>';
 return icon;
}
function makeIcon(symbol,color){
 return lineIcon(symbol,'fp43-more-icon '+color);
}

function buildMore(){
 let view=$('#fp43-more-view');
 if(!view){
  view=document.createElement('section');
  view.id='fp43-more-view';
  view.className='fp43-more-view';
  view.setAttribute('aria-label','Más');
  if(topbar)topbar.insertAdjacentElement('afterend',view);else app.prepend(view);
 }
 return view;
}
const moreView=buildMore();
function populateMore(){
 const available=new Set($$('button[data-fin-tab]',sourceNav||document)
  .filter(button=>!button.disabled&&!button.hidden)
  .map(button=>button.dataset.finTab));
 const groups=[
  [
   {key:'clientes',label:'Clientes',symbol:'users',color:'green',action:'clients'},
   {key:'servicios',label:'Servicios y precios',symbol:'scissors',color:'orange',action:'services'},
   {key:'personal',label:'Horarios',symbol:'clock',color:'blue',action:'hours'},
   {key:'reportes',label:'Reportes',symbol:'chart',color:'purple',action:'reports'}
  ],
  [
   {key:'agenda',label:'Avisos a clientes',symbol:'bell',color:'teal',action:'reminders'},
   {key:'caja',label:'Pagos y cobros',symbol:'credit-card',color:'gray',action:'payments'}
  ]
 ];
 moreView.replaceChildren();
 groups.forEach(items=>{
  const permitted=items.filter(item=>available.has(item.key));
  if(!permitted.length)return;
  const card=document.createElement('div');card.className='fp43-more-card';
  permitted.forEach(item=>{
   const button=document.createElement('button');
   button.type='button';button.className='fp43-more-row';
   button.dataset.fp43MoreAction=item.action;
   button.append(makeIcon(item.symbol,item.color));
   const label=document.createElement('span');label.textContent=item.label;
   button.append(label);
   const arrow=document.createElement('span');arrow.className='fp43-more-chevron';arrow.textContent='›';
   button.append(arrow);
   card.append(button);
  });
  moreView.append(card);
 });
 if(!moreView.childElementCount){
  const empty=document.createElement('p');
  empty.className='fp43-more-empty';
  empty.textContent='No hay herramientas adicionales disponibles para esta cuenta.';
  moreView.append(empty);
 }
}
populateMore();
let moreObserver=null;
if(sourceNav){
 moreObserver=new MutationObserver(()=>{
  if(body.classList.contains('fp43-more-mode'))populateMore();
 });
 moreObserver.observe(sourceNav,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','hidden','class']});
}

function syncDesktopNav(){
 const nav=$('#fp22-nav');
 if(!nav)return;
 const allowed=new Set($('button[data-fin-tab]',sourceNav||document)
  .filter(button=>!button.disabled&&!button.hidden)
  .map(button=>button.dataset.finTab));
 const items=[['home','Inicio'],['turnos','Fila'],['agenda','Agenda'],['cobrar','Cobrar'],['more','Más']];
 const signature=items.filter(([key])=>key==='home'||key==='more'||allowed.has(key))
  .map(([key])=>key+':'+(key==='home'||key==='more'?'':currentTab())).join('|');
 if(nav.dataset.fp43Signature!==signature){
  nav.replaceChildren();
  items.forEach(([key,label])=>{
   if(key!=='home'&&!allowed.has(key))return;
   const button=document.createElement('button');
   button.type='button';button.className='fp43-desktop-link';
   button.dataset.fp43Desktop=key;
   const iconName={home:'house',turnos:'list',agenda:'calendar',cobrar:'wallet',more:'more'}[key];
   button.append(lineIcon(iconName,'fp43-nav-icon'));
   const text=document.createElement('span');text.textContent=label;button.append(text);
   const isHome=body.classList.contains('fp34-home-mode');
   const isMore=body.classList.contains('fp43-more-mode');
   const isActive=key==='home'?isHome:key==='more'?isMore:(!isHome&&!isMore&&currentTab()===key);
   if(isActive)button.setAttribute('aria-current','page');
   button.addEventListener('click',()=>{
    if(key==='more'){showMore();return;}
    if(key==='home'){
     restoreSettings();closeMore();
     window.dispatchEvent(new Event('fp34-home'));
     window.scrollTo(0,0);return;
    }
    openTab(key);
   });
   nav.append(button);
  });
  nav.dataset.fp43Signature=signature;
 }
 const activeKey=body.classList.contains('fp34-home-mode')?'home':
  body.classList.contains('fp43-more-mode')?'more':currentTab();
 nav.querySelectorAll('[data-fp43-desktop]').forEach(button=>{
  if(button.dataset.fp43Desktop===activeKey)button.setAttribute('aria-current','page');
  else button.removeAttribute('aria-current');
 });
 const sideBottom=$('#fp21-sidebar .fp22-side-bottom');
 if(sideBottom)sideBottom.dataset.fp43Ready='1';
}

function setMoreActive(active){
 mobileNav?.querySelectorAll('[data-fp40-nav="more"]').forEach(button=>{
  if(active)button.setAttribute('aria-current','page');else button.removeAttribute('aria-current');
 });
}
function showMore(){
 restoreSettings();
 populateMore();
 body.classList.remove('fp42-more-mode');
 body.classList.remove('fp42-more-mode','fp43-fila-mode','fp43-agenda-mode','fp43-charge-mode','fp43-reminders-mode','fp43-settings-mode');
 body.classList.add('fp43-more-mode');
 moreView.hidden=false;
 setMoreActive(true);sectionTitle('Más');
 syncDesktopNav();
 window.scrollTo(0,0);
}
function closeMore(){
 body.classList.remove('fp42-more-mode','fp43-more-mode');
 const legacyView=$('#fp42-more-view');if(legacyView)legacyView.hidden=true;
 moreView.hidden=true;setMoreActive(false);
 syncDesktopNav();
}
function installMoreTriggers(){
 if(mobileNav){
  const old= $('[data-fp40-nav="more"]',mobileNav);
  if(old&&!old.dataset.fp43Bound){
   const replacement=old.cloneNode(true);
   replacement.dataset.fp43Bound='1';
   old.replaceWith(replacement);
   replacement.addEventListener('click',showMore);
  }
 }
 const sidebar=$('#fp22-nav');
 if(sidebar&&!sidebar.dataset.fp43MoreBound){
  sidebar.dataset.fp43MoreBound='1';
  sidebar.addEventListener('click',event=>{
   const summary=event.target.closest('.fp34-nav-more>summary');
   if(!summary)return;
   event.preventDefault();event.stopImmediatePropagation();showMore();
  },true);
 }
 const summary=$('.fp34-nav-more>summary');
 if(summary)summary.textContent='Más';
 const gear=$('.fp34-settings>summary');
 if(gear&&!gear.dataset.fp43SettingsBound){
  gear.dataset.fp43SettingsBound='1';
  gear.addEventListener('click',event=>{
   event.preventDefault();event.stopImmediatePropagation();showSettings();
  },true);
 }
 installSettingsControls();
}
function showReminders(){
 const panel=$('#fp-reminder-preferences')?.closest('.fp-fin-panel');
 if(!panel)return false;
 body.classList.remove('fp43-more-mode','fp43-settings-mode','fp43-fila-mode','fp43-charge-mode');
 body.classList.add('fp43-agenda-mode','fp43-reminders-mode');
 sectionTitle('Avisos a clientes');
 panel.scrollIntoView({behavior:'smooth',block:'start'});
 return true;
}
function installSettingsControls(){
 const panel=$('#settings-panel');
 if(!panel)return;
 const preferences=$('#fp43-preferences',panel)||(()=>{
  const box=document.createElement('section');box.id='fp43-preferences';box.className='fp43-preferences';
  const title=document.createElement('h3');title.textContent='Preferencias';
  box.append(title);panel.append(box);return box;
 })();
 const refresh=$('#refresh');
 const sound=$('.fp34-sound-slot');
 let timezone=$('#fp43-timezone-setting',preferences);
 if(!timezone){
  timezone=document.createElement('div');timezone.id='fp43-timezone-setting';timezone.className='fp43-timezone-setting';
  const label=document.createElement('span');label.textContent='Zona horaria';
  const value=document.createElement('strong');value.textContent='Hora de Ciudad de México';
  timezone.append(label,value);preferences.append(timezone);
 }
 if(refresh&&refresh.parentElement!==preferences)preferences.append(refresh);
 if(sound&&sound.parentElement!==preferences)preferences.append(sound);
 const theme=$('.fp39-theme-setting');if(theme)theme.remove();
 const control=$('#kt-glass-prefs');
 if(control){
  let slot=$('#fp43-glass-setting',preferences);
  if(!slot){
   slot=document.createElement('div');slot.id='fp43-glass-setting';slot.className='fp43-glass-setting';
   const description=document.createElement('p');description.textContent='Ajusta la intensidad del cristal en la navegación.';
   slot.append(description);preferences.append(slot);
  }
  if(control.parentElement!==slot)slot.append(control);
 }
}
function showSettings(){
 closeMore();
 installSettingsControls();
 const panel=$('#settings-panel');
 if(!panel)return;
 let view=$('#fp43-settings-view');
 if(!view){
  view=document.createElement('section');view.id='fp43-settings-view';view.className='fp43-settings-view';
  const heading=document.createElement('div');heading.className='fp43-settings-heading';
  const title=document.createElement('h2');title.textContent='Configuración';
  const back=document.createElement('button');back.type='button';
  const mobile=()=>matchMedia('(max-width:1000px)').matches;
  back.textContent=mobile()?'← Más':'← Inicio';
  back.addEventListener('click',()=>{
   restoreSettings();
   if(mobile())showMore();
   else window.dispatchEvent(new Event('fp34-home'));
  });
  heading.append(title,back);view.append(heading);
  if(topbar)topbar.insertAdjacentElement('afterend',view);else app.prepend(view);
 }
 if(!settingsOrigin)settingsOrigin={parent:panel.parentElement,next:panel.nextElementSibling};
 $('#fp43-settings-view').append(panel);
 body.classList.remove('fp43-more-mode','fp43-fila-mode','fp43-agenda-mode','fp43-charge-mode','fp43-reminders-mode');
 body.classList.add('fp43-settings-mode');sectionTitle('Configuración');
}
function restoreSettings(){
 const panel=$('#settings-panel');
 if(panel&&settingsOrigin?.parent){
  settingsOrigin.parent.insertBefore(panel,settingsOrigin.next);
  settingsOrigin=null;
 }
 body.classList.remove('fp43-settings-mode');
}
function runMoreAction(action){
 closeMore();
 if(action==='settings'){showSettings();return;}
 const keys={clients:'clientes',services:'servicios',hours:'personal',reports:'reportes',payments:'caja'};
 if(action==='reminders'){
  body.classList.remove('fp43-reminders-mode');
  if(!openTab('agenda'))return;
  if(!showReminders()&&finance){
   reminderObserver?.disconnect();
   reminderObserver=new MutationObserver(()=>{
    if(showReminders())reminderObserver.disconnect();
   });
   reminderObserver.observe(finance,{childList:true,subtree:true});
  }
  return;
 }
 if(!openTab(keys[action]||'clientes'))return;
 if(action==='hours'){
  const locate=()=>{
   const form=$('#fp-agenda-professional');
   if(form){form.scrollIntoView({behavior:'smooth',block:'start'});return true;}
   return false;
  };
  if(!locate()&&finance){
   const observer=new MutationObserver(()=>{if(locate())observer.disconnect();});
   observer.observe(finance,{childList:true,subtree:true});
  }
 }
}
document.addEventListener('click',event=>{
 if(event.target.closest('.fp-fin-tabs [data-fin-tab]'))requestAnimationFrame(updateViews);
 const item=event.target.closest('[data-fp43-more-action]');
 if(item){runMoreAction(item.dataset.fp43MoreAction);return;}
 if(event.target.closest('[data-fp43-open-agenda]')){
  const modal=$('#fp43-agenda-modal');if(modal)modal.hidden=false;
  return;
 }
 if(event.target.closest('[data-fp43-close-agenda]')){
  const modal=$('#fp43-agenda-modal');if(modal)modal.hidden=true;
  return;
 }
 if(event.target.matches('#fp43-agenda-modal')){
  event.target.hidden=true;return;
 }
 const day=event.target.closest('[data-fp43-day]');
 if(day){
  const date=$('#fp-agenda-date');
  if(date&&date.value!==day.dataset.fp43Day){
   date.value=day.dataset.fp43Day;
   date.dispatchEvent(new Event('change',{bubbles:true}));
  }
  return;
 }
 const filter=event.target.closest('[data-fp43-filter]');
 if(filter){setFilaFilter(filter.dataset.fp43Filter);return;}
 if(event.target.closest('#fp43-add-to-queue')){
  const link=$('#publicLink');
  if(link?.href&&link.href!=='')window.open(link.href,'_blank','noopener,noreferrer');
  return;
 }
 if(event.target.closest('[data-fp43-ticket]')){
  const button=event.target.closest('[data-fp43-ticket]');
  window.__fp43FlowPass?.chargeTicket?.(button.dataset.fp43Ticket);
  return;
 }
});
function setFilaFilter(filter){
 filaFilter=filter;
 body.dataset.fp43FilaFilter=filter;
 $$('.fp43-fila-tab').forEach(button=>{
  const on=button.dataset.fp43Filter===filter;
  if(button.classList.contains('active')!==on)button.classList.toggle('active',on);
  if(button.getAttribute('aria-pressed')!==String(on))button.setAttribute('aria-pressed',String(on));
 });
}
function ensureFila(){
 const overview=$('#fp42-queue-overview');
 const queue=$('#queue');
 if(!overview||!queue)return;
 let tabs=$('#fp43-fila-tabs',overview);
 if(!tabs){
  tabs=document.createElement('div');tabs.id='fp43-fila-tabs';tabs.className='fp43-fila-tabs';
  [['waiting','En espera'],['called','Llamando'],['serving','En atención']].forEach(([key,label])=>{
   const button=document.createElement('button');button.type='button';button.className='fp43-fila-tab';
   button.dataset.fp43Filter=key;button.setAttribute('aria-pressed',String(key===filaFilter));
   const text=document.createElement('span');text.textContent=label;
   const count=document.createElement('b');count.dataset.fp43Count=key;count.textContent='0';
   button.append(text,count);tabs.append(button);
  });
  const callButton=$('#call');
  overview.insertBefore(tabs,callButton?.parentElement===overview?callButton:queue);
 }
 let add=$('#fp43-add-to-queue',queueWorkspace);
 if(!add){
  add=document.createElement('button');add.id='fp43-add-to-queue';add.type='button';add.textContent='+ Agregar a la fila';
  overview.insertAdjacentElement('afterend',add);
 }
 const state=ctx();
 const waitingRows=$$('.fp40-waiting-row',queue);
 const calledRows=$$('.fp40-called-card',queue);
 const servingRows=$$('.fp40-serving-row',queue);
 const counts=state.data?.counts||{};
 for(const [key,value] of [['waiting',counts.waiting??waitingRows.length],['called',counts.called??calledRows.length],['serving',counts.serving??servingRows.length]]){
  const count=$('[data-fp43-count="'+key+'"]',tabs);if(count)count.textContent=String(value);
 }

 setFilaFilter(filaFilter);
}
function currentWeek(dateValue){
 const date=new Date((dateValue||new Date().toLocaleDateString('sv-SE'))+'T12:00:00');
 const monday=new Date(date);monday.setDate(date.getDate()-((date.getDay()+6)%7));
 return Array.from({length:7},(_,i)=>{
  const d=new Date(monday);d.setDate(monday.getDate()+i);
  return {date:d,iso:[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')};
 });
}
function enhanceAgenda(){
 if(!finance)return;
 const dateInput=$('#fp-agenda-date',finance);
 const newForm=$('#fp-agenda-new',finance);
 if(!dateInput||!newForm)return;
 const page=dateInput.closest('.fp-fin-page');
 const grid=dateInput.closest('.fp-fin-grid');
 const panel=dateInput.closest('.fp-fin-panel');
 if(!page||!grid||!panel)return;
 let week=$('#fp43-agenda-week',page);
 if(!week){
  week=document.createElement('div');week.id='fp43-agenda-week';week.className='fp43-agenda-week';
  grid.insertAdjacentElement('beforebegin',week);
 }
 if(week.dataset.forDate!==dateInput.value){
  week.replaceChildren();
  const weekdays=['L','M','M','J','V','S','D'];
  currentWeek(dateInput.value).forEach((item,index)=>{
   const button=document.createElement('button');button.type='button';button.className='fp43-day';
   button.dataset.fp43Day=item.iso;
   if(item.iso===dateInput.value)button.classList.add('active');
   const day=document.createElement('small');day.textContent=weekdays[index];
   const number=document.createElement('strong');number.textContent=String(item.date.getDate());
   button.append(day,number);week.append(button);
  });
  week.dataset.forDate=dateInput.value;
 }
 // The original date input remains the data source; only its compact week control is visible.
 dateInput.closest('label')?.classList.add('fp43-date-source');
 const state=ctx();
 const sourceAppointments=state.appointmentData?.appointments||[];
 $$('.fp-fin-listrow',panel).forEach(row=>{
  if(row.dataset.fp43Enhanced==='1')return;
  const oldInfo=row.querySelector(':scope > div');
  const strong=oldInfo?.querySelector('strong');
  const small=oldInfo?.querySelector('small');
  if(!strong||!small)return;
  const heading=strong.textContent.split(' · ');
  const time=heading.shift()||'';
  const customer=heading.join(' · ')||'Cliente';
  const details=small.textContent.split(' · ');
  const service=details[0]||'Servicio';
  const actionArea=row.querySelector('.fp-agenda-actions');
  const moveForm=row.querySelector('form[data-move-form]');
  const actionButton=row.querySelector('[data-agenda-checkin],[data-agenda-cancel],[data-agenda-absent]');
  const id=actionButton?.dataset.agendaCheckin||actionButton?.dataset.agendaCancel||actionButton?.dataset.agendaAbsent||moveForm?.dataset.moveForm;
  const appointment=sourceAppointments.find(item=>item.id===id);
  let status='Por confirmar',statusClass='pending';
  if(appointment?.status==='checked_in'){status='En fila';statusClass='active';}
  else if(appointment?.status==='booked'&&appointment.confirmation_state==='confirmed'){status='Confirmada';statusClass='confirmed';}
  else if(appointment?.status==='cancelled'){status='Cancelada';statusClass='muted';}
  else if(appointment?.status==='no_show'){status='No asistió';statusClass='muted';}
  else if(appointment?.status&&appointment.status!=='booked'){status=appointment.status;statusClass='muted';}
  const timeNode=document.createElement('span');timeNode.className='fp43-appointment-time';timeNode.textContent=time;
  const copy=document.createElement('div');copy.className='fp43-appointment-copy';
  const name=document.createElement('strong');name.textContent=customer;
  const desc=document.createElement('small');desc.textContent=service;
  copy.append(name,desc);
  const badge=document.createElement('span');badge.className='fp43-appointment-status '+statusClass;badge.textContent=status;
  row.classList.add('fp43-appointment-row');row.replaceChildren(timeNode,copy,badge);
  if(actionArea){actionArea.hidden=true;row.append(actionArea);}
  if(moveForm){moveForm.hidden=true;row.append(moveForm);}
  row.dataset.fp43Enhanced='1';
 });
 let modal=$('#fp43-agenda-modal',finance);
 if(!modal){
  modal=document.createElement('div');modal.id='fp43-agenda-modal';modal.className='fp43-agenda-modal';modal.hidden=true;
  const card=document.createElement('div');card.className='fp43-agenda-modal-card';
  const header=document.createElement('div');header.className='fp43-agenda-modal-head';
  const title=document.createElement('strong');title.textContent='Nueva cita';
  const close=document.createElement('button');close.type='button';close.textContent='×';close.setAttribute('aria-label','Cerrar');close.dataset.fp43CloseAgenda='1';
  header.append(title,close);
  const content=document.createElement('div');content.className='fp43-agenda-modal-content';
  card.append(header,content);modal.append(card);finance.append(modal);
 }
 const newPanel=newForm.closest('.fp-fin-panel');
 const modalContent=$('.fp43-agenda-modal-content',modal);
 if(newPanel&&modalContent&&newPanel.parentElement!==modalContent)modalContent.append(newPanel);
 let open=$('#fp43-open-new',page);
 if(!open){
  open=document.createElement('button');open.id='fp43-open-new';open.type='button';open.dataset.fp43OpenAgenda='1';open.textContent='+ Nueva cita';
  page.append(open);
 }
}
function enhanceCharge(){
 if(!finance)return;
 const form=$('#fp-fin-charge',finance);
 const page=form?.closest('.fp-fin-page');
 if(!form||!page)return;
 const state=ctx();
 const data=state.data||{};
 const services=state.fin?.services||[];
 const pending=[...(data.active||[]),...(data.recent||[])].filter(ticket=>['serving','done'].includes(ticket.status)&&!ticket.paid);
 const serviceFor=ticket=>services.find(service=>service.name.toLocaleLowerCase('es')===String(ticket.service||'').toLocaleLowerCase('es'));
 const total=pending.reduce((sum,ticket)=>sum+Number(serviceFor(ticket)?.price_cents||0),0);
 let summary=$('#fp43-charge-summary',page);
 if(!summary){
  summary=document.createElement('div');summary.id='fp43-charge-summary';summary.className='fp43-charge-summary';
  const balance=document.createElement('section');balance.className='fp43-balance';
  const label=document.createElement('span');label.textContent='Pendiente de cobro';
  const amount=document.createElement('strong');amount.dataset.fp43PendingTotal='1';
  const count=document.createElement('small');count.dataset.fp43PendingCount='1';
  balance.append(label,amount,count);
  const list=document.createElement('section');list.className='fp43-pending-list';
  const heading=document.createElement('h2');heading.textContent='POR COBRAR';
  const rows=document.createElement('div');rows.className='fp43-pending-rows';
  list.append(heading,rows);summary.append(balance,list);
  const grid=form.closest('.fp-fin-grid');
  if(grid)grid.insertAdjacentElement('beforebegin',summary);else page.prepend(summary);
 }
 const totalText=money(total),countText=pending.length+' servicios';
 const totalEl=$('[data-fp43-pending-total]',summary),countEl=$('[data-fp43-pending-count]',summary);
 if(totalEl.textContent!==totalText)totalEl.textContent=totalText;
 if(countEl.textContent!==countText)countEl.textContent=countText;
 const rows=$('.fp43-pending-rows',summary);
 const signature=pending.map(ticket=>[ticket.id,ticket.number,ticket.name,ticket.service,serviceFor(ticket)?.price_cents||0,ticket.id===state.ticketToCharge].join(':')).join('|');
 if(rows.dataset.signature!==signature){
  rows.replaceChildren();
  pending.forEach(ticket=>{
   const service=serviceFor(ticket);
   const button=document.createElement('button');button.type='button';button.className='fp43-pending-row';
   button.dataset.fp43Ticket=ticket.id;
   if(ticket.id===state.ticketToCharge)button.classList.add('selected');
   const code=document.createElement('span');code.className='fp43-pending-number';code.textContent='#'+String(ticket.number).padStart(2,'0');
   const copy=document.createElement('span');copy.className='fp43-pending-copy';
   const name=document.createElement('strong');name.textContent=ticket.name||'Cliente';
   const desc=document.createElement('small');desc.textContent=ticket.service||'Servicio';
   copy.append(name,desc);
   const price=document.createElement('strong');price.className='fp43-pending-price';price.textContent=money(service?.price_cents||0);
   button.append(code,copy,price);rows.append(button);
  });
  if(!pending.length){
   const empty=document.createElement('p');empty.className='fp43-pending-empty';empty.textContent='No hay servicios pendientes de cobro.';
   rows.append(empty);
  }
  rows.dataset.signature=signature;
 }
 const method=form.querySelector('.fp-fin-methods')?.parentElement;
 if(method)method.classList.add('fp43-method-wrap');
 form.classList.add('fp43-charge-form');
 const selected=pending.find(ticket=>ticket.id===state.ticketToCharge);
 const selectedService=selected?serviceFor(selected):services.find(s=>s.id===form.elements.service_id?.value);
 const submit=form.querySelector('button[type="submit"]');
 if(submit&&submit.textContent.trim()!=='Cobrar')submit.textContent='Cobrar';
 const grid=form.closest('.fp-fin-grid');
 if(grid)grid.classList.add('fp43-charge-grid');
}
function ensureHomeLayout(){
 const board=$('#board'),dashboard=$('#fp34-dashboard');
 if(board&&dashboard&&board.parentElement===dashboard.parentElement&&board.nextElementSibling!==dashboard){
  board.insertAdjacentElement('afterend',dashboard);
 }
 const extras=$('#fp34-dashboard .fp34-more');
 if(extras&&!extras.open)extras.open=true;
}
function applySharedComponents(){
 $('.panel,.fp-fin-panel,.fp43-more-card,.fp34-action').forEach(node=>node.classList.add('fp-card'));
 $('.metric,.fp-fin-stat,.fp34-metric').forEach(node=>node.classList.add('fp-stat-card'));
 $('button.primary,.button.primary,.fp-fin-form>button[type="submit"]').forEach(node=>node.classList.add('fp-button-primary'));
 $('.fp-fin-minor,.fp40-secondary-action,.fp40-remove-action').forEach(node=>node.classList.add('fp-button-secondary'));
}
function updateViews(){
 ensureHomeLayout();
 applySharedComponents();
 installMoreTriggers();
 syncDesktopNav();
 const tab=currentTab();
 const isHome=body.classList.contains('fp34-home-mode');
 const isFila=!isHome&&tab==='turnos'&&!body.classList.contains('fp43-more-mode')&&!body.classList.contains('fp43-settings-mode');
 body.classList.toggle('fp43-fila-mode',isFila);
 // A remembered finance tab must not activate its workspace styling while
 // the user is viewing Inicio.
 body.classList.toggle('fp43-agenda-mode',!isHome&&tab==='agenda'&&!body.classList.contains('fp43-reminders-mode'));
 body.classList.toggle('fp43-charge-mode',!isHome&&tab==='cobrar');
 if(!isFila)body.removeAttribute('data-fp43-fila-filter');
 if(isFila)ensureFila();
 if(tab==='agenda')enhanceAgenda();
 if(tab==='cobrar')enhanceCharge();
 const heading=body.classList.contains('fp43-more-mode')?'Más':
  body.classList.contains('fp43-settings-mode')?'Configuración':
  body.classList.contains('fp43-reminders-mode')?'Avisos a clientes':
  isHome?'Inicio':({
   turnos:'Fila',agenda:'Agenda',cobrar:'Cobrar',personal:'Horarios',
   servicios:'Servicios y precios',clientes:'Clientes',reportes:'Reportes',
   caja:'Pagos y cobros',ventas:'Ventas',comisiones:'Comisiones',gastos:'Gastos',combinado:'Reportes'
  }[tab]||'Más');
 sectionTitle(heading);
}
const glassObserver=new MutationObserver(installSettingsControls);
const sidebarForGlass=$('#fp21-sidebar');
if(sidebarForGlass)glassObserver.observe(sidebarForGlass,{childList:true,subtree:true});
installSettingsControls();
const board=$('#board');
if(board){
 const observer=new MutationObserver(updateViews);
 observer.observe(board,{childList:true,subtree:true,attributes:true,attributeFilter:['class','hidden']});
}
if(finance){
 financeObserver=new MutationObserver(()=>requestAnimationFrame(updateViews));
 financeObserver.observe(finance,{childList:true,subtree:true});
}
if(queueWorkspace){
 filaObserver=new MutationObserver(()=>requestAnimationFrame(updateViews));
 filaObserver.observe(queueWorkspace,{childList:true,subtree:true});
}
mobileNav?.addEventListener('click',event=>{
 const item=event.target.closest('[data-fp40-nav]');
 if(item&&item.dataset.fp40Nav!=='more'){restoreSettings();closeMore();body.classList.remove('fp43-reminders-mode','fp43-settings-mode');}
});
window.addEventListener('fp34-home',()=>{restoreSettings();closeMore();body.classList.remove('fp43-reminders-mode','fp43-settings-mode','fp43-fila-mode','fp43-agenda-mode','fp43-charge-mode','fp34-workspace-mode');body.classList.add('fp34-home-mode');sectionTitle('Inicio');updateViews();requestAnimationFrame(syncDesktopNav);});
installMoreTriggers();
updateViews();
})();