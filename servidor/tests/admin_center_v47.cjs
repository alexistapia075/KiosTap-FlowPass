/* KiosTap V47: one administrative navigation, actionable homepage, no permission changes. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.join(__dirname,'..','web');
const read=x=>fs.readFileSync(path.join(root,x),'utf8');
const paths=['business_control.html','commercial_console.html','platform_plans.html'];
const [control,consoleHtml,plans]=paths.map(read);
const css=read('admin_center_v47.css');
const ids=['home','companies','finances','licenses','team','plans','alerts','activity'];
const labels=['Inicio','Negocios','Cobros','Licencias','Personal','Planes','Alertas','Historial'];
const nav=(s,p)=>{
 const start=p==='control'?s.indexOf('<nav id="nav" class="nav kt47-nav"'):p==='console'?s.indexOf('<nav class="side-nav kt47-nav"'):s.indexOf('<div class="nav-links kt47-nav"');
 assert(start>=0,p+': unified nav missing');
 const end=s.indexOf(p==='plans'?'<div class="note">':'</nav>',start);
 assert(end>start,p+': nav closing not found');
 return s.slice(start,end);
};
for(const [page,source] of [['control',control],['console',consoleHtml],['plans',plans]]){
 const n=nav(source,page);
 assert.equal((n.match(/kt47-nav-caption/g)||[]).length,3,page+': wrong group count');
 for(let i=0;i<labels.length;i++)assert(n.includes('>'+labels[i]+'</span>'),page+': missing '+labels[i]);
 for(const section of ['home','companies','finances','team','alerts','activity']){
  assert(n.includes('data-page="'+section+'"')||n.includes('/platform/control#'+section),page+': broken deep link '+section);
 }
 assert(n.includes('/platform/licenses')||n.includes('data-page="licenses"'),page+': no licenses navigation');
 assert(n.includes('/platform/plans')||n.includes('data-page="plans"'),page+': no plans navigation');
 assert(source.includes('admin_center_v47.css?v=50'),page+': missing stylesheet');
 const inline=source.match(/<script>([\s\S]*?)<\/script>/);
 assert(inline,page+': script missing');
 new Function(inline[1]);
}
assert(consoleHtml.includes('id="plans-link"'),'License catalog shortcut must remain for preview');
assert(consoleHtml.includes('id="classic-link"'),'License pilot shortcut must remain for preview');
assert(consoleHtml.includes('id="new-business"')&&consoleHtml.includes('id="module-redeem-form"')===false,'Registration & commercial license controls remain separate');
assert(consoleHtml.includes("new URLSearchParams(location.search).get('new')==='1'"),'Register business deeplink must open the modal');
assert(consoleHtml.includes('id="issue-form"'),'Commercial issue form must remain');
assert(plans.includes('id="form"'),'Plan editing form must remain');
assert(control.includes("if(!(next in pages))return"),'Deep link must validate destination');
assert(control.includes("history.replaceState(null,'','#'+next)"),'Navigation should expose stable deep-link URL');
assert(control.includes("quickCompany=e.target.closest('[data-open-company]')"),'Priority cards must open a business');
assert(css.includes('.kt47-overview')&&css.includes('.kt47-quick-action')&&css.includes('.kt47-navlink'),'Unified styles missing');
const script=control.match(/<script>([\s\S]*?)<\/script>/)[1];
const homeCode=script.slice(script.indexOf('function renderHome(){'),script.indexOf('function companyItem('));
const build=new Function('summary','companies','overviewState','header','money','day','esc','statusText',homeCode+'return renderHome();');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const companies=[
 {id:'A',name:'El Café <script>alert(1)</script>',status:'expiring',paid_until:'2026-11-24T00:00:00Z',pending_codes:0},
 {id:'B',name:'Empresa sin licencia',status:'unlicensed',paid_until:null,pending_codes:1},
 {id:'C',name:'Negocio activo',status:'active',paid_until:'2026-12-26T00:00:00Z',pending_codes:0}
];
const home=build(
 {business_count:3,received_month_cents:85000,received_total_cents:225000},
 companies,
 {counts:{active:1,expiring:1,unlicensed:1,expired:0,revoked:0,suspended:0},active_monthly_reference_mxn:1249,team_totals:{active_accounts:6}},
 (title,sub)=>'<h1>'+esc(title)+'</h1><p>'+esc(sub)+'</p>',
 c=>'$'+(Number(c||0)/100).toFixed(2),
 s=>s?.slice(0,10)||'—',
 esc,
 s=>({active:'Activa',expiring:'Por vencer',unlicensed:'Sin licencia'})[s]||s
);
assert(home.includes('Centro de administración'),'Wrong home heading');
assert(home.includes('id="home-alert-count"'),'Alert binding deleted');
assert(home.includes('data-open-company="A"'),'Priority business action missing');
assert(home.includes('data-open-company="B"'),'Unlicensed business missing');
assert(!home.includes('data-open-company="C"'),'Current business should not be urgent');
assert(home.includes('El Café &lt;script&gt;alert(1)&lt;/script&gt;'),'Tenant name not escaped');
assert(!home.includes('El Café <script>'),'Potential injected HTML');
assert(home.includes('$850.00'),'Actual receipts should be in pesos');
assert(home.includes('$1249.00'),'Reference price should not be treated as actual received payment');
assert(home.includes('registrados · mes')&&!home.includes('Ingresos de los restaurantes'),'Finance labels inconsistent');
assert(home.includes('data-go="team"')&&home.includes('data-go="finances"'),'Native shortcuts broken');
assert(home.includes('href="#licenses"')&&home.includes('href="#plans"'),'Unified shortcuts broken');
assert(home.includes('href="#licenses" data-new-business="1"'),'New company shortcut not wired');
console.log('ADMIN_CENTER_V47_NAV_DEEPLINKS_HOME_PERMISSIONS_OK');
