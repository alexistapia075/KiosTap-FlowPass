"""Regression: Simple keeps FlowPass as its own app and business licenses visible."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"

def test_flowpass_cards_and_licensed_activation_in_simple():
    js = (WEB / "premium_online.js").read_text(encoding="utf-8")
    html = (WEB / "premium_online.html").read_text(encoding="utf-8")
    css = (WEB / "kiostap_simple_v32.css").read_text(encoding="utf-8")
    home = js[js.index("function simpleHomePage(){"):js.index("function servicesPage(){")]
    assert "kt41-app-card kt41-app-flow" in home
    assert "kt41-app-card kt41-app-kios" in home
    assert "id=\"module-redeem-form\"" in home
    assert "KT-PLAN-… o KT-FP-…" in home
    assert "KT-FP-" in js and "/activate-plan" in js
    assert "const licenses=owner?" in home
    assert "kt41-flow-side-link" in js
    assert "action('Turnos FlowPass'" not in home
    assert home.index("const apps=") < home.index("const labels=")
    assert "/premium_online.js?v=20261116-onboarding-v43" in html
    assert "/kiostap_simple_v32.css?v=43" in html
    assert ".kt41-license-entry" in css and ".kt41-app-grid" in css
    assert "const simpleLicenseOpen=" in js
    assert "panel.open=true" in js
    assert "<details class=\"kt41-license\"" in home
    assert home.index("const apps=") < home.index("const licenses=")
    assert "'+apps+licenses+" not in home
    assert "<details class=\"kt41-license\"" in home
    assert ".kt42-license-summary" in css
    if not shutil.which("node"):
        return
    check = r"""
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=process.cwd(),js=fs.readFileSync(path.join(root,'web/premium_online.js'),'utf8');
new Function(js);
const a=js.indexOf('function simpleHomePage(){'),b=js.indexOf('function servicesPage(){',a);
const body=js.slice(a,b);
const build=new Function('state','can','allowedPages','canWatchOrders','business','esc','mxn',body+'return simpleHomePage();');
function page(role,flow,orders){
 const state={modules:{flowpass:{enabled:flow},orders:{enabled:orders},plan:{name:'Plan de prueba'}},orders:[],bid:'empresa-1',simpleFilter:null};
 const can=(...roles)=>roles.includes(role);
 const allowedPages=()=>['services','dashboard','orders','cashier','products','settings'];
 return build(state,can,allowedPages,()=>orders,()=>({name:'Empresa Prueba'}),s=>String(s),n=>'$'+n/100);
}
for(const [role,flow,orders] of [['owner',false,true],['owner',true,true],['cashier',true,false],['cashier',false,false]]){
 const out=page(role,flow,orders);
 assert.equal((out.match(/id="module-redeem-form"/g)||[]).length,role==='owner'?1:0);
 assert.equal((out.match(/kt41-app-card/g)||[]).length,2);
 assert(out.includes('>FlowPass</h3>')&&out.includes('>KiosTap</h3>'));
 if(role==='owner'&&!flow)assert(out.includes('data-op="license-open"'));
 if(role==='owner'&&flow)assert(out.includes('href="/flowpass-panel?business=empresa-1"'));
 if(role==='cashier')assert(!out.includes('id="module-license-code"'));
}
console.log('SIMPLE_FLOWPASS_LICENSE_V41_OK');
"""
    proc = subprocess.run(
        ["node", "-e", check], cwd=ROOT, capture_output=True, text=True, timeout=30
    )
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
