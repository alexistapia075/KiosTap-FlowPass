/* KiosTap V51 — premium customer menu, cart interaction, and no regression to order API. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.join(__dirname,'..','web');
const page=fs.readFileSync(path.join(root,'pedido.html'),'utf8');
const css=fs.readFileSync(path.join(root,'customer_qr_v20.css'),'utf8');
const enhancer=fs.readFileSync(path.join(root,'visual_experience_v3.js'),'utf8');
const audio=fs.readFileSync(path.join(root,'visual_feedback_v4.js'),'utf8');
const server=fs.readFileSync(path.join(__dirname,'..','server.py'),'utf8');
const js=page.match(/<script>\s*('use strict';[\s\S]*?)<\/script>/)?.[1];
assert(js,'Client controller must exist');
new Function(js);new Function(enhancer);new Function(audio);
assert(page.includes('/customer_qr_v20.css?v=67.2'),'Customer styles cache version');
assert(page.includes('/visual_experience_v3.js?v=51'),'Glass JS cache version');
assert(page.includes('/visual_feedback_v4.js?v=51'),'Sound JS cache version');
assert(server.includes("@app.get('/customer_qr_v20.css')"),'Customer stylesheet route must exist');
assert(css.includes('.kt51-hero-cta')&&css.includes('.kt51-order-steps'),'Hero and order steps CSS missing');
assert(css.includes('.kt51-cart-line-actions')&&css.includes('.kt51-top-cart'),'Cart UX CSS missing');
assert(css.includes('.kt-guest-product[hidden]'),'Filtered items must stay hidden');
assert(css.includes('@media(max-width:370px)'),'Small iPhone layout not covered');
assert(css.includes('.kt51-top-actions .kt-v4-audio'),'Sound control should not float over checkout');
assert(enhancer.includes("body.dataset.ktSurface==='customer-order'"),'No automatic recoloring in customer menu');
assert(audio.includes("document.querySelector('.kt51-top-actions')"),'Sound toggle should live in header');
assert(js.includes("const d=await api('/orders'"),'Checkout API must not change');
assert(js.includes('client_key:S.clientKey'),'Idempotency key must remain');
assert(js.includes('S.pending={lines:S.cart.map('),'Server order payload must remain');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const S={
 business:{name:'La Providencia <script>',color:'#e7d5ad',hero_image:'',logo:''},
 table:{name:'Mesa 7'},
 products:[
  {id:'p1',name:'Tacos de res <b>',category:'Comida',description:'Con salsa fresca',price_cents:9500,available:true,extras:[{id:'x1',name:'Queso',price_cents:2000}]},
  {id:'p2',name:'Agua mineral',category:'Bebidas',description:'Fría',price_cents:3500,available:true,extras:[]}
 ],
 cart:[],opened:'',qty:1,extra:new Set(),note:'',customer:'',mode:'here',tracking:null,online:true,posting:false,clientKey:'',pending:null,
 cartOpen:false,menuCategory:'',menuQuery:''
};
const cards=[
 {dataset:{category:'Comida',search:'Tacos de res <b> Comida Con salsa fresca'},hidden:false},
 {dataset:{category:'Bebidas',search:'Agua mineral Bebidas Fría'},hidden:false}
];
const chips=['','Bebidas','Comida'].map(cat=>({dataset:{category:cat},classList:{toggle(){}},setAttribute(){}}));
const counter={textContent:''},none={hidden:true},rootEl={innerHTML:''};
const document={
 body:{classList:{toggle(){}}},
 querySelectorAll(selector){
  if(selector==='.kt-guest-product[data-kt49-menu-item]')return cards;
  if(selector==='[data-action="menu-category"]')return chips;
  throw Error('unexpected query '+selector);
 },
 getElementById(id){return id==='kt49-visible-count'?counter:id==='kt49-no-match'?none:null},
 querySelector(){return null}
};
const first=js.indexOf('const menuCategory=p=>');
const last=js.indexOf('function tracking(){',first);
assert(first>0&&last>first,'Render source missing');
const renderFactory=new Function('S','document','$','esc','mxn','slug','tableId','total','banner','requestAnimationFrame',
 js.slice(first,last)+'return {render,applyMenuFilters,menuCategories};');
const currency=v=>'$'+(v/100).toFixed(2);
const app=renderFactory(S,document,id=>id==='#root'?rootEl:null,esc,currency,
 'la-providencia','table7',()=>S.cart.reduce((sum,x)=>sum+x.subtotal_cents,0),()=>{},()=>{});
app.render();
const out=rootEl.innerHTML;
assert(out.includes('<h1>La Providencia &lt;script&gt;</h1>'),'Restaurant should be hero title, escaped');
assert(out.includes('PEDIDO EN TU MESA')&&out.includes('Mesa 7'),'QR table context lost');
assert(out.includes('href="#menu"'),'Hero must scroll to menu');
assert(out.includes('id="menu" class="kt51-menu-column"'),'Menu jump target missing');
assert(out.includes('kt51-order-steps')&&out.includes('Paga en caja'),'Do not suggest nonexistent payment option');
assert(out.includes('kt51-item-category')&&out.includes('kt51-photo-placeholder'),'Menu cards missing enhanced metadata');
assert(out.includes('Agua mineral')&&!out.includes('No hay productos disponibles'),'Menu should render');
assert(out.includes('id="cart-card"')&&out.includes('id="confirm"'),'Cart / confirmation must remain');
assert(out.includes('kt51-cart-empty'),'Empty cart should have useful state');
assert(out.includes('data-action="cart-open"'),'Header cart action missing');
assert(!out.includes('<h1>La Providencia <script>'),'Business name not escaped');
assert(!out.includes('Tacos de res <b>'),'Product title not escaped');
const saved=[],toasts=[],focuses=[];
let confirmation=false;
const handleSource=js.slice(js.indexOf('function handle(act,target){'),js.indexOf("document.addEventListener('click'",js.indexOf('function handle(act,target){')));
assert(handleSource.includes("case'cart-plus':case'cart-minus':"),'Cart quantity actions missing');
const handle=new Function('S','window','document','$','render','save','alertUser','reprice','checkout',handleSource+'return handle;')(
 S,{matchMedia:()=>({matches:true}),confirm:()=>confirmation,KiosTapSound:null},
 {getElementById:()=>({scrollIntoView(){},focus(){}})},
 ()=>({value:''}),
 selector=>focuses.push(selector),()=>saved.push(true),(text,err)=>toasts.push([text,err]),()=>{},()=>{}
);
S.opened='p1';S.qty=2;S.extra=new Set(['x1']);
handle('add',{dataset:{id:'p1'}});
assert.equal(S.cart.length,1);
assert.equal(S.cart[0].quantity,2);
assert.equal(S.cart[0].subtotal_cents,23000);
assert.deepEqual(S.cart[0].extra_ids,['x1']);
assert.equal(S.clientKey,'');
assert(toasts.some(x=>x[0].includes('agregado')),'No feedback on add');
handle('cart-open',{dataset:{}});
assert(S.cartOpen,'Mobile header cart should open');
handle('cart-plus',{dataset:{index:'0'}});
assert.equal(S.cart[0].quantity,3);
assert.equal(S.cart[0].subtotal_cents,34500);
handle('cart-minus',{dataset:{index:'0'}});
assert.equal(S.cart[0].quantity,2);
assert.equal(S.cart[0].subtotal_cents,23000);
confirmation=false;
handle('clear-cart',{dataset:{}});
assert.equal(S.cart.length,1,'Canceling clear should keep order');
confirmation=true;
handle('clear-cart',{dataset:{}});
assert.equal(S.cart.length,0,'Confirmed clear must remove all items');
S.cart=[{name:'Agua',product_id:'p2',quantity:1,subtotal_cents:3500,extra_ids:[],extras:[]}];
S.pending={client_key:'pending'};
handle('cart-plus',{dataset:{index:'0'}});
assert.equal(S.cart[0].quantity,1,'Pending server request must lock modifications');
S.pending=null;
handle('cart-minus',{dataset:{index:'0'}});
assert.equal(S.cart[0].quantity,1,'Cart cannot decrement below one');
assert(saved.length>=4,'Cart changes not persisted');
assert(focuses.some(x=>String(x).includes('cart')),'Cart focus not restored');
console.log('CUSTOMER_EXPERIENCE_V51_HERO_MENU_CART_CHECKOUT_OK');
