"""V43: owners without an active licensed module see onboarding, not empty operations."""
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]

def test_first_use_license_onboarding_and_licensed_regressions():
    js = (ROOT / "web" / "premium_online.js").read_text(encoding="utf-8")
    css = (ROOT / "web" / "kiostap_simple_v32.css").read_text(encoding="utf-8")
    html = (ROOT / "web" / "premium_online.html").read_text(encoding="utf-8")
    assert "function licenseOnboardingPage(){" in js
    assert "if(mod&&!mod.orders?.enabled&&!mod.flowpass?.enabled)return licenseOnboardingPage()" in js
    assert "id=\"module-redeem-form\"" in js
    assert "await loadModules();await loadNfcOrder().catch(()=>{});state.page='services';render();await refresh(false)" in js
    assert "KT-FP-" in js and "/activate-plan" in js
    assert 'src="/premium_online.js?' in html
    assert 'href="/kiostap_simple_v32.css?' in html
    assert ".kt43-onboard" in css and ".kt43-activation-row" in css
    assert "@media(max-width:590px)" in css
    if shutil.which("node") is None:
        return
    script = r"""
const fs=require('node:fs'),assert=require('node:assert/strict');
const js=fs.readFileSync('web/premium_online.js','utf8');
new Function(js);
const first=js.indexOf('function licenseOnboardingPage(){');
const middle=js.indexOf('/* V32 simple start:',first);
const simple=js.indexOf('function simpleHomePage(){',middle);
const services=js.indexOf('function servicesPage(){',simple);
const classic=js.indexOf('const mod=state.modules||{},flow=mod.flowpass',services);
assert(first>=0&&middle>first&&simple>middle&&services>simple&&classic>services);
const source="function nfcCardPanel(){return '';}function uiIcon(){return '';}function offlineCanTakeOrders(){return false;}"+js.slice(first,middle)+'\n'+js.slice(js.indexOf('function homeDraftOpen(){'),js.indexOf('function runCents('))+js.slice(simple,services)+'\n'+js.slice(services,classic)+"return 'classic';}\nreturn servicesPage();";
const build=new Function('SIMPLE_MODE','state','can','business','esc','allowedPages','canWatchOrders','mxn',source);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const test=(name,role,modules,simpleMode=true)=>build(simpleMode,{modules,bid:'business-new',orders:[],cart:[],simpleFilter:null},
 (...roles)=>roles.includes(role),()=>({name:'Café <script>injection</script>'}),esc,
 ()=>['services','dashboard','orders','cashier','finance','products','staff','settings'],
 ()=>!!modules?.orders?.enabled,n=>String(n));
const newAccount={orders:{enabled:false},flowpass:{enabled:false,status:'not_subscribed'}};
const owner=test('new owner','owner',newAccount);
assert(owner.includes('kt43-onboard'));
assert(owner.includes('¡Bienvenido a KiosTap!'));
assert(owner.includes('id="module-redeem-form"'));
assert(owner.includes('id="module-license-code"'));
assert(!owner.includes('Acciones rápidas'));
assert(!owner.includes('Por cobrar'));
assert(owner.includes('Café &lt;script&gt;injection&lt;/script&gt;'));
assert(!owner.includes('<script>injection</script>'));
const employee=test('new staff','cashier',newAccount);
assert(employee.includes('kt43-onboard'));
assert(!employee.includes('id="module-redeem-form"'));
assert(employee.includes('La activación corresponde al propietario'));
const expired=test('expired','owner',{orders:{enabled:false},flowpass:{enabled:false,status:'expired'},plan:{plan:'combo_pro_negocio',status:'expired'}});
assert(expired.includes('Tu negocio necesita renovar su acceso'));
assert(expired.includes('id="module-redeem-form"'));
for(const licensed of [
 {orders:{enabled:true},flowpass:{enabled:false}},
 {orders:{enabled:false},flowpass:{enabled:true}},
 {orders:{enabled:true},flowpass:{enabled:true}}
]){
 const view=test('licensed','owner',licensed);
 assert(!view.includes('kt43-onboard'));
 if(licensed.orders.enabled)assert(view.includes('Acciones rápidas'));
 else {assert(view.includes('kt44-flow-only'));assert(!view.includes('Acciones rápidas'));}
}
assert(!test('loading','owner',null).includes('kt43-onboard'));
assert.equal(test('legacy','owner',newAccount,false),'classic');
console.log('LICENSE_ONBOARDING_V43_8_SCENARIOS_OK');
"""
    proc = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
