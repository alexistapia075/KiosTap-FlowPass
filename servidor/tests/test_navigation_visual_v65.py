"""V65: back navigation, touch gesture, dark contrast, and public board tests.

The route checks run in an isolated temporary database, never production.
"""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/'web'


def test_v65_navigation_and_visual_contract():
    js=(WEB/'premium_online.js').read_text(encoding='utf-8')
    css=(WEB/'kiostap_operator_v65.css').read_text(encoding='utf-8')
    html=(WEB/'premium_online.html').read_text(encoding='utf-8')
    board=(WEB/'espera.html').read_text(encoding='utf-8')
    public_js=(WEB/'kiostap_public_board_v65.js').read_text(encoding='utf-8')
    public_css=(WEB/'kiostap_public_board_v65.css').read_text(encoding='utf-8')
    sound=(WEB/'visual_feedback_v4.js').read_text(encoding='utf-8')

    assert "async function operatorBack()" in js
    assert "function operatorHeaderNav()" in js
    assert "const pageTrail=[]" in js
    assert "await navigate(dest||'services',{fromBack:true})" in js
    assert "pageTrail.length=0" in js
    assert 'data-op="operator-back"' in js
    assert "if(op==='operator-back'&&SIMPLE_MODE)" in js
    assert "if(!allowedPages().includes(page))" in js
    assert 'document.addEventListener(' in js
    assert "'touchstart'" in js and "'touchend'" in js and "'touchcancel'" in js
    assert 'touch.clientX<32||touch.clientX>96' in js
    assert 'Math.abs(dx)<85' in js
    assert 'target.closest(' in js and '.kt-mobile-cart-portal-v25' in js
    assert "if(!start.open&&dx>0)setMenuOpen(true)" in js
    assert "else if(start.open&&dx<0)setMenuOpen(false)" in js
    assert "window.matchMedia('(min-width:1024px)').matches" in js
    assert 'data-op="show-menu"' in js
    assert 'Menú lateral' in js  # accessible fallback in Más
    assert 'body.kt-simple-v32[data-kt-theme="dark"]' in css
    assert '--kt65-elevated:#292e35' in css
    assert 'color-scheme:dark' in css
    assert '.service-switch button.selected' in css
    assert '.service-switch button:not(.selected)' in css
    assert '.kt56-range-group .kt56-range.is-active' in css
    assert '#app>.mobile-bottom' in css
    assert '.kt65-back-btn' in css
    assert 'display:none!important' in css  # hamburger removed from Simple
    assert 'class="mobile-bottom ' not in js
    assert "kt-sidebar-item-in" in (WEB/'mobile_menu_v1.css').read_text(encoding='utf-8')
    assert "dock?.classList.toggle" not in js

    assert 'body.kt-simple-v32' in css
    assert 'kiostap_operator_v65.css?v=65' in html
    assert 'premium_online.js?v=67.3-dark' in html
    assert 'data-ui-revision="67"' in html
    assert css.count('{')==css.count('}')

    assert 'kiostap_public_board_v65.css?v=65' in board
    assert 'kiostap_public_board_v65.js?v=66' in board
    assert 'kiostap_icons_v64.js?v=64' in board
    assert 'kt65-board-sound-slot' in board
    assert 'kt65-ready-list' in board and 'kt65-preparing-list' in board
    assert '✅' not in board and '👨‍🍳' not in board
    assert 'fetch(' in public_js and '/board' in public_js
    assert 'textContent=' in public_js
    assert 'target.replaceChildren(group)' in public_js
    assert 'setInterval(' in public_js
    assert 'data-kt-surface="queue-display"' in board
    assert 'prefers-color-scheme:dark' in public_css
    assert 'prefers-reduced-motion:reduce' in public_css
    assert public_css.count('{')==public_css.count('}')
    assert "if(surface==='queue-display')return document.querySelector('.kt65-board-sound-slot')" in sound
    assert 'window.KiosTapIcons?.svg?.(enabled?' in sound


SCENARIO=r'''
from fastapi.testclient import TestClient
from server import app
with TestClient(app) as client:
    for url,mime,term in [
        ('/kiostap_operator_v65.css','text/css','kt65-back-btn'),
        ('/kiostap_public_board_v65.css','text/css','kt65-board-grid'),
        ('/kiostap_public_board_v65.js','javascript','kt65-board-number'),
    ]:
        r=client.get(url)
        assert r.status_code==200,(url,r.status_code,r.text[:200])
        assert mime in r.headers.get('content-type','')
        assert term in r.text,(url,term)
    page=client.get('/simple')
    assert page.status_code==200
    assert 'kiostap_operator_v65.css?v=65' in page.text
    board=client.get('/espera/test-negocio')
    assert board.status_code==200
    assert 'kiostap_public_board_v65.js?v=66' in board.text
    assert 'kt65-ready-list' in board.text
    classic=client.get('/classic')
    assert classic.status_code==200
    health=client.get('/api/health')
    assert health.status_code==200
print('KT_V65_ROUTE_SMOKE_OK')
'''


def test_v65_isolated_routes():
    with tempfile.TemporaryDirectory(prefix='kt-v65-test-') as folder:
        env={**os.environ,'MESA_DATA_DIR':folder,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        env.pop('RENDER_SERVICE_ID',None)
        p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                         capture_output=True,text=True,timeout=90)
        assert p.returncode==0,p.stdout+'\n'+p.stderr
