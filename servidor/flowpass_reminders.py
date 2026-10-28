"""FlowPass v0.23: reminder planning/queue. No automatic outbound provider configured.
Authenticated business members can prepare WhatsApp messages and attest manual sending.
"""
from __future__ import annotations
from datetime import date, datetime, timedelta, timezone
from fastapi import HTTPException, Request, Query
from pydantic import BaseModel
from typing import Literal

class ReminderMark(BaseModel):
    action: Literal['marked_sent','clear']

class ReminderPrefs(BaseModel):
    enabled: bool = True
    first_hours: Literal[12, 24, 48] = 24
    second_hours: Literal[1, 2, 4] = 2

def attach_flowpass_reminders(app,connection,require_business,require_license,audit,now):
    with connection() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS fp_reminder_preferences(
          business_id TEXT PRIMARY KEY,enabled INTEGER NOT NULL DEFAULT 1,
          first_hours INTEGER NOT NULL DEFAULT 24,second_hours INTEGER NOT NULL DEFAULT 2,
          updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS fp_reminder_stage_marks(
          business_id TEXT NOT NULL,appointment_id TEXT NOT NULL,stage_hours INTEGER NOT NULL,
          appointment_start_utc TEXT NOT NULL,marked_at TEXT NOT NULL,marked_by TEXT NOT NULL,
          PRIMARY KEY(business_id,appointment_id,stage_hours,appointment_start_utc));
        CREATE INDEX IF NOT EXISTS ix_fp_reminder_stage_business ON fp_reminder_stage_marks(business_id,appointment_id);
        ''')

    def auth(req,bid,owner=False):
        user,_=require_business(req,bid,('owner',) if owner else ('owner','cashier'))
        require_license(bid)
        return user

    def prefs(db,bid):
        r=db.execute('SELECT * FROM fp_reminder_preferences WHERE business_id=?',(bid,)).fetchone()
        if r:return {'enabled':bool(r['enabled']),'first_hours':r['first_hours'],'second_hours':r['second_hours']}
        return ReminderPrefs().model_dump()

    @app.get('/api/flowpass/businesses/{bid}/appointments/reminders/preferences')
    def get_preferences(bid:str,request:Request):
        auth(request,bid)
        with connection() as db:return {**prefs(db,bid),'automatic_delivery_enabled':False,'channel':'manual_whatsapp'}

    @app.put('/api/flowpass/businesses/{bid}/appointments/reminders/preferences')
    def put_preferences(bid:str,body:ReminderPrefs,request:Request):
        user=auth(request,bid,owner=True)
        if body.first_hours<=body.second_hours:raise HTTPException(422,'Primer aviso debe ser anterior al segundo')
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('''INSERT INTO fp_reminder_preferences VALUES(?,?,?,?,?)
            ON CONFLICT(business_id) DO UPDATE SET enabled=excluded.enabled,first_hours=excluded.first_hours,
            second_hours=excluded.second_hours,updated_at=excluded.updated_at''',
            (bid,int(body.enabled),body.first_hours,body.second_hours,now()))
            audit(db,bid,user['id'],'flowpass_reminder_preferences_updated',body.model_dump())
        return {**body.model_dump(),'automatic_delivery_enabled':False}

    @app.get('/api/flowpass/businesses/{bid}/appointments/reminders')
    def reminders(bid:str,request:Request,day:date):
        auth(request,bid)
        with connection() as db:
            rows=db.execute('''SELECT a.id,a.customer,a.service_name,a.local_day,a.local_time,a.start_utc,
                      a.status,a.confirmation_state,a.contact_phone,a.reminder_consent,a.reminder_marked_at,
                      p.name AS professional FROM fp_appointments a
                      JOIN fp_professionals p ON p.id=a.professional_id AND p.business_id=a.business_id
                      WHERE a.business_id=? AND a.local_day=? ORDER BY a.start_utc''',(bid,day.isoformat())).fetchall()
        return {'day':day.isoformat(),'automatic_delivery_enabled':False,'appointments':[
            {**dict(a),'reminder_consent':bool(a['reminder_consent']),
             'reminder_eligible':bool(a['reminder_consent'] and a['contact_phone'] and a['status']=='booked' and datetime.fromisoformat(a['start_utc'])>datetime.now(timezone.utc))}
            for a in rows]}

    @app.get('/api/flowpass/businesses/{bid}/appointments/reminders/queue')
    def reminder_queue(bid:str,request:Request,horizon_hours:int=Query(72,ge=24,le=336)):
        auth(request,bid)
        right_now=datetime.now(timezone.utc);cutoff=(right_now+timedelta(hours=horizon_hours)).isoformat()
        with connection() as db:
            config=prefs(db,bid)
            rows=db.execute('''SELECT a.id,a.customer,a.service_name,a.start_utc,a.local_day,a.local_time,
                 a.status,a.confirmation_state,a.contact_phone,a.reminder_consent,p.name AS professional
                 FROM fp_appointments a JOIN fp_professionals p ON p.id=a.professional_id AND p.business_id=a.business_id
                 WHERE a.business_id=? AND a.status='booked' AND a.start_utc>? AND a.start_utc<=?
                 ORDER BY a.start_utc LIMIT 250''',(bid,right_now.isoformat(),cutoff)).fetchall()
            marks=db.execute('SELECT * FROM fp_reminder_stage_marks WHERE business_id=?',(bid,)).fetchall()
        seen={(m['appointment_id'],m['stage_hours'],m['appointment_start_utc']):m['marked_at'] for m in marks}
        items=[]
        for a in rows:
            if not config['enabled'] or not a['reminder_consent'] or not a['contact_phone']:continue
            apstart=datetime.fromisoformat(a['start_utc'])
            for offset in (config['first_hours'],config['second_hours']):
                due=apstart-timedelta(hours=offset)
                mark=seen.get((a['id'],offset,a['start_utc']))
                items.append({'appointment_id':a['id'],'customer':a['customer'],'service_name':a['service_name'],
                     'professional':a['professional'],'local_day':a['local_day'],'local_time':a['local_time'],
                     'contact_phone':a['contact_phone'],'confirmation_state':a['confirmation_state'],
                     'stage_hours':offset,'due_at':due.isoformat(),
                     'status':'marked_manually' if mark else 'due' if due<=right_now else 'upcoming',
                     'marked_at':mark})
        return {'automatic_delivery_enabled':False,'channel':'manual_whatsapp','preferences':config,
                'items':items,'due_count':sum(i['status']=='due' for i in items)}

    @app.post('/api/flowpass/businesses/{bid}/appointments/reminders/queue/{aid}/{stage_hours}/mark')
    def mark_stage(bid:str,aid:str,stage_hours:int,body:ReminderMark,request:Request):
        user=auth(request,bid)
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            config=prefs(db,bid)
            if not config['enabled'] or stage_hours not in (config['first_hours'],config['second_hours']):
                raise HTTPException(409,'Etapa no disponible')
            a=db.execute('''SELECT start_utc,status,contact_phone,reminder_consent FROM fp_appointments
                            WHERE business_id=? AND id=?''',(bid,aid)).fetchone()
            if not a:raise HTTPException(404,'Cita inexistente')
            if a['status']!='booked' or not a['contact_phone'] or not a['reminder_consent'] or datetime.fromisoformat(a['start_utc'])<=datetime.now(timezone.utc):
                raise HTTPException(409,'No se puede marcar un recordatorio para esta cita')
            if body.action=='marked_sent':
                db.execute('''INSERT INTO fp_reminder_stage_marks VALUES(?,?,?,?,?,?)
                            ON CONFLICT(business_id,appointment_id,stage_hours,appointment_start_utc)
                            DO UPDATE SET marked_at=excluded.marked_at,marked_by=excluded.marked_by''',
                            (bid,aid,stage_hours,a['start_utc'],now(),user['id']))
            else:
                db.execute('DELETE FROM fp_reminder_stage_marks WHERE business_id=? AND appointment_id=? AND stage_hours=? AND appointment_start_utc=?',
                    (bid,aid,stage_hours,a['start_utc']))
            audit(db,bid,user['id'],'flowpass_manual_reminder_stage_updated',{'appointment_id':aid,'stage_hours':stage_hours,'action':body.action})
        return {'id':aid,'stage_hours':stage_hours,'manually_recorded':body.action=='marked_sent','delivery_verified':False}

    # Keep v0.22 legacy endpoint for backward-compatible clients.
    @app.post('/api/flowpass/businesses/{bid}/appointments/reminders/{aid}/mark')
    def mark_reminder(bid:str,aid:str,body:ReminderMark,request:Request):
        user=auth(request,bid)
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            a=db.execute('SELECT status,contact_phone,reminder_consent,start_utc FROM fp_appointments WHERE id=? AND business_id=?',(aid,bid)).fetchone()
            if not a:raise HTTPException(404,'Cita inexistente')
            if body.action=='marked_sent':
                if a['status']!='booked' or not a['contact_phone'] or not a['reminder_consent'] or datetime.fromisoformat(a['start_utc'])<=datetime.now(timezone.utc):
                    raise HTTPException(409,'No se puede marcar un recordatorio para esta cita')
            value=now() if body.action=='marked_sent' else None
            db.execute('UPDATE fp_appointments SET reminder_marked_at=? WHERE business_id=? AND id=?',(value,bid,aid))
            audit(db,bid,user['id'],'flowpass_reminder_manually_marked',{'appointment_id':aid,'action':body.action})
        return {'id':aid,'reminder_marked_at':value,'delivery_verified':False}
