/* Mobile 23 regression: no production data, source and isolated DOM tests. */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const root=path.resolve(__dirname,'../web');
const read=n=>fs.readFileSync(path.join(root,n),'utf8');
const css=read('iphone_layout_v23.css');
const premium=read('premium_online.js');
const premiumHtml=read('premium_online.html');
const flow=read('flowpass_panel.html');
const plans=read('planes.html');
const audio=read('visual_feedback_v4.js');
const extract=(content,a,b)=>{
 const start=content.indexOf(a),end=content.indexOf(b,start+a.length);
 assert(start>=0&&end>start,'Could not isolate '+a);
 return content.slice(start,end);
};
for(const page of [premiumHtml,flow,plans]){
 assert(page===flow?page.includes('<style>/* iphone_layout_v23.css */'):page.includes('/iphone_layout_v23.css?v=24'),'Mobile CSS not linked');
 for(const m of page.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)){
  if(m[1])new Function(m[1]);
 }
}
new Function(premium);
new Function(audio);
const planPath=plans.search(/<body\b(?=[^>]*data-kt-surface="operator")(?=[^>]*class="kt-v23-plans")[^>]*>/);
assert(planPath>=0,'Pricing surface not scoped');
for(const requirement of [
 'position:relative!important;top:auto!important','kt-v23-catalog-cards',
 'kt-v23-catalog-table','fp23-plan-link','.cash-shift-banner',
 'overflow-x:clip!important','kt-v23-mobile-logout',
 '.kt-v23-toolbar-sound','background:linear-gradient(130deg,rgba(252,255,253,.96)',
 '#settings .switch','max-width:100%'
]){
 assert(css.includes(requirement),'Missing CSS fix: '+requirement);
}
{
 let balance=0,min=0;
 for(const character of css){if(character==='{')balance++;if(character==='}')balance--;min=Math.min(min,balance);}
 assert.equal(balance,0);assert.equal(min,0);
}
const prodSrc=extract(premium,'function productsPage(){','function staffPage(){');
const p={id:'test-product',name:'Café',description:'Bebidas',category:'Café',price_cents:5000,available:false};
function renderCards(canEdit,productLayout="grid3"){
 const state={products:[p],productLayout};
 const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const can=()=>canEdit;
 const pageHeader=()=>'';
 const mxn=v=>'$'+(v/100).toFixed(2);
 return new Function('state','can','pageHeader','mxn','esc','function uiIcon(name){return name}'+prodSrc+'return productsPage();')(state,can,pageHeader,mxn,esc);
}
const owner=renderCards(true),readonly=renderCards(false);
assert(owner.includes('kt-v23-catalog-cards'));
for(const layout of ['list','grid2','grid3','grid4']){
 const view=renderCards(true,layout);
 assert(view.includes('kt-v23-layout-'+layout+'"'));
 assert(view.includes('data-layout="'+layout+'" class="selected" aria-pressed="true"'));
 assert.equal((view.match(/class="kt-v23-product-card"/g)||[]).length,1);
}
assert(owner.includes('data-op="availability"'));
assert(owner.includes('data-op="edit-product"'));
assert(owner.includes('aria-checked="false"'));
assert(owner.includes('No disponible'));
assert(owner.includes('$50.00'));
assert(readonly.includes('kt-v23-product-card'));
assert(!readonly.includes('data-op="edit-product"'));
assert(!readonly.includes('data-op="availability"'));
assert(premium.includes('kt-v23-mobile-logout'));
assert(premium.includes('kt-v23-mobile-alerts'));
assert(flow.includes("finNav.after(planLink)"),'Plan link must be outside scroll tabs');
assert(flow.includes("finNav.innerHTML=tabs.map("));
assert(!flow.includes('class="fp-fin-tab" href="/planes?business='),'Old overlaid link remains');
assert(audio.includes("function soundToolbar()"));
assert(audio.includes("const liveSoundButton="));
assert(audio.includes("soundObserver.observe(document.body"));
assert(audio.includes("document.querySelector('.fp22-topbar-actions')"));
assert(audio.includes("document.querySelector('.shell > .header')"));
console.log('IPHONE_LAYOUT_V23_SOURCE_AND_PERMISSIONS_OK');
