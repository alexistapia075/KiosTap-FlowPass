"""FlowPass queues (multi-tenant) for KiosTap and standalone service businesses.

Uses the host application's session, membership, SQLite connection and audit facilities.
Tickets are polled, not push notifications; no SMS / WhatsApp claim.
"""
from __future__ import annotations
import io, hashlib, re, secrets, sqlite3, html
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from uuid import uuid4
import qrcode
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, Response, HTMLResponse
from pydantic import BaseModel, Field, field_validator

class QueueSettings(BaseModel):
    enabled: bool = False
    business_type: str = Field(default='general', pattern='^(restaurant|barbershop|salon|clinic|general)$')
    service_minutes: int = Field(default=15, ge=1, le=240)
    stations: int = Field(default=1, ge=1, le=30)
    services: list[str] = Field(default_factory=lambda: ['Atención general'], min_length=1, max_length=12)
    @field_validator('services')
    @classmethod
    def clean_services(cls, v):
        cleaned = [x.strip() for x in v]
        if any(not x or len(x)>60 for x in cleaned) or len(set(x.casefold() for x in cleaned))!=len(cleaned):
            raise ValueError('Servicios inválidos o duplicados (máximo 60 caracteres)')
        return cleaned

class JoinRequest(BaseModel):
    service: str = Field(min_length=1, max_length=60)
    name: str = Field(default='', max_length=60)
    client_key: str = Field(min_length=16, max_length=100, pattern=r'^[a-zA-Z0-9_-]+$')

class TicketLookup(BaseModel):
    ticket_id: str = Field(min_length=30, max_length=60)
    token: str = Field(min_length=40, max_length=120)

class QueueAction(BaseModel):
    action: str = Field(pattern='^(start|finish|absent|cancel)$')


def attach_flowpass(app, connection, require_business, public_business, audit, now, track_key, web_dir, public_base_url='', require_license=None):
    """Register FlowPass without changing order/cash/kitchen schemas."""
    with connection() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS flowpass_settings(
          business_id TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0,
          business_type TEXT NOT NULL DEFAULT 'general', service_minutes INTEGER NOT NULL DEFAULT 15,
          stations INTEGER NOT NULL DEFAULT 1, services TEXT NOT NULL DEFAULT '["Atención general"]',
          updated_at TEXT NOT NULL, FOREIGN KEY(business_id) REFERENCES businesses(id));
        CREATE TABLE IF NOT EXISTS flowpass_tickets(
          id TEXT PRIMARY KEY, business_id TEXT NOT NULL, day TEXT NOT NULL, number INTEGER NOT NULL,
          service TEXT NOT NULL, name TEXT NOT NULL DEFAULT '', status TEXT NOT NULL,
          client_key TEXT NOT NULL, token_hash TEXT NOT NULL, ip_hash TEXT NOT NULL,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
          UNIQUE(business_id, day, number), UNIQUE(business_id,client_key),
          FOREIGN KEY(business_id) REFERENCES businesses(id));
        CREATE INDEX IF NOT EXISTS ix_flowpass_queue ON flowpass_tickets(business_id,status,created_at);
        ''')

    import json
    from zoneinfo import ZoneInfo
    from os import getenv
    local_zone=ZoneInfo(getenv('MESA_BUSINESS_TIMEZONE','America/Mexico_City'))
    def get_settings(con,bid):
        row=con.execute('SELECT * FROM flowpass_settings WHERE business_id=?',(bid,)).fetchone()
        return {'enabled':bool(row['enabled']),'business_type':row['business_type'],
                'service_minutes':row['service_minutes'],'stations':row['stations'],
                'services':json.loads(row['services'])} if row else QueueSettings().model_dump()
    def get_business(slug):
        business = public_business(slug)
        if require_license is not None:require_license(business['id'])
        return business
    def cleanup(con,bid):
        """Keep stale queues out of the next day's service; cap name retention."""
        cutoff=(datetime.now(timezone.utc)-timedelta(hours=24)).isoformat()
        old=(datetime.now(timezone.utc)-timedelta(days=30)).isoformat()
        con.execute("UPDATE flowpass_tickets SET status='absent',updated_at=? WHERE business_id=? AND status IN ('waiting','called','serving') AND created_at<?",(now(),bid,cutoff))
        con.execute("DELETE FROM flowpass_tickets WHERE business_id=? AND status IN ('done','absent','cancelled') AND created_at<?",(bid,old))
    def privacy_hash(value):return hashlib.sha256(track_key + value.encode()).hexdigest()
    def counts(con,bid):
        rows=con.execute("SELECT status,COUNT(*) n FROM flowpass_tickets WHERE business_id=? AND status IN ('waiting','called','serving') GROUP BY status",(bid,)).fetchall()
        d={'waiting':0,'called':0,'serving':0}
        for x in rows:d[x['status']]=x['n']
        return d
    def ticket_view(con,ticket,settings):
        x=dict(ticket)
        ahead=con.execute("SELECT COUNT(*) n FROM flowpass_tickets WHERE business_id=? AND status='waiting' AND (created_at<? OR (created_at=? AND id<?))",(x['business_id'],x['created_at'],x['created_at'],x['id'])).fetchone()['n']
        active=counts(con,x['business_id'])
        return {'id':x['id'],'number':x['number'],'service':x['service'],'name':x['name'],'status':x['status'],
                'position':(ahead+1 if x['status']=='waiting' else 0),
                'ahead':(ahead if x['status']=='waiting' else 0),
                'estimated_minutes':(int((ahead+active['called']+active['serving'])/settings['stations'])*settings['service_minutes'] if x['status']=='waiting' else 0),
                'created_at':x['created_at'],'updated_at':x['updated_at']}
    def ticket_admin(row):
        return {k:row[k] for k in ('id','number','service','name','status','created_at','updated_at')}
    def public_summary(slug):
        b=get_business(slug)
        with connection() as con:
            cleanup(con,b['id'])
            s=get_settings(con,b['id']); stats=counts(con,b['id'])
        return {'business':{'name':b['name'],'slug':b['slug'],'color':b['color']}, 'settings':s,
                'counts':stats,'estimated_minutes':int(stats['waiting']/s['stations'])*s['service_minutes']}

    @app.get('/api/flowpass/public/{slug}')
    def public_flowpass(slug:str):return public_summary(slug)

    @app.post('/api/flowpass/public/{slug}/join', status_code=201)
    def flowpass_join(slug:str,body:JoinRequest,request:Request):
        b=get_business(slug)
        # Escaping is performed on the client; never return the bearer token in public summaries.
        visitor_ip=(request.client.host if request.client else 'unknown')
        token=secrets.token_urlsafe(36)
        # BEGIN IMMEDIATE serializes ticket numbering and capacity checks even with parallel workers.
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            cleanup(con,b['id'])
            settings=get_settings(con,b['id'])
            if not settings['enabled']:raise HTTPException(409,'FlowPass está cerrado para nuevos turnos')
            if body.service not in settings['services']:raise HTTPException(422,'Selecciona un servicio vigente')
            existing=con.execute('SELECT * FROM flowpass_tickets WHERE business_id=? AND client_key=?',(b['id'],body.client_key)).fetchone()
            if existing:raise HTTPException(409,'Esta solicitud ya fue registrada. Recupera el turno en el dispositivo original.')
            anon=privacy_hash(b['id']+':'+visitor_ip)
            active_from_ip=con.execute("SELECT COUNT(*) FROM flowpass_tickets WHERE business_id=? AND ip_hash=? AND status IN ('waiting','called','serving')",(b['id'],anon)).fetchone()[0]
            if active_from_ip>=5:raise HTTPException(429,'Límite de turnos activos alcanzado')
            day=datetime.now(local_zone).strftime('%Y-%m-%d')
            num=con.execute('SELECT COALESCE(MAX(number),0)+1 FROM flowpass_tickets WHERE business_id=? AND day=?',(b['id'],day)).fetchone()[0]
            t=now(); iid=str(uuid4())
            con.execute('INSERT INTO flowpass_tickets(id,business_id,day,number,service,name,status,client_key,token_hash,ip_hash,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
              (iid,b['id'],day,num,body.service,body.name.strip(),'waiting',body.client_key,privacy_hash(token),anon,t,t))
            ticket=con.execute('SELECT * FROM flowpass_tickets WHERE id=?',(iid,)).fetchone()
            return {'ticket':ticket_view(con,ticket,settings),'token':token}

    @app.post('/api/flowpass/public/{slug}/ticket')
    def public_ticket(slug:str,body:TicketLookup):
        b=get_business(slug)
        with connection() as con:
            row=con.execute('SELECT * FROM flowpass_tickets WHERE id=? AND business_id=? AND token_hash=?',
                 (body.ticket_id,b['id'],privacy_hash(body.token))).fetchone()
            if not row:raise HTTPException(404,'No encontramos este turno')
            return {'ticket':ticket_view(con,row,get_settings(con,b['id']))}

    @app.get('/api/flowpass/public-base')
    def public_base(request:Request):
        base=public_base_url or str(request.base_url).rstrip('/')
        return {'base_url':base}

    @app.get('/flowpass-cartel/{slug}', response_class=HTMLResponse)
    def printable_flowpass_poster(slug:str,request:Request):
        """Independent print document: never inherit the app's glass/print CSS."""
        business=get_business(slug)
        base=public_base_url or str(request.base_url).rstrip('/')
        link=base+'/flowpass/'+quote(slug,safe='')
        qr_src='/api/flowpass/public/'+quote(slug,safe='')+'/qr.png'
        name=html.escape(business['name'], quote=True)
        safe_link=html.escape(link, quote=True)
        local_only=base.startswith(('http://127.0.0.1:', 'http://localhost:', 'http://0.0.0.0:'))
        warning=('<p class="warn">Este QR apunta a una dirección local del equipo. '
                 'No lo imprimas para clientes hasta configurar la IP Wi-Fi o un dominio público.</p>') if local_only else ''
        page="""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cartel de turnos · {name}</title>
<style>
*{{box-sizing:border-box}}html,body{{margin:0;background:#fff;color:#122c27;font:16px -apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif}}
.toolbar{{background:#e8f5ee;border-bottom:1px solid #b4d9cc;padding:14px;display:flex;justify-content:center;align-items:center;gap:16px;flex-wrap:wrap}}
.toolbar button{{background:#135f50;color:white;border:0;border-radius:8px;padding:12px 22px;font:inherit;font-weight:700;cursor:pointer}}
.sheet{{max-width:186mm;min-height:265mm;margin:0 auto;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:17mm 10mm;background:#fff!important}}
.brand{{font-size:20px;font-weight:800;letter-spacing:.04em;margin-bottom:14mm;color:#122c27}}
h1{{font-size:37px;line-height:1.16;margin:0 0 16mm;font-weight:850;color:#122c27}}.qr{{width:94mm;height:94mm;max-width:100%;object-fit:contain;image-rendering:auto;background:#fff!important;filter:none!important;opacity:1!important}}
.hint{{font-size:19px;font-weight:550;margin:14mm 0 7mm;line-height:1.35;color:#24473e}}.url{{font-size:12px;overflow-wrap:anywhere;max-width:155mm;color:#163e35}}.warn{{font-size:13px;line-height:1.4;color:#922c24;background:#fff1ee;border:2px solid #b85448;border-radius:8px;padding:10px;max-width:150mm}}
@page{{size:A4 portrait;margin:0}}@media print{{.toolbar{{display:none!important}}.sheet{{width:210mm;max-width:210mm;min-height:290mm;padding:18mm;break-after:avoid;page-break-after:avoid}}html,body{{margin:0!important;padding:0!important;height:auto!important;background:white!important;print-color-adjust:exact;-webkit-print-color-adjust:exact}}}}
</style></head><body>
<div class="toolbar"><strong>Vista de cartel para clientes</strong><button type="button" onclick="window.print()">Imprimir cartel</button></div>
<main class="sheet"><div class="brand">{name}</div><h1>Escanea para tomar tu turno</h1>
<img class="qr" src="{qr_src}" alt="QR de turnos del negocio">
<p class="hint">Escanea con tu teléfono para solicitar tu turno.</p>
<p class="url">{safe_link}</p>{warning}</main></body></html>"""
        return HTMLResponse(page.format(name=name,qr_src=qr_src,safe_link=safe_link,warning=warning), headers={'Cache-Control':'no-store'})

    @app.get('/api/flowpass/public/{slug}/qr.png')
    def flowpass_qr(slug:str,request:Request):
        get_business(slug)
        base=public_base_url or str(request.base_url).rstrip('/')
        url=base+'/flowpass/'+quote(slug,safe='')
        qr=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H,box_size=9,border=3)
        qr.add_data(url);qr.make(fit=True)
        image=qr.make_image(fill_color='#142d25',back_color='white')
        output=io.BytesIO();image.save(output,format='PNG')
        return Response(output.getvalue(),media_type='image/png',headers={'Cache-Control':'no-store'})

    @app.get('/api/flowpass/businesses/{bid}')
    def flowpass_dashboard(bid:str,request:Request):
        require_business(request,bid,('owner','cashier'))
        if require_license is not None:require_license(bid)
        with connection() as con:
            cleanup(con,bid)
            s=get_settings(con,bid)
            rows=con.execute("SELECT * FROM flowpass_tickets WHERE business_id=? AND status IN ('waiting','called','serving') ORDER BY created_at,id LIMIT 400",(bid,)).fetchall()
            recent=con.execute("SELECT * FROM flowpass_tickets WHERE business_id=? AND status IN ('done','absent','cancelled') ORDER BY updated_at DESC LIMIT 20",(bid,)).fetchall()
            today=datetime.now(local_zone).date()
            start=today.isoformat()
            # Pending charges have a separate lifetime from the recent activity feed.
            pending=con.execute("""SELECT t.* FROM flowpass_tickets t
                WHERE t.business_id=? AND t.status='done' AND NOT EXISTS(
                  SELECT 1 FROM fp_sales s WHERE s.business_id=t.business_id
                  AND s.ticket_id=t.id AND s.status='paid')
                ORDER BY t.updated_at DESC""",(bid,)).fetchall()
            served=con.execute("SELECT count(*) FROM flowpass_tickets WHERE business_id=? AND day=? AND status='done'",(bid,start)).fetchone()[0]
            paid_ids={x[0] for x in con.execute("""SELECT s.ticket_id FROM fp_sales s
                JOIN flowpass_tickets t ON t.id=s.ticket_id AND t.business_id=s.business_id
                WHERE s.business_id=? AND s.status='paid' AND t.status IN ('serving','done')""",(bid,))}
            appointments=con.execute("""SELECT a.ticket_id,a.local_time,a.customer,a.service_name,a.status,p.name professional
                FROM fp_appointments a LEFT JOIN fp_professionals p ON p.id=a.professional_id AND p.business_id=a.business_id
                WHERE a.business_id=? AND a.local_day=? AND a.status IN ('booked','checked_in')
                ORDER BY a.local_time""",(bid,start)).fetchall()
            staff={x['ticket_id']:x['professional'] for x in appointments if x['ticket_id']}
            def administrative_ticket(x):
                result=ticket_admin(x)
                result['paid']=x['id'] in paid_ids
                result['professional']=staff.get(x['id'])
                result['day']=x['day']
                return result
            return {'settings':s,'counts':counts(con,bid),'active':[administrative_ticket(x) for x in rows],
                    'recent':[administrative_ticket(x) for x in recent],
                    'pending':[administrative_ticket(x) for x in pending],
                    'today':start,'served':served,
                    'bookings':[dict(x) for x in appointments if x['status']=='booked']}

    @app.put('/api/flowpass/businesses/{bid}/settings')
    def flowpass_configure(bid:str,body:QueueSettings,request:Request):
        user,_=require_business(request,bid,('owner',))
        if require_license is not None:require_license(bid)
        with connection() as con:
            con.execute('INSERT INTO flowpass_settings(business_id,enabled,business_type,service_minutes,stations,services,updated_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(business_id) DO UPDATE SET enabled=excluded.enabled,business_type=excluded.business_type,service_minutes=excluded.service_minutes,stations=excluded.stations,services=excluded.services,updated_at=excluded.updated_at',
                (bid,int(body.enabled),body.business_type,body.service_minutes,body.stations,json.dumps(body.services,ensure_ascii=False),now()))
            audit(con,bid,user['id'],'flowpass_settings',body.model_dump())
        return {'settings':body.model_dump()}

    @app.post('/api/flowpass/businesses/{bid}/next')
    def flowpass_next(bid:str,request:Request):
        user,_=require_business(request,bid,('owner','cashier'))
        if require_license is not None:require_license(bid)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            cleanup(con,bid)
            settings=get_settings(con,bid)
            if not settings['enabled']:raise HTTPException(409,'Activa FlowPass antes de llamar')
            busy=con.execute("SELECT COUNT(*) FROM flowpass_tickets WHERE business_id=? AND status IN ('called','serving')",(bid,)).fetchone()[0]
            if busy>=settings['stations']:raise HTTPException(409,'Todos los puestos están ocupados; finaliza una atención')
            row=con.execute("SELECT * FROM flowpass_tickets WHERE business_id=? AND status='waiting' ORDER BY created_at,id LIMIT 1",(bid,)).fetchone()
            if not row:raise HTTPException(409,'No hay personas en espera')
            con.execute("UPDATE flowpass_tickets SET status='called',updated_at=? WHERE id=? AND status='waiting'",(now(),row['id']))
            audit(con,bid,user['id'],'flowpass_called',{'number':row['number'],'ticket_id':row['id']})
            return {'ticket':ticket_admin(con.execute('SELECT * FROM flowpass_tickets WHERE id=?',(row['id'],)).fetchone())}

    @app.post('/api/flowpass/businesses/{bid}/tickets/{iid}/call')
    def flowpass_call_ticket(bid:str,iid:str,request:Request):
        user,_=require_business(request,bid,('owner','cashier'))
        if require_license is not None:require_license(bid)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            settings=get_settings(con,bid)
            if not settings['enabled']:raise HTTPException(409,'FlowPass está cerrado para nuevos turnos')
            busy=con.execute("SELECT COUNT(*) FROM flowpass_tickets WHERE business_id=? AND status IN ('called','serving')",(bid,)).fetchone()[0]
            if busy>=settings['stations']:raise HTTPException(409,'Todos los puestos están ocupados; finaliza una atención')
            row=con.execute('SELECT * FROM flowpass_tickets WHERE id=? AND business_id=?',(iid,bid)).fetchone()
            if not row:raise HTTPException(404,'Turno inexistente')
            if row['status']!='waiting':raise HTTPException(409,'Este turno ya no está en espera')
            con.execute("UPDATE flowpass_tickets SET status='called',updated_at=? WHERE id=? AND status='waiting'",(now(),iid))
            audit(con,bid,user['id'],'flowpass_called',{'number':row['number'],'ticket_id':iid,'manual_selection':True})
            return {'ticket':ticket_admin(con.execute('SELECT * FROM flowpass_tickets WHERE id=?',(iid,)).fetchone())}

    @app.post('/api/flowpass/businesses/{bid}/tickets/{iid}/action')
    def flowpass_action(bid:str,iid:str,body:QueueAction,request:Request):
        user,_=require_business(request,bid,('owner','cashier'))
        if require_license is not None:require_license(bid)
        transitions={'start':('called','serving'),'finish':('serving','done'),
                     'absent':('called','absent'),'cancel':('waiting','cancelled')}
        old,new=transitions[body.action]
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            row=con.execute('SELECT * FROM flowpass_tickets WHERE id=? AND business_id=?',(iid,bid)).fetchone()
            if not row:raise HTTPException(404,'Turno inexistente')
            if row['status']!=old:raise HTTPException(409,'La acción no corresponde al estado actual')
            con.execute('UPDATE flowpass_tickets SET status=?,updated_at=? WHERE id=?',(new,now(),iid))
            audit(con,bid,user['id'],'flowpass_'+body.action,{'number':row['number'],'ticket_id':iid})
            return {'ticket':ticket_admin(con.execute('SELECT * FROM flowpass_tickets WHERE id=?',(iid,)).fetchone())}

    @app.get('/flowpass_reference_v43.css')
    def flowpass_reference_v43_css():
        return FileResponse(web_dir/'flowpass_reference_v43.css',media_type='text/css',
                            headers={'Cache-Control':'no-cache, must-revalidate'})

    @app.get('/flowpass_reference_v43.js')
    def flowpass_reference_v43_js():
        return FileResponse(web_dir/'flowpass_reference_v43.js',media_type='application/javascript',
                            headers={'Cache-Control':'no-cache, must-revalidate'})

    @app.get('/flowpass_redesign_v1.css')
    def flowpass_redesign_v1_css():
        return FileResponse(web_dir/'flowpass_redesign_v1.css',media_type='text/css',
                            headers={'Cache-Control':'no-cache, must-revalidate'})

    @app.get('/flowpass_redesign_v2.css')
    def flowpass_redesign_v2_css():
        return FileResponse(web_dir/'flowpass_redesign_v2.css',media_type='text/css',
                            headers={'Cache-Control':'no-cache, must-revalidate'})

    @app.get('/flowpass-panel')
    def flowpass_panel():return FileResponse(web_dir/'flowpass_panel.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
    @app.get('/flowpass/{slug}')
    def flowpass_client(slug:str):return FileResponse(web_dir/'flowpass_cliente.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
