"""Private commercial catalogue: all writes are authenticated and versioned.

The five product identities/permissions are fixed in code. Admin can edit prices,
marketing text, employee allocations and availability for NEW activation codes.
Each issued code and redeemed licence has immutable monetary/seat snapshots.
"""
from __future__ import annotations
import json
from datetime import datetime, timezone
from fastapi import Request, HTTPException
from pydantic import BaseModel, Field
from commercial_plans import PLANS
from feature_access import paid_until_utc, utc_now

class Change(BaseModel):
    price_mxn: int = Field(ge=0,le=1000000)
    annual_price_mxn: int|None = Field(default=None,ge=0,le=12000000)
    included_employees: int|None = Field(default=None,ge=1,le=10000)
    extra_price_mxn: int|None = Field(default=None,ge=0,le=100000)
    kiosk_staff_limit: int|None = Field(default=None,ge=1,le=10000)
    features: list[str] = Field(min_length=1,max_length=15)
    available: bool
    revision: int = Field(ge=0)
    reason: str = Field(min_length=5,max_length=240)

def prepare(connection):
    with connection() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS plan_catalog_settings(
        plan_id TEXT PRIMARY KEY,price_mxn INTEGER NOT NULL,included_employees INTEGER,
        extra_price_mxn INTEGER,features_json TEXT NOT NULL,available INTEGER NOT NULL,
        revision INTEGER NOT NULL,updated_at TEXT NOT NULL,updated_by TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS plan_catalog_history(
        id INTEGER PRIMARY KEY AUTOINCREMENT,plan_id TEXT NOT NULL,revision INTEGER NOT NULL,
        previous_json TEXT NOT NULL,new_json TEXT NOT NULL,reason TEXT NOT NULL,
        updated_at TEXT NOT NULL,updated_by TEXT NOT NULL);
        ''')
        cols={r['name'] for r in c.execute('PRAGMA table_info(plan_catalog_settings)')}
        if 'annual_price_mxn' not in cols:c.execute('ALTER TABLE plan_catalog_settings ADD COLUMN annual_price_mxn INTEGER')
        if 'kiosk_staff_limit' not in cols:c.execute('ALTER TABLE plan_catalog_settings ADD COLUMN kiosk_staff_limit INTEGER')

def get_catalog(connection):
    with connection() as c:
        return catalog_in_transaction(c)

def catalog_in_transaction(c):
    values={k:{**v,'features':v['features'][:], 'available':True,'revision':0} for k,v in PLANS.items()}
    rows=c.execute('SELECT * FROM plan_catalog_settings').fetchall()
    for r in rows:
        if r['plan_id'] not in values:continue
        values[r['plan_id']].update(annual_price_mxn=r['annual_price_mxn'] if r['annual_price_mxn'] is not None else PLANS[r['plan_id']]['annual_price_mxn'],price_mxn=r['price_mxn'],included_employees=r['included_employees'],
          extra_price_mxn=r['extra_price_mxn'],kiosk_staff_limit=(r['kiosk_staff_limit'] if r['kiosk_staff_limit'] is not None else PLANS[r['plan_id']].get('kiosk_staff_limit')),features=json.loads(r['features_json']),
          available=bool(r['available']),revision=r['revision'])
    # Normalize the approved new-offer rules, never rewrite issued snapshots.
    for p in values.values():
        if p['extra_price_mxn'] is None:p['extra_price_mxn']=49
    combo=values['combo_pro_negocio']
    combo['included_employees']=combo['kiosk_staff_limit']
    return values

def attach_plan_management(app,connection,platform_auth):
    prepare(connection)
    @app.get('/api/platform/plans')
    def admin_catalog(request:Request):
        platform_auth(request)
        catalog=get_catalog(connection)
        with connection() as c:
            rows=c.execute('SELECT plan,status,paid_until FROM commercial_licenses WHERE is_trial=0').fetchall()
            codes=c.execute('SELECT plan FROM commercial_codes WHERE redeemed_at IS NULL AND revoked_at IS NULL').fetchall()
        for key,p in catalog.items():
            p['id']=key
            p['subscribers']=sum(r['plan']==key and r['status']=='active' and (paid_until_utc(r['paid_until']) or utc_now())>utc_now() for r in rows)
            p['pending_codes']=sum(r['plan']==key for r in codes)
            p['identity_locked']=True
        return {'currency':'MXN','plans':catalog,'policy':'Solo afecta a códigos emitidos en el futuro; las licencias ya emitidas mantienen precio y cupos.'}

    @app.get('/api/platform/plans/history')
    def history(request:Request):
        platform_auth(request)
        with connection() as c:
            rows=c.execute('SELECT plan_id,revision,previous_json,new_json,reason,updated_at,updated_by FROM plan_catalog_history ORDER BY id DESC LIMIT 100').fetchall()
        return {'history':[dict(r)|{'previous':json.loads(r['previous_json']),'new':json.loads(r['new_json'])} for r in rows]}

    @app.put('/api/platform/plans/{plan_id}')
    def edit(plan_id:str,data:Change,request:Request):
        who=platform_auth(request)
        if plan_id not in PLANS:raise HTTPException(404,'Plan no encontrado')
        original=PLANS[plan_id]
        if (original['included_employees'] is None and data.included_employees is not None or
            original['included_employees'] is not None and data.included_employees is None or
            (original['extra_price_mxn'] is None)!=(data.extra_price_mxn is None)):
            raise HTTPException(422,'No se puede cambiar el tipo de producto ni activar cupos extra en planes que no los tienen')
        if bool(original['orders']) != (data.kiosk_staff_limit is not None) and data.kiosk_staff_limit is not None:
            raise HTTPException(422,'Cupos KiosTap solo corresponden a planes con pedidos')
        clean=[v.strip() for v in data.features]
        if any(not v or len(v)>120 for v in clean):raise HTTPException(422,'Las funciones deben tener entre 1 y 120 caracteres')
        with connection() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM plan_catalog_settings WHERE plan_id=?',(plan_id,)).fetchone()
            prior={'price_mxn':r['price_mxn'],'included_employees':r['included_employees'],'extra_price_mxn':r['extra_price_mxn'],'kiosk_staff_limit':(r['kiosk_staff_limit'] if r['kiosk_staff_limit'] is not None else original.get('kiosk_staff_limit')),'features':json.loads(r['features_json']),'available':bool(r['available']),'revision':r['revision']} if r else {
              'price_mxn':original['price_mxn'],'included_employees':original['included_employees'],
              'extra_price_mxn':original['extra_price_mxn'],'kiosk_staff_limit':original.get('kiosk_staff_limit'),'features':original['features'],'available':True,'revision':0}
            prior['annual_price_mxn']=r['annual_price_mxn'] if r and r['annual_price_mxn'] is not None else original['annual_price_mxn']
            if prior['revision']!=data.revision:raise HTTPException(409,'El plan cambió desde que lo abriste. Actualiza y vuelve a intentarlo')
            kiosk_cap=(data.kiosk_staff_limit if data.kiosk_staff_limit is not None else prior['kiosk_staff_limit'])
            if plan_id=='combo_pro_negocio' and data.included_employees!=kiosk_cap:
                raise HTTPException(422,'Business tiene un único cupo compartido: ambos límites deben coincidir')
            next_values={'kiosk_staff_limit':kiosk_cap,'price_mxn':data.price_mxn,'included_employees':data.included_employees,
              'extra_price_mxn':data.extra_price_mxn,'features':clean,'available':data.available,'revision':data.revision+1}
            next_values['annual_price_mxn']=prior['annual_price_mxn'] if data.annual_price_mxn is None else data.annual_price_mxn
            if all(prior[k]==next_values[k] for k in ('annual_price_mxn','price_mxn','included_employees','extra_price_mxn','kiosk_staff_limit','features','available')):
                raise HTTPException(409,'No hay cambios para guardar')
            when=datetime.now(timezone.utc).isoformat()
            c.execute('''INSERT INTO plan_catalog_settings(plan_id,price_mxn,included_employees,extra_price_mxn,kiosk_staff_limit,features_json,available,revision,updated_at,updated_by)
              VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(plan_id) DO UPDATE SET price_mxn=excluded.price_mxn,
              included_employees=excluded.included_employees,extra_price_mxn=excluded.extra_price_mxn,kiosk_staff_limit=excluded.kiosk_staff_limit,
              features_json=excluded.features_json,available=excluded.available,revision=excluded.revision,
              updated_at=excluded.updated_at,updated_by=excluded.updated_by''',
              (plan_id,data.price_mxn,data.included_employees,data.extra_price_mxn,kiosk_cap,json.dumps(clean,ensure_ascii=False),int(data.available),data.revision+1,when,who['id']))
            c.execute('UPDATE plan_catalog_settings SET annual_price_mxn=? WHERE plan_id=?',(next_values['annual_price_mxn'],plan_id))
            c.execute('INSERT INTO plan_catalog_history(plan_id,revision,previous_json,new_json,reason,updated_at,updated_by) VALUES(?,?,?,?,?,?,?)',
              (plan_id,data.revision+1,json.dumps(prior,ensure_ascii=False),json.dumps(next_values,ensure_ascii=False),data.reason.strip(),when,who['id']))
        return {'ok':True,'plan_id':plan_id,'revision':data.revision+1}
