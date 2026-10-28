"""Cookie session transport and CSRF proof (no authorization or business logic)."""
from __future__ import annotations
import hashlib
import hmac
from fastapi import Request, Response

SESSION_NAME = 'kt_session'
CSRF_NAME = 'kt_csrf'
SESSION_TTL = 12 * 3600

def csrf_proof(token: str, secret: bytes) -> str:
    digest = hashlib.sha256(token.encode('utf-8')).hexdigest()
    return hmac.new(secret, ('csrf-v044:' + digest).encode('utf-8'), hashlib.sha256).hexdigest()

def issue(response: Response, request: Request, token: str, secret: bytes, production: bool) -> None:
    secure = production or request.url.scheme == 'https'
    response.set_cookie(SESSION_NAME, token, httponly=True, secure=secure,
                        samesite='lax', path='/', max_age=SESSION_TTL)
    response.set_cookie(CSRF_NAME, csrf_proof(token, secret), httponly=False,
                        secure=secure, samesite='lax', path='/', max_age=SESSION_TTL)

def revoke(response: Response) -> None:
    response.delete_cookie(SESSION_NAME, path='/', samesite='lax')
    response.delete_cookie(CSRF_NAME, path='/', samesite='lax')
