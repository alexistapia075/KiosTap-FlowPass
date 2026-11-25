"""Server-authoritative add-on entitlements for KiosTap.

FlowPass starts locked for every business, including trials and active KiosTap
subscriptions. Only a platform administrator can record a manually verified
payment and expiry. This module does NOT process or verify money transfers.
Payment-gateway webhooks must perform server-side verification before calling
an equivalent internal entitlement service.
"""
from __future__ import annotations
from datetime import datetime, timezone, timedelta
from typing import Optional
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field, field_validator, model_validator

FEATURE = 'flowpass'


def utc_now():
    return datetime.now(timezone.utc)


def paid_until_utc(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (ValueError, AttributeError):
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def license_phase(state, end_date, business_active=True, *, at=None, trial=False):
    if not business_active:return 'suspended'
    if state!='active':return 'revoked' if state=='revoked' else 'inactive'
    expires=paid_until_utc(end_date)
    if not expires:return 'inactive'
    current=at if at is not None else utc_now()
    if current<expires:return 'active'
    if not trial and current<expires+timedelta(days=3):return 'grace'
    if current<expires+timedelta(days=90):return 'readonly'
    return 'expired'


def licensed(state, end_date, business_active=True):
    return license_phase(state,end_date,business_active) in ('active','grace')


class ManualFlowPassLicense(BaseModel):
    active: bool
    paid_until: Optional[datetime] = None
    payment_reference: str = Field(default='', max_length=120)

    @field_validator('payment_reference')
    @classmethod
    def clean_reference(cls, value):
        return value.strip()

    @model_validator(mode='after')
    def validate_payment(self):
        if self.active:
            if self.paid_until is None or self.paid_until.tzinfo is None or self.paid_until.utcoffset() is None:
                raise ValueError('Indica vencimiento con zona horaria UTC u offset')
            if self.paid_until.astimezone(timezone.utc) <= utc_now():
                raise ValueError('La fecha de vencimiento debe ser futura')
            if len(self.payment_reference) < 4:
                raise ValueError('Registra la referencia del pago que verificaste')
        return self


def attach_feature_access(app, connection, require_business, platform_auth, audit, now):
    with connection() as con:
        con.executescript('''
            CREATE TABLE IF NOT EXISTS feature_entitlements (
              business_id TEXT NOT NULL,
              feature TEXT NOT NULL,
              status TEXT NOT NULL CHECK(status IN ('active', 'revoked')),
              paid_until TEXT,
              payment_reference TEXT NOT NULL DEFAULT '',
              source TEXT NOT NULL DEFAULT 'manual_verified',
              updated_by TEXT,
              updated_at TEXT NOT NULL,
              PRIMARY KEY(business_id, feature),
              FOREIGN KEY(business_id) REFERENCES businesses(id)
            );
        ''')

    def read_status(business_id):
        with connection() as con:
            row = con.execute('''
                SELECT b.active AS business_active, e.status, e.paid_until
                FROM businesses b LEFT JOIN feature_entitlements e
                ON e.business_id = b.id AND e.feature=? WHERE b.id=?
            ''', (FEATURE, business_id)).fetchone()
        if row is None:
            raise HTTPException(404, 'Negocio no encontrado')
        ok = licensed(row['status'], row['paid_until'], bool(row['business_active']))
        with connection() as con:
            plan=con.execute('SELECT * FROM commercial_licenses WHERE business_id=?',(business_id,)).fetchone() if con.execute("SELECT name FROM sqlite_master WHERE name='commercial_licenses'").fetchone() else None
        if plan:
            from commercial_plans import PLANS
            ok = bool(row['business_active'] and PLANS[plan['plan']]['flowpass'] and license_phase(plan['status'],plan['paid_until'],trial=bool(plan['is_trial']) if 'is_trial' in plan.keys() else False) in ('active','grace'))
        if plan:
            expiry = paid_until_utc(plan['paid_until'])
            reason = ('business_suspended' if not row['business_active'] else
                      'not_in_plan' if not PLANS[plan['plan']]['flowpass'] else
                      'revoked' if plan['status']=='revoked' else
                      license_phase(plan['status'],plan['paid_until'],bool(row['business_active']),trial=bool(plan['is_trial']) if 'is_trial' in plan.keys() else False))
            paid_until = plan['paid_until']
        else:
            reason = ('active' if ok else 'business_suspended' if not row['business_active'] else
                      'revoked' if row['status']=='revoked' else
                      'expired' if row['status']=='active' else 'not_subscribed')
            paid_until = row['paid_until']
        return {'feature': FEATURE, 'active': ok, 'status': reason, 'paid_until': paid_until}

    def require_feature(business_id, *, read_only=False):
        status = read_status(business_id)
        if not status['active'] and not (read_only and status['status']=='readonly'):
            raise HTTPException(403, 'FlowPass no está contratado, está vencido o el negocio está suspendido')
        return status

    @app.get('/api/flowpass/businesses/{bid}/license')
    def current_flowpass_license(bid: str, request: Request):
        require_business(request, bid, ('owner', 'cashier'))
        return read_status(bid)

    @app.put('/api/platform/businesses/{bid}/flowpass-license')
    def platform_flowpass_license(bid: str, data: ManualFlowPassLicense, request: Request):
        administrator = platform_auth(request)
        with connection() as con:
            if not con.execute('SELECT 1 FROM businesses WHERE id=?', (bid,)).fetchone():
                raise HTTPException(404, 'Negocio no encontrado')
            status = 'active' if data.active else 'revoked'
            expires = (data.paid_until.astimezone(timezone.utc).isoformat()
                       if data.active else None)
            con.execute('''INSERT INTO feature_entitlements
                   (business_id,feature,status,paid_until,payment_reference,source,updated_by,updated_at)
                   VALUES (?,?,?,?,?,'manual_verified',?,?)
                   ON CONFLICT(business_id,feature) DO UPDATE SET
                       status=excluded.status, paid_until=excluded.paid_until,
                       payment_reference=excluded.payment_reference,
                       source=excluded.source, updated_by=excluded.updated_by,
                       updated_at=excluded.updated_at''',
                (bid, FEATURE, status, expires, data.payment_reference,
                 administrator['id'], now()))
            # An explicit admin revocation also voids unused vouchers for this
            # business, so an old unsent code cannot silently override it.
            if not data.active and con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='activation_codes'").fetchone():
                con.execute("""UPDATE activation_codes SET revoked_by=?,revoked_at=?
                               WHERE business_id=? AND feature=? AND redeemed_at IS NULL AND revoked_at IS NULL""",
                            (administrator['id'], now(), bid, FEATURE))
            audit(con, bid, administrator['id'], 'flowpass_license_'+status,
                  {'expires': expires, 'payment_reference': data.payment_reference,
                   'source': 'manual_verified'})
        return read_status(bid)

    return require_feature, read_status
