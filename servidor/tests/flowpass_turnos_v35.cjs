/* FlowPass V35: avoid long Turnos page and auto-scroll-to-history regression. */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const web=path.join(__dirname,'../web');
const load=p=>fs.readFileSync(path.join(web,p),'utf8');
const html=load('flowpass_panel.html');
const js=load('flowpass_simple_v34.js');
const shell=load('flowpass_unified_shell_v22.js');
const css=load('flowpass_simple_v34.css');
new Function(js);new Function(shell);
assert(html.includes('FLOWPASS · SIMPLE V37'));
assert(html.includes('<style>/* flowpass_simple_v34.css */'));
assert(html.includes('<script>/* flowpass_simple_v34.js */'));
assert(html.includes('<script>/* flowpass_unified_shell_v22.js */'));
assert(js.includes('function organizeTurnos()'));
assert(js.includes('organizeTurnos();'));
assert(js.includes("const history=workspace?.querySelector('#recent')?.closest('section.panel')"));
assert(js.includes("const qr=workspace?.querySelector('#qr')?.closest('section.panel')"));
assert(js.includes("const config=workspace?.querySelector('#settings-panel')"));
assert(js.includes("add('Historial reciente'"));
assert(js.includes("add('QR para clientes'"));
assert(js.includes("add('Configuración de turnos'"));
assert(js.includes('window.scrollTo(0,0)'));
assert(shell.includes('if(simplified){'));
assert(shell.includes('window.scrollTo(0,0)'));
assert(css.includes('.fp35-queue-grid'));
assert(css.includes('details.fp35-detail[open]'));
assert(css.includes('.fp35-queue-live #call'));
assert(html.includes('id="call"'));
assert(html.includes('id="settings-panel"'));
assert(html.includes('id="recent"'));
assert(html.includes('id="qr"'));
assert(html.includes('id="queue-toggle"'));
class ElementMock {
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.className='';this.classList={values:new Set(),add:v=>this.classList.values.add(v),contains:v=>this.classList.values.has(v)};this.parent=null;}
 append(...nodes){for(const n of nodes){this.children.push(n);n.parent=this}}
 setAttribute(k,v){this.attrs[k]=v}
 after(node){this.afterNode=node;node.parent=this.parent;}
 closest(){return this}
}
const grid=new ElementMock('div');
const live=new ElementMock('section');
const recent=new ElementMock('section');
const qr=new ElementMock('section');
const config=new ElementMock('section');
const queue=new ElementMock('div');
const rec=new ElementMock('div');
const qrImg=new ElementMock('img');
const workspace={
 secondary:null,
 querySelector(s){
  if(s==='.grid')return grid;
  if(s==='#queue')return queue;
  if(s==='#recent')return rec;
  if(s==='#qr')return qrImg;
  if(s==='#settings-panel')return config;
  if(s==='.fp35-secondary')return this.secondary;
  return null;
 }
};
queue.closest=()=>live;rec.closest=()=>recent;qrImg.closest=()=>qr;
grid.after=n=>{workspace.secondary=n;n.parent=workspace};
const document={getElementById:id=>id==='fp-queue-workspace'?workspace:null,createElement:t=>new ElementMock(t)};
const from=js.indexOf(' function organizeTurnos(){'),to=js.indexOf('\n organizeTurnos();',from);
assert(from>0&&to>from);
const fn=new Function('document',js.slice(from,to)+'\nreturn organizeTurnos;')(document);
assert.equal(fn(),true);
assert.equal(fn(),false,'Reinitialization must not move duplicate panels');
assert(grid.classList.values.has('fp35-queue-grid'));
assert(live.classList.values.has('fp35-queue-live'));
const details=workspace.secondary.children.filter(c=>c.tag==='details');
assert.equal(details.length,3);
assert.deepEqual(details.map(d=>d.children[1]),[recent,qr,config],
 'Reuse exact panels so existing event listeners, form values, IDs, and API hooks stay attached');
assert.equal(details[0].children[0].children[0].textContent,'Historial reciente');
assert.equal(details[1].children[0].children[0].textContent,'QR para clientes');
assert.equal(details[2].children[0].children[0].textContent,'Configuración de turnos');
console.log('FLOWPASS_TURNOS_V35_STRUCTURE_SCROLL_AND_EVENT_PRESERVATION_OK');
