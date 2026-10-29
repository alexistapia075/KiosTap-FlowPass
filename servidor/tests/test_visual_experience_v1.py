"""UI asset and route smoke tests. These do not replace Safari/iPhone visual QA."""
from pathlib import Path
from fastapi.testclient import TestClient
from server import app

WEB=Path(__file__).resolve().parents[1]/'web'


def test_visual_assets_and_routes():
    client=TestClient(app)
    for path,mime,fragment in [
        ('/visual_experience_v1.css','text/css','prefers-reduced-motion'),
        ('/visual_experience_v1.js','javascript','syncCart'),
        ('/','text/html','data-kt-surface="operator"'),
        ('/pedido/negocio-prueba','text/html','data-kt-surface="customer-order"'),
        ('/inventario','text/html','visual_experience_v1.css'),
        ('/platform','text/html','visual_experience_v1.css'),
    ]:
        r=client.get(path)
        assert r.status_code==200, (path,r.status_code,r.text[:200])
        assert mime in r.headers.get('content-type',''), path
        assert fragment in r.text, path


def test_all_adapted_pages_load_shared_visual_assets():
    names=['premium_online','index','pedido','flowpass_cliente','flowpass_reservar',
           'flowpass_panel','espera','business_control','cloud','commercial_console',
           'inventario','planes','platform','platform_plans']
    for name in names:
        html=(WEB/(name+'.html')).read_text(encoding='utf-8')
        assert '/visual_experience_v1.css?v=1' in html,name
        assert '/visual_experience_v1.js?v=1' in html,name
        assert 'data-kt-surface=' in html,name


def test_client_progress_and_accessibility():
    html=(WEB/'pedido.html').read_text(encoding='utf-8')
    for fragment in ['kt-order-steps','aria-current="step"',
                     'role="status" aria-live="polite"','status===\'cancelled\'']:
        assert fragment in html
    css=(WEB/'visual_experience_v1.css').read_text()
    assert '@media(prefers-reduced-motion:reduce)' in css
    assert 'focus-visible' in css
    assert '.kt-mobile-cart' in css
