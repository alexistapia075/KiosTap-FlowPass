/* V54: printed unapproved/cancelled orders must never look like authorized kitchen tickets. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'..','web','imprimir.html'),'utf8');
const js=html.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert(js,'Print script must exist');
new Function(js);
const start=js.indexOf(' function draw(data){'),end=js.indexOf(' async function load(){',start);
assert(start>=0&&end>start,'Print layout function missing');
const code=js.slice(start,end);
function make(){
 let nodes=[];
 function node(tag,text='',cls=''){
  return {tag,text:String(text),className:cls,children:[],appendChild(child){this.children.push(child)},
   append(...children){this.children.push(...children)}};
 }
 const paper={replaceChildren(){nodes=[]},appendChild(x){nodes.push(x)}};
 const add=(tag,text='',cls='')=>{const n=node(tag,text,cls);paper.appendChild(n);return n};
 const line=()=>add('div','','rule'),center=(s,cls='')=>add('div',s,'center '+cls);
 const pair=(key,value,cls='')=>{const n=add('div','','pair '+cls);n.append(node('span',key),node('strong',value));return n};
 const controls={error:{hidden:false},print:{disabled:true}};
 const $=name=>controls[name]||null;
 const money=cents=>'$'+(Number(cents||0)/100).toFixed(2);
 const draw=new Function('paper','add','center','line','pair','el','$','money',
  code+'return draw;')(paper,add,center,line,pair,node,$,money);
 return {render:draw,visible:()=>JSON.stringify(nodes),controls};
}
const base={kind:'kitchen',status:'pending',folio:7,business_day:'2026-11-17',
 mode:'here',table_name:'Mesa 2',customer:'Prueba',paid:false,refunded:false,
 kitchen_stage:null,created_at:'2026-11-17T12:00:00',items:[
  {quantity:1,name:'Taco',extras:[{name:'Queso'}],note:'Sin cebolla',subtotal_cents:9500}
 ],total_cents:9500,remaining_cents:9500,refund_total_cents:0};
for(const scenario of [
 {payload:base,phrase:'NO PREPARAR'},
 {payload:{...base,paid:true,status:'paid'},phrase:'COMANDA PARA COCINA'},
 {payload:{...base,kitchen_stage:'preparing'},phrase:'COMANDA PARA COCINA'},
 {payload:{...base,status:'cancelled'},phrase:'COMANDA CANCELADA · NO PREPARAR'},
 {payload:{...base,refunded:true,status:'refunded'},phrase:'COMANDA CANCELADA · NO PREPARAR'},
 {payload:{...base,kind:'receipt'},phrase:'PRECUENTA · PENDIENTE DE PAGO'},
 {payload:{...base,kind:'receipt',paid:true,status:'paid'},phrase:'COMPROBANTE NO FISCAL'}
]){
 const d=make();d.render({business_name:'Restaurante Prueba',ticket:scenario.payload});
 const visible=d.visible();
 assert(visible.includes(scenario.phrase),scenario.phrase+' missing from printed document');
 assert.equal(d.controls.print.disabled,false);
 if(scenario.payload.kind==='kitchen'&&!scenario.payload.paid&&!scenario.payload.kitchen_stage){
  assert(visible.includes('NO PREPARAR'),'Unpaid kitchen ticket must show warning');
 }
 if(scenario.payload.kind==='receipt'){
  assert(visible.includes('No sustituye una factura CFDI'));
 }
}
console.log('PRINT_SAFETY_V54_PENDING_CANCELLED_RECEIPT_OK');
