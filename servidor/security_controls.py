"""HTTP hardening for KiosTap / FlowPass.

Responsibilities: transport & response policy only. It does not decide user roles,
licensing, or business permissions. Those remain server-side in their services.
"""
from __future__ import annotations
from fastapi import Request
from fastapi.responses import JSONResponse

FRAME_POLICY = "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'"

def requires_private_response(path: str) -> bool:
    return (path.startswith('/api/') or path.startswith('/platform') or path in ('/', '/cloud', '/premium_online.js', '/sw.js'))

async def apply_security_policy(request: Request, call_next, production: bool):
    # The reverse proxy must be explicitly trusted/configured to supply scheme correctly.
    # A production response over plain HTTP could expose bearer tokens and personal data.
    if production and request.url.scheme != 'https':
        return JSONResponse({'detail':'Se requiere una conexión HTTPS segura'}, status_code=426,
                            headers={'Cache-Control':'no-store'})
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=(), payment=()'
    # Minimal enforceable CSP; inline styles and scripts require a separate future migration
    # to nonce/hash CSP. Do NOT claim strict XSS prevention from this directive alone.
    response.headers['Content-Security-Policy'] = FRAME_POLICY
    if request.url.scheme == 'https':
        response.headers['Strict-Transport-Security'] = 'max-age=31536000' if production else 'max-age=300'
    if requires_private_response(request.url.path):
        response.headers['Cache-Control'] = 'no-store, private'
    return response


def verify_public_launch_prerequisites(environment):
    """Fail closed on legally incomplete or unencrypted commercial deployments.

    Passing this configuration check is NOT a certification of legal compliance.
    """
    missing = []
    if not (environment.get('MESA_PUBLIC_URL') or environment.get('RENDER_EXTERNAL_URL') or '').startswith('https://'):
        missing.append('MESA_PUBLIC_URL debe utilizar https://')
    if not environment.get('MESA_PRIVACY_CONTROLLER_NAME', '').strip():
        missing.append('MESA_PRIVACY_CONTROLLER_NAME')
    if '@' not in environment.get('MESA_PRIVACY_CONTACT_EMAIL', ''):
        missing.append('MESA_PRIVACY_CONTACT_EMAIL válido')
    import base64
    encoded = environment.get('MESA_MFA_MASTER_KEY','')
    try:
        raw = base64.urlsafe_b64decode(encoded+'='*(-len(encoded)%4))
    except Exception:
        raw = b''
    if len(raw)!=32:
        missing.append('MESA_MFA_MASTER_KEY (32 bytes aleatorios, fuera del respaldo)')
    if environment.get('MESA_LEGAL_REVIEW_CONFIRMED') != '1':
        missing.append('MESA_LEGAL_REVIEW_CONFIRMED=1 (solo tras revisión profesional real)')
    if missing:
        raise RuntimeError('Bloqueado el lanzamiento comercial: ' + '; '.join(missing))
