"""KiosTap NFC gift-card orders.

A business can save the two-card setup before subscribing. The order is
released exactly once when a KiosTap-capable commercial plan is activated.
Physical shipment remains an operational step recorded by the platform team.
"""
from __future__ import annotations

import json
from uuid import uuid4
from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field


class CardBackDesign(BaseModel):
    title: str = Field(default="Gracias por tu preferencia", min_length=1, max_length=40)
    subtitle: str = Field(default="Vuelve pronto · Escanea el QR del frente", max_length=70)
    finish: str | None = Field(default=None, pattern="^(verde|negro|crema|prisma)$")


class CardDesign(BaseModel):
    title: str = Field(default="Mi menú", min_length=1, max_length=40)
    subtitle: str = Field(default="", max_length=70)
    finish: str = Field(default="verde", pattern="^(verde|negro|crema|prisma)$")
    size: str | None = Field(default=None, pattern="^(standard|display)$")
    # Coordinates are numeric, while layout.items also carries text and other
    # display metadata. Keep the JSON structure intact for round-trip editing.
    layout: dict[str, Any] = Field(default_factory=dict)
    image_data: str | None = Field(default=None, max_length=1400000, pattern="^data:image/(png|jpeg|webp);base64,")
    back: CardBackDesign | None = None


class NFCOrderInput(BaseModel):
    cards: list[CardDesign] = Field(min_length=2, max_length=2)
    # Legacy field accepted for older clients; new clients set size per card.
    card_size: str | None = Field(default=None, pattern="^(standard|display)$")


class NFCShipmentInput(BaseModel):
    status: str = Field(pattern="^(queued|in_production|shipped|delivered|cancelled)$")
    carrier: str = Field(default="", max_length=80)
    tracking_number: str = Field(default="", max_length=120)
    note: str = Field(default="", max_length=300)



def _send_nfc_order_emails(order, business_name: str, customer_email: str, admin_email: str):
    """Send order notification through Resend; never blocks saving the order."""
    import base64
    import os
    import re
    import urllib.request
    from html import escape

    api_key = os.getenv("RESEND_API_KEY", "").strip()
    sender = os.getenv("RESEND_FROM_EMAIL", "").strip()
    if not api_key or not sender:
        return {"status": "not_configured", "admin_sent": False, "customer_sent": False}

    cards = order.get("cards") or []
    labels = ("KiosTap Card · 8.6 × 5.4 cm", "KiosTap Display · 10 × 15 cm")
    rows = []
    attachments = []
    for index, card in enumerate(cards[:2]):
        label = labels[index] if index < len(labels) else f"Tarjeta {index + 1}"
        rows.append(
            f"<h3>{escape(label)}</h3><p><b>{escape(str(card.get('title') or ''))}</b><br>"
            f"{escape(str(card.get('subtitle') or ''))}<br>Acabado: "
            f"{escape(str(card.get('finish') or ''))}</p>"
        )
        data_url = card.get("image_data") or ""
        match = re.fullmatch(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)", data_url)
        if match:
            ext = "jpg" if match.group(1) == "jpeg" else match.group(1)
            attachments.append({
                "filename": f"kiostap-{index + 1}.{ext}",
                "content": match.group(2),
                "content_type": f"image/{match.group(1)}",
            })

    order_id = escape(str(order.get("id") or ""))
    menu_url = escape(str(order.get("menu_url") or ""))
    status = escape(str(order.get("status") or ""))
    details = "".join(rows)
    html_admin = (
        f"<h2>Nuevo pedido de tarjetas NFC · KiosTap</h2>"
        f"<p><b>Negocio:</b> {escape(business_name)}<br>"
        f"<b>Folio:</b> {order_id}<br><b>Estado:</b> {status}<br>"
        f"<b>Fecha:</b> {escape(str(order.get('requested_at') or ''))}<br>"
        f"<b>Enlace QR:</b> <a href=\"{menu_url}\">{menu_url}</a></p>{details}"
        "<p>Las imágenes adjuntas son los recursos cargados en la personalización; "
        "el diseño completo y sus posiciones se conservan en el pedido de KiosTap.</p>"
    )
    html_customer = (
        f"<h2>Recibimos tu personalización NFC</h2>"
        f"<p>Hola, {escape(business_name)}. Tu configuración de tarjetas quedó registrada.</p>"
        f"<p><b>Folio:</b> {order_id}<br><b>Estado:</b> {status}</p>{details}"
        f"<p>Enlace QR de tu negocio: <a href=\"{menu_url}\">{menu_url}</a></p>"
        "<p>Te notificaremos cuando haya novedades sobre la preparación y el envío.</p>"
        "<p>Equipo KiosTap</p>"
    )

    def send(to, subject, html, files=None, reply_to=None):
        payload = {"from": sender, "to": [to], "subject": subject, "html": html}
        if files:
            payload["attachments"] = files
        if reply_to:
            payload["reply_to"] = reply_to
        request = urllib.request.Request(
            "https://api.resend.com/emails",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=12) as response:
            return 200 <= response.status < 300

    result = {"status": "sent", "admin_sent": False, "customer_sent": False}
    try:
        send(admin_email, f"Nuevo pedido NFC {order_id} · {business_name}", html_admin, attachments,
             customer_email or None)
        result["admin_sent"] = True
    except Exception:
        result["status"] = "failed"
    if customer_email and customer_email.lower() != admin_email.lower():
        try:
            send(customer_email, f"Confirmación de personalización NFC · {order_id}", html_customer)
            result["customer_sent"] = True
        except Exception:
            result["status"] = "partial" if result["admin_sent"] else "failed"
    return result

def attach_nfc_orders(app, connection, require_business, platform_auth, audit, now, public_base_url=""):
    with connection() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS nfc_card_orders (
          id TEXT PRIMARY KEY,
          business_id TEXT NOT NULL UNIQUE,
          cards_json TEXT NOT NULL,
          menu_url TEXT NOT NULL,
          status TEXT NOT NULL CHECK(status IN
            ('pending_subscription','queued','in_production','shipped','delivered','cancelled')),
          requested_at TEXT NOT NULL,
          queued_at TEXT,
          shipped_at TEXT,
          delivered_at TEXT,
          carrier TEXT NOT NULL DEFAULT '',
          tracking_number TEXT NOT NULL DEFAULT '',
          note TEXT NOT NULL DEFAULT '',
          updated_at TEXT NOT NULL,
          FOREIGN KEY(business_id) REFERENCES businesses(id)
        );
        CREATE INDEX IF NOT EXISTS ix_nfc_orders_status ON nfc_card_orders(status, requested_at);
        """)
        columns = {row["name"] for row in c.execute("PRAGMA table_info(nfc_card_orders)").fetchall()}
        if "card_size" not in columns:
            c.execute("ALTER TABLE nfc_card_orders ADD COLUMN card_size TEXT NOT NULL DEFAULT 'standard'")

    def has_active_kios_license(c, bid):
        row = c.execute("SELECT plan,status,paid_until FROM commercial_licenses WHERE business_id=?", (bid,)).fetchone()
        if not row or row["status"] != "active":
            return False
        from commercial_plans import PLANS
        from feature_access import paid_until_utc, utc_now
        expiry = paid_until_utc(row["paid_until"])
        return bool(expiry and expiry > utc_now() and PLANS.get(row["plan"], {}).get("orders"))

    def release_pending(c, bid):
        """Idempotent transition called inside the license-activation transaction."""
        if not has_active_kios_license(c, bid):
            return False
        changed = c.execute("""
          UPDATE nfc_card_orders SET status='queued', queued_at=COALESCE(queued_at, ?), updated_at=?
          WHERE business_id=? AND status='pending_subscription'
        """, (now(), now(), bid))
        if changed.rowcount:
            audit(c, bid, None, "nfc_order_released", {"reason": "kios_license_activated", "card_count": 2})
            return True
        return False

    def serialize(row):
        if not row:
            return None
        return {
            "id": row["id"], "business_id": row["business_id"],
            "cards": [{**card, "size": card.get("size") or row["card_size"]} for card in json.loads(row["cards_json"])], "card_size": row["card_size"], "menu_url": row["menu_url"],
            "status": row["status"], "requested_at": row["requested_at"],
            "queued_at": row["queued_at"], "shipped_at": row["shipped_at"],
            "delivered_at": row["delivered_at"], "carrier": row["carrier"],
            "tracking_number": row["tracking_number"], "note": row["note"],
            "updated_at": row["updated_at"],
        }

    @app.get("/api/businesses/{bid}/nfc-order")
    def get_order(bid: str, request: Request):
        require_business(request, bid, ("owner",))
        with connection() as c:
            row = c.execute("SELECT * FROM nfc_card_orders WHERE business_id=?", (bid,)).fetchone()
            business = c.execute("SELECT slug,name FROM businesses WHERE id=?", (bid,)).fetchone()
            if row is None:
                return {"order": None, "menu_url": (public_base_url or str(request.base_url).rstrip("/")) + "/pedido/" + business["slug"]}
            return {"order": serialize(row), "menu_url": row["menu_url"]}

    @app.put("/api/businesses/{bid}/nfc-order")
    def save_order(bid: str, body: NFCOrderInput, request: Request):
        user, _ = require_business(request, bid, ("owner",))
        if body.cards[1].back is not None:
            raise HTTPException(422, "El reverso solo está disponible para KiosTap Card")
        cards = [card.model_dump(exclude_none=True) for card in body.cards]
        # Older clients submitted one size for both cards; preserve that behavior.
        for card in cards:
            card["size"] = card.get("size") or body.card_size or "standard"
        card_size = body.card_size or cards[0]["size"]
        with connection() as c:
            c.execute("BEGIN IMMEDIATE")
            business = c.execute("SELECT slug,name FROM businesses WHERE id=? AND active=1", (bid,)).fetchone()
            if not business:
                raise HTTPException(404, "Negocio no encontrado")
            existing = c.execute("SELECT * FROM nfc_card_orders WHERE business_id=?", (bid,)).fetchone()
            if existing and existing["status"] in ("in_production", "shipped", "delivered"):
                raise HTTPException(409, "La tarjeta ya está en producción o fue enviada; contacta a soporte para modificarla")
            menu_url = (public_base_url or str(request.base_url).rstrip("/")) + "/pedido/" + business["slug"]
            status = "queued" if has_active_kios_license(c, bid) else "pending_subscription"
            order_id = existing["id"] if existing else str(uuid4())
            requested_at = existing["requested_at"] if existing else now()
            queued_at = (existing["queued_at"] if existing and existing["queued_at"] else now()) if status == "queued" else None
            c.execute("""
              INSERT INTO nfc_card_orders
                (id,business_id,cards_json,card_size,menu_url,status,requested_at,queued_at,updated_at)
              VALUES(?,?,?,?,?,?,?,?,?)
              ON CONFLICT(business_id) DO UPDATE SET
                cards_json=excluded.cards_json,card_size=excluded.card_size,menu_url=excluded.menu_url,status=excluded.status,
                queued_at=COALESCE(nfc_card_orders.queued_at,excluded.queued_at),updated_at=excluded.updated_at
            """, (order_id, bid, json.dumps(cards, ensure_ascii=False), card_size, menu_url, status, requested_at, queued_at, now()))
            audit(c, bid, user["id"], "nfc_order_saved", {"order_id": order_id, "status": status, "card_count": 2})
            row = c.execute("SELECT * FROM nfc_card_orders WHERE business_id=?", (bid,)).fetchone()
            saved_order = serialize(row)
        # The administrator reviews and processes saved requests directly in
        # the KiosTap platform panel; no external email provider is required.
        return {"order": saved_order, "menu_url": menu_url}

    @app.get("/api/platform/nfc-orders")
    def list_orders(request: Request, status: str | None = None):
        platform_auth(request)
        allowed = {"pending_subscription", "queued", "in_production", "shipped", "delivered", "cancelled"}
        if status and status not in allowed:
            raise HTTPException(422, "Estado inválido")
        with connection() as c:
            rows = c.execute("""
              SELECT o.*,b.name AS business_name,b.slug AS business_slug
              FROM nfc_card_orders o JOIN businesses b ON b.id=o.business_id
              WHERE (? IS NULL OR o.status=?) ORDER BY
                CASE o.status WHEN 'queued' THEN 0 WHEN 'in_production' THEN 1
                WHEN 'pending_subscription' THEN 2 WHEN 'shipped' THEN 3 ELSE 4 END,
                o.requested_at ASC LIMIT 50
            """, (status, status)).fetchall()
        orders = []
        for row in rows:
            order = serialize(row)
            # Keep the admin overview lightweight: base64 card images can be megabytes.
            for card in order.get("cards", []):
                image_data = card.pop("image_data", None)
                card["image_attached"] = bool(image_data)
            orders.append({**order, "business_name": row["business_name"],
                           "business_slug": row["business_slug"]})
        return {"orders": orders, "has_more": len(rows) == 50}

    @app.get("/api/platform/nfc-orders/{order_id}")
    def get_platform_order(order_id: str, request: Request):
        platform_auth(request)
        with connection() as c:
            row = c.execute("""SELECT o.*,b.name AS business_name,b.slug AS business_slug
              FROM nfc_card_orders o JOIN businesses b ON b.id=o.business_id WHERE o.id=?""",
              (order_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Pedido NFC no encontrado")
        return {**serialize(row), "business_name": row["business_name"], "business_slug": row["business_slug"]}

    @app.put("/api/platform/nfc-orders/{order_id}")
    def update_shipment(order_id: str, body: NFCShipmentInput, request: Request):
        actor = platform_auth(request)
        with connection() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM nfc_card_orders WHERE id=?", (order_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Pedido NFC no encontrado")
            if body.status in ("queued", "in_production", "shipped", "delivered") and not has_active_kios_license(c, row["business_id"]):
                raise HTTPException(409, "No se puede procesar el pedido sin una licencia KiosTap vigente")
            if body.status == "delivered" and row["status"] != "shipped":
                raise HTTPException(409, "Registra primero el envío y su número de guía")
            if body.status == "cancelled" and row["status"] in ("shipped", "delivered"):
                raise HTTPException(409, "No se puede cancelar un pedido que ya fue enviado")
            if body.status == "shipped" and not body.tracking_number.strip():
                raise HTTPException(422, "Registra el número de guía antes de marcar el pedido como enviado")
            timestamp = now()
            shipped_at = timestamp if body.status == "shipped" else row["shipped_at"]
            delivered_at = timestamp if body.status == "delivered" else row["delivered_at"]
            c.execute("""UPDATE nfc_card_orders SET status=?,carrier=?,tracking_number=?,note=?,
                         shipped_at=?,delivered_at=?,queued_at=CASE WHEN ?='queued' THEN COALESCE(queued_at,?) ELSE queued_at END,
                         updated_at=? WHERE id=?""",
                      (body.status, body.carrier.strip(), body.tracking_number.strip(), body.note.strip(),
                       shipped_at, delivered_at, body.status, timestamp, timestamp, order_id))
            audit(c, row["business_id"], actor["id"], "nfc_order_status_updated",
                  {"order_id": order_id, "status": body.status, "carrier": body.carrier.strip(),
                   "tracking_number": body.tracking_number.strip()})
            updated = c.execute("SELECT * FROM nfc_card_orders WHERE id=?", (order_id,)).fetchone()
        return {"order": serialize(updated)}

    return release_pending
