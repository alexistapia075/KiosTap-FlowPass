"""Smoke test for the shared optical UI assets and their public routes."""
from pathlib import Path
from fastapi.testclient import TestClient
from server import app

ROOT=Path(__file__).resolve().parents[1]

def test_prismatic_assets_and_integration():
    c=TestClient(app)
    for endpoint,needle in [('/prismatic_ui_v24.css','liquid-lens'),('/prismatic_ui_v24.js','kt_prismatic_quality_v24')]:
        r=c.get(endpoint)
        assert r.status_code==200, endpoint
        assert needle in r.text
    for url in ['/','/cloud']:
        r=c.get(url)
        assert r.status_code==200
        assert 'prismatic_ui_v24.css' in r.text
        assert 'prismatic_ui_v24.js' in r.text
    web=ROOT/'web'
    # El panel usa el motor compartido; la página pública de turnos se
    # aisló intencionalmente después de corregir conflictos de CSS en iPhone.
    for name in ['flowpass_panel.html','flowpass_reservar.html']:
        content=(web/name).read_text(encoding='utf-8')
        assert 'prismatic_ui_v24.css' in content,name
        assert 'prismatic_ui_v24.js' in content,name
    public=(web/'flowpass_cliente.html').read_text(encoding='utf-8')
    assert 'name="viewport"' in public
    assert 'width=device-width' in public
    assert '.field input,.field select' in public
    assert 'prismatic_ui_v24.css' not in public  # prevenir regresión visual
    assert "'/join'" in public  # conservar solicitud real de turnos
