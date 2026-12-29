/* V25 floating cart regression: no real orders, users, payments or browser storage. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const web=path.join(__dirname,'../web');
const js=fs.readFileSync(path.join(web,'premium_online.js'),'utf8');
const css=fs.readFileSync(path.join(web,'mobile_cart_v25.css'),'utf8');
const html=fs.readFileSync(path.join(web,'premium_online.html'),'utf8');
new Function(js);
assert(html.includes('/mobile_cart_v25.css?v=25'));
assert(html.includes('/premium_online.js?v=125-saldo'));
assert(html.includes('data-ui-revision="68"'));
assert(js.includes("SIMPLE_MODE?'Operación':'Business Studio · Clásico'"));
assert(css.includes('position:fixed!important'));
assert(css.includes('#kt-mobile-cart-portal-v25 .quick-order-cart'));
assert(css.includes('body[data-kt-surface="operator"].kt-mobile-cart-open-v25'));
assert(css.includes('env(safe-area-inset-bottom)'));
assert(css.includes('pointer-events:none!important'));
assert(css.includes('.quick-order-cart.is-open'));
assert(css.includes('.quick-order-backdrop.is-open'));
assert(js.includes("updateCartVisibility(op==='cart-toggle'?!state.cartOpen:false)"));
for(const danger of ['checkout','cart-reprice','paid','availability']){
 assert(!js.includes("updateCartVisibility(op==='"+danger+"'"),'Cart popup must not invoke mutations');
}
let depth=0,min=0;for(const c of css){depth+=c==='{'?1:c==='}'?-1:0;min=Math.min(min,depth)}
assert.equal(depth,0);assert.equal(min,0);
const start=js.indexOf('/* V25: Safari positions'),end=js.indexOf('function render(){',start);
assert(start>=0&&end>start);
const snippet="const SIMPLE_MODE=true;"+js.slice(js.indexOf('function homeDraftOpen(){'),js.indexOf('function homeStage('))+js.slice(start,end);
let focused='';
function element(initialId,name=''){
 let id=initialId;const classes=new Set(name.split(/\s+/).filter(Boolean));
 const n={parentNode:null,children:[],attrs:{},className:name,tabIndex:0,
  get id(){return id},set id(v){id=v},
  classList:{add:v=>classes.add(v),remove:v=>classes.delete(v),toggle(v,on){if(on)classes.add(v);else classes.delete(v)},contains:v=>classes.has(v)},
  append(...nodes){for(const x of nodes){x.remove();x.parentNode=n;n.children.push(x)}},
  appendChild(x){n.append(x);return x},
  remove(){if(n.parentNode){const i=n.parentNode.children.indexOf(n);if(i>=0)n.parentNode.children.splice(i,1)}n.parentNode=null},
  setAttribute(k,v){n.attrs[k]=String(v)},getAttribute:k=>n.attrs[k],
  querySelector:k=>k==='.quick-cart-close'?close:null,
  focus(){focused=n.id}};
 return n;
}
const body=element('body'),cart=element('quick-order-cart'),
 backdrop=element('backdrop','quick-order-backdrop'),button=element('toggle','quick-order-bar'),
 close=element('close');
const find=(root,id)=>root.id===id?root:root.children.map(x=>find(x,id)).find(Boolean)||null;
const document={body,getElementById:id=>find(body,id)|| (id==='quick-order-cart'?cart:null),
 querySelector:k=>k==='.quick-order-backdrop'?backdrop:k==='.quick-order-bar'?button:null,
 createElement:()=>element(''),addEventListener(){}};
let mobile=true;const state={page:'orders',cartOpen:false,cart:[{quantity:2}]};
const functions=new Function('document','window','state','can','mxn','totalCart','requestAnimationFrame',
 snippet+';return {syncMobileCartPortal,updateCartVisibility}')(
  document,{matchMedia:()=>({get matches(){return mobile},addEventListener(){}})},
  state,()=>true,()=>'$50.00',()=>5000,callback=>callback()
 );
functions.syncMobileCartPortal();
let root=find(body,'kt-mobile-cart-portal-v25');
assert(root);assert.equal(root.parentNode,body);
assert.deepEqual(root.children,[backdrop,cart,button]);
assert.equal(button.getAttribute('aria-label'),'Ver carrito: 2 artículos, $50.00');
functions.updateCartVisibility(true);
assert.equal(state.cartOpen,true);
assert(cart.classList.contains('is-open'));
assert(backdrop.classList.contains('is-open'));
assert(body.classList.contains('kt-mobile-cart-open-v25'));
assert.equal(focused,'close');assert.equal(cart.getAttribute('aria-modal'),'true');
functions.updateCartVisibility(false);
assert.equal(state.cartOpen,false);assert.equal(focused,'toggle');
assert(!backdrop.classList.contains('is-open'));
state.page='services';functions.syncMobileCartPortal();assert(!find(body,'kt-mobile-cart-portal-v25'));
state.page='orders';mobile=false;functions.syncMobileCartPortal();assert(!find(body,'kt-mobile-cart-portal-v25'));
console.log('MOBILE_CART_V25_PORTAL_INTERACTION_OK');
