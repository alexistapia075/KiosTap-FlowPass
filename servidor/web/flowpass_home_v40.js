/* FlowPass V40 — compact business header and native permission-aware mobile tabs. */
(()=>{'use strict';
function start(){
 const body=document.body;if(body.dataset.ktSurface!=='flowpass-operator'||!body.classList.contains('fp-ui-v34'))return;
 const sidebar=document.getElementById('fp21-sidebar'),scrim=document.getElementById('fp21-scrim'),menu=document.getElementById('fp21-menu-toggle');
 const topCopy=document.querySelector('.fp22-topbar-copy'),business=document.getElementById('business'),status=document.getElementById('status');
 if(topCopy&&business&&status&&!topCopy.querySelector('.fp40-business-head')){
  const head=document.createElement('div');head.className='fp40-business-head';head.append(business,status);topCopy.prepend(head);
 }
 const mobile=matchMedia('(max-width:1000px)');
 function setShell(){
  if(!sidebar)return;
  if(!mobile.matches){sidebar.inert=false;sidebar.setAttribute('aria-hidden','false');body.classList.remove('fp21-drawer-open','fp22-menu-open');scrim?.setAttribute('aria-hidden','true')}
  else if(!body.classList.contains('fp21-drawer-open')){sidebar.inert=true;sidebar.setAttribute('aria-hidden','true')}
 }
 setShell();mobile.addEventListener?.('change',setShell);
 const nav=document.createElement('nav');nav.className='fp40-mobile-nav';nav.setAttribute('aria-label','Navegación principal');nav.hidden=true;
 const make=(label,mark,action,key)=>{const b=document.createElement('button');b.type='button';b.dataset.fp40Nav=key;const icon=document.createElement('span');icon.setAttribute('aria-hidden','true');icon.textContent=mark;const text=document.createElement('small');text.textContent=label;b.append(icon,text);b.addEventListener('click',action);nav.append(b);return b};
 const goHome=()=>window.dispatchEvent(new Event('fp34-home'));
 const goTab=key=>{const source=document.querySelector('.fp-fin-tabs button[data-fin-tab="'+key+'"]');if(source&&!source.disabled&&!source.hidden)source.click()};
 make('Inicio','⌂',goHome,'home');
 make('Fila','≡',()=>goTab('turnos'),'turnos');
 make('Agenda','▦',()=>goTab('agenda'),'agenda');
 make('Cobrar','$',()=>goTab('cobrar'),'cobrar');
 make('Más','•••',()=>{if(menu)menu.click()},'more');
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