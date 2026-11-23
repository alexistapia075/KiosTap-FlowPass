/* KiosTap V49: customer QR menu discovery and checkout invariants. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.join(__dirname,'..','web');
const html=fs.readFileSync(path.join(root,'pedido.html'),'utf8');
const css=fs.readFileSync(path.join(root,'customer_qr_v20.css'),'utf8');
const match=html.match(/<script>\s*('use strict';[\s\S]*?)<\/script>/);
assert(match,'QR app inline script missing');
const js=match[1];
new Function(js);
assert(html.includes('/customer_qr_v20.css?v=67.3'),'QR style cache version must be V49');
assert(html.includes('/visual_experience_v3.js?v=51'),'QR enhancement script version must be updated');
assert(css.includes('.kt49-menu-tools')&&css.includes('.kt49-category-btn'),'Search/category UI must be styled');
assert(css.includes('.kt-guest-product[hidden]'),'Hidden filter items must not occupy space');
assert(css.includes('@media(max-width:370px)'),'iPhone narrow viewport needs explicit layout');
assert(css.includes('body[data-kt-surface="customer-order"]'),'CSS must not affect operator/admin');
assert(js.includes("if(e.target.id==='kt49-menu-search')"),'Search must be wired to input');
assert(js.includes("if(act==='menu-category'||act==='menu-reset')"),'Category and reset actions missing');
assert(js.includes("S.menuCategory=act==='menu-reset'?'':target.dataset.category||''"),'Category filter must set local UI state');
assert(js.includes("const d=await api('/orders'"),'Order submission must stay on authenticated public endpoint');
assert(js.includes('client_key:S.clientKey'),'Checkout idempotency key must be preserved');
assert(js.includes('S.pending={lines:S.cart.map('),'Server checkout payload should remain intact');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const S={
 business:{name:'La Providencia <s>',color:'#177b62'},table:{name:'Mesa 5'},
 products:[
  {id:'a',name:'Tacos <br>',category:'Comida',description:'Tacos y salsa',price_cents:9500,available:true,extras:[],photo:''},
  {id:'b',name:'Café espresso',category:'Bebidas',description:'Café caliente',price_cents:6000,available:true,extras:[],photo:''},
  {id:'c',name:'Producto agotado',category:'Bebidas',description:'Sin stock',price_cents:5000,available:false,extras:[],photo:''}
 ],
 cart:[],opened:'',qty:1,extra:new Set(),note:'',customer:'',mode:'here',tracking:null,online:true,posting:false,pending:null,cartOpen:false,
 menuCategory:'',menuQuery:''
};
const rootNode={innerHTML:''};
const cards=[
 {dataset:{category:'Comida',search:'Tacos <br> Comida Tacos y salsa'},hidden:false},
 {dataset:{category:'Bebidas',search:'Café espresso Bebidas Café caliente'},hidden:false}
];
const cats=['','Bebidas','Comida'].map(x=>({dataset:{category:x},classList:{toggle(name,on){this[name]=on}},setAttribute(name,value){this[name]=value}}));
const count={textContent:''};
const empty={hidden:true};
const document={
 body:{classList:{toggle() {}}},
 querySelectorAll(selector){
  if(selector==='.kt-guest-product[data-kt49-menu-item]')return cards;
  if(selector==='[data-action="menu-category"]')return cats;
  throw Error('Unknown DOM selector '+selector);
 },
 getElementById(id){return id==='kt49-visible-count'?count:id==='kt49-no-match'?empty:null}
};
const first=js.indexOf('const menuCategory=p=>');
const last=js.indexOf('function tracking(){',first);
assert(first>0&&last>first,'Cannot extract menu render');
const exec=new Function('S','document','$','esc','mxn','slug','tableId','total','banner',
 js.slice(first,last)+'return {render,menuCategories,applyMenuFilters};');
const app=exec(S,document,id=>id==='#root'?rootNode:null,esc,v=>'$'+(v/100).toFixed(2),
 'la-providencia','mesa-5',()=>0,()=>{});
assert.deepEqual(Array.from(app.menuCategories()),['Bebidas','Comida']);
app.render();
const output=rootNode.innerHTML;
assert(output.includes('kt49-menu-search')&&output.includes('kt49-category-btn'),'Search & categories not rendered');
assert(output.includes('Café espresso')&&output.includes('Tacos &lt;br&gt;'),'Products missing or unescaped');
assert(!output.includes('Producto agotado'),'Unavailable products must remain hidden');
assert(output.includes('Mesa 5'),'Table context must stay');
assert(output.includes('PEDIDO EN TU MESA'),'Table-specific guest welcome missing');
assert(output.includes('id="confirm"')&&output.includes('data-action="checkout"'),'Checkout button must remain');
assert(output.includes('Pago')||output.includes('pago'),'Payment guidance missing');
assert(!output.includes('La Providencia <s>'),'Business title not escaped');
const glass=fs.readFileSync(path.join(root,'visual_experience_v3.js'),'utf8');
assert(glass.includes('.kt49-menu-tools,.kt49-no-match'),'Glass enhancer must exempt new guest category and search controls');
assert(glass.includes("body.dataset.ktSurface==='customer-order'"),'Custom guest controls must not receive global button recoloring');
assert.equal(count.textContent,'2 opciones disponibles');
assert(empty.hidden);
S.menuCategory='Bebidas';app.applyMenuFilters();
assert(cards[0].hidden&&(!cards[1].hidden),'Category filtering wrong');
assert.equal(count.textContent,'1 opción disponible');
assert(cats[1].classList['is-active']&&cats[1]['aria-pressed']==='true');
S.menuQuery='sin coincidencias';app.applyMenuFilters();
assert(cards.every(x=>x.hidden),'Nonmatching search must hide all visible products');
assert(!empty.hidden,'Search empty state should be visible');
S.menuCategory='';S.menuQuery='espresso';app.applyMenuFilters();
assert(cards[0].hidden&&!cards[1].hidden,'Live search match wrong');
S.products=[];app.applyMenuFilters();
assert(empty.hidden,'Do not duplicate empty-menu message if menu is empty');
console.log('CUSTOMER_QR_V49_FILTERS_RENDER_CHECKOUT_OK');
