"""Development-only, synthetic FlowPass Health preview.

Zero persistent state, zero clinical API, zero access to real FlowPass tickets.
The entire route set is ABSENT unless both requirements are met:
  - app runs outside production
  - FLOWPASS_HEALTH_DEMO is explicitly set to "1"
  - process is not running in Render (defense in depth)
"""
from __future__ import annotations

from fastapi import Request

def demo_enabled(mode: str, flag: str, *, hosted: bool = False) -> bool:
    """Feature never turns on in production, even with the flag set."""
    return mode not in ("production", "") and flag == "1" and not hosted


def attach_flowpass_health_demo(app, require_login, web_dir, *, mode: str, flag: str,
                                hosted: bool = False, roster_json: str = "") -> bool:
    # No endpoints are installed unless the local pilot and staff roster are explicit.
    if not demo_enabled(mode, flag, hosted=hosted) or not roster_json:
        return False

    from fastapi.responses import FileResponse
    from flowpass_health_demo_api import ClinicalDemoRoster, attach_health_workflow_api
    roster = ClinicalDemoRoster(roster_json)
    attach_health_workflow_api(app, require_login, roster_json)

    def require_demo_actor(req: Request):
        user = require_login(req)
        return roster.actor(user["id"])


    safe_headers = {
        "Cache-Control": "no-store, max-age=0",
        "X-Robots-Tag": "noindex, nofollow, noarchive",
    }

    @app.get("/api/flowpass-health/demo-enabled", include_in_schema=False)
    def flowpass_health_demo_status(req: Request):
        require_demo_actor(req)
        return {"enabled": True, "synthetic_only": True}

    @app.get("/flowpass-health-demo", include_in_schema=False)
    def flowpass_health_demo_page(req: Request):
        require_demo_actor(req)
        return FileResponse(
            web_dir / "flowpass_health_workflow.html",
            media_type="text/html; charset=utf-8",
            headers=safe_headers,
        )

    @app.get("/flowpass_health_demo.css", include_in_schema=False)
    def flowpass_health_demo_css(req: Request):
        require_demo_actor(req)
        return FileResponse(
            web_dir / "flowpass_health_demo.css",
            media_type="text/css; charset=utf-8",
            headers=safe_headers,
        )

    @app.get("/flowpass_health_workflow.js", include_in_schema=False)
    def flowpass_health_demo_js(req: Request):
        require_demo_actor(req)
        return FileResponse(
            web_dir / "flowpass_health_workflow.js",
            media_type="application/javascript; charset=utf-8",
            headers=safe_headers,
        )

    return True
