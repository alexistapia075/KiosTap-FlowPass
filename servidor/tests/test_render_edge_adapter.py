"""Transport adapter security regression tests: isolated from commercial credentials."""
import os
from unittest.mock import patch
import sys
from types import ModuleType

# Import the edge adapter without booting the real application or touching its database.
_fake_server = ModuleType('server')
_fake_server.app = object()
with patch.dict(sys.modules, {'server': _fake_server}):
    from render_gateway import RenderEdgeAdapter, _is_render_edge


def test_edge_detection_requires_render_and_https():
    cases=[
        ({},False),
        ({"MESA_PRODUCTION":"1","RENDER_EXTERNAL_URL":"https://example.onrender.com"},False),
        ({"MESA_PRODUCTION":"0","RENDER_SERVICE_ID":"srv-test","RENDER_EXTERNAL_URL":"https://example.onrender.com"},False),
        ({"MESA_PRODUCTION":"1","RENDER_SERVICE_ID":"srv-test","RENDER_EXTERNAL_URL":"http://example.onrender.com"},False),
        ({"MESA_PRODUCTION":"1","RENDER_SERVICE_ID":"srv-test","RENDER_EXTERNAL_URL":"https://example.onrender.com"},True),
    ]
    for env,expected in cases:
        with patch.dict(os.environ,env,clear=True):
            assert _is_render_edge() is expected


def test_scope_scheme_is_not_driven_by_spoofed_headers():
    import asyncio
    seen=[]
    async def downstream(scope,receive,send):
        seen.append(scope.copy())
    adapter=RenderEdgeAdapter(downstream)
    scope={"type":"http","scheme":"http","headers":[(b"x-forwarded-proto",b"http"),(b"x-forwarded-for",b"1.2.3.4")]}
    with patch.dict(os.environ,{"MESA_PRODUCTION":"1","RENDER_SERVICE_ID":"srv-test","RENDER_EXTERNAL_URL":"https://example.onrender.com"},clear=True):
        asyncio.run(adapter(scope,None,None))
    assert seen[0]["scheme"]=="https"
    assert seen[0]["headers"]==scope["headers"]
    assert scope["scheme"]=="http"


def test_local_mode_preserves_http_and_websocket():
    import asyncio
    seen=[]
    async def downstream(scope,receive,send):
        seen.append(scope["scheme"])
    adapter=RenderEdgeAdapter(downstream)
    with patch.dict(os.environ,{},clear=True):
        asyncio.run(adapter({"type":"http","scheme":"http"},None,None))
        asyncio.run(adapter({"type":"websocket","scheme":"ws"},None,None))
    assert seen==["http","ws"]
