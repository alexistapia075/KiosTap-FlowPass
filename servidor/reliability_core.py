"""Núcleo de confiabilidad: huellas de operaciones, sin depender de FastAPI ni SQLite.

No guardar datos personales en claro dentro de la huella. Solo las claves de negocio
pueden autorizar solicitudes; el hash NO es un mecanismo de autenticación.
"""
from __future__ import annotations
import hashlib
import hmac
import json


def order_request_fingerprint(order, secret: bytes) -> str:
    """Huella HMAC de la INTENCIÓN original (no del precio del catálogo).

    El orden de las líneas se conserva; el orden de extras no afecta su significado.
    Las cantidades y observaciones sí son significativas. No cambiar este formato
    sin versionar la huella y migrar los pedidos guardados.
    """
    content = {
        'version': 1,
        'mode': order.mode,
        'customer': order.customer.strip(),
        'lines': [
            {'product_id': line.product_id, 'quantity': line.quantity,
             'extra_ids': sorted(line.extra_ids), 'note': line.note}
            for line in order.lines
        ],
    }
    # Preserve historical fingerprints for requests without a table.
    if getattr(order,'table_id',None):content['table_id']=order.table_id
    if getattr(order,'expected_total_cents',None) is not None:
        content['version']=2
        content['expected_total_cents']=order.expected_total_cents
    # Only new explicit choices affect the hash; historical order retries stay valid.
    if getattr(order,'payment_timing',None) is not None:
        content['payment_timing']=order.payment_timing
    kitchen_note=getattr(order,'kitchen_note','').strip()
    if kitchen_note:
        content['version']=3
        content['kitchen_note']=kitchen_note
    encoded = json.dumps(content,sort_keys=True,ensure_ascii=False,separators=(',', ':')).encode('utf-8')
    return hmac.new(secret,encoded,hashlib.sha256).hexdigest()
