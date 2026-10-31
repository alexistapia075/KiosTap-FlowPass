/* KiosTap + FlowPass — accessible motion layer. No business requests or navigation interception. */
(()=>{'use strict';
 const body=document.body;if(!body||!body.dataset.ktSurface)return;
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 const css='button,a,[role="button"]';
 const dialog='.cloud-modal,.modal,[role="dialog"],.delivery-card';
 const view='#screen,#view,.fp-fin-page,#fp-fin-workspace,#fp-queue-workspace,.auth-shell';
 const enter=(el,cls)=>{if(reduced.matches||!(el instanceof HTMLElement)||el.hidden||el.closest('[hidden]'))return;el.classList.remove(cls);void el.offsetWidth;el.classList.add(cls);};
 let frame=0;const pending=new Set();
 const observer=new MutationObserver(records=>{
  for(const record of records)for(const node of record.addedNodes)if(node.nodeType===1)pending.add(node);
  if(frame||!pending.size)return;
  frame=requestAnimationFrame(()=>{
   frame=0;const batch=[...pending];pending.clear();
   for(const node of batch){
    if(!(node instanceof Element))continue;
    if(node.matches(dialog))enter(node,'kt-motion-dialog-enter');
    node.querySelectorAll(dialog).forEach(el=>enter(el,'kt-motion-dialog-enter'));
    if(node.matches(view))enter(node,'kt-motion-enter');
   }
  });
 });
 observer.observe(body,{subtree:true,childList:true});
 const allow=el=>el instanceof HTMLElement&&el.matches(css)&&!el.matches(':disabled,[aria-disabled="true"]');
 document.addEventListener('pointerdown',e=>{
  if(reduced.matches)return;
  const el=e.target instanceof Element?e.target.closest(css):null;
  if(!allow(el))return;
  el.classList.add('kt-motion-pressed');
 },{capture:true,passive:true});
 const release=e=>{const el=e.target instanceof Element?e.target.closest(css):null;if(el)el.classList.remove('kt-motion-pressed')};
 for(const type of ['pointerup','pointercancel','pointerleave'])document.addEventListener(type,release,{capture:true,passive:true});
 document.addEventListener('animationend',e=>{const el=e.target;if(el instanceof HTMLElement)el.classList.remove('kt-motion-enter','kt-motion-dialog-enter','kt-motion-confirm')},{passive:true});
})();
