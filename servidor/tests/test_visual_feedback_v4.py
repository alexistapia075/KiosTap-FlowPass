"""V4 UI regression checks; Safari sound playback still requires real-device testing."""
from pathlib import Path
from fastapi.testclient import TestClient
from server import app

WEB=Path(__file__).resolve().parents[1]/'web'


def test_v4_static_assets_and_routes():
    client=TestClient(app)
    for route,media,marker in [
        ('/visual_feedback_v4.css','text/css','business-select.kt-glass'),
        ('/visual_feedback_v4.js','javascript','KiosTapSound'),
        ('/','text/html','visual_feedback_v4.css?v=4'),
        ('/pedido/negocio-prueba','text/html','visual_feedback_v4.js?v=4'),
    ]:
        result=client.get(route)
        assert result.status_code==200,route
        assert media in result.headers.get('content-type',''),route
        assert marker in result.text,route


def test_v4_is_used_on_all_fourteen_visual_pages():
    pages=[p for p in WEB.glob('*.html') if 'visual_experience_v3.css?v=3' in p.read_text(encoding='utf-8')]
    assert len(pages)==14
    for p in pages:
        text=p.read_text(encoding='utf-8')
        assert 'visual_feedback_v4.css?v=4' in text,p
        assert 'visual_feedback_v4.js?v=4' in text,p


def test_v4_audio_events_only_after_confirmation_and_no_payment_logic_change():
    operator=(WEB/'premium_online.js').read_text(encoding='utf-8')
    customer=(WEB/'pedido.html').read_text(encoding='utf-8')
    finance=(WEB/'flowpass_panel.html').read_text(encoding='utf-8')
    assert "window.KiosTapSound?.emit(to==='paid'?'charge'" in operator
    assert "window.KiosTapSound?.emit('order',d.order.id" in customer
    assert "if(id==='fp-fin-charge')window.KiosTapSound?.emit('charge',out.sale?.id)" in finance
    assert "localStorage.getItem(KEY)!=='off'" in (WEB/'visual_feedback_v4.js').read_text(encoding='utf-8')
