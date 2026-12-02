"""Internal KiosTap messaging between platform administration and businesses."""
from __future__ import annotations
from uuid import uuid4
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

class MessageInput(BaseModel):
    body: str = Field(min_length=1, max_length=4000)

class PlatformMessageInput(BaseModel):
    business_id: str | None = None
    body: str = Field(min_length=1, max_length=4000)

def attach_messages(app, connection, require_business, platform_auth, now):
    with connection() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS platform_messages (
          id TEXT PRIMARY KEY, business_id TEXT NOT NULL,
          sender_role TEXT NOT NULL CHECK(sender_role IN ('platform','business')),
          sender_user_id TEXT NOT NULL, body TEXT NOT NULL,
          created_at TEXT NOT NULL, read_at TEXT,
          FOREIGN KEY(business_id) REFERENCES businesses(id)
        );
        CREATE INDEX IF NOT EXISTS ix_platform_messages_thread
          ON platform_messages(business_id, created_at);
        CREATE INDEX IF NOT EXISTS ix_platform_messages_unread
          ON platform_messages(sender_role, read_at, business_id);
        """)

    def serialize(row):
        return {"id":row["id"],"business_id":row["business_id"],
                "business_name":row["business_name"] if "business_name" in row.keys() else "",
                "sender_role":row["sender_role"],"sender_user_id":row["sender_user_id"],
                "body":row["body"],"created_at":row["created_at"],"read_at":row["read_at"]}

    @app.get("/api/businesses/{bid}/messages/unread-count")
    def business_unread_count(bid: str, request: Request):
        user, membership = require_business(request, bid)
        with connection() as c:
            count=c.execute("SELECT COUNT(*) FROM platform_messages WHERE business_id=? AND sender_role='platform' AND read_at IS NULL",(bid,)).fetchone()[0]
        return {"unread":count}

    @app.get("/api/businesses/{bid}/messages")
    def business_messages(bid: str, request: Request):
        user, membership = require_business(request, bid)
        with connection() as c:
            c.execute("UPDATE platform_messages SET read_at=? WHERE business_id=? AND sender_role='platform' AND read_at IS NULL",(now(),bid))
            rows=c.execute("""SELECT m.*,b.name AS business_name FROM platform_messages m
                JOIN businesses b ON b.id=m.business_id WHERE m.business_id=?
                ORDER BY m.created_at DESC LIMIT 300""",(bid,)).fetchall()
        return {"messages":[serialize(x) for x in reversed(rows)]}

    @app.post("/api/businesses/{bid}/messages", status_code=201)
    def business_reply(bid: str, body: MessageInput, request: Request):
        user, membership = require_business(request, bid)
        content=body.body.strip()
        if not content: raise HTTPException(422,"Escribe un mensaje antes de enviarlo.")
        with connection() as c:
            c.execute("INSERT INTO platform_messages(id,business_id,sender_role,sender_user_id,body,created_at) VALUES(?,?,?,?,?,?)",
                      (str(uuid4()),bid,"business",user["id"],content,now()))
        return {"ok":True}

    @app.get("/api/platform/messages")
    def platform_messages(request: Request):
        platform_auth(request)
        with connection() as c:
            c.execute("UPDATE platform_messages SET read_at=? WHERE sender_role='business' AND read_at IS NULL",(now(),))
            rows=c.execute("""SELECT m.*,b.name AS business_name FROM platform_messages m
                JOIN businesses b ON b.id=m.business_id ORDER BY m.created_at DESC LIMIT 1000""").fetchall()
        return {"messages":[serialize(x) for x in rows]}

    @app.post("/api/platform/messages", status_code=201)
    def platform_send_message(body: PlatformMessageInput, request: Request):
        actor=platform_auth(request)
        content=body.body.strip()
        if not content: raise HTTPException(422,"Escribe un mensaje antes de enviarlo.")
        with connection() as c:
            if body.business_id:
                targets=c.execute("SELECT id FROM businesses WHERE id=? AND active=1",(body.business_id,)).fetchall()
                if not targets: raise HTTPException(404,"Negocio no encontrado o inactivo.")
            else:
                targets=c.execute("SELECT id FROM businesses WHERE active=1 ORDER BY created_at").fetchall()
            if not targets: raise HTTPException(409,"No hay negocios activos para recibir el comunicado.")
            timestamp=now()
            c.executemany("INSERT INTO platform_messages(id,business_id,sender_role,sender_user_id,body,created_at) VALUES(?,?,?,?,?,?)",
                [(str(uuid4()),row["id"],"platform",actor["id"],content,timestamp) for row in targets])
        return {"ok":True,"sent_to":len(targets)}
