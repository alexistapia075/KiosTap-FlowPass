/* KiosTap V32 simple workspace: permissions, navigation and fast cart.
   Works on mock state without writing production orders or personal data. */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const web=path.join(__dirname,'../web');
const read=name=>fs.readFileSync(path.join(web,name),'utf8');
const js=read('premium_online.js');
const html=read('premium_online.html');
const css=read('kiostap_simple_v32.css');
const server=fs.readFileSync(path.join(__dirname,'../server.py'),'utf8');
new Function(js);
assert(server.includes("@app.get('/simple')"));
assert(server.includes("@app.get('/classic')"));
assert(!js.includes('<a href="/">Interfaz clásica</a>'));
assert(js.includes("class=\"kt32-home kt33-home kt62-home\""));
assert(server.includes("@app.get('/kiostap_simple_v32.css')"));
assert(html.includes('/kiostap_simple_v32.css?v=45-nfc'));
assert(html.includes('/premium_online.js?v=125-saldo'));
assert(js.includes("const SIMPLE_MODE=location.pathname!=='/classic'"));
assert(css.includes('body.kt-simple-v32 .kt32-home'));
assert(!css.includes('\n#app {'),'Simple stylesheet must not affect classic page');
const extract=(a,b)=>{
 const start=js.indexOf(a),end=js.indexOf(b,start+a.length);
 assert(start>=0&&end>start,'Missing '+a);
 return js.slice(start,end);
};
const fixture=js.slice(js.indexOf('function homeDraftOpen(){'),js.indexOf('function runCents('))+
 "function uiIcon(name){return name}function offlineCanTakeOrders(){return false}function stamp(x){return x||''}";
const nav=extract('const dockLabels=', 'let homeData=')+extract('function initialSection()', 'async function loadHome(')+extract('function nav(){','function readOperatorTheme(');
const home=extract('function simpleHomePage(){','function servicesPage(){');
const make=(role,granted,flow=false,simple=true)=>{
 const state={role,cart:[],bid:'tenant-test',orders:[
  {id:'1',status:'pending',total_cents:5000,service_managed:false},
  {id:'2',status:'paid',total_cents:5000,service_managed:false},
  {id:'3',status:'ready',total_cents:5000,service_managed:false}
 ],offline:false,connected:true,modules:{orders:{enabled:true},flowpass:{enabled:flow}}};
 const titles={services:'Mis servicios',orders:'Tomar pedidos',cashier:'Caja',products:'Menú',settings:'Negocio',kitchen:'Cocina',catalog:'Catálogo',history:'Historial'};
 const symbols=Object.fromEntries(Object.keys(titles).map(k=>[k,'●']));
 const esc=x=>String(x).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
 return new Function('state','SIMPLE_MODE','allowedPages','can','titles','symbols','esc','business','canWatchOrders',
  fixture+"function mxn(v){return String(v)}"+nav+home+'return {nav,simpleHomePage};')(
   state,simple,()=>granted,(...r)=>r.includes(role),titles,symbols,esc,
   ()=>({name:'Negocio <prueba>'}),()=>granted.some(k=>['orders','cashier','kitchen'].includes(k))
  );
};
const owner=make('owner',['overview','finance','services','dashboard','orders','catalog','cashier','kitchen','history','products','staff','settings','audit'],true);
assert.deepEqual(owner.nav().map(x=>x[0]),['overview','services','cashier','finance','orders','kitchen','history','catalog']);
const ownerHome=owner.simpleHomePage();
assert(ownerHome.includes('Nuevo pedido'));
assert(!ownerHome.includes('Servicio y cobros'));
assert(ownerHome.includes('data-filter="unpaid"'));
assert(ownerHome.includes('data-op="simple-filter"'));
assert(ownerHome.includes('Más herramientas'));
assert(ownerHome.includes('Editar menú'));
assert(ownerHome.includes('Abrir FlowPass'));
assert.equal((ownerHome.match(/↗/g)||[]).length,1);
assert(ownerHome.includes('Abrir FlowPass <span aria-hidden="true">↗</span>'));
assert(!ownerHome.includes('data-page="products"')||ownerHome.indexOf('data-page="products"')>ownerHome.indexOf('<details class="kt32-more kt62-more">'));
assert(ownerHome.includes('Cobrar'));
assert(ownerHome.includes('Abrir FlowPass'));
assert(ownerHome.includes('/flowpass-panel?business=tenant-test'));
assert(ownerHome.includes('Negocio &lt;prueba&gt;'));
assert(!ownerHome.includes('Negocio <prueba>'));
assert(ownerHome.includes('<details class="kt32-more kt62-more">'));
const waiter=make('waiter',['services','orders','history']);
assert.deepEqual(waiter.nav().map(x=>x[0]),['services','orders','history']);
assert(!waiter.simpleHomePage().includes('data-page="cashier"'));
assert(!waiter.simpleHomePage().includes('data-page="staff"'));
const kitchen=make('kitchen',['services','kitchen']);
assert.deepEqual(kitchen.nav().map(x=>x[0]),['kitchen','services']);
assert(!kitchen.simpleHomePage().includes('data-page="orders"'));
const cashier=make('cashier',['services','cashier','catalog','history']);
assert(!cashier.simpleHomePage().includes('data-page="orders"'));
assert(cashier.simpleHomePage().includes('data-page="cashier"'));
const classic=make('owner',['services','orders','cashier','kitchen','history','products','settings'],false,false);
assert.equal(classic.nav().length,7,'Classic navigation remains unchanged');

const cartPart=extract('function cartLinesHTML(){','function ordersPage(){');
const state={page:'orders',cart:[{name:'Café',quantity:2,subtotal:9000,extras:[],note:''}],offline:false,pendingSubmission:null};
const lineBox={innerHTML:''},total={textContent:''},checkout={disabled:true};
const cart={querySelector:s=>({'.cart-lines':lineBox,'.cart-total .total-row strong':total,'.checkout-btn':checkout})[s]||null};
const badge={textContent:''},amount={textContent:''};
const bar={attrs:{},querySelector:s=>({'span':badge,'strong':amount})[s]||null,setAttribute(k,v){this.attrs[k]=v}};
const doc={getElementById:id=>id==='quick-order-cart'?cart:null,querySelector:s=>s==='.quick-order-bar'?bar:null};
let fullRenders=0;
const factory=new Function('state','SIMPLE_MODE','document','render','mxn','totalCart','esc','blank',
 "function uiIcon(name){return name}"+cartPart+'return {refreshCartUI,cartLinesHTML};');
const mount=(simple)=>factory(state,simple,doc,()=>fullRenders++,v=>'$'+(v/100).toFixed(2),
 ()=>state.cart.reduce((a,b)=>a+b.subtotal,0),x=>String(x),()=>'<div>Vacío</div>');
mount(true).refreshCartUI();
assert.equal(fullRenders,0,'Fast update must not rebuild all product cards');
assert.match(lineBox.innerHTML,/Café/);
assert.match(lineBox.innerHTML,/data-op="cart-qty"/);
assert.equal(badge.innerHTML,'shopping-cart 2');
assert.equal(amount.textContent,'$90.00 · Ver carrito ↑');
assert.equal(total.textContent,'$90.00');
assert.equal(checkout.disabled,false);
assert.equal(bar.attrs['aria-label'],'Ver carrito: 2 artículos, $90.00');
state.cart=[];
mount(true).refreshCartUI();
assert.equal(checkout.disabled,true);
mount(false).refreshCartUI();
assert.equal(fullRenders,1,'Classic cart still uses its original render path');
console.log('SIMPLE_WORKSPACE_V32_ROLE_AND_CART_OK');