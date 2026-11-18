"""Minimal, data-free HTTP health target for isolated Render release checks.

This web service is not the KiosTap production app. The build command runs
pytest; a deployment succeeds only if the isolated regressions pass.
"""
from fastapi import FastAPI

app = FastAPI(title="KiosTap release check", docs_url=None, redoc_url=None, openapi_url=None)

@app.get("/health")
def health():
    return {"ok": True, "mode": "release-test-only", "no_business_data": True}
