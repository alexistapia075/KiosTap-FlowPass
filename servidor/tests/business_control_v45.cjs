/* Business Control V45 — no network, browser, or database required. */
'use strict';
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'..','web','commercial_console.html'),'utf8');
const scripts=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
const match=scripts.find(m=>m[1].includes('const attentionStatuses='));
assert(match,'Commercial console must contain the controller script');
const js=match[1];
new Function(js);
assert(html.includes('id="priority-list"'));
assert(html.includes('id="quick-filters"'));
assert(html.includes('id="sort-filter"'));
assert(html.includes('id="bc45-attention-title"'));
assert(html.includes('id="companies"')&&html.includes('id="activity-section"'));
assert(!html.includes('Personal y cupos (Business Control)'),'No redundant sidebar links');
assert(html.includes('/kiostap-logo-official-64.png?v=40'),'Show the real KiosTap logo');
assert(html.includes("form.dataset.sending='1'"),'License issue has anti-double-click protection');
assert(html.includes('id="bc45-team-details"'),'Read-only tenant roster is available');
assert(html.includes('id="bc45-codes-details"'),'Code history remains accessible');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const labels={active:'Vigente',expiring:'Por vencer',expired:'Vencida',revoked:'Revocada',unlicensed:'Sin plan',suspended:'Suspendida'};
const dte=s=>String(s||'').slice(0,10);
const sample=[
 {id:'1',name:'A expiring',slug:'a',status:'expiring',plan_name:'Pro',paid_until:'2026-11-28T00:00:00Z',pending_codes:0,team:{active_accounts:2}},
 {id:'2',name:'B expired',slug:'b',status:'expired',plan_name:'Solo',paid_until:'2026-11-05T00:00:00Z',pending_codes:0,team:{active_accounts:3}},
 {id:'3',name:'C pending',slug:'c',status:'active',plan_name:'Pro',paid_until:'2027-01-01T00:00:00Z',pending_codes:2,team:{active_accounts:4}},
 {id:'4',name:'D unlicensed',slug:'d',status:'unlicensed',plan_name:null,pending_codes:0,team:{active_accounts:1}},
 {id:'5',name:'<img src=x onerror=evil()>',slug:'s',status:'revoked',plan_name:'Pro',pending_codes:0,team:{active_accounts:0}}
];
function ui(filter){
 const nodes={};
 const $=id=>nodes[id]||(nodes[id]={innerHTML:'',textContent:'',value:'',setAttribute(){},classList:{toggle(){}}});
 const chips=['all','attention','expiring','unlicensed','pending'].map(x=>({dataset:{quickFilter:x},classList:{toggle(){}},setAttribute(){}}));
 $('#search').value='';$('#sort-filter').value='priority';$('#status-filter').value='';
 const document={querySelectorAll:()=>chips};
 const excerpt=js.slice(js.indexOf('const attentionStatuses='),js.indexOf('function renderActivity(){'));
 assert(excerpt.startsWith('const attentionStatuses='));
 const factory=new Function('overview','quickFilter','selected','labels','dte','esc','document','$',excerpt+'return {sortBusinesses,renderPriority,renderList}');
 return {f:factory({businesses:sample},filter,'1',labels,dte,esc,document,$),$};
}
const all=ui('all');all.f.renderPriority();all.f.renderList();
assert.equal(all.$('#priority-count').textContent,'4 empresas');
assert(all.$('#priority-list').innerHTML.includes('C pending'));
assert(!all.$('#priority-list').innerHTML.includes('D unlicensed'));
assert(!all.$('#priority-list').innerHTML.includes('<img src=x'),'Priority cards must escape user input');
assert(!all.$('#company-list').innerHTML.includes('<img src=x'),'Company rows must escape user input');
assert.equal(all.$('#company-count').textContent,'5 de 5 empresas');
const pending=ui('pending');pending.f.renderList();
assert.equal(pending.$('#company-count').textContent,'1 de 5 empresas');
assert(pending.$('#company-list').innerHTML.includes('C pending'));
assert(!pending.$('#company-list').innerHTML.includes('B expired'));
const attention=ui('attention');attention.f.renderList();
assert.equal(attention.$('#company-count').textContent,'3 de 5 empresas');
assert.equal(all.f.sortBusinesses(sample,'name')[0].id,'5');
const renderSource=js.slice(js.indexOf('function renderDetail(panels={})'),js.indexOf('function updatePrice(){'));
const company={id:'1',name:'Café <script>',slug:'cafe',status:'expiring',paid_until:'2026-11-24T00:00:00Z',plan_name:'KiosTap Pro',price_mxn:499,pending_codes:1,kiosk_employee_limit:6,kiosk_seats_used:2,employee_limit:null,extra_employees:0,team:{active_accounts:3}};
const detail={business:company,owner:{display_name:'Propietario <owner>',email:'owner@example.invalid'},codes:[{id:'old'}],team:{people:[{name:'Luz <script>',email:'luz@example.invalid',role:'cashier',active:true,retired:false,kiosk_seat:true,flowpass_seat:false}]}};
const dom={};
const $=id=>dom[id]||(dom[id]={innerHTML:'',addEventListener(){},textContent:'',value:''});
const render=new Function('$','document','detail','esc','dte','mx','labels','plans','renderCodeRows','updatePrice','issueCode','revokePlan','revokeCode','demo',renderSource+'return renderDetail;')(
 $, {querySelectorAll:()=>[]},detail,esc,dte,n=>'$'+n,labels,{kiostap_pro:['KiosTap Pro',499]},()=>'<div>Code records</div>',()=>{},()=>{},()=>{},()=>{},false
);
render({issue:true,codes:true,team:true});
const detailMarkup=$('#detail').innerHTML;
assert(detailMarkup.includes('Café &lt;script&gt;'));
assert(detailMarkup.includes('Luz &lt;script&gt;'));
assert(!detailMarkup.includes('Café <script>'),'Detail must escape tenant names');
assert(detailMarkup.includes('id="bc45-issue-details" open'));
assert(detailMarkup.includes('id="bc45-codes-details" open'));
assert(detailMarkup.includes('id="bc45-team-details" open'));
assert(detailMarkup.indexOf('PLAN ACTUAL')<detailMarkup.indexOf('Historial de códigos'),'License facts before history');
assert(detailMarkup.includes('id="issue-form"')&&detailMarkup.includes('id="stop-plan"'));
(async()=>{
 const source=js.slice(js.indexOf('async function issueCode(e){'),js.indexOf('async function refreshWithoutDetail(){'));
 let count=0,resolveApi;
 const apiResponse=new Promise(resolve=>{resolveApi=resolve});
 const api=async()=>{count++;return apiResponse};
 const submit={textContent:'Generar código único',disabled:false};
 const form={dataset:{},querySelector:()=>submit};
 const fields={'#issue-plan':{value:'kiostap_pro'},'#issue-extra':{value:'0'},'#issue-days':{value:'30'},'#issue-ref':{value:'PAGO-VERIFICADO'}};
 const fn=new Function('$','api','selected','detail','confirm','showMessage','deliverCode','refreshWithoutDetail','openBusiness',source+'return issueCode;')(
  id=>fields[id],api,'1',detail,()=>true,()=>{},()=>{},async()=>{},async()=>{}
 );
 const event={preventDefault(){},currentTarget:form};
 const first=fn(event),second=fn(event);
 assert.equal(count,1,'Two rapid clicks must never issue two codes');
 assert(submit.disabled);
 resolveApi({code:'TEST-CODE-NOT-REAL',id:'generated'});
 await Promise.all([first,second]);
 assert.equal(count,1);
 assert.equal(submit.disabled,false);
 assert.equal(form.dataset.sending,undefined);
 console.log('BUSINESS_CONTROL_V45_FILTERS_CODES_ROSTER_OK');
})().catch(e=>{console.error(e);process.exitCode=1});
