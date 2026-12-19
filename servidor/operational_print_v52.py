"""Print-only order snapshot for 58/80 mm thermal browser printing.

This is NOT a fiscal CFDI and NEVER triggers payment, stock or state changes.
Access is always scoped to the authenticated business and the member's sections.
"""
import json
from typing import Literal
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse


def attach(app, connection, require_business, employee_sections, order_json, web):
    @app.get('/imprimir')
    def print_page():
        return FileResponse(web / 'imprimir.html',
            headers={'Cache-Control': 'no-store, max-age=0, must-revalidate'})

    @app.get('/api/businesses/{bid}/orders/{oid}/print-preview')
    def print_preview(req: Request, bid: str, oid: str,
                      kind: Literal['kitchen', 'receipt'] = 'kitchen'):
        user, member = require_business(req, bid)
        role = member['role']
        with connection() as con:
            if role != 'owner':
                allowed = set(employee_sections(con, bid, user['id'], role))
                sections = {'kitchen', 'orders'} if kind == 'kitchen' else {'cashier'}
                if not (allowed & sections):
                    raise HTTPException(403, 'No tienes permiso para imprimir este documento')
            b = con.execute('SELECT name FROM businesses WHERE id=?', (bid,)).fetchone()
            row = con.execute('SELECT * FROM orders WHERE id=? AND business_id=?',
                              (oid, bid)).fetchone()
            if not b or not row:
                raise HTTPException(404, 'Pedido no encontrado en este negocio')
            if row['split_at']:
                raise HTTPException(409, 'Esta cuenta fue dividida. Imprime cada cuenta hija.')
            data = order_json(row)
        # Never return sensitive tokens or raw payment identifiers. Receipts are
        # non-fiscal, and a pending account is explicitly labelled as such.
        public = {
            'id': data['id'], 'folio': data['folio'], 'business_day': data['business_day'],
            'created_at': data['created_at'], 'status': data['status'],
            'mode': data['mode'], 'table_name': data.get('table_name') or '',
            'customer': data.get('customer') or '', 'kitchen_note': data.get('kitchen_note') or '', 'items': data['items'],
            'total_cents': data['total_cents'],
            'remaining_cents': (0 if data.get('paid_at') else
                                max(0, data['total_cents'] - (data.get('settled_cents') or 0))),
            'kitchen_stage': data.get('kitchen_stage'),
            'paid': bool(data.get('paid_at')), 'refunded': bool(data.get('refunded_at')),
            'refund_total_cents': data.get('refund_total_cents') or 0,
            'kind': kind,
        }
        return {'business_name': b['name'], 'ticket': public}
