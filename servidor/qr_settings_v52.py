"""Opt-in QR orders awaiting human approval before kitchen preparation.

Default stays pay_first. Public orders never start cooking by themselves; an
authorized waiter/owner must use the existing revision-safe service workflow.
"""
from typing import Literal
from fastapi import Request
from pydantic import BaseModel


class QrPreference(BaseModel):
    qr_mode: Literal['pay_first', 'staff_approval']


def schema(con):
    business_cols = {row['name'] for row in con.execute('PRAGMA table_info(businesses)')}
    if 'qr_mode' not in business_cols:
        con.execute("ALTER TABLE businesses ADD COLUMN qr_mode TEXT NOT NULL DEFAULT 'pay_first'")
    order_cols = {row['name'] for row in con.execute('PRAGMA table_info(orders)')}
    if 'qr_mode' not in order_cols:
        con.execute("ALTER TABLE orders ADD COLUMN qr_mode TEXT NOT NULL DEFAULT 'pay_first'")


def attach(app, connection, require_business, audit):
    @app.get('/api/businesses/{bid}/qr-settings')
    def read_settings(bid: str, req: Request):
        require_business(req, bid, ('owner',))
        with connection() as con:
            row = con.execute('SELECT qr_mode FROM businesses WHERE id=?', (bid,)).fetchone()
        return {'qr_mode': row['qr_mode'] if row and row['qr_mode'] in
                ('pay_first', 'staff_approval') else 'pay_first'}

    @app.put('/api/businesses/{bid}/qr-settings')
    def save_settings(bid: str, data: QrPreference, req: Request):
        user, _ = require_business(req, bid, ('owner',))
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT qr_mode FROM businesses WHERE id=?', (bid,)).fetchone()
            if row is None:
                from fastapi import HTTPException
                raise HTTPException(404, 'Negocio no encontrado')
            if row['qr_mode'] != data.qr_mode:
                con.execute('UPDATE businesses SET qr_mode=? WHERE id=?', (data.qr_mode, bid))
                audit(con, bid, user['id'], 'qr_mode_changed',
                      {'from': row['qr_mode'], 'to': data.qr_mode})
        return {'ok': True, 'qr_mode': data.qr_mode,
                'note': 'El empleado deberá aprobar cada pedido antes de comenzar la preparación'
                        if data.qr_mode == 'staff_approval' else 'Cocina comienza al registrar el pago'}
