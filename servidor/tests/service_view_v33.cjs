/* KiosTap V33: direct service filters must not mix kitchen and payment queues. */
'use strict';
const fs=require('node:fs'),path=require('node:path');
const assert=require('node:assert/strict');
const js=fs.readFileSync(path.join(__dirname,'../web/service_workflow.js'),'utf8');
const a=js.indexOf('function render(){'),b=js.indexOf('function modal(',a);
assert(a>0&&b>a,'Service render source missing');
const source=js.slice(a,b);
const orders=[
 {id:'u1',folio:201,status:'pending',total_cents:6000,settled_cents:1000,items:[],customer:'Pendiente'},
 {id:'p1',folio:202,status:'paid',total_cents:3000,paid_at:'2026-11-16T14:00:00Z',kitchen_stage:'preparing',items:[],customer:'Preparando'},
 {id:'r1',folio:203,status:'ready',total_cents:4000,paid_at:'2026-11-16T14:00:00Z',kitchen_stage:'ready',items:[],customer:'Listo'},
 {id:'c1',folio:204,status:'cancelled',total_cents:3000,items:[],customer:'Cancelado'}
];
const S={orders,role:'owner',shift:{},pending:null};
const filter={value:'active'},result={innerHTML:''};
const $=key=>({'#filter':filter,'#orders':result})[key]||null;
const money=n=>'$'+(n/100).toFixed(2);
const esc=x=>String(x||'');
const stage=o=>o.kitchen_stage||({paid:'preparing',ready:'ready',delivered:'delivered'})[o.status];
const remaining=o=>o.paid_at?0:o.total_cents-(o.settled_cents||0);
const stageNames={preparing:'En preparación',ready:'Listo para entregar',delivered:'Entregado'};
const render=new Function('
const check=(v,inc,exc)=>{
 filter.value=v;render();
 for(const name of inc)assert(result.innerHTML.includes(name),v+' should include '+name);
 for(const name of exc)assert(!result.innerHTML.includes(name),v+' should exclude '+name);
};
check('unpaid',['Pendiente'],['Preparando','Listo','Cancelado']);
check('preparing',['Preparando'],['Pendiente','Listo','Cancelado']);
check('ready',['Listo'],['Pendiente','Preparando','Cancelado']);
check('active',['Pendiente','Preparando','Listo'],['Cancelado']);
console.log('SERVICE_VIEW_V33_FILTERS_OK');,'S','stage','remaining','can','owner','esc','money','recoverView','stageNames',source+'return render;')($,S,stage,remaining,()=>false,()=>false,esc,money,()=>{},stageNames);
const check=(v,inc,exc)=>{
 filter.value=v;render();
 for(const name of inc)assert(result.innerHTML.includes(name),v+' should include '+name);
 for(const name of exc)assert(!result.innerHTML.includes(name),v+' should exclude '+name);
};
check('unpaid',['Pendiente'],['Preparando','Listo','Cancelado']);
check('preparing',['Preparando'],['Pendiente','Listo','Cancelado']);
check('ready',['Listo'],['Pendiente','Preparando','Cancelado']);
check('active',['Pendiente','Preparando','Listo'],['Cancelado']);
console.log('SERVICE_VIEW_V33_FILTERS_OK');