/* KiosTap × FlowPass Visual Experience 1.0
   Motion is progressive, reduced-motion aware; order/payment/auth/booking state untouched. */
(()=>{'use strict';
const surface=document.body?.getAttribute('data-kt-surface')||'';
if(!surface)return;
const reduced=window.matchMedia?.('(prefers-reduced-motion: reduce)').matches||false;
let timer=0,lastPage=null;
// Screen changes get one short entrance; recurring live updates don't reanimate everything.
const root=document.querySelector(surface==='customer-order'?'#root':surface==='operator'?'#app':surface==='booking'?'#view':'main');
function refresh(){
 const current=document.querySelector('[data-page].active, .nav-item.active, .nav button.active, .side-link.active');
 const stamp=current?.getAttribute('data-page')||current?.textContent?.trim()||document.title;
 if(stamp!==lastPage){lastPage=stamp;
  const target=document.querySelector(surface==='customer-order'?'#root > div':surface==='booking'?'#view > :first-child':surface==='operator'?'#app .container, #app main':'main');
  if(target&&!reduced){target.classList.remove('kt-arrive');void target.offsetWidth;target.classList.add('kt-arrive')}
 }
 if(surface==='customer-order')syncCart();
}
const mobileCart=surface==='customer-order'?createCart():null;
function createCart(){
 const btn=document.createElement('button');btn.type='button';btn.className='kt-mobile-cart';btn.setAttribute('aria-label','Ir al carrito del pedido');btn.hidden=true;
 const text=document.createElement('span');text.textContent='Ver mi carrito';
 const price=document.createElement('small');price.textContent='';btn.append(text,price);
 btn.addEventListener('click',()=>{const cart=document.querySelector('#cart-card');if(!cart)return;cart.scrollIntoView({behavior:reduced?'instant':'smooth',block:'center'});cart.setAttribute('tabindex','-1');cart.focus({preventScroll:true});});
 document.body.appendChild(btn);return btn;
}
function syncCart(){
 if(!mobileCart)return;const cart=document.querySelector('#cart-card');
 const confirmation=cart?.querySelector('#confirm');
 const hasItems=!!cart?.querySelector('[data-action="remove"]');
 mobileCart.hidden=!cart||!hasItems;
 const price=confirmation?.textContent||'';
 mobileCart.children[1].textContent=price.replace(/confirmar pedido\s*·?/i,'').trim();
}
// Short feedback only after UI clicks; does not imply payment or order success.
document.addEventListener('click',e=>{
 const b=e.target.closest('button,[role="button"]');if(!b||b.disabled||reduced)return;
 b.classList.remove('kt-tapped');void b.offsetWidth;b.classList.add('kt-tapped');
 setTimeout(()=>b.classList.remove('kt-tapped'),300);
},true);
if(root){const obs=new MutationObserver(()=>{if(timer)return;timer=requestAnimationFrame(()=>{timer=0;refresh()})});obs.observe(root,{childList:true,subtree:surface==='customer-order'||surface==='booking'});}
refresh();
})();
