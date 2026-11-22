/* Shared operator preference. Runs before paint; never reads session data. */
(()=>{'use strict';
 const key='kiostap-operator-theme';
 let current='light';
 try{current=localStorage.getItem(key)==='dark'?'dark':'light'}catch{}
 function apply(theme){
  current=theme==='dark'?'dark':'light';
  document.documentElement.dataset.ktTheme=current;
  if(document.body)document.body.dataset.ktTheme=current;
  const meta=document.querySelector('meta[name="theme-color"]');
  if(meta)meta.content=current==='dark'?'#121417':'#f2f2f7';
  document.querySelectorAll('[data-op="set-theme"]').forEach(button=>{
   button.setAttribute('aria-pressed',String(button.dataset.theme===current));
  });
  return current;
 }
 window.KiosTapTheme={read:()=>current,apply:()=>apply(current),set(theme){
  if(!['light','dark'].includes(theme))return current;
  try{localStorage.setItem(key,theme)}catch{}
  return apply(theme);
 }};
 apply(current);
 document.addEventListener('DOMContentLoaded',()=>apply(current),{once:true});
 window.addEventListener('storage',event=>{
  if(event.key===key||event.key===null)apply(event.newValue);
 });
})();
