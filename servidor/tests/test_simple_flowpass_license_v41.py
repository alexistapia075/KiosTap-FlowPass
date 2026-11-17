"""Regression: FlowPass remains separate, without a redundant KiosTap launch button."""
import shutil
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/"web"

def test_simple_workspace_license_and_separate_flowpass():
    js=(WEB/"premium_online.js").read_text(encoding="utf-8")
    html=(WEB/"premium_online.html").read_text(encoding="utf-8")
    css=(WEB/"kiostap_simple_v32.css").read_text(encoding="utf-8")
    home=js[js.index("function simpleHomePage(){"):js.index("function servicesPage(){")]
    assert "Entrar a KiosTap" not in home
    assert "kt41-app-card" not in home
    assert "kt44-flow-link" in home
    assert "kt44-flow-addon" in home
    assert "function flowPassOnlyHomePage(){" in js
    assert "function licenseSettingsSection(){" in js
    assert 'id="module-redeem-form"' in js
    assert "KT-FP-" in js and "/activate-plan" in js
    assert "kt41-flow-side-link" in js
    assert "const simpleLicenseOpen=" in js
    assert "panel.open=true" in js
    assert "if(state.page!=='settings')" in js
    assert "/premium_online.js?v=20261116-navigation-v44" in html
    assert "/kiostap_simple_v32.css?v=44" in html
    assert ".kt44-flow-link" in css and ".kt44-flow-only" in css and ".kt44-settings-license" in css
    if not shutil.which("node"):
        return
    script = r"""
const fs=require('node:fs'),assert=require('node:assert/strict');
const js=fs.readFileSync('web/premium_online.js','utf8');new Function(js);
const h=js.indexOf('function licenseSettingsSection(){');
const a=js.indexOf('function simpleHomePage(){');
const b=js.indexOf('function servicesPage(){',a);
assert(h>=0&&a>h&&b>a);
const helpers=js.slice(h,a);
const home=js.slice(a,b);
const build=new Function('state','can','allowedPages','canWatchOrders','business','esc','mxn',helpers+home+'return simpleHomePage();');
function page(role,orders,flow){
 const state={modules:{flowpass:{enabled:flow},orders:{enabled:orders},plan:{name:'Plan de prueba'}},orders:[],bid:'empresa-1',simpleFilter:null};
 const can=(...roles)=>roles.includes(role);
 const allowedPages=()=>['services','dashboard','orders','cashier','products','settings'];
 return build(state,can,allowedPages,()=>orders,()=>({name:'Empresa Prueba'}),s=>String(s),n=>String(n));
}
const kiosk=page('owner',true,false);
assert(kiosk.includes('Acciones rápidas'));
assert(!kiosk.includes('Entrar a KiosTap'));
assert(!kiosk.includes('kt41-app-card'));
assert(!kiosk.includes('id="module-redeem-form"'));
assert(kiosk.includes('data-op="license-open"'));
const both=page('owner',true,true);
assert(both.includes('kt44-flow-link'));
assert(both.includes('href="/flowpass-panel?business=empresa-1"'));
assert(both.includes('Acciones rápidas'));
assert(!both.includes('id="module-redeem-form"'));
const only=page('owner',false,true);
assert(only.includes('kt44-flow-only'));
assert(!only.includes('Acciones rápidas'));
assert(!only.includes('Nuevo pedido'));
assert(only.includes('data-page="settings"'));
const staff=page('cashier',false,true);
assert(staff.includes('kt44-flow-only'));
assert(!staff.includes('id="module-redeem-form"'));
assert(!staff.includes('data-page="settings"'));
const settings=new Function('state','can','business','esc',helpers+'return licenseSettingsSection();');
const ownerSettings=settings({modules:{plan:{name:'Negocio'}},bid:'empresa-1'},(...r)=>r.includes('owner'),()=>({name:'Empresa Prueba'}),s=>String(s));
assert(ownerSettings.includes('id="module-redeem-form"'));
assert(ownerSettings.includes('id="kt-license-section"'));
const staffSettings=settings({modules:{},bid:'empresa-1'},(...r)=>r.includes('cashier'),()=>({name:'Empresa Prueba'}),s=>String(s));
assert.equal(staffSettings,'');
console.log('SIMPLE_FLOWPASS_V44_NAV_AND_SETTINGS_OK');
"""
    proc=subprocess.run(["node","-e",script],cwd=ROOT,capture_output=True,text=True,timeout=30)
    assert proc.returncode==0,proc.stdout+"\n"+proc.stderr
