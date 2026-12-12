/* FlowPass V40 — compact business header and native permission-aware mobile tabs. */
(()=>{'use strict';
function start(){
 const body=document.body;if(body.dataset.ktSurface!=='flowpass-operator'||!body.classList.contains('fp-ui-v34'))return;
 const sidebar=document.getElementById('fp21-sidebar'),scrim=document.getElementById('fp21-scrim'),menu=document.getElementById('fp21-menu-toggle');
 const topCopy=document.querySelector('.fp22-topbar-copy'),business=document.getElementById('business'),status=document.getElementById('status');
 if(topCopy&&business&&status&&!topCopy.querySelector('.fp40-business-head')){
  const head=document.createElement('div');head.className='fp40-business-head';head.append(business,status);topCopy.prepend(head);
 }
 const iconPaths={
  house:'<path d="m3 10 9-7 9 7"/><path d="M5 9v12h14V9"/><path d="M9 21v-7h6v7"/>',
  list:'<path d="M8 6h13M8 12h13M8 18h13"/><path d="M3 6h.01M3 12h.01M3 18h.01"/>',
  calendar:'<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  wallet:'<rect x="3" y="5" width="18" height="15" rx="2"/><path d="M3 9h18M16 14h.01"/>',
  more:'<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
  menu:'<path d="M4 6h16M4 12h16M4 18h16"/>'
 };
 const makeSvg=name=>'<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'+(iconPaths[name]||iconPaths.more)+'</svg>';
 if(menu&&!menu.dataset.fp40Icon){menu.dataset.fp40Icon='1';menu.innerHTML=makeSvg('menu');}
 document.querySelectorAll('.fp34-action').forEach(tile=>{
  const symbol=tile.querySelector('.fp34-action-symbol');
  const key=tile.dataset.fp34Tab;
  if(symbol){symbol.innerHTML=makeSvg(key==='agenda'?'calendar':key==='turnos'?'list':'wallet');symbol.setAttribute('aria-hidden','true');}
 });
 const mobile=matchMedia('(max-width:1000px)');
 function setShell(){
  if(!sidebar)return;
  // FlowPass uses a persistent, visible side menu. The old responsive drawer
  // logic marked this same visible sidebar inert below 1001px, so the cursor
  // became an arrow and every menu item stopped receiving pointer events.
  // Keep the real navigation interactive at every viewport width.
  sidebar.inert=false;
  sidebar.removeAttribute('inert');
  sidebar.setAttribute('aria-hidden','false');
  body.classList.remove('fp21-drawer-open','fp22-menu-open');
  scrim?.setAttribute('aria-hidden','true');
 }
 setShell();mobile.addEventListener?.('change',setShell);
 const nav=document.createElement('nav');nav.className='fp40-mobile-nav';nav.setAttribute('aria-label','Navegación principal');nav.hidden=true;
 const make=(label,iconName,action,key)=>{const b=document.createElement('button');b.type='button';b.dataset.fp40Nav=key;const icon=document.createElement('span');icon.className='fp40-nav-icon';icon.setAttribute('aria-hidden','true');icon.innerHTML=makeSvg(iconName);const text=document.createElement('small');text.textContent=label;b.append(icon,text);b.addEventListener('click',action);nav.append(b);return b};
 const goHome=()=>window.dispatchEvent(new Event('fp34-home'));
 const goTab=key=>{const source=document.querySelector('.fp-fin-tabs button[data-fin-tab="'+key+'"]');if(source&&!source.disabled&&!source.hidden)source.click()};
 make('Inicio','house',goHome,'home');
 make('Fila','list',()=>goTab('turnos'),'turnos');
 make('Agenda','calendar',()=>goTab('agenda'),'agenda');
 make('Cobrar','wallet',()=>goTab('cobrar'),'cobrar');
 make('Más','more',()=>{if(menu)menu.click()},'more');
 document.body.append(nav);
 function sync(){
  const board=document.getElementById('board'),auth=document.getElementById('auth'),license=document.getElementById('license');
  const loggedOut=!!auth&&!auth.classList.contains('hidden');const locked=!!license&&!license.classList.contains('hidden');
  const shouldHide=!mobile.matches||!board||board.classList.contains('hidden')||loggedOut||locked;
  // Do not write the reflected boolean attribute on every observer pass.
  // Re-writing nav.hidden while observing the whole body created a mutation loop.
  if(nav.hidden!==shouldHide)nav.hidden=shouldHide;
  const home=body.classList.contains('fp34-home-mode');
  const active=document.querySelector('.fp-fin-tabs button[data-fin-tab].on')?.dataset.finTab||'turnos';
  nav.querySelectorAll('[data-fp40-nav]').forEach(b=>{
   const key=b.dataset.fp40Nav;const on=key==='home'?home:(key===active&&!home);
   if(on){if(b.getAttribute('aria-current')!=='page')b.setAttribute('aria-current','page');}
   else if(b.hasAttribute('aria-current'))b.removeAttribute('aria-current');
  });
  setShell();
 }
 // Observe only the sources that can change navigation state. The mobile nav
 // itself is intentionally outside the observer to prevent self-triggering.
 const observer=new MutationObserver(sync);
 const board=document.getElementById('board'),auth=document.getElementById('auth'),license=document.getElementById('license');
 if(board)observer.observe(board,{attributes:true,attributeFilter:['class','hidden']});
 if(auth)observer.observe(auth,{attributes:true,attributeFilter:['class']});
 if(license)observer.observe(license,{attributes:true,attributeFilter:['class']});
 const originalNav=document.querySelector('.fp-fin-tabs');
 if(originalNav)observer.observe(originalNav,{subtree:true,childList:true,attributes:true,attributeFilter:['class','hidden','disabled']});
 window.addEventListener('fp34-home',sync);window.addEventListener('resize',sync,{passive:true});sync();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();