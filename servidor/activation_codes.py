"""One-time per-business FlowPass activation codes.

Issuance requires a platform admin; redemption requires the business owner.
Codes are generated from 120 bits of CSPRNG entropy and only SHA256 digests
are stored. The reveal happens exactly once, in the issuance response.
"""
from __future__ import annotations
import base64
import hashlib
import re
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from feature_access import FEATURE, paid_until_utc, utc_now

CODE_RX = re.compile(r'^KT-FP-([A-Z2-7]{6}-){3}[A-Z2-7]{6}$')
VALID_DAYS = {30, 90, 365}


def normalize(raw: str) -> str:
    # Ignore spaces and separators for better entry on mobile. Do not try to
    # correct ambiguous characters; rejected codes are handled uniformly.
    letters = re.sub(r'[\s-]', '', str(raw).upper())
    if letters.startswith('KTFP') and len(letters) == 28:
        groups = [letters[i:i+6] for i in range(4, 28, 6)]
        return 'KT-FP-' + '-'.join(groups)
    return ''


def make_code() -> str:
    payload = base64.b32encode(secrets.token_bytes(15)).decode('ascii')
    return 'KT-FP-' + '-'.join(payload[i:i+6] for i in range(0, 24, 6))


def fingerprint(code: str) -> str:
    return hashlib.sha256(code.encode('ascii')).hexdigest()


class CodeIssue(BaseModel):
    days: int = Field(default=30)
    reference: str = Field(min_length=4, max_length=120)

    @field_validator('reference')
    @classmethod
    def validate_reference(cls, value):
        value = value.strip()
        if len(value) < 4:
            raise ValueError('Introduce una referencia de venta válida')
        return value


class CodeRedeem(BaseModel):
    code: str = Field(min_length=12, max_length=100)


def attach_activation_codes(app, connection, require_business, platform_auth, audit, now):
    with connection() as con:
        con.executescript('''
          CREATE TABLE IF NOT EXISTS activation_codes (
            id TEXT PRIMARY KEY,
            business_id TEXT NOT NULL,
            feature TEXT NOT NULL,
            code_hash TEXT NOT NULL UNIQUE,
            days INTEGER NOT NULL CHECK(days > 0 AND days <= 365),
            reference TEXT NOT NULL,
            issued_by TEXT NOT NULL,
            issued_at TEXT NOT NULL,
            redeemed_by TEXT,
            redeemed_at TEXT,
            revoked_by TEXT,
            revoked_at TEXT,
            FOREIGN KEY(business_id) REFERENCES businesses(id)
          );
          CREATE INDEX IF NOT EXISTS ix_codes_business ON activation_codes(business_id, issued_at DESC);
          CREATE TABLE IF NOT EXISTS code_redeem_limits (
            business_id TEXT PRIMARY KEY,
            window_start INTEGER NOT NULL,
            failed_count INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(business_id) REFERENCES businesses(id)
          );
        ''')

    @app.post('/api/platform/businesses/{bid}/activation-codes', status_code=201)
    def issue(bid: str, data: CodeIssue, request: Request):
        user = platform_auth(request)
        if data.days not in VALID_DAYS:
            raise HTTPException(422, 'Duración inválida: 30, 90 o 365 días')
        code = make_code()
        record_id = str(uuid4())
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            if not con.execute('SELECT 1 FROM businesses WHERE id=?', (bid,)).fetchone():
                raise HTTPException(404, 'Negocio no encontrado')
            con.execute('''INSERT INTO activation_codes
              (id,business_id,feature,code_hash,days,reference,issued_by,issued_at)
              VALUES (?,?,?,?,?,?,?,?)''',
              (record_id, bid, FEATURE, fingerprint(code), data.days, data.reference.strip(), user['id'], now()))
            audit(con, bid, user['id'], 'activation_code_issued',
                  {'code_id': record_id, 'days': data.days, 'reference': data.reference.strip()})
        return {'id': record_id, 'feature': FEATURE, 'days': data.days, 'code': code,
                'warning': 'Copia este código ahora. Por seguridad no volverá a mostrarse.'}

    @app.get('/api/platform/businesses/{bid}/activation-codes')
    def list_codes(bid: str, request: Request):
        platform_auth(request)
        with connection() as con:
            if not con.execute('SELECT 1 FROM businesses WHERE id=?', (bid,)).fetchone():
                raise HTTPException(404, 'Negocio no encontrado')
            rows = con.execute('''SELECT id, days, reference, issued_at, redeemed_at, revoked_at
                       FROM activation_codes WHERE business_id=? AND feature=?
                       ORDER BY issued_at DESC LIMIT 100''', (bid, FEATURE)).fetchall()
        return {'codes': [dict(x) | {'status': 'redeemed' if x['redeemed_at'] else 'revoked' if x['revoked_at'] else 'available'} for x in rows]}

    @app.post('/api/platform/businesses/{bid}/activation-codes/{cid}/revoke')
    def revoke(bid: str, cid: str, request: Request):
        user = platform_auth(request)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('''SELECT redeemed_at, revoked_at FROM activation_codes
                                 WHERE id=? AND business_id=?''', (cid, bid)).fetchone()
            if row is None:
                raise HTTPException(404, 'Código no encontrado')
            if row['redeemed_at']:
                raise HTTPException(409, 'Este código ya fue canjeado; revoca la licencia si necesitas bloquear el servicio')
            if row['revoked_at']:
                raise HTTPException(409, 'El código ya está anulado')
            con.execute('UPDATE activation_codes SET revoked_by=?,revoked_at=? WHERE id=?', (user['id'], now(), cid))
            audit(con, bid, user['id'], 'activation_code_revoked', {'code_id': cid})
        return {'ok': True}

    @app.post('/api/flowpass/businesses/{bid}/redeem-code')
    def redeem(bid: str, data: CodeRedeem, request: Request):
        user, _ = require_business(request, bid, ('owner',))
        normalized = normalize(data.code)
        # Business scoped, server-side rate limit; persists across process restarts.
        # Protects code guessing even though tokens have 120 bits entropy.
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            epoch = int(time.time())
            bucket = con.execute('SELECT window_start,failed_count FROM code_redeem_limits WHERE business_id=?', (bid,)).fetchone()
            count = bucket['failed_count'] if bucket and epoch - bucket['window_start'] < 900 else 0
            start = bucket['window_start'] if bucket and epoch - bucket['window_start'] < 900 else epoch
            if count >= 8:
                raise HTTPException(429, 'Demasiados intentos. Inténtalo en 15 minutos')
            row = (con.execute('''SELECT id,days FROM activation_codes
                     WHERE code_hash=? AND business_id=? AND feature=? AND redeemed_at IS NULL AND revoked_at IS NULL''',
                    (fingerprint(normalized), bid, FEATURE)).fetchone()
                   if CODE_RX.fullmatch(normalized) else None)
            if row is None:
                con.execute('''INSERT INTO code_redeem_limits(business_id,window_start,failed_count)
                     VALUES(?,?,?) ON CONFLICT(business_id) DO UPDATE SET
                     window_start=excluded.window_start,failed_count=excluded.failed_count''',
                     (bid, start, count + 1))
                # Commit failure counter before raising, or the context manager rolls it back.
                con.commit()
                raise HTTPException(400, 'Código inválido, anulado, ya usado o asignado a otro negocio')
            previous = con.execute('''SELECT status,paid_until FROM feature_entitlements
                           WHERE business_id=? AND feature=?''', (bid, FEATURE)).fetchone()
            current_end = paid_until_utc(previous['paid_until']) if previous and previous['status'] == 'active' else None
            begins = max(utc_now(), current_end) if current_end is not None else utc_now()
            expires = (begins + timedelta(days=row['days'])).isoformat()
            timestamp = now()
            updated = con.execute('''UPDATE activation_codes SET redeemed_by=?,redeemed_at=?
                                   WHERE id=? AND redeemed_at IS NULL AND revoked_at IS NULL''',
                                   (user['id'], timestamp, row['id']))
            if updated.rowcount != 1:
                raise HTTPException(409, 'Código ya utilizado')
            con.execute('''INSERT INTO feature_entitlements
                   (business_id,feature,status,paid_until,payment_reference,source,updated_by,updated_at)
                   VALUES (?,?,'active',?,?,'activation_code',?,?)
                   ON CONFLICT(business_id,feature) DO UPDATE SET
                   status='active',paid_until=excluded.paid_until,payment_reference=excluded.payment_reference,
                   source='activation_code',updated_by=excluded.updated_by,updated_at=excluded.updated_at''',
                   (bid, FEATURE, expires, 'CODE:'+row['id'], user['id'], timestamp))
            con.execute('DELETE FROM code_redeem_limits WHERE business_id=?', (bid,))
            audit(con, bid, user['id'], 'activation_code_redeemed',
                  {'code_id': row['id'], 'days': row['days'], 'paid_until': expires})
        return {'ok': True, 'feature': FEATURE, 'days_added': row['days'], 'active': True, 'paid_until': expires}
