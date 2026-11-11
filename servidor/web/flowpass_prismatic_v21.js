/* FlowPass V21: accessible opt-in disclosure for the existing navigation.
   Changes only presentation; it never touches sessions, business/queue state or APIs. */
(()=>{
 'use strict';
 function init(){
  const body=document.body;
  if(body?.dataset.ktSurface!=='flowpass-operator')return;
  const toggle=document.getElementById('fp21-menu-toggle');
  const close=document.getElementById('fp21-close');
  const aside=document.getElementById('fp21-sidebar');
  const scrim=document.getElementById('fp21-scrim');
  if(!toggle||!close||!aside||!scrim)return;
  function setOpen(value,focus){
   const open=Boolean(value);
   body.classList.toggle('fp21-drawer-open',open);
   aside.inert=!open;
   aside.setAttribute('aria-hidden',String(!open));
   scrim.tabIndex=open?0:-1;
   toggle.setAttribute('aria-expanded',String(open));
   toggle.setAttribute('aria-label',open?'Cerrar menú de FlowPass':'Abrir menú de FlowPass');
   if(focus)(open?close:toggle).focus();
  }
  toggle.addEventListener('click',()=>setOpen(!body.classList.contains('fp21-drawer-open'),true));
  close.addEventListener('click',()=>setOpen(false,true));
  scrim.addEventListener('click',()=>setOpen(false,true));
  aside.addEventListener('click',e=>{if(e.target.closest('a'))setOpen(false,false)});
  document.addEventListener('keydown',e=>{
   if(!body.classList.contains('fp21-drawer-open'))return;
   if(e.key==='Escape'){e.preventDefault();setOpen(false,true);return;}
   if(e.key==='Tab'){
    const controls=[...aside.querySelectorAll('a[href],button:not([disabled])')];
    const first=controls[0],last=controls[controls.length-1];
    if(!first)return;
    if(e.shiftKey&&(document.activeElement===first||document.activeElement===aside)){
     e.preventDefault();last.focus();
    }else if(!e.shiftKey&&document.activeElement===last){
     e.preventDefault();first.focus();
    }
   }
  });
  setOpen(false,false);
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});
 else init();
})();
