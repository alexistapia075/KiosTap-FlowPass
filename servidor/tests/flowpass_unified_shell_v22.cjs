/* FlowPass V22 regression without network and without business records. */
'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const W=path.join(__dirname,'..','web');
const read=name=>fs.readFileSync(path.join(W,name),'utf8');
const panel=read('flowpass_panel.html');
const customer=read('flowpass_cliente.html');
const booking=read('flowpass_reservar.html');
const css=read('flowpass_unified_shell_v22.css');
const js=read('flowpass_unified_shell_v22.js');
for(const html of [panel,customer,booking]){
 if(html===booking){
  assert(html.includes('data-kt-surface="booking"')&&html.includes('data-booking-ui='));
  assert(html.includes("encodeURIComponent(slug)+'/booking'"));
 }else assert(html.includes('/flowpass_unified_shell_v22.css?v=22')||html.includes('<style>/* flowpass_unified_shell_v22.css */'),'New theme not linked');
 assert.strictEqual((html.match(/<style\b/g)||[]).length,(html.match(/<\/style>/g)||[]).length);
 for(const m of html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)){
  if(m[1])new Function(m[1]);
 }
}
assert(panel.includes('<script>/* flowpass_unified_shell_v22.js */'));
assert(!panel.includes('/flowpass_prismatic_v21.js?v=21'),'Old drawer script double binds click');
assert(panel.includes('class="fp22-topbar"'));
assert(panel.includes('class="top fp22-hero"'));
assert(panel.includes('id="fp22-hero-name"'));
assert(!panel.includes('class="top" data-prism-theme="flowpass"'),'Legacy WebGL dark hero still active');
assert(panel.includes('id="fp22-nav"'));
assert(panel.includes('id="queue-toggle"'));
assert(panel.includes('id="business"'));
assert(panel.includes('id="status"'));
assert(panel.includes('id="refresh"'));
assert(css.includes('.fp22-topbar'));
assert(css.includes('.fp22-hero'));
assert(css.includes('body[data-kt-surface="flowpass-turn"] .card'));
assert(css.includes('body[data-kt-surface="booking"] .hero'));
{
 let depth=0,min=0;for(const c of css){if(c==='{')depth++;if(c==='}')depth--;min=Math.min(min,depth)}
 assert.strictEqual(depth,0);assert.strictEqual(min,0);
}
new Function(js);
function elt(id){
 const handlers={};
 return {
  id,handlers,children:[],attrs:{},dataset:{},className:'',textContent:'',hidden:false,disabled:false,inert:false,tabIndex:-1,
  classList:{contains(v){return (this.owner?.className||'').split(' ').includes(v)}},
  setAttribute(k,v){this.attrs[k]=String(v)},getAttribute(k){return this.attrs[k]},
  addEventListener(k,cb){handlers[k]=cb},focus(){doc.activeElement=this},
  append(...items){this.children.push(...items)},
  replaceChildren(...items){this.children=[...items]},
  querySelectorAll(){return []},
  closest(){return null}
 };
}
const classes=new Set();
const body={dataset:{ktSurface:'flowpass-operator'},classList:{
 toggle(k,v){if(v)classes.add(k);else classes.delete(k)},contains:k=>classes.has(k)
}};
const tabs=['turnos','agenda','caja'].map((key,i)=>{
 const x=elt('source-'+key);x.dataset.finTab=key;x.textContent={turnos:'Turnos',agenda:'Agenda',caja:'Caja'}[key];
 x.classList.contains=(name)=>name==='on'&&i===0;
 x.click=function(){this.clicked=true};return x;
});
const realNav=elt('fin-nav');realNav.querySelectorAll=(q)=>q==='button[data-fin-tab]'?tabs:[];
realNav.querySelector=(q)=>tabs.find(t=>q.includes('"'+t.dataset.finTab+'"'))||null;
const elements={};
for(const id of ['fp21-sidebar','fp21-menu-toggle','fp21-close','fp21-scrim','fp22-nav','fp22-section-label','business','fp22-hero-name']){
 elements[id]=elt(id);
}
elements.business.selectedOptions=[{textContent:'La Providencia'}];
const dhandlers={};
const doc={body,readyState:'complete',activeElement:null,
 getElementById:id=>elements[id]||null,
 querySelector:q=>q==='.fp-fin-tabs'?realNav:null,
 createElement:tag=>elt(tag),
 addEventListener(k,cb){dhandlers[k]=cb}
};
const windowMock={matchMedia:()=>({matches:false})};
const ctx={document:doc,window:windowMock,matchMedia:windowMock.matchMedia,requestAnimationFrame:cb=>{cb();return 1},
 MutationObserver:class{constructor(cb){this.cb=cb}observe(){}},console};
vm.createContext(ctx);
vm.runInContext(js,ctx);
assert.strictEqual(elements['fp22-nav'].children.length,3,'Sidebar must derive actual authorized tabs');
assert.deepStrictEqual(elements['fp22-nav'].children.map(b=>b.dataset.fp22Tab),['turnos','agenda','caja']);
assert(!elements['fp22-nav'].children.some(b=>b.dataset.fp22Tab==='comisiones'),'Unauthorized menu item');
assert.strictEqual(elements['fp22-section-label'].textContent,'Turnos');
assert.strictEqual(elements['fp22-hero-name'].textContent,'La Providencia');
elements.business.selectedOptions=[{textContent:'Otra empresa'}];
elements.business.handlers.change();
assert.strictEqual(elements['fp22-hero-name'].textContent,'Otra empresa');
assert.strictEqual(elements['fp21-sidebar'].inert,true);
elements['fp21-menu-toggle'].handlers.click();
assert.strictEqual(elements['fp21-sidebar'].inert,false);
assert(classes.has('fp21-drawer-open'));
assert.strictEqual(elements['fp21-menu-toggle'].attrs['aria-expanded'],'true');
elements['fp22-nav'].children[1].handlers.click();
assert(tabs[1].clicked,'Sidebar must delegate to existing FlowPass agenda control');
assert(!classes.has('fp21-drawer-open'));
assert.strictEqual(doc.activeElement,elements['fp21-menu-toggle']);
elements['fp21-menu-toggle'].handlers.click();
dhandlers.keydown({key:'Escape',preventDefault(){}});
assert(!classes.has('fp21-drawer-open'),'Escape must close the menu');
console.log('FLOWPASS_UNIFIED_SHELL_V22_OK');
