/* V24 regression — first tap is immediate; tabs survive polling; safe writes.
   No browser accounts, network, real orders, or shared production database. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.join(__dirname,'../web');
const read=name=>fs.readFileSync(path.join(root,name),'utf8');
const js=read('premium_online.js');
const flow=read('flowpass_panel.html');
const operator=read('premium_online.html');
const plans=read('planes.html');
const between=(s,a,b)=>{const i=s.indexOf(a),j=s.indexOf(b,i+a.length);assert(i>=0&&j>i,'Missing '+a);return s.slice(i,j)};
(async()=>{
 new Function(js);
 for(const page of [flow,operator,plans]){
  assert(page.includes('data-ui-revision="'),'Missing version indicator');
  for(const m of page.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)){
   if(m[1])new Function(m[1]);
  }
 }
 assert(operator.includes('/premium_online.js?v='));
 // The operator's visible revision must match the actual shell, including later redesigns.
 const revision=flow.match(/<body[^>]*data-kt-surface="flowpass-operator"[^>]*data-ui-revision="(\d+)"/);
 assert(revision&&Number(revision[1])>=24,'Missing FlowPass operator revision');
 assert(flow.includes('FLOWPASS · SIMPLE V'+revision[1]),'FlowPass shell revision mismatch');
 const instant=between(js,'const instantOps=new Set([',']);');
 const instantOps=new Function('return new Set(['+instant.split('const instantOps=new Set([')[1]+'])')();
 for(const op of ['nav','show-menu','hide-menu','cart-toggle','cart-close','open-shift','close-shift','new-product','edit-product'])
  assert(instantOps.has(op),op+' must stay instant');
 for(const op of ['checkout','availability','paid','status','pending-retry','staff-active','quick-add'])
  assert(!instantOps.has(op),op+' must keep mutation lock');
 // A simulated slow server must not delay painting the clicked page.
 const navSource=between(js,'async function navigate(page,','function clearBusinessData()');
 let paints=0,refreshes=[],allowNetwork;
 const state={page:'services',mobile:true,cartOpen:true,bid:'test-business'};
 const nav=new Function('state','allowedPages','notice','render','window','loadModules','refresh',
  "const SIMPLE_MODE=true,pageTrail=[];"+navSource+';return navigate')(state,()=>['services','orders'],()=>{},()=>{paints++},
   {scrollTo(){}},()=>new Promise(resolve=>allowNetwork=resolve),async flag=>refreshes.push(flag));
 const orders=nav('orders');
 assert.equal(state.page,'orders');assert.equal(paints,1);
 assert.equal(state.mobile,false);assert.equal(state.cartOpen,false);
 await orders;assert.deepEqual(refreshes,[false]);
 const services=nav('services');assert.equal(state.page,'services');assert.equal(paints,2);
 assert.equal(typeof allowNetwork,'function');
 allowNetwork();await services;assert.equal(paints,3);
 // FlowPass: keep a tapped DOM button alive while finance polling runs.
 const tabsSource=between(flow,'function finTabs(){','function statCards(');
 let tabs=[],replacements=0,plan=null;
 const newButton=(key,label,on)=>({dataset:{finTab:key},textContent:label,
  classList:{active:on,toggle(k,v){this.active=v}},attrs:{},
  setAttribute(k,v){this.attrs[k]=v},removeAttribute(k){delete this.attrs[k]}});
 const navEl={
  querySelectorAll(){return tabs},
  set innerHTML(v){replacements++;tabs=[...v.matchAll(/data-fin-tab="([^"]+)" class="([^"]*)">([^<]*)<\/button>/g)]
   .map(m=>newButton(m[1],m[3],m[2].includes('on')))},
  after(v){plan=v}
 };
 const document={getElementById:()=>plan,createElement:()=>({})};
 const finTabs=new Function('finNav','document','fpPlanInfo','me','bid','queueWorkspace','financeWorkspace',
  "let finTab='turnos',combinedReport=null;"+tabsSource+
  ';return {render:finTabs,setTab(v){finTab=v}}')(
   navEl,document,{plan:'negocio',flowpass_tier:'negocio'},
   {user:{is_platform_admin:false},businesses:[{id:'test-business',role:'owner'}]},
   'test-business',{},{});
 finTabs.render();const first=tabs[0];
 finTabs.render();assert.equal(replacements,1);assert.equal(first,tabs[0]);
 finTabs.setTab('agenda');finTabs.render();
 assert.equal(replacements,1);assert.equal(first,tabs[0]);
 assert.equal(tabs.find(b=>b.classList.active).dataset.finTab,'agenda');
 assert.equal(tabs.find(b=>b.classList.active).attrs['aria-current'],'page');
 assert.equal(plan.href,'/planes?business=test-business');
 // Exercise the real panel selectors and navigation with several matches.
 // A single querySelector result must never be used as an array.
 const panel=flow.slice(flow.indexOf('function startReferencePanel()'));
 const shared=between(panel,'function applySharedComponents(){','function updateViews()');
 const desktop=between(panel,'function syncDesktopNav(){','function setMoreActive(');
 const node=()=>({dataset:{},attrs:{},children:[],classes:new Set(),
  get classList(){return {add:k=>this.classes.add(k),contains:k=>this.classes.has(k)}},
  append(el){this.children.push(el)},replaceChildren(){this.children=[]},
  querySelectorAll(){return this.children},addEventListener(){},
  setAttribute(k,v){this.attrs[k]=v},removeAttribute(k){delete this.attrs[k]}});
 const navRoot=node(),surface=node(),cards=[node(),node()];
 surface.matches=()=>false;
 const sources=['turnos','agenda','cobrar'].map(finTab=>({dataset:{finTab}}));
 const query=s=>s==='#fp22-nav'?navRoot:s==='#board'?surface:s==='#auth'||s==='#license'?{classList:{contains:()=>true}}:null;
 const queryAll=s=>s==='button[data-fin-tab]'?sources:cards;
 const renderPanel=new Function('$','$$','body','document','moreView',
  "const sourceNav={},mobileNav=null,currentTab=()=>'turnos',lineIcon=()=>({});"+
  shared+desktop+';return ()=>{applySharedComponents();syncDesktopNav()}')(
   query,queryAll,surface,{createElement:node},node());
 renderPanel();
 assert(cards.every(card=>card.classes.has('fp-card')));
 const keys=()=>navRoot.children.map(b=>b.dataset.fp43Desktop);
 assert.deepEqual(keys(),['home','turnos','agenda','cobrar','more']);
 const stable=navRoot.children[1];renderPanel();assert.equal(navRoot.children[1],stable);
 assert.equal(stable.attrs['aria-current'],'page');
 sources[1].disabled=true;renderPanel();
 assert.deepEqual(keys(),['home','turnos','cobrar','more']);
 // Request fan-out and out-of-order response protections for FlowPass.
 assert(flow.includes('let financeLoadSequence=0'));
 assert(flow.includes('Promise.all([pFin,pReport,pAgenda,pCombined])'));
 assert(flow.includes('sequence!==financeLoadSequence||requestedBid!==bid'));
 // Parallel finance loading: a slower, older Agenda response must never
 // replace the Caja screen selected with a newer first tap.
 const financeSource='let financeLoadSequence=0;'+between(flow,'async function reloadFinance(){','function chargeFromTicket(');
 const calls=[];let financeRenders=0;
 const api=url=>new Promise(resolve=>calls.push({url,resolve}));
 const finance=new Function('api','finRender',
  "let bid='test-business',data={},finTab='agenda',appointmentDay='2026-11-11',"+
  "reportFromDay='',reportToDay='',fin=null,dailyReport=null,appointmentData=null,"+
  "reminderData=null,reminderQueue=null,reminderPrefs=null,combinedReport=null;"+
  financeSource+";return {load:reloadFinance,setTab(x){finTab=x},getFin(){return fin}}")(
  api,()=>financeRenders++);
 const oldLoad=finance.load(),oldCalls=[...calls];
 finance.setTab('caja');
 const newLoad=finance.load(),newCalls=calls.slice(oldCalls.length);
 for(const request of newCalls)
  request.resolve(request.url.endsWith('/finance')?{id:'new-caja'}:{orders:{enabled:false}});
 await newLoad;
 for(const request of oldCalls)
  request.resolve(request.url.endsWith('/finance')?{id:'old-agenda'}:
    request.url.endsWith('/modules')?{orders:{enabled:false}}:{id:'old-date'});
 await oldLoad;
 assert.equal(finance.getFin().id,'new-caja');
 assert.equal(financeRenders,1,'Old response should never repaint a newer tab');
 console.log('SAFARI_FIRST_TAP_V24_OK');
})().catch(err=>{console.error(err);process.exitCode=1});
