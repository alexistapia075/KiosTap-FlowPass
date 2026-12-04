/* Design-layer only. No changes to orders, licensing, payments, auth or booking data. */
(()=>{'use strict';
const root=document.documentElement;
const fastOperator=document.body?.dataset.ktSurface==='operator'&&location.pathname!=='/classic';
const flowpassOperator=document.body?.dataset.ktSurface==='flowpass-operator';
const key=fastOperator?'kt_prismatic_quality_operator_v62':'kt_prismatic_quality_v24';
let quality=fastOperator?'light':'full';
try{const saved=localStorage.getItem(key);if(saved==='full'||saved==='light')quality=saved}catch{}
if(matchMedia('(prefers-reduced-motion: reduce)').matches)quality='light';
root.dataset.glassQuality=quality;
const targetSelector=['body:has(.hero[data-prism-theme=\"booking\"]) .card','body:has(.hero[data-prism-theme=\"booking\"]) .pick','body:has(.hero[data-prism-theme=\"booking\"]) .date-pick','body:has(.hero[data-prism-theme=\"booking\"]) .slot','.flow-module .fp-surface','.flow-module .fp-metric','.flow-module .fp-service-tile','.flow-module .fp-action-card','.flow-module .fp-panel','.flow-module .fp-primary-small','.flow-module .fp-charge','.flow-module .fp-mini','.flow-module .fp-hero-button','.flow-module .fp-page-tools button','.cloud-card','.cloud-pane','.module-card','.auth-form-box','.cash-panel','.product','.panel','.metric','.fp-fin-panel','.sidebar .nav button','.sidebar button[data-page]','.sidebar .side-link'].join(',');
function sync(){
 if(flowpassOperator){
  document.body.dataset.prismProduct='flowpass';
  document.querySelectorAll('.liquid-lens').forEach(el=>{
   if(!el.matches('.fp22-sidebar,.fp22-topbar'))el.classList.remove('liquid-lens');
  });
  const sidebar=document.querySelector('.fp22-sidebar,.sidebar');
  const topbar=document.querySelector('.fp22-topbar');
  [sidebar,topbar].filter(Boolean).forEach(el=>el.classList.add('liquid-lens'));
  if(sidebar&&!document.querySelector('#kt-glass-prefs')){
   const b=document.createElement('button');b.id='kt-glass-prefs';b.type='button';b.setAttribute('aria-label','Cambiar intensidad visual del cristal');
   b.addEventListener('click',()=>{quality=root.dataset.glassQuality==='full'?'light':'full';root.dataset.glassQuality=quality;try{localStorage.setItem(key,quality)}catch{}label(b)});
   const foot=sidebar.querySelector('.fp22-side-bottom,.sidefoot');(foot||sidebar).appendChild(b);label(b);
  }
  return;
 }
 if(fastOperator){
  // V62 keeps readable content solid; any optional lens belongs only to navigation.
  document.body.dataset.prismProduct='kiostap';
  document.querySelectorAll('.mobile-bottom,.topbar-actions .kt33-settings').forEach(el=>{
   if(!el.classList.contains('liquid-lens'))el.classList.add('liquid-lens');
  });
  document.querySelector('#kt-glass-prefs')?.remove();
  return;
 }
 const flow=!!document.querySelector('.flow-module,.fp-hero,.top[data-prism-theme="flowpass"],.hero[data-prism-theme="booking"]');
 document.body.dataset.prismProduct=flow?'flowpass':'kiostap';
 // Decorative optics are on glass surfaces, not content or state containers.
 document.querySelectorAll(targetSelector).forEach(el=>{if(!el.classList.contains('liquid-lens'))el.classList.add('liquid-lens')});
 const sidebar=document.querySelector('.sidebar');
 if(sidebar&&!document.querySelector('#kt-glass-prefs')){
  const b=document.createElement('button');b.id='kt-glass-prefs';b.type='button';b.setAttribute('aria-label','Cambiar intensidad visual del cristal');
  b.addEventListener('click',()=>{quality=root.dataset.glassQuality==='full'?'light':'full';root.dataset.glassQuality=quality;try{localStorage.setItem(key,quality)}catch{}label(b)});
  const foot=sidebar.querySelector('.sidefoot');(foot||sidebar).appendChild(b);label(b);
 }
}
function label(b){let full=root.dataset.glassQuality==='full';b.innerHTML='<span>✧ Efecto cristal</span><strong>'+ (full?'Alto':'Ligero') +' ↻</strong>';b.setAttribute('aria-pressed',String(full));b.title=full?'Reducir los efectos visuales':'Activar los efectos visuales completos';}
let queued=false;
function schedule(){if(queued)return;queued=true;requestAnimationFrame(()=>{queued=false;sync()})}
const observer=new MutationObserver(schedule);
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>{sync();observer.observe(document.body,{childList:true,subtree:true})},{once:true});
else {sync();observer.observe(document.body,{childList:true,subtree:true})}
// Pointer light tracks only the active optical surface; no per-card listeners or canvas allocation.
let target=null,frame=0,x=0,y=0;
document.addEventListener('pointermove',e=>{
 if(root.dataset.glassQuality==='light'||matchMedia('(prefers-reduced-motion: reduce)').matches)return;
 const el=e.target.closest?.('.liquid-lens');if(!el)return;
 target=el;const rect=el.getBoundingClientRect();x=Math.round(100*(e.clientX-rect.left)/Math.max(rect.width,1));y=Math.round(100*(e.clientY-rect.top)/Math.max(rect.height,1));
 if(!frame)frame=requestAnimationFrame(()=>{frame=0;if(target&&target.isConnected){target.style.setProperty('--mx',x+'%');target.style.setProperty('--my',y+'%')}});
},{passive:true});
})();
