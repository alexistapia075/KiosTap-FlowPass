/*
 FlowPass V22 · Navigation uses the EXISTING, permission-filtered FlowPass tabs.
 No new routes/roles/actions. Sidebar buttons delegate to the original tab buttons,
 so finance/agenda/queue logic stays authoritative and in one place.
*/
(()=>{
 'use strict';
 const symbols={
  turnos:'◫',agenda:'▦',personal:'♙',cobrar:'▣',
  caja:'◈',ventas:'▤',servicios:'✦',clientes:'◎',
  comisiones:'⌁',gastos:'−',reportes:'◧',combinado:'⊞'
 };
 function start(){
  if(document.body?.dataset.ktSurface!=='flowpass-operator')return;
  const body=document.body;
  const simplified=body.classList.contains('fp-ui-v34');
  const sidebar=document.getElementById('fp21-sidebar');
  const openBtn=document.getElementById('fp21-menu-toggle');
  const closeBtn=document.getElementById('fp21-close');
  const scrim=document.getElementById('fp21-scrim');
  const nav=document.getElementById('fp22-nav');
  const sectionLabel=document.getElementById('fp22-section-label');
  const originalNav=document.querySelector('.fp-fin-tabs');
  if(!sidebar||!openBtn||!closeBtn||!scrim||!nav)return;
  function isOpen(){return body.classList.contains('fp21-drawer-open');}
  function toggle(value,restoreFocus){
   // V34 renders this sidebar as permanent navigation, not as a drawer.
   // Never make its visible navigation inert when a tab is selected or Home is opened.
   if(simplified){
    body.classList.remove('fp21-drawer-open','fp22-menu-open');
    sidebar.inert=false;
    sidebar.removeAttribute('inert');
    sidebar.setAttribute('aria-hidden','false');
    scrim.hidden=true;
    scrim.setAttribute('aria-hidden','true');
    scrim.tabIndex=-1;
    openBtn.setAttribute('aria-expanded','false');
    openBtn.setAttribute('aria-label','Menú de FlowPass');
    return;
   }
   const visible=!!value;
   body.classList.toggle('fp21-drawer-open',visible);
   body.classList.toggle('fp22-menu-open',visible);
   sidebar.inert=!visible;
   sidebar.setAttribute('aria-hidden',String(!visible));
   scrim.tabIndex=visible?0:-1;
   openBtn.setAttribute('aria-expanded',String(visible));
   openBtn.setAttribute('aria-label',visible?'Cerrar menú de FlowPass':'Abrir menú de FlowPass');
   if(restoreFocus)(visible?closeBtn:openBtn).focus();
  }
  openBtn.addEventListener('click',()=>toggle(!isOpen(),true));
  closeBtn.addEventListener('click',()=>toggle(false,true));
  scrim.addEventListener('click',()=>toggle(false,true));
  sidebar.addEventListener('click',event=>{
   if(event.target.closest('a[href]'))toggle(false,false);
  });
  document.addEventListener('keydown',event=>{
   if(!isOpen())return;
   if(event.key==='Escape'){
    event.preventDefault();toggle(false,true);return;
   }
   if(event.key!=='Tab')return;
   const focusables=[...sidebar.querySelectorAll('button:not([disabled]),a[href]')]
    .filter(el=>!el.hidden&&el.offsetParent!==null);
   if(!focusables.length)return;
   const first=focusables[0],last=focusables[focusables.length-1];
   if(event.shiftKey&&document.activeElement===first){
    event.preventDefault();last.focus();
   }else if(!event.shiftKey&&document.activeElement===last){
    event.preventDefault();first.focus();
   }
  });
  let scheduled=false,lastSignature='';
  function sync(){
   scheduled=false;
   const available=originalNav?
    [...originalNav.querySelectorAll('button[data-fin-tab]')].filter(b=>!b.disabled&&!b.hidden):[];
   const active=available.find(b=>b.classList.contains('on'))||available[0];
   const activeKey=active?.dataset.finTab||'';
   const signature=available.map(b=>b.dataset.finTab+'='+b.textContent.trim()).join('|')+'#'+activeKey;
   if(signature===lastSignature)return;
   lastSignature=signature;
   nav.replaceChildren();
   let primaryGroup=null,extraGroup=null,extraItems=null;
   if(simplified){
    const home=document.createElement('button');
    home.type='button';home.className='fp34-nav-home';home.textContent='⌂  Inicio';
    home.addEventListener('click',()=>{
      window.dispatchEvent(new Event('fp34-home'));
      toggle(false,true);
    });
    nav.append(home);
    primaryGroup=document.createElement('div');primaryGroup.className='fp34-nav-primary';
    const heading=document.createElement('span');heading.className='fp34-nav-heading';heading.textContent='OPERACIÓN DIARIA';
    primaryGroup.append(heading);nav.append(primaryGroup);
    extraGroup=document.createElement('details');extraGroup.className='fp34-nav-more';
    const summary=document.createElement('summary');summary.textContent='Más herramientas';
    extraGroup.append(summary);
    extraItems=document.createElement('div');extraItems.className='fp34-nav-extra';
    extraGroup.append(extraItems);
   }
   if(!available.length){
    const text=document.createElement('span');text.className='fp22-nav-loading';
    text.textContent='Tus módulos aparecerán al iniciar sesión.';
    nav.append(text);
    if(sectionLabel)sectionLabel.textContent='Vista general';
    return;
   }
   for(const source of available){
    const button=document.createElement('button');
    button.type='button';
    button.dataset.fp22Tab=source.dataset.finTab;
    const icon=document.createElement('span');icon.className='fp22-icon';
    icon.setAttribute('aria-hidden','true');icon.textContent=symbols[source.dataset.finTab]||'◈';
    const label=document.createElement('span');label.textContent=source.textContent.trim();
    button.append(icon,label);
    if(source.dataset.finTab===activeKey)button.setAttribute('aria-current','page');
    button.addEventListener('click',()=>{
     const actual=originalNav?.querySelector('button[data-fin-tab="'+source.dataset.finTab+'"]');
     if(!actual||actual.disabled||actual.hidden)return;
     actual.click();
     toggle(false,true);
     requestAnimationFrame(()=>{
      if(simplified){
       // The V34 sidebar could auto-scroll users to the *bottom* of a long
       // Turnos screen. Always open the module at the start instead.
       window.scrollTo(0,0);
       requestAnimationFrame(()=>window.scrollTo(0,0));
       return;
      }
      const workspace=document.getElementById(source.dataset.finTab==='turnos'?'fp-queue-workspace':'fp-fin-workspace');
      workspace?.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'start'});
     });
    });
    if(simplified){
      const target=['turnos','agenda','cobrar'].includes(source.dataset.finTab)?primaryGroup:extraItems;
      target.append(button);
    }else nav.append(button);
   }
   if(simplified && extraItems.childElementCount)nav.append(extraGroup);
   if(sectionLabel)sectionLabel.textContent=simplified&&body.classList.contains('fp34-home-mode')?'Inicio':active.textContent.trim()||'Vista general';
  }
  function schedule(){if(scheduled)return;scheduled=true;requestAnimationFrame(sync);}
  if(originalNav){
   const observer=new MutationObserver(schedule);
   observer.observe(originalNav,{childList:true,subtree:true,attributes:true,attributeFilter:['class','hidden','disabled']});
  }
  const businessSelect=document.getElementById('business');
  const heroTitle=document.getElementById('fp22-hero-name');
  function refreshBusinessHeading(){
   if(!heroTitle||!businessSelect)return;
   const name=businessSelect.selectedOptions?.[0]?.textContent?.trim()||'';
   heroTitle.textContent=name&&name!=='Conectando…'&&name!=='Acceso requerido'?name:'Tu negocio, en orden.';
  }
  if(businessSelect){
   businessSelect.addEventListener('change',refreshBusinessHeading);
   new MutationObserver(refreshBusinessHeading).observe(businessSelect,{childList:true,subtree:true});
  }
  toggle(false,false);
  sync();
  refreshBusinessHeading();
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});
 else start();
})();
