/* FlowPass V42 — reference layout: preserve the existing live queue and finance handlers. */
(()=>{'use strict';
function start(){
 const body=document.body;
 if(body?.dataset.ktSurface!=='flowpass-operator'||!body.classList.contains('fp-ui-v34'))return;
 const board=document.getElementById('board');
 const app=document.getElementById('app');
 const queue=document.getElementById('queue');
 const call=document.getElementById('call');
 if(!board||!app)return;

 /* Put the live queue directly below its metrics. The nodes are moved, never cloned,
    so the original click delegation, form state and refresh cycle remain in place. */
 function arrangeQueue(){
  const workspace=document.getElementById('fp-queue-workspace');
  const metrics=workspace?.querySelector(':scope > .metrics');
  const sourceGrid=workspace?.querySelector('.fp35-queue-grid')||workspace?.querySelector('.grid');
  const live=sourceGrid?.querySelector('.fp35-queue-live')||queue?.closest('section.panel');
  if(!workspace||!metrics||!queue||!sourceGrid||!live)return;
  let overview=workspace.querySelector('#fp42-queue-overview');
  if(!overview){
   overview=document.createElement('div');
   overview.id='fp42-queue-overview';
   overview.setAttribute('aria-label','Estado de la fila');
   metrics.insertAdjacentElement('afterend',overview);
  }
  if(queue.parentElement!==overview)overview.append(queue);
  const action=call||document.getElementById('call');
  if(action){
   const tabs=overview.querySelector('#fp43-fila-tabs');
   const next=tabs?tabs.nextSibling:queue;
   const anchor=next===action?action.nextSibling:next;
   if(action.parentElement!==overview||action.nextSibling!==anchor)overview.insertBefore(action,anchor||queue);
  }
  if(!sourceGrid.classList.contains('fp35-queue-grid'))sourceGrid.classList.add('fp35-queue-grid');
  return true;
 }
 arrangeQueue();
 const observer=new MutationObserver(()=>requestAnimationFrame(arrangeQueue));
 observer.observe(board,{subtree:true,childList:true});


}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});
else start();
})();