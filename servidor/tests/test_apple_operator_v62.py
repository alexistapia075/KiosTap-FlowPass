"""KiosTap V62 Apple-inspired operator UI: presentation-only regression.

Runs against isolated data, never the production Render database.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/'web'


def test_apple_operator_files_and_role_safety():
    source=(WEB/'premium_online.js').read_text(encoding='utf-8')
    template=(WEB/'premium_online.html').read_text(encoding='utf-8')
    css=(WEB/'kiostap_apple_operator_v62.css').read_text(encoding='utf-8')

    assert 'kiostap_apple_operator_v62.css?v=62' in template
    assert 'premium_online.js?v=123-inicio&amp;live=124' in template
    assert 'body.kt-simple-v32' in css
    assert 'kiostap_apple_operator_v63.css?v=63' in template
    assert "Interfaz V67" in source
    assert 'kt62-home' in css and 'kt62-quick' in css
    assert '#app>.mobile-bottom' in css  # the dock is a sibling of .app
    assert 'env(safe-area-inset-bottom)' in css
    assert 'prefers-reduced-motion' in css
    assert 'data-kt-theme="dark"' in css
    assert 'backdrop-filter:none!important' in css

    start=source.index('function simpleHomePage(){')
    end=source.index('function servicesPage()',start)
    home=source[start:end]
    layout=home[home.index("return '<section class=\"kt32-home"):]
    assert layout.index('activeList+') < layout.index('class="kt62-quick"') < layout.index('offlineSetup+')
    assert 'protectedOrders?homeBoard(state.orders' in home
    assert 'if(!enabled&&state.modules?.flowpass?.enabled)return flowPassOnlyHomePage()' in home
    assert 'kt57-offline-prep' not in home
    assert 'dashboardHero()' not in home
    assert 'financeTrendChart' not in home
    board=source[source.index('function homeBoard('):source.index('function runCents(')]
    assert 'state.simpleFilter' in board and 'homeStage(o)===filter' in board
    assert "can('kitchen')||homeStage(o)!=='unpaid'" in board
    assert 'new Set(allowedPages())' in home
    assert "can('kitchen')" in board and "can('owner','cashier','platform')" in home

    nav=source[source.index('function nav(){'):source.index('function moduleCheckboxes')]
    assert "can('kitchen')?['services','kitchen','messages']" in nav
    assert "can('waiter')?['services','orders','history','messages']" in nav
    assert "can('cashier')?['services','cashier','history','messages']" in nav
    assert "['services','orders','kitchen','cashier','finance','nfc','messages']" in nav
    assert 'priority.filter(k=>granted.has(k))' in nav
    assert "k==='services'||staffModuleChoices.includes(k)" not in nav

    # Important: changes to the operator home must not alter server-side access
    # controls, QR order payloads, cash ledger, or offline IndexedDB storage.
    assert "if(!allowedPages().includes(page))" in source
    assert "const offlineStore=" in source
    assert "async function prepareOfflineDevice" in source
    assert "async function reconcilePending" in source
    assert "async function checkout" in source
    assert "function readOperatorTheme" in source
    assert "function readableOperatorAccent" in source
    assert "function simpleAppearanceSettings" in source
    assert "data-op=\"set-effects\"" in source
    assert "kt_prismatic_quality_operator_v62" in source
    visual=(WEB/'prismatic_ui_v24.js').read_text(encoding='utf-8')
    assert 'fastOperator' in visual
    assert "document.querySelector('#kt-glass-prefs')?.remove()" in visual

    assert "function operatorMoreSheet" in source
    assert 'data-op="operator-more"' in source
    assert "if(state.modal==='operator-more')closeModal()" in source
    assert "data-op=\"set-theme\"" in source
    assert "kt62-operator-accent" in source


SCENARIO=r'''
from fastapi.testclient import TestClient
from server import app
with TestClient(app) as client:
    css=client.get('/kiostap_apple_operator_v62.css')
    assert css.status_code==200,css.text[:400]
    assert css.headers['content-type'].startswith('text/css')
    assert 'kt62-home' in css.text
    page=client.get('/simple')
    assert page.status_code==200
    assert '/kiostap_apple_operator_v62.css?v=62' in page.text
    assert 'premium_online.js?v=123-inicio&amp;live=124' in page.text
    classic=client.get('/classic')
    assert classic.status_code==200
print('KIOSTAP_V62_SHELL_OK')
'''

def test_v62_routes_with_temporary_database():
    with tempfile.TemporaryDirectory(prefix='kt-v62-ui-') as directory:
        env={**os.environ,'MESA_DATA_DIR':directory,
             'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
        result=subprocess.run(
            [sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
            capture_output=True,text=True,timeout=80
        )
        assert result.returncode==0,result.stdout+'\n'+result.stderr


def test_v63_cross_screen_parity_smoke():
    """The isolated release build also checks the new cross-screen fixes."""
    import subprocess
    import sys
    import os
    import tempfile
    with tempfile.TemporaryDirectory(prefix="kt-v63-suite-") as workdir:
        env={**os.environ, "MESA_DATA_DIR":workdir,
             "MESA_PRODUCTION":"0", "MESA_ENABLE_DAILY_BACKUPS":"0"}
        env.pop("RENDER_SERVICE_ID",None)
        result=subprocess.run(
            [sys.executable,"-m","pytest","-q","tests/test_apple_operator_v63.py","tests/test_ui_icons_v64.py","tests/test_navigation_visual_v65.py"],
            cwd=ROOT,env=env,capture_output=True,text=True,timeout=95)
        assert result.returncode==0,result.stdout+"\n"+result.stderr
