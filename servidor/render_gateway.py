"""Render edge adapter: never trusts client-supplied forwarded headers.

Render's public web services terminate TLS at Render's edge and forward requests
internally over HTTP. Only when running on Render with a verified HTTPS external
URL do we map ASGI's internal scheme to the public one. This is NOT a substitute
for authenticating users, authorization, or trustworthy per-client IPs.
"""
from __future__ import annotations
import os
from urllib.parse import urlsplit
from server import app as internal_app


def _is_render_edge() -> bool:
    external = urlsplit(os.getenv("RENDER_EXTERNAL_URL", ""))
    return (
        os.getenv("MESA_PRODUCTION") == "1"
        and bool(os.getenv("RENDER_SERVICE_ID"))
        and external.scheme == "https"
        and bool(external.hostname)
    )


class RenderEdgeAdapter:
    def __init__(self, application):
        self.application = application

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket") and _is_render_edge():
            # Never accept or inspect X-Forwarded-For/Proto: Uvicorn is started
            # with --no-proxy-headers. The Render networking boundary is trusted,
            # not request-controlled header values.
            scope = dict(scope)
            scope["scheme"] = "wss" if scope["type"] == "websocket" else "https"
        await self.application(scope, receive, send)


app = RenderEdgeAdapter(internal_app)
