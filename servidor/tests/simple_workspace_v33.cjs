/* KiosTap Simple V33: task hierarchy, live filters, roles, and compact settings. */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const web=path.join(__dirname,'../web');
const read=p=>fs.readFileSync(path.join(web,p),'utf8');
const js=read('premium_online.js'),html=read('premium_online.html'),css=read('kiostap_simple_v32.css');
const sound=read('visual_feedback_v4.js'),service=read('service_workflow.js'),servicePage=read('service_workflow.html');
new Function(js);new Function(sound);new Function(service);
assert(html.includes('/premium_online.js?v=125-saldo'));
assert(html.includes('/kiostap_simple_v32.css?v=45-nfc'));
assert(html.includes('/visual_feedback_v4.js?v=65-board'));
assert(sound.includes("document.querySelector('.kt39-sound-slot')"));
assert(js.includes('class="kt33-settings-panel"'));
assert(js.includes('class="kt39-sound-slot"'));
assert(js.includes("data-op=\"simple-filter\""));
assert(js.includes("state.simpleFilter=filter===\"all\"||state.simpleFilter===filter?null:filter"));
assert(css.includes('.kt33-settings-panel #connection'));
assert(css.includes('.kt33-stats button.kt33-metric'));
assert(css.includes('.kt33-live-list'));
assert(css.includes('.kt33-settings-panel button.kt33-setting-row[data-op="logout"]'));
assert(servicePage.includes('<option value="unpaid">Por cobrar</option>'));
assert(servicePage.includes('<option value="preparing">En cocina</option>'));
assert(servicePage.includes('<option value="ready">Listos</option>'));
assert(service.includes("view==='unpaid'?remaining(o)>0"));
assert(service.includes("params.get('from')==='simple'"));
const i=js.indexOf('function simpleHomePage(){'),j=js.indexOf('function servicesPage(){',i);
assert(i>0&&j>i);
const fixture=js.slice(js.indexOf('function homeDraftOpen(){'),js.indexOf('function runCents('))+
 "function uiIcon(name){return name}function offlineCanTakeOrders(){return false}function stamp(x){return x||''}";
const code="const SIMPLE_MODE=true;"+fixture+js.slice(i,j);
const esc=x=>String(x??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function create(role,permissions,filter=null){
 const state={role,cart:[],bid:'test-biz',simpleFilter:filter,modules:{orders:{enabled:true},flowpass:{enabled:true}},
  offline:false,connected:true,orders:[
   {id:'a',folio:101,status:'pending',table_name:'Mesa A',total_cents:12500},
   {id:'b',folio:102,status:'paid',paid_at:'2026-11-16T13:00:00',kitchen_stage:'preparing',total_cents:8000},
   {id:'c',folio:103,status:'ready',paid_at:'2026-11-16T13:00:00',kitchen_stage:'ready',total_cents:9000},
   {id:'d',folio:104,status:'cancelled',table_name:'No mostrar',total_cents:5000},
   {id:'e',folio:105,status:'pending',service_managed:true,settled_cents:3000,total_cents:10000,table_name:'Mesa E'}
  ]};
 const result=new Function('state','allowedPages','can','canWatchOrders','esc','business','mxn',code+'return simpleHomePage;');
 return result(state,()=>permissions,(...roles)=>roles.includes(role),()=>permissions.some(x=>['orders','cashier','kitchen'].includes(x)),esc,()=>({name:'La <Providencia>'}),n=>'$'+(n/100).toFixed(2))();
}
const ownerPermissions=['services','orders','cashier','kitchen','products','staff','settings','history','audit','catalog'];
const home=create('owner',ownerPermissions);
const main=home.split('<div class="kt32-actions kt33-actions">')[1].split('</div>')[0];
assert(home.includes('data-op="run-new"')&&home.indexOf('Nuevo pedido')<home.indexOf('Acciones rápidas'));
assert(main.includes('Cobrar'));
assert(main.includes('Cocina'));
assert(!main.includes('Servicio y cobros'),'one charge entry, no duplicate');
assert(!main.includes('Editar menú'),'catalog is secondary');
assert(!main.includes('Abrir FlowPass'),'FlowPass is secondary');
assert(!main.includes('↗'),'in-app actions use a chevron, not external-link arrow');
assert(home.includes('<details class="kt32-more kt62-more">'));
assert(home.includes('Editar menú'));
assert(home.includes('Abrir FlowPass'));
assert(home.includes('href="/servicio?business=test-biz&amp;from=simple"'));
assert.equal((home.match(/data-op="simple-filter"/g)||[]).length,4);
assert(home.includes('data-filter="all"'));
assert(home.includes('aria-controls="kt33-live-list"'));
assert(home.includes('Por cobrar <b>2</b>'));
assert(home.includes('En cocina <b>1</b>'));
assert(home.includes('Listos <b>1</b>'));
assert(home.includes('La &lt;Providencia&gt;'));
assert(!home.includes('Conectando al servidor'),'the sticky topbar should not overlap connection text');
const debts=create('owner',ownerPermissions,'unpaid');
assert(debts.includes('Pedido #101'));
assert(debts.includes('Pedido #105'));
assert(!debts.includes('Pedido #104'));
assert(debts.includes('$70.00'),'partial payment should show only outstanding balance');
assert.equal((debts.match(/class="kt-run-order"/g)||[]).length,2);
const prep=create('owner',ownerPermissions,'preparing');
assert(prep.includes('Pedido #102'));
assert(!prep.includes('Pedido #103'));
const ready=create('owner',ownerPermissions,'ready');
assert(ready.includes('Pedido #103'));
assert(!ready.includes('Pedido #102'));
const waiter=create('waiter',['services','orders','history']);
assert(waiter.includes('Nuevo pedido'));
assert(!waiter.includes('<strong>Cobrar</strong>'));
assert(!waiter.includes('<strong>Cocina</strong>'));
const chef=create('kitchen',['services','kitchen']);
assert(chef.includes('<strong>Cocina</strong>'));
assert(!chef.includes('data-filter="unpaid"'),'kitchen has no cash collection metric');
assert(!chef.includes('<strong>Cobrar</strong>'));
const cash=create('cashier',['services','cashier','catalog','history']);
assert(cash.includes('<strong>Cobrar</strong>'));
assert(!cash.includes('Nuevo pedido'));
assert(!cash.includes('<strong>Cocina</strong>'));
console.log('SIMPLE_WORKSPACE_V33_DASHBOARD_ROLES_AND_SETTINGS_OK');
