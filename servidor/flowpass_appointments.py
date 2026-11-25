"""FlowPass v0.19: citas privadas y agenda por profesional; reutiliza cola QR.
Los clientes aún no reservan desde Internet: el personal registra citas desde el panel.
"""
from __future__ import annotations
import json, os, re, secrets, sqlite3
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from uuid import uuid4
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field
from typing import Literal

TZ = ZoneInfo(os.getenv('MESA_BUSINESS_TIMEZONE', 'America/Mexico_City'))
DEFAULT_DAYS = [0,1,2,3,4,5]  # Lun-Sáb, domingo cerrado

def valid_clock(s):
    if not isinstance(s,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', s):
        raise HTTPException(422, 'La hora debe tener formato HH:MM')
    return s

class Professional(BaseModel):
    name: str = Field(min_length=2,max_length=70)
    days: list[int] = Field(default_factory=lambda: DEFAULT_DAYS[:],min_length=1,max_length=7)
    opens: str = '09:00'
    closes: str = '19:00'
    active: bool = True

class Booking(BaseModel):
    customer: str = Field(min_length=2,max_length=70)
    service_id: str = Field(min_length=1,max_length=70)
    professional_id: str = Field(min_length=1,max_length=70)
    day: date
    start_time: str
    note: str = Field(default='',max_length=250)
    contact_phone: str = Field(default='',max_length=20)
    reminder_consent: bool = False

class BookingAction(BaseModel):
    action: str = Field(pattern='^(cancel|checkin|no_show)$')

class StaffBlock(BaseModel):
    professional_id: str = Field(min_length=1,max_length=70)
    kind: Literal['break','timeoff']
    days: list[int] = Field(default_factory=list,max_length=7)
    opens: str = '13:00'
    closes: str = '14:00'
    first_day: date | None = None
    last_day: date | None = None
    reason: str = Field(default='',max_length=100)

class MoveAppointment(BaseModel):
    professional_id: str = Field(min_length=1,max_length=70)
    day: date
    start_time: str

def blocked_by_staff(db,bid,pid,day,start_time,end_time):
    """Include recurring breaks and all-day absences in private and public availability."""
    for block in db.execute('SELECT * FROM fp_staff_blocks WHERE business_id=? AND professional_id=?',(bid,pid)):
        if block['kind']=='timeoff':
            if block['first_day']<=day.isoformat()<=block['last_day']:
                return True
        elif day.weekday() in json.loads(block['days_json']):
            if start_time<block['closes'] and end_time>block['opens']:
                return True
    return False

def attach_flowpass_appointments(app,connection,require_business,require_license,audit,now):
    with connection() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS fp_professionals(
          id TEXT PRIMARY KEY, business_id TEXT NOT NULL,name TEXT NOT NULL,
          days_json TEXT NOT NULL,opens TEXT NOT NULL,closes TEXT NOT NULL,
          active INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_fp_pro_business ON fp_professionals(business_id);
        CREATE TABLE IF NOT EXISTS fp_staff_blocks(
          id TEXT PRIMARY KEY,business_id TEXT NOT NULL,professional_id TEXT NOT NULL,
          kind TEXT NOT NULL,days_json TEXT NOT NULL DEFAULT '[]',opens TEXT NOT NULL DEFAULT '',closes TEXT NOT NULL DEFAULT '',
          first_day TEXT NOT NULL DEFAULT '',last_day TEXT NOT NULL DEFAULT '',reason TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_fp_staff_blocks ON fp_staff_blocks(business_id,professional_id);
        CREATE TABLE IF NOT EXISTS fp_appointments(
          id TEXT PRIMARY KEY,business_id TEXT NOT NULL,professional_id TEXT NOT NULL,
          customer TEXT NOT NULL,service_id TEXT NOT NULL,service_name TEXT NOT NULL,
          start_utc TEXT NOT NULL,end_utc TEXT NOT NULL,local_day TEXT NOT NULL,
          local_time TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'booked',
          ticket_id TEXT, created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_fp_appointment_staff ON fp_appointments(business_id,professional_id,start_utc,end_utc);
        CREATE UNIQUE INDEX IF NOT EXISTS ix_fp_appointment_ticket ON fp_appointments(ticket_id) WHERE ticket_id IS NOT NULL;
        ''')

    def auth(req,bid,owner=False):
        user,member=require_business(req,bid,('owner',) if owner else ('owner','cashier'))
        try:require_license(bid)
        except HTTPException:
            if req.method!='GET' or req.url.path!=f'/api/flowpass/businesses/{bid}/appointments' or member['role']!='owner':raise
            require_license(bid,read_only=True)
        return user

    def schedule(body):
        days=body.days
        if len(days)!=len(set(days)) or any(type(x) is not int or x<0 or x>6 for x in days):
            raise HTTPException(422,'Días de semana inválidos')
        opens,closes=valid_clock(body.opens),valid_clock(body.closes)
        if closes<=opens:raise HTTPException(422,'El cierre debe ser después de la apertura')
        return json.dumps(sorted(days)),opens,closes

    @app.get('/api/flowpass/businesses/{bid}/appointments')
    def overview(bid:str,request:Request,day:str=''):
        auth(request,bid)
        if day:
            try: filter_day=date.fromisoformat(day).isoformat()
            except ValueError:raise HTTPException(422,'Fecha inválida')
        else:filter_day=datetime.now(TZ).date().isoformat()
        with connection() as db:
            staff=[dict(r) for r in db.execute('SELECT * FROM fp_professionals WHERE business_id=? ORDER BY name',(bid,))]
            for s in staff:
                s['days']=json.loads(s.pop('days_json'));s['active']=bool(s['active'])
            a=[dict(r) for r in db.execute('SELECT * FROM fp_appointments WHERE business_id=? AND local_day=? ORDER BY start_utc,created_at',(bid,filter_day))]
            blocks=[dict(r) for r in db.execute('SELECT * FROM fp_staff_blocks WHERE business_id=? ORDER BY created_at',(bid,))]
            for b in blocks:b['days']=json.loads(b.pop('days_json'))
            return {'day':filter_day,'timezone':str(TZ),'professionals':staff,'appointments':a,'blocks':blocks}

    @app.post('/api/flowpass/businesses/{bid}/appointments/professionals',status_code=201)
    def add_professional(bid:str,body:Professional,request:Request):
        user=auth(request,bid,owner=True)
        days,opens,closes=schedule(body);name=body.name.strip()
        if len(name)<2:raise HTTPException(422,'Nombre corto')
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT COUNT(*) FROM fp_professionals WHERE business_id=?',(bid,)).fetchone()[0]>=30:
                raise HTTPException(409,'Máximo de 30 profesionales')
            pid=str(uuid4())
            db.execute('INSERT INTO fp_professionals VALUES (?,?,?,?,?,?,?,?)',(pid,bid,name,days,opens,closes,int(body.active),now()))
            audit(db,bid,user['id'],'flowpass_professional_created',{'id':pid})
        return {'id':pid,'name':name}

    @app.put('/api/flowpass/businesses/{bid}/appointments/professionals/{pid}')
    def edit_professional(bid:str,pid:str,body:Professional,request:Request):
        user=auth(request,bid,owner=True)
        days,opens,closes=schedule(body);name=body.name.strip()
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            count=db.execute('UPDATE fp_professionals SET name=?,days_json=?,opens=?,closes=?,active=? WHERE business_id=? AND id=?',(name,days,opens,closes,int(body.active),bid,pid)).rowcount
            if count!=1:raise HTTPException(404,'Profesional inexistente')
            audit(db,bid,user['id'],'flowpass_professional_updated',{'id':pid})
        return {'id':pid,'name':name}

    @app.post('/api/flowpass/businesses/{bid}/appointments/blocks',status_code=201)
    def add_staff_block(bid:str,body:StaffBlock,request:Request):
        user=auth(request,bid,owner=True)
        reason=body.reason.strip()
        if body.kind=='break':
            days=body.days
            if not days or len(days)!=len(set(days)) or any(type(d)!=int or d<0 or d>6 for d in days):
                raise HTTPException(422,'Selecciona los días del descanso')
            opens,closes=valid_clock(body.opens),valid_clock(body.closes)
            if closes<=opens:raise HTTPException(422,'El descanso debe terminar después de empezar')
            start_day=end_day=''
        else:
            if not body.first_day or not body.last_day:raise HTTPException(422,'Indica las fechas de ausencia')
            if body.first_day>body.last_day or (body.last_day-body.first_day).days>60:
                raise HTTPException(422,'La ausencia no puede superar 61 días')
            if body.last_day<datetime.now(TZ).date() or body.first_day>datetime.now(TZ).date()+timedelta(days=90):
                raise HTTPException(422,'Ausencia fuera del periodo permitido')
            start_day,end_day=body.first_day.isoformat(),body.last_day.isoformat()
            days=[];opens=closes=''
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            pro=db.execute('SELECT 1 FROM fp_professionals WHERE business_id=? AND id=?',(bid,body.professional_id)).fetchone()
            if not pro:raise HTTPException(404,'Profesional inexistente')
            if db.execute('SELECT COUNT(*) FROM fp_staff_blocks WHERE business_id=?',(bid,)).fetchone()[0]>=250:
                raise HTTPException(409,'Límite de 250 bloqueos por negocio')
            # Don't strand appointments: owner must reschedule appointments before blocking time.
            appointments=db.execute('''SELECT local_day,local_time,end_utc FROM fp_appointments
                WHERE business_id=? AND professional_id=? AND status IN ('booked','checked_in')''',(bid,body.professional_id)).fetchall()
            for ap in appointments:
                if ap['local_day']<datetime.now(TZ).date().isoformat():continue
                d=date.fromisoformat(ap['local_day']);end=datetime.fromisoformat(ap['end_utc']).astimezone(TZ).strftime('%H:%M')
                if (body.kind=='timeoff' and start_day<=ap['local_day']<=end_day) or (body.kind=='break' and d.weekday() in days and ap['local_time']<closes and end>opens):
                    raise HTTPException(409,'Primero reprograma las citas afectadas antes de bloquear este horario')
            key=str(uuid4())
            db.execute('''INSERT INTO fp_staff_blocks(id,business_id,professional_id,kind,days_json,opens,closes,first_day,last_day,reason,created_at)
                         VALUES(?,?,?,?,?,?,?,?,?,?,?)''',(key,bid,body.professional_id,body.kind,json.dumps(sorted(days)),opens,closes,start_day,end_day,reason,now()))
            audit(db,bid,user['id'],'flowpass_staff_block_created',{'id':key,'kind':body.kind})
        return {'id':key,'kind':body.kind}

    @app.delete('/api/flowpass/businesses/{bid}/appointments/blocks/{block_id}')
    def delete_staff_block(bid:str,block_id:str,request:Request):
        user=auth(request,bid,owner=True)
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('DELETE FROM fp_staff_blocks WHERE id=? AND business_id=?',(block_id,bid)).rowcount!=1:
                raise HTTPException(404,'Bloqueo inexistente')
            audit(db,bid,user['id'],'flowpass_staff_block_removed',{'id':block_id})
        return {'status':'removed'}

    @app.post('/api/flowpass/businesses/{bid}/appointments/{aid}/reschedule')
    def reschedule_appointment(bid:str,aid:str,body:MoveAppointment,request:Request):
        user=auth(request,bid)
        clk=valid_clock(body.start_time)
        today=datetime.now(TZ).date()
        if body.day<today or body.day>today+timedelta(days=60):
            raise HTTPException(422,'Solo se admiten citas entre hoy y 60 días después')
        naive=datetime.combine(body.day,time.fromisoformat(clk)); local=naive.replace(tzinfo=TZ)
        if local.astimezone(timezone.utc).astimezone(TZ).replace(tzinfo=None)!=naive:
            raise HTTPException(422,'Hora local inexistente')
        if local.astimezone(timezone.utc)<=datetime.now(timezone.utc):
            raise HTTPException(422,'La nueva hora debe ser futura')
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            ap=db.execute('SELECT * FROM fp_appointments WHERE business_id=? AND id=?',(bid,aid)).fetchone()
            if not ap:raise HTTPException(404,'Cita inexistente')
            if ap['status']!='booked':raise HTTPException(409,'Solo se reprograman citas reservadas')
            pro=db.execute('SELECT * FROM fp_professionals WHERE business_id=? AND id=? AND active=1',(bid,body.professional_id)).fetchone()
            if not pro:raise HTTPException(422,'Profesional no disponible')
            if body.day.weekday() not in json.loads(pro['days_json']):
                raise HTTPException(409,'No trabaja ese día')
            service=db.execute('SELECT minutes FROM fp_services WHERE business_id=? AND id=?',(bid,ap['service_id'])).fetchone()
            if not service:raise HTTPException(409,'El servicio original ya no existe')
            end=local+timedelta(minutes=int(service['minutes']))
            if clk<pro['opens'] or end.date()!=body.day or end.strftime('%H:%M')>pro['closes']:
                raise HTTPException(409,'Fuera de la jornada')
            if blocked_by_staff(db,bid,body.professional_id,body.day,clk,end.strftime('%H:%M')):
                raise HTTPException(409,'El profesional tiene un descanso o ausencia')
            start_utc=local.astimezone(timezone.utc).isoformat();end_utc=end.astimezone(timezone.utc).isoformat()
            collision=db.execute('''SELECT 1 FROM fp_appointments WHERE business_id=? AND professional_id=? AND id!=?
                              AND status IN ('booked','checked_in') AND start_utc<? AND end_utc>? LIMIT 1''',
                              (bid,body.professional_id,aid,end_utc,start_utc)).fetchone()
            if collision:raise HTTPException(409,'Ya existe una cita en ese horario')
            db.execute('''UPDATE fp_appointments SET professional_id=?,start_utc=?,end_utc=?,local_day=?,local_time=?,confirmation_state='pending',confirmed_at=NULL,reminder_marked_at=NULL,updated_at=? WHERE id=? AND business_id=?''',
                       (body.professional_id,start_utc,end_utc,body.day.isoformat(),clk,now(),aid,bid))
            audit(db,bid,user['id'],'flowpass_appointment_rescheduled',{'id':aid,'day':body.day.isoformat(),'time':clk})
        return {'id':aid,'day':body.day.isoformat(),'time':clk,'status':'booked','customer_notification_sent':False}

    @app.post('/api/flowpass/businesses/{bid}/appointments',status_code=201)
    def create_appointment(bid:str,body:Booking,request:Request):
        user=auth(request,bid)
        phone=body.contact_phone.strip()
        if phone and not re.fullmatch(r'\+?[0-9]{10,15}',phone):raise HTTPException(422,'Teléfono inválido')
        if body.reminder_consent and not phone:raise HTTPException(422,'Indica teléfono para avisos')
        if not body.reminder_consent:phone=''
        clk=valid_clock(body.start_time)
        today=datetime.now(TZ).date()
        if body.day<today or body.day>today+timedelta(days=60):
            raise HTTPException(422,'Solo se admiten citas entre hoy y 60 días después')
        naive=datetime.combine(body.day,time.fromisoformat(clk))
        start_local=naive.replace(tzinfo=TZ)
        # Reject nonexistent wall-clock times from DST transitions.
        if start_local.astimezone(timezone.utc).astimezone(TZ).replace(tzinfo=None)!=naive:
            raise HTTPException(422,'Hora local inexistente')
        start_utc=start_local.astimezone(timezone.utc)
        if start_utc <= datetime.now(timezone.utc):raise HTTPException(422,'La cita debe ser futura')
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            pro=db.execute('SELECT * FROM fp_professionals WHERE business_id=? AND id=? AND active=1',(bid,body.professional_id)).fetchone()
            if not pro:raise HTTPException(422,'Selecciona un profesional activo')
            if body.day.weekday() not in json.loads(pro['days_json']):
                raise HTTPException(409,'El profesional no trabaja ese día')
            svc=db.execute('SELECT * FROM fp_services WHERE business_id=? AND id=? AND enabled=1',(bid,body.service_id)).fetchone()
            if not svc or (svc['name']=='Atención general' and svc['price_cents']==0):raise HTTPException(422,'Servicio no disponible')
            duration=int(svc['minutes'])
            if duration<1 or duration>240:raise HTTPException(422,'Duración inválida')
            end_local=start_local+timedelta(minutes=duration)
            if clk<pro['opens'] or end_local.date()!=body.day or end_local.strftime('%H:%M')>pro['closes']:
                raise HTTPException(409,'El servicio no cabe dentro del horario del profesional')
            if blocked_by_staff(db,bid,body.professional_id,body.day,clk,end_local.strftime('%H:%M')):
                raise HTTPException(409,'El profesional tiene un descanso o ausencia')
            end_utc=end_local.astimezone(timezone.utc)
            occupied=db.execute("SELECT id FROM fp_appointments WHERE business_id=? AND professional_id=? AND status IN ('booked','checked_in') AND start_utc<? AND end_utc>? LIMIT 1",(bid,body.professional_id,end_utc.isoformat(),start_utc.isoformat())).fetchone()
            if occupied:raise HTTPException(409,'Ese horario ya está reservado con este profesional')
            id=str(uuid4());t=now()
            db.execute('INSERT INTO fp_appointments(id,business_id,professional_id,customer,service_id,service_name,start_utc,end_utc,local_day,local_time,note,status,created_at,updated_at,contact_phone,reminder_consent) VALUES (?,?,?,?,?,?,?,?,?,?,?,\'booked\',?,?,?,?)',
              (id,bid,body.professional_id,body.customer.strip(),body.service_id,svc['name'],start_utc.isoformat(),end_utc.isoformat(),body.day.isoformat(),clk,body.note.strip(),t,t,phone,int(body.reminder_consent)))
            audit(db,bid,user['id'],'flowpass_appointment_booked',{'id':id,'professional_id':body.professional_id,'day':body.day.isoformat()})
            return {'id':id,'status':'booked'}

    @app.post('/api/flowpass/businesses/{bid}/appointments/{aid}/action')
    def appointment_action(bid:str,aid:str,body:BookingAction,request:Request):
        user=auth(request,bid)
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            a=db.execute('SELECT * FROM fp_appointments WHERE id=? AND business_id=?',(aid,bid)).fetchone()
            if not a:raise HTTPException(404,'Cita inexistente')
            if a['status']!='booked':raise HTTPException(409,'La cita ya fue procesada')
            if body.action=='no_show':
                start=datetime.fromisoformat(a['start_utc'])
                if datetime.now(timezone.utc)<start+timedelta(minutes=15):
                    raise HTTPException(409,'Marca ausente después de 15 minutos del inicio')
                db.execute('UPDATE fp_appointments SET status=?,updated_at=? WHERE id=?',('no_show',now(),aid))
                audit(db,bid,user['id'],'flowpass_appointment_no_show',{'id':aid})
                return {'status':'no_show'}
            if body.action=='cancel':
                db.execute("UPDATE fp_appointments SET status=?,confirmation_state='cancelled',contact_phone='',reminder_consent=0,reminder_marked_at=NULL,updated_at=? WHERE id=?",('cancelled',now(),aid))
                audit(db,bid,user['id'],'flowpass_appointment_cancelled',{'id':aid})
                return {'status':'cancelled'}
            current=datetime.now(timezone.utc)
            start=datetime.fromisoformat(a['start_utc'])
            if current<start-timedelta(minutes=60) or current>start+timedelta(minutes=120):
                raise HTTPException(409,'El check-in solo está disponible desde 60 minutos antes hasta 120 minutos después')
            conf=db.execute('SELECT * FROM flowpass_settings WHERE business_id=?',(bid,)).fetchone()
            if not conf or not conf['enabled']:raise HTTPException(409,'Abre la fila FlowPass antes del check-in')
            allowed=json.loads(conf['services'])
            if a['service_name'] not in allowed:raise HTTPException(409,'El servicio ya no está disponible en la fila')
            day=current.astimezone(TZ).date().isoformat()
            num=db.execute('SELECT COALESCE(MAX(number),0)+1 FROM flowpass_tickets WHERE business_id=? AND day=?',(bid,day)).fetchone()[0]
            iid=str(uuid4());t=now()
            db.execute('INSERT INTO flowpass_tickets(id,business_id,day,number,service,name,status,client_key,token_hash,ip_hash,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
              (iid,bid,day,num,a['service_name'],a['customer'],'waiting',secrets.token_hex(32),'','',t,t))
            db.execute('UPDATE fp_appointments SET status=?,ticket_id=?,updated_at=? WHERE id=?',('checked_in',iid,t,aid))
            audit(db,bid,user['id'],'flowpass_appointment_checkin',{'id':aid,'ticket_id':iid,'number':num})
            return {'status':'checked_in','ticket':{'id':iid,'number':num,'service':a['service_name'],'name':a['customer']}}
