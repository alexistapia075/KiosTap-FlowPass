"""Static and route checks for the V3 progressive UI layer."""
from pathlib import Path
from fastapi.testclient import TestClient
from server import app
WEB=Path(__file__).resolve().parents[1]/'web'
PAGES=['premium_online','index','pedido','flowpass_cliente','flowpass_reservar','flowpass_panel',
       'espera','business_control','cloud','commercial_console','inventario','planes','platform','platform_plans']

def test_v3_routes():
    with TestClient(app) as client:
        for path,mime,token in [('/visual_experience_v3.css','text/css','.kt-glass'),
                                ('/visual_experience_v3.js','javascript','MutationObserver')]:
            r=client.get(path)
            assert r.status_code==200
            assert mime in r.headers.get('content-type','')
            assert token in r.text

def test_v3_linked_on_all_surfaces():
    for page in PAGES:
        html=(WEB/(page+'.html')).read_text(encoding='utf-8')
        assert 'visual_experience_v1.css?v=1' in html
        assert 'visual_experience_v3.css?v=3' in html
        assert 'visual_experience_v1.js?v=1' in html
        assert 'visual_experience_v3.js?v=3' in html
        assert html.index('visual_experience_v1.css?v=1')<html.index('visual_experience_v3.css?v=3')
        assert html.index('visual_experience_v1.js?v=1')<html.index('visual_experience_v3.js?v=3')

def test_v3_motion_keyboard_and_states():
    css=(WEB/'visual_experience_v3.css').read_text(encoding='utf-8')
    js=(WEB/'visual_experience_v3.js').read_text(encoding='utf-8')
    for x in ['prefers-reduced-motion:reduce',':focus-visible',':disabled','aria-busy','pointer:fine']:
        assert x in css
    for x in ['cancel','danger','neutral','MutationObserver','requestAnimationFrame']:
        assert x in js
    assert 'fetch(' not in js and 'localStorage' not in js
