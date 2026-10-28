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
    encoded = json.dumps(content,sort_keys=True,ensure_ascii=False,separators=(',', ':')).encode('utf-8')
    return hmac.new(secret,encoded,hashlib.sha256).hexdigest()
