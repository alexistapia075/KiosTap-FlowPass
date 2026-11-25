"""KiosTap/FlowPass commercial plans; server-side codes and FlowPass seat entitlements.

Every code is single-use, company-bound and generated from cryptographic randomness.
Pricing is a catalog, NOT a payment processor; only platform administrators issue codes
once a payment is checked outside the application.
"""
from __future__ import annotations
import base64, hashlib, re, secrets, sqlite3, time
from datetime import timedelta
from uuid import uuid4
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field
from feature_access import utc_now, paid_until_utc, license_phase

PLANS = {
 'flowpass_solo': {'name':'FlowPass Essential','price_mxn':249,'annual_price_mxn':2690,'flowpass':'solo','orders':False,'included_employees':1,'extra_price_mxn':49,'features':['Agenda y reservas','Cobros y caja','Clientes y servicios','Estadísticas básicas']},
 'flowpass_negocio': {'name':'FlowPass Pro','price_mxn':449,'annual_price_mxn':4850,'flowpass':'negocio','orders':False,'included_employees':3,'extra_price_mxn':49,'features':['Todo Essential','Comisiones','Roles y permisos','Estadísticas avanzadas','Reportes por empleado']},
 'kiostap_esencial': {'kiosk_staff_limit':2,'name':'KiosTap Essential','price_mxn':249,'annual_price_mxn':2690,'flowpass':None,'orders':True,'included_employees':None,'extra_price_mxn':49,'features':['Menú QR','Pedidos y cocina','Caja','Catálogo e historial']},
 'kiostap_pro': {'kiosk_staff_limit':5,'name':'KiosTap Pro','price_mxn':449,'annual_price_mxn':4850,'flowpass':None,'orders':True,'included_employees':None,'extra_price_mxn':49,'features':['Todo Essential','Exportación y reportes ampliados']},
 'combo_pro_negocio': {'kiosk_staff_limit':10,'name':'KiosTap Business','price_mxn':649,'annual_price_mxn':6990,'flowpass':'negocio','orders':True,'included_employees':10,'extra_price_mxn':49,'features':['KiosTap Pro','FlowPass Pro','Resumen conjunto de ventas']},
}
# Commercial policy V1 applies to newly issued codes; old snapshots retain legacy entitlements.
PREMIUM_KIOS = {'kiostap_pro','combo_pro_negocio'}
RX = re.compile(r'^KT-PLAN-(?:[A-Z2-7]{6}-){3}[A-Z2-7]{6}$')
DAYS = {30,90,365}

def code_new():
    value=base64.b32encode(secrets.token_bytes(15)).decode('ascii')
    return 'KT-PLAN-'+'-'.join(value[i:i+6] for i in range(0,24,6))

def normalize(value):
    letters=re.sub(r'[\s-]','',str(value).upper())
    if letters.startswith('KTPLAN') and len(letters)==30:
        return 'KT-PLAN-'+'-'.join(letters[i:i+6] for i in range(6,30,6))
    return ''

def stamp(code):return hashlib.sha256(code.encode('ascii')).hexdigest()

class Issue(BaseModel):
    plan: str
    days: int = 30
    extra_employees: int = Field(default=0,ge=0)
    reference: str = Field(default='',max_length=120)
    trial: bool = False

class Redeem(BaseModel):
    code: str = Field(min_length=20,max_length=100)

class SeatRole(BaseModel):
    role: str = Field(pattern="^(reception|cashier|manager)$")


def attach_commercial_plans(app, connection, require_business, platform_auth, audit, now):
    with connection() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS commercial_licenses(
          business_id TEXT PRIMARY KEY,plan TEXT NOT NULL,extra_employees INTEGER NOT NULL DEFAULT 0,
          status TEXT NOT NULL CHECK(status IN ('active','revoked')),
          paid_until TEXT,code_id TEXT,updated_at TEXT NOT NULL,
          FOREIGN KEY(business_id) REFERENCES businesses(id));
        CREATE TABLE IF NOT EXISTS commercial_codes(
          id TEXT PRIMARY KEY,business_id TEXT NOT NULL,code_hash TEXT UNIQUE NOT NULL,
          plan TEXT NOT NULL,extra_employees INTEGER NOT NULL,days INTEGER NOT NULL,
          reference TEXT NOT NULL,issued_by TEXT NOT NULL,issued_at TEXT NOT NULL,
          redeemed_at TEXT,redeemed_by TEXT,revoked_at TEXT,revoked_by TEXT,
          FOREIGN KEY(business_id) REFERENCES businesses(id));
        CREATE TABLE IF NOT EXISTS flowpass_staff_seats(
          business_id TEXT NOT NULL,user_id TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 0,
          suspended_plan INTEGER NOT NULL DEFAULT 0,updated_at TEXT NOT NULL,
          PRIMARY KEY(business_id,user_id),FOREIGN KEY(business_id) REFERENCES businesses(id),
          FOREIGN KEY(user_id) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS kiosk_staff_seats(
          business_id TEXT NOT NULL,user_id TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 0,
          suspended_plan INTEGER NOT NULL DEFAULT 0,updated_at TEXT NOT NULL,
          PRIMARY KEY(business_id,user_id),FOREIGN KEY(business_id) REFERENCES businesses(id),
          FOREIGN KEY(user_id) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS commercial_attempts(
          business_id TEXT PRIMARY KEY,window INTEGER NOT NULL,failures INTEGER NOT NULL DEFAULT 0);
        ''')
        columns={r['name'] for r in c.execute('PRAGMA table_info(flowpass_staff_seats)')}
        if 'flowpass_role' not in columns:
            c.execute("ALTER TABLE flowpass_staff_seats ADD COLUMN flowpass_role TEXT NOT NULL DEFAULT 'cashier'")
        # v0.30: snapshot of commercial terms, keeping older customers' entitlements unchanged.
        for table, spec in [('commercial_codes', [('base_price_snapshot','INTEGER'),('included_snapshot','INTEGER'),('extra_price_snapshot','INTEGER'),('kiosk_staff_snapshot','INTEGER')]),
                            ('commercial_licenses',[('base_price_snapshot','INTEGER'),('included_snapshot','INTEGER'),('extra_price_snapshot','INTEGER'),('kiosk_staff_snapshot','INTEGER')])]:
            cols={r['name'] for r in c.execute(f'PRAGMA table_info({table})')}
            for col,typ in spec:
                if col not in cols: c.execute(f'ALTER TABLE {table} ADD COLUMN {col} {typ}')
            if 'policy_version' not in cols:
                c.execute(f'ALTER TABLE {table} ADD COLUMN policy_version INTEGER NOT NULL DEFAULT 0')
            if 'is_trial' not in cols:
                c.execute(f'ALTER TABLE {table} ADD COLUMN is_trial INTEGER NOT NULL DEFAULT 0')
            # Restore missing snapshots using the prices in force before annual billing.
            historical = {'flowpass_solo': (250,None,None), 'flowpass_negocio': (350,50,None),
                          'kiostap_esencial': (299,None,2), 'kiostap_pro': (499,None,6),
                          'combo_pro_negocio': (699,50,6)}
            for key,plan in PLANS.items():
                price, extra, cap = historical[key]
                c.execute(f"UPDATE {table} SET base_price_snapshot=? WHERE plan=? AND base_price_snapshot IS NULL AND policy_version=0",(price,key))
                c.execute(f"UPDATE {table} SET included_snapshot=? WHERE plan=? AND included_snapshot IS NULL AND policy_version=0",(3 if key=='combo_pro_negocio' else plan['included_employees'],key))
                c.execute(f"UPDATE {table} SET extra_price_snapshot=? WHERE plan=? AND extra_price_snapshot IS NULL AND policy_version=0",(extra,key))
                # Historical KiosTap licences retain their seat cap after catalog edits.
                c.execute(f"UPDATE {table} SET kiosk_staff_snapshot=? WHERE plan=? AND kiosk_staff_snapshot IS NULL AND policy_version=0",(cap,key))
        code_columns={r['name'] for r in c.execute('PRAGMA table_info(commercial_codes)')}
        if 'period_total_mxn' not in code_columns:
            c.execute('ALTER TABLE commercial_codes ADD COLUMN period_total_mxn INTEGER')
    def license_row(c,bid):
        return c.execute('SELECT * FROM commercial_licenses WHERE business_id=?',(bid,)).fetchone()
    def active(row):
        return bool(row and license_phase(row['status'],row['paid_until'],trial=bool(row['is_trial'])) in ('active','grace'))
    def is_shared(row):
        return bool(row and row['policy_version']>=1 and row['plan']=='combo_pro_negocio')
    def seats_cap(row):
        spec=PLANS[row['plan']]
        if is_shared(row):return kiosk_cap(row)
        n=row['included_snapshot'] if row['included_snapshot'] is not None else (3 if row['plan']=='combo_pro_negocio' and row['policy_version']==0 else spec['included_employees'])
        return None if n is None else n+row['extra_employees']
    def kiosk_cap(row):
        if not row or not PLANS[row['plan']]['orders']:return None
        cap=row['kiosk_staff_snapshot']
        return cap+row['extra_employees'] if cap is not None and row['policy_version']>=1 else cap
    def shared_users(c,bid):
        return {r['user_id'] for r in c.execute('''SELECT m.user_id FROM memberships m
          WHERE m.business_id=? AND m.role!='owner' AND m.active=1 AND
          (EXISTS(SELECT 1 FROM kiosk_staff_seats k WHERE k.business_id=m.business_id AND k.user_id=m.user_id AND k.enabled=1)
          OR EXISTS(SELECT 1 FROM flowpass_staff_seats f WHERE f.business_id=m.business_id AND f.user_id=m.user_id AND f.enabled=1))''',(bid,))}
    def verify_shared(c,bid,row,uid=None):
        used=shared_users(c,bid)
        cap=kiosk_cap(row)
        if cap is None:raise HTTPException(409,'Cupo compartido Business sin configurar')
        if uid not in used and len(used)>=cap:
            raise HTTPException(409,'Cupo compartido Business alcanzado')
    def sync_shared(c,bid,row,grant_unassigned):
        # Preserve manual disabling (suspended_plan=0); restore only plan-suspended seats.
        cap=kiosk_cap(row)
        if cap is None:raise HTTPException(409,'Cupo compartido Business sin configurar')
        people=c.execute("SELECT user_id FROM memberships WHERE business_id=? AND role!='owner' AND active=1 ORDER BY rowid",(bid,)).fetchall()
        if grant_unassigned:
            for p in people:
                c.execute('INSERT OR IGNORE INTO kiosk_staff_seats VALUES(?,?,0,1,?)',(bid,p['user_id'],now()))
        active_users=shared_users(c,bid)
        candidates=[]
        for p in people:
            uid=p['user_id']
            k=c.execute('SELECT enabled,suspended_plan FROM kiosk_staff_seats WHERE business_id=? AND user_id=?',(bid,uid)).fetchone()
            f=c.execute('SELECT enabled,suspended_plan FROM flowpass_staff_seats WHERE business_id=? AND user_id=?',(bid,uid)).fetchone()
            if any(x and (x['enabled'] or x['suspended_plan']) for x in (k,f)):
                candidates.append(uid)
        chosen=set(([u for u in candidates if u in active_users]+[u for u in candidates if u not in active_users])[:cap])
        for table in ('kiosk_staff_seats','flowpass_staff_seats'):
            for p in c.execute(f'SELECT user_id,enabled,suspended_plan FROM {table} WHERE business_id=?',(bid,)).fetchall():
                uid=p['user_id']
                if uid not in chosen and p['enabled']:
                    c.execute(f'UPDATE {table} SET enabled=0,suspended_plan=1,updated_at=? WHERE business_id=? AND user_id=?',(now(),bid,uid))
                elif uid in chosen and p['suspended_plan']:
                    c.execute(f'UPDATE {table} SET enabled=1,suspended_plan=0,updated_at=? WHERE business_id=? AND user_id=?',(now(),bid,uid))
    def sync_kiosk_seats(c,bid,row,*,grant_unassigned=True):
        """Keep all memberships and data; only suspend KiosTap access above the cap."""
        if not row:return
        if is_shared(row):return sync_shared(c,bid,row,grant_unassigned)
        cap=kiosk_cap(row)
        existing=c.execute("""SELECT s.user_id,s.enabled,s.suspended_plan,m.active FROM kiosk_staff_seats s
          JOIN memberships m ON m.business_id=s.business_id AND m.user_id=s.user_id
          WHERE s.business_id=? AND m.role!='owner' ORDER BY s.updated_at,s.rowid""",(bid,)).fetchall()
        if cap is None:
            c.execute('UPDATE kiosk_staff_seats SET enabled=0,suspended_plan=1 WHERE business_id=?',(bid,))
            return
        if grant_unassigned:
            for u in c.execute("""SELECT m.user_id FROM memberships m LEFT JOIN kiosk_staff_seats s
                 ON s.business_id=m.business_id AND s.user_id=m.user_id
                 WHERE m.business_id=? AND m.role!='owner' AND s.user_id IS NULL ORDER BY m.rowid""",(bid,)).fetchall():
                c.execute('INSERT INTO kiosk_staff_seats VALUES(?,?,0,1,?)',(bid,u['user_id'],now()))
        existing=c.execute("""SELECT s.user_id,s.enabled,s.suspended_plan,m.active FROM kiosk_staff_seats s
          JOIN memberships m ON m.business_id=s.business_id AND m.user_id=s.user_id
          WHERE s.business_id=? AND m.role!='owner' ORDER BY s.rowid""",(bid,)).fetchall()
        chosen=[x['user_id'] for x in existing if x['enabled'] and x['active']][:cap]
        for x in existing:
            if x['enabled'] and x['user_id'] not in chosen:
                c.execute('UPDATE kiosk_staff_seats SET enabled=0,suspended_plan=1,updated_at=? WHERE business_id=? AND user_id=?',(now(),bid,x['user_id']))
        for x in existing:
            if len(chosen)>=cap:break
            if x['active'] and x['user_id'] not in chosen:
                c.execute('UPDATE kiosk_staff_seats SET enabled=1,suspended_plan=0,updated_at=? WHERE business_id=? AND user_id=?',(now(),bid,x['user_id']))
                chosen.append(x['user_id'])
    def verify_kiosk_staff_add(c,bid,uid=None):
        row=license_row(c,bid)
        # Existing, unlicensed pilot businesses remain in legacy mode. New commercial
        # licences always enforce seats in both the pilot and production.
        if not row:return
        if not active(row) or not PLANS[row['plan']]['orders']:
            raise HTTPException(403,'No hay una licencia KiosTap vigente para añadir personal')
        cap=kiosk_cap(row)
        if cap is None:
            raise HTTPException(403,'El cupo KiosTap aún no está configurado; contacta al administrador')
        if is_shared(row):return verify_shared(c,bid,row,uid)
        used=c.execute("""SELECT COUNT(*) FROM kiosk_staff_seats s JOIN memberships m
          ON m.business_id=s.business_id AND m.user_id=s.user_id
          WHERE s.business_id=? AND s.enabled=1 AND m.active=1""",(bid,)).fetchone()[0]
        if used>=cap:raise HTTPException(409,'Cupo KiosTap alcanzado: desactiva un empleado o ajusta la licencia')
    def assign_kiosk_staff(c,bid,uid):
        c.execute("""INSERT INTO kiosk_staff_seats VALUES(?,?,1,0,?)
          ON CONFLICT(business_id,user_id) DO UPDATE SET enabled=1,suspended_plan=0,updated_at=excluded.updated_at""",
          (bid,uid,now()))
    def sync_seats(c,bid,row,*,grant_unassigned=False):
        """Non-destructive: disable only the FlowPass seat, never an account/membership.
        Existing staff are enrolled when the plan is first activated; after downgrades,
        plan-suspended seats are restored before inviting anyone else.
        """
        if not row:return
        if is_shared(row) and not grant_unassigned:return
        cap=seats_cap(row)
        if cap is None:return
        people=c.execute("""SELECT m.user_id,m.active,COALESCE(s.enabled,0) enabled,
                    COALESCE(s.suspended_plan,0) suspended_plan FROM memberships m
                    LEFT JOIN flowpass_staff_seats s ON s.business_id=m.business_id AND s.user_id=m.user_id
                    WHERE m.business_id=? AND m.role!='owner' ORDER BY m.rowid""",(bid,)).fetchall()
        for p in people:
            if grant_unassigned and p['active'] and c.execute("SELECT role FROM memberships WHERE business_id=? AND user_id=?",(bid,p['user_id'])).fetchone()['role']=='cashier' and not c.execute('SELECT 1 FROM flowpass_staff_seats WHERE business_id=? AND user_id=?',(bid,p['user_id'])).fetchone():
                c.execute('INSERT INTO flowpass_staff_seats(business_id,user_id,enabled,suspended_plan,updated_at) VALUES(?,?,1,0,?)',(bid,p['user_id'],now()))
        # Keep existing active seats first, by assigned time. On downsizing the newest go dormant.
        people=c.execute("""SELECT s.user_id,s.enabled,s.suspended_plan,m.active FROM flowpass_staff_seats s
                     JOIN memberships m ON m.user_id=s.user_id AND m.business_id=s.business_id
                     WHERE s.business_id=? AND m.role!='owner' ORDER BY s.updated_at,s.rowid""",(bid,)).fetchall()
        chosen=[p['user_id'] for p in people if p['enabled'] and p['active']][:cap]
        for p in people:
            if p['enabled'] and p['user_id'] not in chosen:
                c.execute('UPDATE flowpass_staff_seats SET enabled=0,suspended_plan=1 WHERE business_id=? AND user_id=?',(bid,p['user_id']))
        remaining=cap-len(chosen)
        if remaining>0:
            for p in people:
                if p['suspended_plan'] and p['active'] and p['user_id'] not in chosen:
                    c.execute('UPDATE flowpass_staff_seats SET enabled=1,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,p['user_id']))
                    remaining-=1
                    if remaining==0:break
    def read(bid):
        with connection() as c:
            business=c.execute('SELECT active,subscription FROM businesses WHERE id=?',(bid,)).fetchone()
            if not business:raise HTTPException(404,'Negocio no encontrado')
            r=license_row(c,bid)
            if not r:
                return {'business_id':bid,'plan':None,'status':'legacy_unconfigured','enabled':False,
                        'orders':None,'flowpass':None,'price_mxn':None,'included_employees':None,'extra_employees':0,'total_mxn':None,'paid_until':None}
            terms=c.execute('SELECT days,period_total_mxn FROM commercial_codes WHERE id=?',(r['code_id'],)).fetchone()
            p=PLANS[r['plan']]
            enabled=bool(business['active']) and active(r)
            kiosk_used=c.execute('''SELECT COUNT(*) FROM kiosk_staff_seats s JOIN memberships m
                 ON m.business_id=s.business_id AND m.user_id=s.user_id
                 WHERE s.business_id=? AND s.enabled=1 AND m.active=1''',(bid,)).fetchone()[0]
            used=c.execute('''SELECT COUNT(*) FROM flowpass_staff_seats s JOIN memberships m
                ON m.business_id=s.business_id AND m.user_id=s.user_id WHERE s.business_id=? AND s.enabled=1 AND m.active=1''',(bid,)).fetchone()[0]
            shared=is_shared(r)
            return {'policy_version':r['policy_version'],'is_trial':bool(r['is_trial']),'shared_employee_limit':kiosk_cap(r) if shared else None,'shared_active_employees':len(shared_users(c,bid)) if shared else None,'business_id':bid,'plan':r['plan'],'name':p['name'],'status':license_phase(r['status'],r['paid_until'],bool(business['active']),trial=bool(r['is_trial'])),
                'period_days':terms['days'] if terms else None, 'period_total_mxn':terms['period_total_mxn'] if terms else None,
                'enabled':enabled,'orders':enabled and p['orders'],'flowpass':enabled and bool(p['flowpass']),
                'flowpass_tier':p['flowpass'],'price_mxn':r['base_price_snapshot'] if r['base_price_snapshot'] is not None else p['price_mxn'],'included_employees':r['included_snapshot'] if r['included_snapshot'] is not None else p['included_employees'],
                'extra_employees':r['extra_employees'],'employee_limit':seats_cap(r),'active_employees':used,'kiosk_employee_limit':kiosk_cap(r),'kiosk_active_employees':kiosk_used,
                'total_mxn':0 if r['is_trial'] else (r['base_price_snapshot'] if r['base_price_snapshot'] is not None else p['price_mxn'])+(r['extra_price_snapshot'] if r['extra_price_snapshot'] is not None else (p['extra_price_mxn'] or 0))*r['extra_employees'],'paid_until':r['paid_until']}
    def require_seat(req,bid,roles=None):
        user,member=require_business(req,bid,roles)
        if member['role']=='owner' or user.get('is_platform_admin'):return user,member
        with connection() as c:
            r=license_row(c,bid)
            if r and PLANS[r['plan']]['flowpass']:
                seat=c.execute('SELECT enabled,flowpass_role FROM flowpass_staff_seats WHERE business_id=? AND user_id=?',(bid,user['id'])).fetchone()
                if not seat or not seat['enabled']:
                    raise HTTPException(403,'Tu cuenta no tiene un lugar activo en la licencia FlowPass')
                if PLANS[r['plan']]['flowpass']=='negocio':
                    scope=req.url.path
                    if seat['flowpass_role']=='reception' and '/finance' in scope and not scope.endswith('/finance/customers'):
                        raise HTTPException(403,'El rol Recepción no tiene permiso para operaciones de caja o reportes')
                    if seat['flowpass_role']=='cashier' and scope.endswith('/finance/reports'):
                        raise HTTPException(403,'Los reportes avanzados requieren rol Supervisor o ser propietario')
        return user,member
    def require_tier(bid,tier,*,read_only=False):
        s=read(bid)
        if s['plan'] is None:return # legacy license migration compatibility, not new subscriptions
        if (not s['enabled'] and not (read_only and s['status']=='readonly')) or s['flowpass_tier']!='negocio':
            raise HTTPException(403,'Esta herramienta requiere FlowPass Pro')
    def verify_staff_add(c,bid,role,uid=None):
        row=license_row(c,bid)
        if not row or not PLANS[row['plan']]['flowpass']:return
        if not active(row):raise HTTPException(403,'Renueva FlowPass antes de asignar empleados')
        cap=seats_cap(row)
        if role!='cashier' and PLANS[row['plan']]['flowpass']=='solo':
            raise HTTPException(403,'Los roles avanzados requieren FlowPass Pro y KiosTap Business')
        if is_shared(row):return verify_shared(c,bid,row,uid)
        used=c.execute('''SELECT COUNT(*) FROM flowpass_staff_seats s JOIN memberships m
                     ON s.user_id=m.user_id AND s.business_id=m.business_id
                     WHERE s.business_id=? AND s.enabled=1 AND m.active=1''',(bid,)).fetchone()[0]
        if used>=cap:
            raise HTTPException(409,'Límite de empleados FlowPass alcanzado. Amplía los lugares de tu licencia.')
    def assign_new(c,bid,uid):
        row=license_row(c,bid)
        if row and PLANS[row['plan']]['flowpass']:
            c.execute('''INSERT INTO flowpass_staff_seats(business_id,user_id,enabled,suspended_plan,updated_at) VALUES(?,?,1,0,?) ON CONFLICT(business_id,user_id) DO UPDATE SET enabled=1,suspended_plan=0,updated_at=excluded.updated_at''',(bid,uid,now()))
    # Migrate existing licensed pilot accounts on boot without deleting memberships.
    # First seats retain access; excess seats are suspended only for KiosTap.
    with connection() as c:
        for existing_license in c.execute('SELECT * FROM commercial_licenses').fetchall():
            sync_kiosk_seats(c,existing_license['business_id'],existing_license,grant_unassigned=True)

    @app.get('/api/plans/catalog')
    def catalog():
        from plan_catalog_admin import get_catalog
        plans=get_catalog(connection)
        return {'currency':'MXN','period':'30 o 365 días','plans':{k:{**v,'id':k,'unlimited_additional_employees':v['extra_price_mxn'] is not None} for k,v in plans.items()},'billing':'Activación manual por código; no se cargan tarjetas ni se comprueba un pago automáticamente'}
    @app.get('/api/businesses/{bid}/plan')
    def current_plan(bid:str,request:Request):
        require_business(request,bid)
        return read(bid)
    @app.post('/api/platform/businesses/{bid}/plan-codes',status_code=201)
    def issue(bid:str,body:Issue,request:Request):
        admin=platform_auth(request)
        if not body.trial and len(body.reference.strip())<4:raise HTTPException(422,'Referencia de pago insuficiente')
        if body.trial and (body.days!=15 or body.extra_employees):raise HTTPException(422,'Prueba: 15 días, sin empleados extra')
        if not body.trial and body.days==15:raise HTTPException(422,'El periodo de 15 días es exclusivamente de prueba')
        value=code_new();cid=str(uuid4())
        with connection() as c:
            c.execute('BEGIN IMMEDIATE')
            from plan_catalog_admin import catalog_in_transaction
            current=catalog_in_transaction(c)
            if body.plan not in current or body.days not in (DAYS|{15} if body.trial else DAYS):raise HTTPException(422,'Plan o duración inválidos')
            if not current[body.plan]['available']:raise HTTPException(409,'Este plan está pausado para nuevas licencias')
            if body.extra_employees and current[body.plan]['extra_price_mxn'] is None:
                raise HTTPException(422,'Este plan no admite empleados adicionales')
            if not c.execute('SELECT 1 FROM businesses WHERE id=?',(bid,)).fetchone():raise HTTPException(404,'Negocio no encontrado')
            v=current[body.plan]
            if body.trial:
                if license_row(c,bid) or c.execute('SELECT 1 FROM commercial_codes WHERE business_id=? AND is_trial=1',(bid,)).fetchone():
                    raise HTTPException(409,'Este negocio ya tiene licencia o recibió una prueba')
                months=0;total=0
            else:
                months={30:1,90:3,365:12}[body.days]
                base=v['annual_price_mxn'] if body.days==365 else v['price_mxn']*months
                total=base+months*body.extra_employees*(v['extra_price_mxn'] or 0)
            c.execute('''INSERT INTO commercial_codes(id,business_id,code_hash,plan,extra_employees,days,reference,issued_by,issued_at,base_price_snapshot,included_snapshot,extra_price_snapshot,kiosk_staff_snapshot,period_total_mxn,policy_version,is_trial) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?)''',
                (cid,bid,stamp(value),body.plan,body.extra_employees,body.days,'PRUEBA GRATUITA' if body.trial else body.reference.strip(),admin['id'],now(),v['price_mxn'],v['included_employees'],v['extra_price_mxn'],v.get('kiosk_staff_limit'),total,int(body.trial)))
            audit(c,bid,admin['id'],'plan_code_issued',{'code_id':cid,'plan':body.plan,'days':body.days,'extra_employees':body.extra_employees,'is_trial':body.trial})
        return {'id':cid,'code':value,'plan':body.plan,'days':body.days,'extra_employees':body.extra_employees,
                'is_trial':body.trial,'period_total_mxn':total,'monthly_price_mxn':0 if body.trial else current[body.plan]['price_mxn']+body.extra_employees*(current[body.plan]['extra_price_mxn'] or 0),
                'notice':'Prueba gratuita, sin cobro. Copia el código ahora.' if body.trial else 'Copia el código ahora; solo se muestra una vez. Su emisión presupone un pago verificado.'}
    @app.get('/api/platform/businesses/{bid}/plan-codes')
    def code_list(bid:str,request:Request):
        platform_auth(request)
        with connection() as c:
            rows=c.execute('SELECT id,plan,days,period_total_mxn,extra_employees,reference,is_trial,issued_at,redeemed_at,revoked_at FROM commercial_codes WHERE business_id=? ORDER BY issued_at DESC LIMIT 100',(bid,)).fetchall()
        return {'codes':[dict(r)|{'status':'redeemed' if r['redeemed_at'] else 'revoked' if r['revoked_at'] else 'available'} for r in rows]}
    @app.post('/api/platform/businesses/{bid}/plan-codes/{cid}/revoke')
    def code_revoke(bid:str,cid:str,request:Request):
        admin=platform_auth(request)
        with connection() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT redeemed_at,revoked_at FROM commercial_codes WHERE business_id=? AND id=?',(bid,cid)).fetchone()
            if not row:raise HTTPException(404,'Código no encontrado')
            if row['redeemed_at'] or row['revoked_at']:raise HTTPException(409,'Código usado o revocado')
            c.execute('UPDATE commercial_codes SET revoked_at=?,revoked_by=? WHERE id=?',(now(),admin['id'],cid))
            audit(c,bid,admin['id'],'plan_code_revoked',{'code_id':cid})
        return {'ok':True}
    @app.post('/api/businesses/{bid}/activate-plan')
    def redeem(bid:str,body:Redeem,request:Request):
        user,_=require_business(request,bid,('owner',))
        value=normalize(body.code)
        with connection() as c:
            c.execute('BEGIN IMMEDIATE')
            ts=int(time.time());bucket=c.execute('SELECT window,failures FROM commercial_attempts WHERE business_id=?',(bid,)).fetchone()
            count=bucket['failures'] if bucket and ts-bucket['window']<900 else 0
            if count>=8:raise HTTPException(429,'Demasiados intentos. Espera 15 minutos')
            code=c.execute('SELECT * FROM commercial_codes WHERE code_hash=? AND business_id=? AND redeemed_at IS NULL AND revoked_at IS NULL',(stamp(value),bid)).fetchone() if RX.fullmatch(value) else None
            if not code:
                c.execute('INSERT INTO commercial_attempts VALUES(?,?,?) ON CONFLICT(business_id) DO UPDATE SET window=excluded.window,failures=excluded.failures',(bid,ts,count+1))
                c.commit()
                raise HTTPException(400,'Código no válido, ya utilizado o asignado a otra empresa')
            previous=license_row(c,bid)
            if code['is_trial'] and previous:raise HTTPException(409,'La prueba no puede reemplazar una licencia existente')
            legacy_state=c.execute('''SELECT b.subscription,e.status,e.paid_until FROM businesses b
                LEFT JOIN feature_entitlements e ON e.business_id=b.id AND e.feature='flowpass' WHERE b.id=?''',(bid,)).fetchone()
            # Import legacy FlowPass workers once. Existing KiosTap kitchen/cashier
            # accounts must NOT silently consume FlowPass seats when activating a combo.
            migrate_legacy=bool(not previous and legacy_state and legacy_state['subscription']=='flowpass_only' and
                  legacy_state['status']=='active' and paid_until_utc(legacy_state['paid_until']) and
                  paid_until_utc(legacy_state['paid_until'])>utc_now())
            end=paid_until_utc(previous['paid_until']) if previous and previous['status']=='active' and not previous['is_trial'] else None
            base=max(utc_now(),end) if end else utc_now()
            expiry=(base+timedelta(days=code['days'])).isoformat()
            c.execute('UPDATE commercial_codes SET redeemed_at=?,redeemed_by=? WHERE id=? AND redeemed_at IS NULL',(now(),user['id'],code['id']))
            c.execute('''INSERT INTO commercial_licenses(business_id,plan,extra_employees,status,paid_until,code_id,updated_at,base_price_snapshot,included_snapshot,extra_price_snapshot,kiosk_staff_snapshot,policy_version,is_trial)
                  VALUES(?,?,?,'active',?,?,?,?,?,?,?,?,?) ON CONFLICT(business_id) DO UPDATE SET
                  plan=excluded.plan,extra_employees=excluded.extra_employees,status='active',
                  paid_until=excluded.paid_until,code_id=excluded.code_id,updated_at=excluded.updated_at,
                  base_price_snapshot=excluded.base_price_snapshot,included_snapshot=excluded.included_snapshot,extra_price_snapshot=excluded.extra_price_snapshot,kiosk_staff_snapshot=excluded.kiosk_staff_snapshot,policy_version=excluded.policy_version,is_trial=excluded.is_trial''',
                  (bid,code['plan'],code['extra_employees'],expiry,code['id'],now(),code['base_price_snapshot'],code['included_snapshot'],code['extra_price_snapshot'],code['kiosk_staff_snapshot'],code['policy_version'],code['is_trial']))
            if PLANS[code['plan']]['flowpass']:
                c.execute('''INSERT INTO feature_entitlements(business_id,feature,status,paid_until,payment_reference,source,updated_by,updated_at)
                  VALUES(?,'flowpass','active',?,?,'plan_code',?,?) ON CONFLICT(business_id,feature) DO UPDATE SET
                  status='active',paid_until=excluded.paid_until,payment_reference=excluded.payment_reference,
                  source='plan_code',updated_by=excluded.updated_by,updated_at=excluded.updated_at''',
                  (bid,expiry,'CODE:'+code['id'],user['id'],now()))
            else:
                c.execute("UPDATE feature_entitlements SET status='revoked',paid_until=NULL,source='commercial_plan' WHERE business_id=? AND feature='flowpass'",(bid,))
            c.execute("UPDATE businesses SET subscription=? WHERE id=?",('active' if PLANS[code['plan']]['orders'] else 'flowpass_only',bid))
            new=license_row(c,bid)
            sync_seats(c,bid,new,grant_unassigned=migrate_legacy)
            sync_kiosk_seats(c,bid,new,grant_unassigned=True)
            c.execute('DELETE FROM commercial_attempts WHERE business_id=?',(bid,))
            audit(c,bid,user['id'],'commercial_plan_activated',{'code_id':code['id'],'plan':code['plan'],'expires':expiry})
        return read(bid)
    @app.post('/api/platform/businesses/{bid}/plan-license/revoke')
    def revoke_plan(bid:str,request:Request):
        admin=platform_auth(request)
        with connection() as c:
            c.execute('BEGIN IMMEDIATE')
            changed=c.execute("UPDATE commercial_licenses SET status='revoked',updated_at=? WHERE business_id=?",(now(),bid))
            if not changed.rowcount:raise HTTPException(404,'Plan inexistente')
            c.execute('UPDATE commercial_codes SET revoked_at=?,revoked_by=? WHERE business_id=? AND redeemed_at IS NULL AND revoked_at IS NULL',(now(),admin['id'],bid))
            c.execute("UPDATE feature_entitlements SET status='revoked',paid_until=NULL WHERE business_id=? AND feature='flowpass'",(bid,))
            audit(c,bid,admin['id'],'commercial_plan_revoked',{})
        return read(bid)
    @app.get('/api/businesses/{bid}/flowpass-seats')
    def seats(bid:str,request:Request):
        require_business(request,bid,('owner',))
        status=read(bid)
        with connection() as c:
            people=[dict(r) for r in c.execute('''SELECT m.user_id,u.display_name,m.role,m.active,
               COALESCE(s.enabled,0) seat_enabled,COALESCE(s.suspended_plan,0) suspended_plan,COALESCE(s.flowpass_role,'cashier') flowpass_role
               FROM memberships m JOIN users u ON u.id=m.user_id
               LEFT JOIN flowpass_staff_seats s ON s.user_id=m.user_id AND s.business_id=m.business_id
               WHERE m.business_id=? ORDER BY u.display_name''',(bid,))]
        return {'plan':status,'staff':people}
    @app.put('/api/businesses/{bid}/flowpass-seats/{uid}/role')
    def set_staff_role(bid:str,uid:str,body:SeatRole,request:Request):
        user,_=require_business(request,bid,('owner',))
        require_tier(bid,'negocio')
        with connection() as c:
            result=c.execute('''UPDATE flowpass_staff_seats SET flowpass_role=?,updated_at=?
                    WHERE business_id=? AND user_id=? AND EXISTS (
                      SELECT 1 FROM memberships WHERE business_id=? AND user_id=? AND role!='owner')''',
                      (body.role,now(),bid,uid,bid,uid))
            if not result.rowcount:raise HTTPException(404,'Este empleado no tiene un lugar FlowPass asignado')
            audit(c,bid,user['id'],'flowpass_role_updated',{'user_id':uid,'role':body.role})
        return {'ok':True,'role':body.role}
    return read,require_seat,require_tier,verify_staff_add,assign_new,sync_seats,verify_kiosk_staff_add,assign_kiosk_staff,sync_kiosk_seats
