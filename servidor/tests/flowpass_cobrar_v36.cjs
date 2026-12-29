/* FlowPass V36 — finance UX: safe prereqs, optional-field order, no duplicate forms. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const web=path.join(__dirname,'../web');
const js=fs.readFileSync(path.join(web,'flowpass_simple_v34.js'),'utf8');
const html=fs.readFileSync(path.join(web,'flowpass_panel.html'),'utf8');
const css=fs.readFileSync(path.join(web,'flowpass_simple_v34.css'),'utf8');
const fx=fs.readFileSync(path.join(web,'visual_experience_v3.js'),'utf8');
new Function(js);new Function(fx);
assert(html.includes('FLOWPASS · SIMPLE V37'));
assert(html.includes('data-ui-revision="37"'));
assert(html.includes('<script>/* flowpass_simple_v34.js */'));
assert(html.includes('<style>/* flowpass_simple_v34.css */'));
assert(html.includes('<script>/* visual_experience_v3.js */'));
assert(html.includes('data-shift-open="\${active?'), 'Real shift status must be provided by finance backend');
assert(html.includes('data-price-cents="\${Number(s.price_cents)||0}"'), 'Option must carry an actual service price');
assert(html.includes("submit.disabled=!shiftIsOpen()||Number(x.price_cents)<=0"), 'Switching service updates button disabled state');
assert(js.includes('function enhanceCharge()'));
assert(js.includes('enhanceCharge();'), 'Enhancement must be initialized after dynamic finance render');
assert(js.includes('const children=[...form.children]'));
assert(js.includes('for(const node of children.slice(firstIndex,lastIndex+1))extra.append(node);'));
assert(js.includes("form.elements.service_id.addEventListener('change',showState)"));
assert(js.includes("btn.dataset.finTab=tab"), 'Navigate using existing finance tab handler');
assert(css.includes('fp36-charge-layout'));
assert(css.includes('fp36-ready-state[hidden]'));
assert(css.includes('fp36-extras'));
assert(fx.includes('.fp36-ready-state,.fp36-extras,.fp36-cash-more,.fp36-review'));
class Node {
 constructor(tag='div'){
  this.tagName=tag.toUpperCase();this.tag=tag;this.children=[];
  this.parentElement=null;this.dataset={};this.attrs={};this.textContent='';
  this.className='';this.classList={s:new Set(),add:(x)=>this.classList.s.add(x),contains:(x)=>this.classList.s.has(x)};
  this.open=false;this.hidden=false;this.listeners={};
 }
 append(...nodes){for(const node of nodes){if(node.parentElement){const old=node.parentElement.children;const i=old.indexOf(node);if(i!==-1)old.splice(i,1)}node.parentElement=this;this.children.push(node)}}
 before(node){if(!this.parentElement)throw Error('Detached before');this.parentElement.insertBefore(node,this)}
 insertBefore(node,target){
  if(node.parentElement){const old=node.parentElement.children;const prev=old.indexOf(node);if(prev>=0)old.splice(prev,1);}
  const idx=this.children.indexOf(target);if(idx<0)throw Error('insertBefore target missing');
  node.parentElement=this;this.children.splice(idx,0,node);
 }
 replaceChildren(...nodes){this.children=[];this.append(...nodes)}
 setAttribute(k,v){this.attrs[k]=v}
 closest(sel){if(sel==='section.fp-fin-panel')return this.panel;if(sel==='.fp-fin-fields'||sel==='label')return this.marker;return null}
 querySelectorAll(sel){return sel==='[name=extra_service_ids]'?[]:[]}
 addEventListener(event,fn){this.listeners[event]=fn}
}
function scenario(shiftOpen,selectedPrice,edited=false){
 const layout=new Node('div'),panel=new Node('section'),aside=new Node('aside'),form=new Node('form');
 const serviceLabel=new Node('label'),clientFields=new Node('div'),extras=new Node('div'),discountFields=new Node('div'),
  professional=new Node('label'),notice=new Node('div'),frequent=new Node('label'),bill=new Node('div'),
  payment=new Node('div'),submit=new Node('button');
 layout.append(panel,aside);panel.append(new Node('h2'),form,new Node('div'));
 form.append(serviceLabel,clientFields,extras,discountFields,professional,notice,frequent,bill,payment,submit);
 form.panel=panel;form.dataset.shiftOpen=shiftOpen?'1':'0';
 const choice={dataset:{priceCents:String(selectedPrice)}},service=new Node('select');service.selectedOptions=[choice];
 const customer=new Node('input');customer.value=edited?'Ana':'';
 customer.marker=clientFields;const frequentEl=new Node('select');frequentEl.value='';frequentEl.marker=frequent;
 form.elements={service_id:service,customer,ticket_id:{value:''},professional_id:{value:''},
  customer_id:frequentEl,discount:{value:'0'},tip:{value:'0'}};
 const finance={querySelector:s=>s==='#fp-fin-charge'?form:null};
 const doc={getElementById:id=>id==='fp-fin-workspace'?finance:null,createElement:t=>new Node(t)};
 const start=js.indexOf(' function enhanceCharge(){'),end=js.indexOf(' function update(){',start);
 assert(start>=0&&end>start);
 const enhance=new Function('document',js.slice(start,end)+'\nreturn enhanceCharge;')(doc);
 const first=[serviceLabel,clientFields,extras,discountFields,professional,notice,frequent,bill,payment,submit];
 enhance();
 assert(form.classList.contains('fp36-enhanced'));
 assert(layout.classList.contains('fp36-charge-layout'));
 assert.equal(layout.children.filter(x=>x.className==='fp36-cash-more').length,1);
 assert.equal(panel.children.filter(x=>x.className==='fp36-ready-state').length,1);
 const optional=form.children.find(x=>x.className==='fp36-extras');
 assert(optional,'Advanced fields group exists');
 assert.deepEqual(optional.children.slice(1),first.slice(1,7),
  'All optional fields retain their DOM identity and relative order for draft index safety');
 assert.equal(optional.open,edited,'Existing customer draft should remain visible');
 const checklist=panel.children.find(x=>x.className==='fp36-ready-state');
 const buttons=()=>checklist.children.flatMap(x=>x.children||[]).filter(x=>x.tagName==='BUTTON');
 const review=panel.children.find(x=>x.className==='fp36-review');
 assert.equal(!!review,!(shiftOpen&&selectedPrice>0));
 assert.equal(checklist.hidden,shiftOpen&&selectedPrice>0);
 if(!shiftOpen&&selectedPrice===0){
  assert.deepEqual(buttons().map(x=>x.dataset.finTab),['servicios','caja']);
  assert.equal(review.open,edited);
  choice.dataset.priceCents='12000';
  service.listeners.change();
  assert.deepEqual(buttons().map(x=>x.dataset.finTab),['caja'],
   'Selecting a priced service should remove the price blocker but keep cash prerequisite');
 }
 if(shiftOpen&&selectedPrice===0){
  assert.deepEqual(buttons().map(x=>x.dataset.finTab),['servicios']);
  choice.dataset.priceCents='12000';service.listeners.change();
  assert.equal(checklist.hidden,true);
  assert.equal(review.open,true,'Available form reopens once prerequisites are satisfied');
 }
 if(shiftOpen&&selectedPrice>0)assert(!review,'Paid-ready view displays main form immediately');
 enhance();
 assert.equal(layout.children.filter(x=>x.className==='fp36-cash-more').length,1,'No duplicate cash panel on refresh');
}
scenario(false,0,false);
scenario(true,0,true);
scenario(true,12000,false);
console.log('FLOWPASS_COBRAR_V36_PRICES_CASH_AND_DRAFT_ORDER_OK');