'''FlowPass v0.20 — reservation surface open to clients, scoped to licensed businesses.
All availability is advisory; POST rechecks inside BEGIN IMMEDIATE to avoid double booking.
Only a bearer receipt token grants access to a customer's reservation.
'''
from __future__ import annotations
import hashlib, hmac, json, secrets, re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from uuid import uuid4
from fastapi import HTTPException, Request, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from flowpass_appointments import TZ, valid_clock, blocked_by_staff

class PublicBooking(BaseModel):
    customer: str = Field(min_length=2, max_length=70)
    service_id: str = Field(min_length=1,max_length=70)
    professional_id: str = Field(min_length=1,max_length=70)
    day: date
    start_time: str
    client_key: str = Field(min_length=16,max_length=100,pattern=r'^[a-zA-Z0-9_-]+$')
    retry_secret: str = Field(default="", max_length=128, pattern=r"^(?:[a-zA-Z0-9_-]{32,128})?$")
    contact_phone: str = Field(default="",max_length=20)
    reminder_consent: bool = False


def attach_public_booking(app, connection, public_business, require_license, audit, now, web_dir):
    with connection() as db:
        cols={c['name'] for c in db.execute('PRAGMA table_info(fp_appointments)')}
        if 'public_token_hash' not in cols:
            db.execute('ALTER TABLE fp_appointments ADD COLUMN public_token_hash TEXT')
        if 'public_client_key' not in cols:
            db.execute('ALTER TABLE fp_appointments ADD COLUMN public_client_key TEXT')
        db.execute('CREATE UNIQUE INDEX IF NOT EXISTS ix_fp_public_booking_key ON fp_appointments(business_id, public_client_key) WHERE public_client_key IS NOT NULL')
        for name, definition in (
            ('public_retry_hash', 'TEXT'),
            ('public_request_hash', 'TEXT'),
            ('confirmation_state', "TEXT NOT NULL DEFAULT 'pending'"),
            ('confirmed_at', 'TEXT'),
            ('contact_phone', "TEXT NOT NULL DEFAULT ''"),
            ('reminder_consent', 'INTEGER NOT NULL DEFAULT 0'),
            ('reminder_marked_at', 'TEXT'),
        ):
            if name not in cols:
                db.execute(f'ALTER TABLE fp_appointments ADD COLUMN {name} {definition}')

    def business(slug):
        b=public_business(slug)
        require_license(b['id'])
        return b

    def catalog(db,bid):
        conf=db.execute('SELECT services FROM flowpass_settings WHERE business_id=?',(bid,)).fetchone()
        configured=json.loads(conf['services']) if conf else []
        services=[{'id':s['id'],'name':s['name'],'minutes':s['minutes'],'price_cents':s['price_cents']}
                  for s in db.execute('SELECT * FROM fp_services WHERE business_id=? AND enabled=1 ORDER BY name',(bid,))
                  if s['name'] in configured and not (s['name']=='Atención general' and int(s['price_cents'])==0) and 1<=int(s['minutes'])<=240]
        staff=[{'id':p['id'],'name':p['name'],'days':json.loads(p['days_json']), 'opens':p['opens'],'closes':p['closes']}
               for p in db.execute('SELECT * FROM fp_professionals WHERE business_id=? AND active=1 ORDER BY name',(bid,))]
        return services,staff

    def local_start(day,clk):
        valid_clock(clk)
        n=datetime.combine(day,time.fromisoformat(clk))
        local=n.replace(tzinfo=TZ)
        if local.astimezone(timezone.utc).astimezone(TZ).replace(tzinfo=None)!=n:
            raise HTTPException(422,'La hora no existe en la zona horaria del negocio')
        return local

    def slot_bounds(day,clk,svc,pro):
        local=local_start(day,clk)
        if day.weekday() not in pro['days']:
            raise HTTPException(409,'El profesional no trabaja ese día')
        end=local+timedelta(minutes=int(svc['minutes']))
        if clk<pro['opens'] or end.date()!=day or end.strftime('%H:%M')>pro['closes']:
            raise HTTPException(409,'Fuera del horario disponible')
        if local.astimezone(timezone.utc) <= datetime.now(timezone.utc)+timedelta(minutes=30):
            raise HTTPException(409,'Reserva con al menos 30 minutos de anticipación')
        return local.astimezone(timezone.utc).isoformat(),end.astimezone(timezone.utc).isoformat()

    def day_range(day):
        today=datetime.now(TZ).date()
        if day<today or day>today+timedelta(days=60):
            raise HTTPException(422,'Se admiten fechas desde hoy hasta 60 días después')

    def occupied(db,bid,pid,start,end):
        return db.execute("SELECT 1 FROM fp_appointments WHERE business_id=? AND professional_id=? AND status IN ('booked','checked_in') AND start_utc<? AND end_utc>? LIMIT 1",(bid,pid,end,start)).fetchone() is not None

    @app.get('/api/flowpass/public/{slug}/booking/catalog')
    def public_catalog(slug:str):
        b=business(slug)
        with connection() as db: services,professionals=catalog(db,b['id'])
        return {'business':{'name':b['name'],'slug':b['slug'],'color':b['color']},'timezone':str(TZ),
                'services':services,'professionals':professionals,'advance_days':60,'minimum_lead_minutes':30}

    @app.get('/api/flowpass/public/{slug}/booking/availability')
    def availability(slug:str,day:date,service_id:str,professional_id:str):
        b=business(slug);day_range(day)
        with connection() as db:
            services,pros=catalog(db,b['id'])
            svc=next((x for x in services if x['id']==service_id),None)
            pro=next((x for x in pros if x['id']==professional_id),None)
            if not svc or not pro:raise HTTPException(422,'Elige servicio y profesional disponibles')
            if day.weekday() not in pro['days']:return {'day':str(day),'slots':[],'timezone':str(TZ)}
            start_minutes=int(pro['opens'][:2])*60+int(pro['opens'][3:])
            end_minutes=int(pro['closes'][:2])*60+int(pro['closes'][3:])
            first=((start_minutes+14)//15)*15
            slots=[]
            for mins in range(first,end_minutes,15):
                if mins+int(svc['minutes'])>end_minutes:break
                clk=f'{mins//60:02d}:{mins%60:02d}'
                try: start,end=slot_bounds(day,clk,svc,pro)
                except HTTPException:continue
                local_end=datetime.fromisoformat(end).astimezone(TZ).strftime('%H:%M')
                if not blocked_by_staff(db,b['id'],professional_id,day,clk,local_end) and not occupied(db,b['id'],professional_id,start,end):slots.append(clk)
        return {'day':str(day),'slots':slots,'timezone':str(TZ)}

    @app.post('/api/flowpass/public/{slug}/booking/reservations',status_code=201)
    def book(slug:str,body:PublicBooking,request:Request):
        b=business(slug)
        if body.customer.strip()!=body.customer or len(body.customer.strip())<2:
            raise HTTPException(422,'Escribe un nombre válido')
        if len(body.customer.strip().split())>9:raise HTTPException(422,'Nombre demasiado largo')
        phone=body.contact_phone.strip()
        if phone and not re.fullmatch(r'\+?[0-9]{10,15}',phone):
            raise HTTPException(422,'Escribe un teléfono con 10 a 15 dígitos y código de país opcional')
        if body.reminder_consent and not phone:
            raise HTTPException(422,'Ingresa un teléfono para recibir recordatorios')
        if not body.reminder_consent:phone=''
        # The customer chooses 15-minute increments from the published availability.
        clk=valid_clock(body.start_time)
        if int(clk[:2])*60+int(clk[3:]) not in range(0,1440,15):
            raise HTTPException(422,'Selecciona uno de los horarios disponibles')
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            # Retry proof is separate from the public idempotency identifier.
            payload=body.model_dump(mode='json',exclude={'retry_secret'})
            fingerprint=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            proof=hashlib.sha256(body.retry_secret.encode()).hexdigest() if body.retry_secret else None
            token=(hmac.new(body.retry_secret.encode(),('booking:'+b['id']+':'+body.client_key).encode(),hashlib.sha256).hexdigest()
                   if body.retry_secret else secrets.token_urlsafe(36))
            previous=db.execute('SELECT * FROM fp_appointments WHERE business_id=? AND public_client_key=?',(b['id'],body.client_key)).fetchone()
            if previous:
                if not proof or not previous['public_retry_hash'] or not hmac.compare_digest(proof,previous['public_retry_hash']):
                    raise HTTPException(409,'Ya recibimos esta solicitud. Consulta tu comprobante guardado.')
                if not hmac.compare_digest(fingerprint,previous['public_request_hash'] or ''):
                    raise HTTPException(409,'La solicitud pendiente tiene otros datos; recupera primero su comprobante.')
                pro=db.execute('SELECT name FROM fp_professionals WHERE business_id=? AND id=?',(b['id'],previous['professional_id'])).fetchone()
                return {'id':previous['id'],'token':token,'status':previous['status'],'day':previous['local_day'],
                        'time':previous['local_time'],'service':previous['service_name'],'professional':pro['name'] if pro else '',
                        'business':b['name'],'confirmation_state':previous['confirmation_state'],'reminder_consent':bool(previous['reminder_consent'])}
            day_range(body.day)
            services,pros=catalog(db,b['id'])
            svc=next((x for x in services if x['id']==body.service_id),None)
            pro=next((x for x in pros if x['id']==body.professional_id),None)
            if not svc or not pro:raise HTTPException(422,'El servicio o profesional ya no está disponible')
            # Global, serialised uniqueness check: retries do not create extra appointments.
            if db.execute('SELECT 1 FROM fp_appointments WHERE business_id=? AND public_client_key=?',(b['id'],body.client_key)).fetchone():
                raise HTTPException(409,'Ya recibimos esta solicitud. Consulta tu comprobante guardado.')
            start,end=slot_bounds(body.day,clk,svc,pro)
            local_end=datetime.fromisoformat(end).astimezone(TZ).strftime('%H:%M')
            if blocked_by_staff(db,b['id'],body.professional_id,body.day,clk,local_end):
                raise HTTPException(409,'El profesional tiene un descanso o ausencia')
            if occupied(db,b['id'],body.professional_id,start,end):
                raise HTTPException(409,'Ese horario acaba de reservarse. Selecciona otro.')
            digest=hashlib.sha256(token.encode()).hexdigest()
            aid=str(uuid4());ts=now()
            db.execute('''INSERT INTO fp_appointments(id,business_id,professional_id,customer,service_id,service_name,start_utc,end_utc,local_day,local_time,note,status,created_at,updated_at,public_token_hash,public_client_key,contact_phone,reminder_consent)
              VALUES(?,?,?,?,?,?,?,?,?,?,?,'booked',?,?,?,?,?,?)''',(aid,b['id'],body.professional_id,body.customer,svc['id'],svc['name'],start,end,str(body.day),clk,'',ts,ts,digest,body.client_key,phone,int(body.reminder_consent)))
            db.execute('UPDATE fp_appointments SET public_retry_hash=?,public_request_hash=? WHERE id=?',(proof,fingerprint,aid))
            audit(db,b['id'],None,'flowpass_public_booking',{'appointment_id':aid,'day':str(body.day)})
        return {'id':aid,'token':token,'status':'booked','day':str(body.day),'time':clk,
                'service':svc['name'],'professional':pro['name'],'business':b['name'],'confirmation_state':'pending','reminder_consent':bool(body.reminder_consent)}

    def customer_receipt(slug,aid,token):
        b=business(slug)
        if len(token)<40 or len(token)>120:raise HTTPException(404,'Comprobante no encontrado')
        with connection() as db:
            row=db.execute('''SELECT a.*,p.name professional_name FROM fp_appointments a JOIN fp_professionals p ON a.professional_id=p.id
                              WHERE a.business_id=? AND a.id=? AND a.public_token_hash IS NOT NULL''',(b['id'],aid)).fetchone()
        if not row or not hmac.compare_digest(row['public_token_hash'],hashlib.sha256(token.encode()).hexdigest()):
            raise HTTPException(404,'Comprobante no encontrado')
        return b,dict(row)

    @app.get('/api/flowpass/public/{slug}/booking/reservations/{aid}')
    def booking_receipt(slug:str,aid:str,token:str=Header(default='',alias='X-Booking-Token')):
        b,a=customer_receipt(slug,aid,token)
        return {'id':a['id'],'status':a['status'],'customer':a['customer'],'business':b['name'],
                'day':a['local_day'],'time':a['local_time'],'service':a['service_name'],'professional':a['professional_name'],
                'confirmation_state':a['confirmation_state'],'reminder_consent':bool(a['reminder_consent'])}

    @app.post('/api/flowpass/public/{slug}/booking/reservations/{aid}/confirm')
    def booking_confirm(slug:str,aid:str,token:str=Header(default='',alias='X-Booking-Token')):
        b,_=customer_receipt(slug,aid,token)
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT status,start_utc,confirmation_state FROM fp_appointments WHERE id=? AND business_id=?',(aid,b['id'])).fetchone()
            if not row or row['status']!='booked':raise HTTPException(409,'Esta cita ya no está disponible para confirmar')
            if datetime.now(timezone.utc)>=datetime.fromisoformat(row['start_utc']):
                raise HTTPException(409,'No se puede confirmar una cita que ya comenzó')
            if row['confirmation_state']!='confirmed':
                db.execute('UPDATE fp_appointments SET confirmation_state=?,confirmed_at=?,updated_at=? WHERE id=? AND business_id=?',('confirmed',now(),now(),aid,b['id']))
                audit(db,b['id'],None,'flowpass_public_booking_confirmed',{'appointment_id':aid})
        return {'id':aid,'confirmation_state':'confirmed'}

    @app.post('/api/flowpass/public/{slug}/booking/reservations/{aid}/cancel')
    def booking_cancel(slug:str,aid:str,token:str=Header(default='',alias='X-Booking-Token')):
        b,a=customer_receipt(slug,aid,token)
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT status,start_utc FROM fp_appointments WHERE business_id=? AND id=?',(b['id'],aid)).fetchone()
            if row['status']!='booked':raise HTTPException(409,'Esta cita ya fue atendida o cancelada')
            if datetime.now(timezone.utc)>=datetime.fromisoformat(row['start_utc'])-timedelta(minutes=60):
                raise HTTPException(409,'Para cancelar durante la última hora contacta al establecimiento')
            db.execute("UPDATE fp_appointments SET status=?,confirmation_state=?,contact_phone='',reminder_consent=0,reminder_marked_at=NULL,updated_at=? WHERE id=? AND business_id=?",('cancelled','cancelled',now(),aid,b['id']))
            audit(db,b['id'],None,'flowpass_public_booking_cancelled',{'appointment_id':aid})
        return {'status':'cancelled'}

    @app.get('/flowpass-reservar/{slug}')
    def public_booking_page(slug:str):
        return FileResponse(web_dir/'flowpass_reservar.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
