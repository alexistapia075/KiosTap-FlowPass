/* FlowPass V39 · share the exact appearance preference used by KiosTap. */
(()=>{
 'use strict';
 function refresh(){
  const current=document.documentElement.dataset.ktTheme==='dark'?'dark':'light';
  document.querySelectorAll('[data-op="set-theme"]').forEach(button=>{
   button.setAttribute('aria-pressed',String(button.dataset.theme===current));
  });
 }
 document.addEventListener('click',event=>{
  const button=event.target instanceof Element?event.target.closest('[data-op="set-theme"]'):null;
  if(!button)return;
  if(!['light','dark'].includes(button.dataset.theme))return;
  if(window.KiosTapTheme?.set)window.KiosTapTheme.set(button.dataset.theme);
  refresh();
 });
 document.addEventListener('DOMContentLoaded',refresh,{once:true});
 window.addEventListener('storage',event=>{
  if(event.key==='kiostap-operator-theme'||event.key===null)refresh();
 });
 if(document.readyState!=='loading')refresh();
})();