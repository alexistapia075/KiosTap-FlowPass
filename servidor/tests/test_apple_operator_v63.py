"""V63 iPhone visual parity regression without touching production data.

These checks are intentionally about asset routing, cascade boundaries, and
operator layout. They never create orders or share production credentials.
"""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/'web'


def test_consistent_operator_and_tables_css_contract():
    operator=(WEB/'kiostap_apple_operator_v63.css').read_text(encoding='utf-8')
    tables=(WEB/'kiostap_apple_tables_v63.css').read_text(encoding='utf-8')
    inventory=(WEB/'kiostap_apple_inventory_v63.css').read_text(encoding='utf-8')
    inventory_html=(WEB/'inventario.html').read_text(encoding='utf-8')
    html=(WEB/'premium_online.html').read_text(encoding='utf-8')
    mesas=(WEB/'mesas.html').read_text(encoding='utf-8')
    js=(WEB/'premium_online.js').read_text(encoding='utf-8')
    assert '/kiostap_apple_operator_v62.css?v=62' in html
    assert '/kiostap_apple_operator_v63.css?v=63' in html
    assert html.index('/kiostap_apple_operator_v62.css?v=62') < html.index('/kiostap_apple_operator_v63.css?v=63')
    assert '/premium_online.js?v=63-apple-consistency' in html
    assert 'kiostap_apple_tables_v63.css?v=63' in mesas
    assert 'href="/simple"' in mesas
    assert 'kt63-qr-help' in mesas
    assert 'name="qr-mode"' not in mesas  # the original id handles the QR option
    assert 'id="qr-mode"' in mesas and 'id="save-qr-mode"' in mesas
    assert 'id="new-table"' in mesas and 'id="tables"' in mesas
    assert 'viewport-fit=cover' in mesas
    assert 'kiostap_apple_inventory_v63.css?v=63' in inventory_html
    assert 'href="/simple"' in inventory_html
    assert 'body[data-kt-surface="operator"]>main .card' in inventory
    assert 'overflow-wrap:anywhere' in inventory
    assert 'Interfaz V63' in js
    assert 'async function checkout' in js
    assert 'async function prepareOfflineDevice' in js
    assert 'async function reconcilePending' in js
    assert "if(op==='availability')" in js
    assert "function operatorMoreSheet()" in js
    assert 'style="--kt-dock-items:' in js
    for token in (
        '#page-content>.page-head',
        '#page-content .kt-v23-product-card',
        '#page-content .access-row-content',
        '#page-content .kt62-theme-options>button[aria-pressed="true"]',
        '#page-content .kt56-range-group .kt56-range',
        '#page-content .kt62-flow-secondary .kt44-flow-brand strong',
        '.kt-integrated-shell .topbar',
        '.kt-mobile-cart-portal-v25 .quick-order-bar',
        'bottom:calc(91px + env(safe-area-inset-bottom))',
        '#app>.mobile-bottom',
        'prefers-reduced-motion'
    ):
        assert token in operator, token
    assert 'position:relative!important;top:auto!important;' in operator
    assert 'overflow-wrap:anywhere' in operator
    assert 'grid-template-columns:44px minmax(0,1fr)' in operator
    assert 'color:#fff!important;-webkit-text-fill-color:#fff!important' in operator
    assert 'min-height:44px!important' in operator
    assert 'body .workspace #qr-mode' in tables
    assert 'body .workspace .tile' in tables
    assert 'body .workspace .actions' in tables
    assert "fetch('/api" not in tables
    assert operator.count('{') == operator.count('}')
    assert tables.count('{') == tables.count('}')
    assert inventory.count('{') == inventory.count('}')


SCENARIO=r"""
from fastapi.testclient import TestClient
from server import app
with TestClient(app) as c:
    for url,token in [
        ('/kiostap_apple_operator_v63.css','--kt63-bg'),
        ('/kiostap_apple_tables_v63.css','kt-tables-bg'),
        ('/kiostap_apple_inventory_v63.css','color-scheme:light')
    ]:
        resp=c.get(url)
        assert resp.status_code==200,(url,resp.status_code,resp.text[:250])
        assert 'text/css' in resp.headers['content-type'],resp.headers
        assert token in resp.text,(url,token)
    simple=c.get('/simple')
    assert simple.status_code==200
    assert 'kiostap_apple_operator_v63.css?v=63' in simple.text
    table=c.get('/mesas')
    assert table.status_code==200,table.text[:300]
    assert 'kiostap_apple_tables_v63.css?v=63' in table.text
    stock=c.get('/inventario')
    assert stock.status_code==200,stock.text[:300]
    assert 'kiostap_apple_inventory_v63.css?v=63' in stock.text
    classic=c.get('/classic')
    assert classic.status_code==200
    assert 'body.kt-simple-v32' in c.get('/kiostap_apple_operator_v63.css').text
    health=c.get('/api/health')
    assert health.status_code==200
print('V63_OPERATOR_AND_TABLES_ROUTES_OK')
"""


def test_isolated_v63_http_routes():
    with tempfile.TemporaryDirectory(prefix='kt-v63-') as data:
        env={**os.environ,'MESA_DATA_DIR':data,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        env.pop('RENDER_SERVICE_ID',None)
        run=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                           capture_output=True,text=True,timeout=90)
        assert run.returncode==0,run.stdout+'\n'+run.stderr
