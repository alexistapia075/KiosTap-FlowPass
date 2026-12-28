"""V64 shared SVG icon system: load order, accessibility, operator route."""
from __future__ import annotations
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/'web'

def test_v64_inline_svg_contract():
    icons=(WEB/'kiostap_icons_v64.js').read_text(encoding='utf-8')
    css=(WEB/'kiostap_icons_v64.css').read_text(encoding='utf-8')
    html=(WEB/'premium_online.html').read_text(encoding='utf-8')
    js=(WEB/'premium_online.js').read_text(encoding='utf-8')
    sound=(WEB/'visual_feedback_v4.js').read_text(encoding='utf-8')
    js_url='/kiostap_icons_v64.js?v=64'
    main_url='/premium_online.js?v=123-inicio&amp;live=124'
    sound_url='/visual_feedback_v4.js?v=65-board'
    assert html.index(js_url)<html.index(main_url)<html.index(sound_url)
    assert html.index('/kiostap_apple_operator_v63.css?v=63')<html.index('/kiostap_icons_v64.css?v=64')
    assert 'data-ui-revision="68"' in html
    for name in ('settings','volume-2','volume-x','home','plus','chef-hat',
                 'credit-card','shopping-cart','users','store','utensils',
                 'calendar-days','moon','sun','search','camera','lock-keyhole',
                 'package','clipboard-list','bell-ring','arrow-up-right'):
        assert name in icons,name
    assert 'root.KiosTapIcons=Object.freeze' in icons
    assert 'aria-hidden="true"' in icons
    assert 'stroke-width="1.85"' in icons
    assert 'fill="none"' in icons
    assert 'window.KiosTapIcons?.svg' in js
    assert 'function simpleIcon(kind)' in js
    assert 'title="Ajustes rápidos">' in js and 'uiIcon("settings")' in js
    assert "uiIcon('shopping-cart',18)" in js
    assert "uiIcon('sun',19)" in js and "uiIcon('moon',19)" in js
    assert 'window.KiosTapIcons?.svg?.(enabled?' in sound
    assert '🔊' not in sound and '🔇' not in sound
    assert 'kt-v4-sound-toggle' in css and '.kt33-settings>summary' in css
    assert 'min-width:44px!important' in css and ':focus-visible' in css
    assert 'prefers-reduced-motion:reduce' in css
    assert css.count('{')==css.count('}')
    assert 'data-op="checkout"' in js and 'data-op="cart-toggle"' in js
    assert "b.addEventListener('click'" in sound
    assert 'b.setAttribute(' in sound

SCENARIO=r'''
from fastapi.testclient import TestClient
from server import app
with TestClient(app) as client:
    for url,needle,mime in (
      ('/kiostap_icons_v64.js','KiosTapIcons','javascript'),
      ('/kiostap_icons_v64.css','kt-ui-icon','text/css'),
    ):
        response=client.get(url)
        assert response.status_code==200,(url,response.status_code)
        assert mime in response.headers['content-type']
        assert needle in response.text
    page=client.get('/simple')
    assert page.status_code==200
    assert '/kiostap_icons_v64.js?v=64' in page.text
    assert '/kiostap_icons_v64.css?v=64' in page.text
    assert '/premium_online.js?v=123-inicio&amp;live=124' in page.text
    assert '/visual_feedback_v4.js?v=65-board' in page.text
print('KIOSTAP_V64_ICONS_LOADED')
'''

def test_v64_icon_routes():
    with tempfile.TemporaryDirectory(prefix='kt-v64-icons-') as directory:
        env={**os.environ,'MESA_DATA_DIR':directory,
             'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
        env.pop('RENDER_SERVICE_ID',None)
        result=subprocess.run([sys.executable,'-c',SCENARIO],
            cwd=ROOT,env=env,capture_output=True,text=True,timeout=90)
        assert result.returncode==0,result.stdout+'\n'+result.stderr
