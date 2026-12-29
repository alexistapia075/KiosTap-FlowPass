/* V52: QR approval / print wiring and front-end syntax without real mutations. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.join(__dirname,'..'),web=path.join(root,'web');
const read=file=>fs.readFileSync(path.join(root,file),'utf8');
const page=file=>fs.readFileSync(path.join(web,file),'utf8');
const server=read('server.py'),qr=read('qr_settings_v52.py'),printer=read('operational_print_v52.py'),serviceBackend=read('service_workflow.py');
const ticket=page('imprimir.html'),guest=page('pedido.html'),mesas=page('mesas.html');
const restaurant=page('restaurant_ui.js'),service=page('service_workflow.js'),operator=page('premium_online.js');
assert(page('premium_online.html').includes('/premium_online.js?v=125-saldo'),'Operator must load new script');
assert(page('mesas.html').includes('/restaurant_ui.js?v=52'),'Tables must load new QR settings');
assert(page('service_workflow.html').includes('/service_workflow.js?v=53'),'Service must load QR approval action');
for(const [name,code] of [
 ['guest',guest.match(/<script>\s*('use strict';[\s\S]*?)<\/script>/)?.[1]],
 ['restaurant',restaurant],['service',service],['operator',operator],
 ['print',ticket.match(/<script>([\s\S]*?)<\/script>/)?.[1]]
]){assert(code,name+' script missing');new Function(code)}
assert(server.includes('qr_schema(con)'),'Additive QR mode DB migration not registered');
assert(server.includes('attach_qr_settings(app,connection,require_business,audit)'),'Settings API not attached');
assert(server.includes('attach_operational_print(app,connection,require_business,employee_sections,order_json,WEB)'),'Print API not attached');
assert(qr.includes("DEFAULT 'pay_first'")&&qr.includes("Literal['pay_first', 'staff_approval']"),'Safe default and mode validation required');
assert(qr.includes("require_business(req, bid, ('owner',))"),'Owner-only settings required');
assert(qr.includes("'qr_mode_changed'"),'Mode changes must be audited');
assert(server.includes("if not table or data.mode!='here':")&&server.includes("if table and data.mode=='here' and settings"),'Staff approval must require a real table');
assert(serviceBackend.includes("o['public_order'] and o['qr_mode']=='pay_first' and not o['paid_at']"),'Pay-first QR must not authorize unpaid kitchen work');
assert(server.includes("UPDATE orders SET table_id=?,table_name=?,qr_mode=?"),'Per-order QR mode snapshot required');
assert(server.includes("'qr_mode':order['qr_mode']"),'Public tracking should reveal original QR mode');
assert(server.includes("'qr_mode':b.get('qr_mode','pay_first')"),'Public menu should describe mode');
assert(printer.includes("require_business(req, bid)")&&printer.includes("SELECT * FROM orders WHERE id=? AND business_id=?"),'Print must be tenant scoped');
assert(printer.includes("allowed = set(employee_sections"),'Print roles must check employee sections');
assert(printer.includes("'kitchen', 'orders'")&&printer.includes("'cashier'"),'Ticket permissions must be independent');
assert(!printer.includes("tracking_hash"),'Print preview must not expose tracking secret');
assert(printer.includes('raise HTTPException(409'),'Split parent should not print as valid receipt');
assert(ticket.includes('58 mm')&&ticket.includes('80 mm')&&ticket.includes('@media print'),'Thermal formats missing');
assert(ticket.includes('No es una factura CFDI'),'Non-fiscal disclaimer missing');
assert(ticket.includes('x.textContent=String(text)'),'Use textContent for user-provided ticket fields');
assert(ticket.includes('money(order.refund_total_cents)'),'Partial refund disclosure missing');
assert(ticket.includes("credentials:'same-origin'"),'Print must use authenticated same-origin API');
assert(!ticket.includes('javascript:history'),'Do not use javascript URLs');
assert(mesas.includes('id="qr-settings"')&&mesas.includes('id="qr-mode"'),'Owner QR mode UI missing');
assert(restaurant.includes("base()+'/qr-settings'")&&restaurant.includes("'PUT',{qr_mode:"),'Owner preference update missing');
assert(restaurant.includes('root+\'&kind=kitchen"')&&restaurant.includes('root+\'&kind=receipt"'),'Table print actions missing');
assert(service.includes('Autorizar y enviar a cocina'),'Human approval action missing');
assert(service.includes("o.public_order&&o.qr_mode!=='staff_approval'&&!o.paid_at"),'Staff interface must disable pay-first QR preparation');
assert(service.includes("o.public_order&&o.qr_mode==='staff_approval'"),'Only opted-in QR gets approval label');
assert(service.includes('function printActions(o)'),'Service ticket links missing');
assert(operator.includes('function printLinks(o)'),'KiosTap kitchen and cash ticket links missing');
assert(guest.includes("const qrApproval=qrApprovalChoice()==='after'")&&guest.includes('payment_timing:qrApprovalChoice()'));
const choice=guest.match(/function qrApprovalChoice\(\)\{[\s\S]*?\n\}/)[0];
const timing=new Function('S',choice+';return qrApprovalChoice()');
for(const [mode,table,timingChoice,pref,expected] of [
 ['here',{},'before','before','before'],['here',{},'after','flexible','after'],
 ['here',{},'before','flexible','before'],['here',{},'before','after','after'],
 ['here',null,'after','after','before'],['takeout',{},'after','after','before'],
 ['here',{},'before',undefined,'after']
])assert.equal(timing({mode,table,paymentTiming:timingChoice,business:{payment_mode:pref,qr_mode:'staff_approval'}}),expected);
assert(guest.includes('El personal debe autorizarlo')&&guest.includes('Esperando autorización'),'Guest copy missing');
assert(guest.includes("status==='pending'?(approved?"),'Tracking explanation missing');
assert(guest.includes("const d=await api('/orders'"),'Checkout endpoint must remain');
assert(guest.includes('client_key:S.clientKey'),'Idempotency must remain');
console.log('OPERATIONAL_READINESS_V52_QR_PRINT_SAFETY_UI_OK');
const boardSource=operator.slice(operator.indexOf('function homeStage('),operator.indexOf('function runCents('));
function renderBalance(role,orders){
 const board=new Function('state','can','esc','mxn','stamp',boardSource+';return homeBoard;')({cart:[]},(...roles)=>roles.includes(role),String,cents=>'$'+(cents/100).toFixed(2),()=> '');
 return board(orders,true,false,false,'/servicio');
}
const partialBill={id:'partial-1',status:'pending',folio:105,service_managed:true,settled_cents:3000,total_cents:10000};
for(const role of ['owner','cashier']){
 const ticket=renderBalance(role,[partialBill]);
 assert(ticket.includes('Saldo $70.00'));
 assert(!ticket.includes('$100.00'));
}
assert(!renderBalance('kitchen',[partialBill]).includes('data-ticket="partial-1"'));
