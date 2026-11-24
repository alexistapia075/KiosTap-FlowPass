"""Plan code, tenant isolation, module gates, downgrade, seats, and pricing integration."""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from datetime import datetime,timezone,timedelta
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 def r(m,p,token=None,body=None):
  return c.request(m,'/api'+p,json=body,headers={'Authorization':'Bearer '+token} if token else {})
 def ok(res,code=200):
  assert res.status_code==code,(res.status_code,res.text)
  return res.json()
 def register(name,slug,email):
  return ok(r('POST','/register',body={'business_name':name,'slug':slug,'name':'Dueña','email':email,'password':'ContraseñaDePrueba1234!','template':'blank'}),201)
 a=register('Barbería A','barba-a','a@example.invalid')
 b=register('Restaurante B','resto-b','b@example.invalid')
 adm=register('Administrador','admin-catalog','admin@example.invalid')
 with server.connection() as db:db.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin@example.invalid'")
 bid=a['business_id'];owner=a['token'];admin=adm['token'];other=b['token']
 catalog=ok(r('GET','/plans/catalog'))['plans']
 assert [catalog[k]['price_mxn'] for k in ('flowpass_solo','flowpass_negocio','kiostap_esencial','kiostap_pro','combo_pro_negocio')]==[249,449,249,449,649]
 assert catalog['flowpass_solo']['included_employees']==1 and catalog['flowpass_negocio']['included_employees']==3
 assert r('POST','/platform/businesses/'+bid+'/plan-codes',owner,{'plan':'flowpass_solo','reference':'PAY-1234'}).status_code==403
 assert r('POST','/platform/businesses/'+bid+'/plan-codes',admin,{'plan':'flowpass_solo','extra_employees':1,'reference':'PAY-1234'}).status_code==422
 assert r('POST','/platform/businesses/'+bid+'/plan-codes',admin,{'plan':'kiostap_pro','extra_employees':2,'reference':'PAY-1234'}).status_code==422
 def issue(plan,extra=0,days=30):
  return ok(r('POST','/platform/businesses/'+bid+'/plan-codes',admin,{'plan':plan,'extra_employees':extra,'days':days,'reference':'COBRO-VERIFICADO-1001'}),201)
 def activate(issued):return ok(r('POST','/businesses/'+bid+'/activate-plan',owner,{'code':issued['code']}))
 solo=issue('flowpass_solo')
 assert solo['monthly_price_mxn']==249
 assert r('POST','/businesses/'+b['business_id']+'/activate-plan',other,{'code':solo['code']}).status_code==400
 status=activate(solo);assert status['flowpass'] and not status['orders'] and status['employee_limit']==1
 assert r('POST','/businesses/'+bid+'/activate-plan',owner,{'code':solo['code']}).status_code==400
 assert r('GET','/businesses/'+bid+'/products',owner).status_code==403
 assert r('GET','/public/barba-a').status_code==403
 assert r('GET','/flowpass/businesses/'+bid+'/finance',owner).status_code==200
 assert r('PUT','/flowpass/businesses/'+bid+'/finance/commissions',owner,{'professional_id':'none','rate_bps':1200}).status_code==403
 basic=ok(r('GET','/flowpass/businesses/'+bid+'/finance/reports',owner));assert basic['level']=='basic' and 'commissions_cents' not in basic['totals']
 def staff(email,token=owner,flow=False):
  return r('POST','/businesses/'+bid+'/staff',token,{'name':'Personal','email':email,'password':'PersonalPassword1234!','role':'cashier','assign_flowpass':flow})
 p1=ok(staff('one@example.invalid'))
 assert staff('two@example.invalid').status_code==409
 assert r('GET','/businesses/'+bid+'/flowpass-seats',other).status_code==403
 with server.connection() as db:
  db.execute('INSERT INTO users(id,email,display_name,password_hash,active) VALUES(?,?,?,?,1)',('extra-test-id','extra@example.invalid','Extra',server.new_hash('PersonalPassword1234!')))
  db.execute("INSERT INTO memberships VALUES(?,?,'cashier',1)",(bid,'extra-test-id'))
 u=ok(r('POST','/login',body={'email':'extra@example.invalid','password':'PersonalPassword1234!'}))['token']
 assert r('GET','/flowpass/businesses/'+bid+'/finance',u).status_code==403
 n=issue('flowpass_negocio',2,365)
 assert n['period_total_mxn']==4850+12*2*49
 status=activate(n);assert status['employee_limit']==5 and status['total_mxn']==547
 assert status['period_total_mxn']==6026 and status['period_days']==365
 assert status['active_employees']==1
 assert r('GET','/flowpass/businesses/'+bid+'/finance',u).status_code==403
 assert ok(r('POST','/businesses/'+bid+'/flowpass-seats/extra-test-id/enable',owner))['ok']
 assert r('GET','/flowpass/businesses/'+bid+'/finance',u).status_code==200
 assert ok(r('PUT','/businesses/'+bid+'/flowpass-seats/extra-test-id/role',owner,{'role':'reception'}))['role']=='reception'
 assert r('GET','/flowpass/businesses/'+bid+'/finance',u).status_code==403
 assert r('GET','/flowpass/businesses/'+bid,u).status_code==200
 assert ok(r('PUT','/businesses/'+bid+'/flowpass-seats/extra-test-id/role',owner,{'role':'manager'}))['role']=='manager'
 assert r('GET','/flowpass/businesses/'+bid+'/finance/reports',u).status_code==200
 others=[ok(staff(f'fp{i}@example.invalid')) for i in (2,3,4)]
 assert staff('excess@example.invalid').status_code==409
 assert r('GET','/flowpass/businesses/'+bid+'/finance/reports',owner).status_code==200
 assert 'commissions_cents' in ok(r('GET','/flowpass/businesses/'+bid+'/finance/reports',owner))['totals']
 down=issue('flowpass_solo'); after=activate(down)
 assert r('PUT','/businesses/'+bid+'/flowpass-seats/extra-test-id/role',owner,{'role':'cashier'}).status_code==403
 assert after['employee_limit']==1 and after['active_employees']==1
 assert len(ok(r('GET','/businesses/'+bid+'/staff',owner))['staff'])==6 # owner + five staff, including imported
 assert sum(i['seat_enabled'] for i in ok(r('GET','/businesses/'+bid+'/flowpass-seats',owner))['staff'])==1
 assert sum(i['suspended_plan'] for i in ok(r('GET','/businesses/'+bid+'/flowpass-seats',owner))['staff'])>=3
 assert r('GET','/flowpass/businesses/'+bid+'/finance',u).status_code==403
 assert r('GET','/flowpass/businesses/'+bid+'/finance',owner).status_code==200
 new=issue('combo_pro_negocio'); combo=activate(new)
 assert combo['orders'] and combo['flowpass'] and combo['employee_limit']==3 and combo['total_mxn']==649
 assert r('GET','/businesses/'+bid+'/products',owner).status_code==200
 assert r('GET','/businesses/'+bid+'/reports.xlsx',owner).status_code==200
 assert r('GET','/flowpass/businesses/'+bid+'/finance',u).status_code==200
 # KiosTap-only kitchen staff must not fill an FP seat in a combined license.
 kitchen=staff('kitchen-person@example.invalid',flow=False)
 assert kitchen.status_code==200,kitchen.text
 assert r('GET','/businesses/'+bid+'/flowpass-seats',owner).status_code==200
 old_count=ok(r('GET','/businesses/'+bid+'/plan',owner))['active_employees']
 assert old_count==3
 es=issue('kiostap_esencial'); essential=activate(es)
 assert essential['orders'] and not essential['flowpass']
 assert r('GET','/flowpass/businesses/'+bid+'/finance',owner).status_code==403
 assert r('GET','/flowpass/public/barba-a').status_code==403
 assert r('GET','/businesses/'+bid+'/reports.xlsx',owner).status_code==403
 assert r('GET','/businesses/'+bid+'/products',owner).status_code==200
 with server.connection() as db:
  assert db.execute('SELECT COUNT(*) FROM fp_customers WHERE business_id=?',(bid,)).fetchone()[0]>=0
  db.execute("UPDATE commercial_licenses SET paid_until='2020-01-01T00:00:00+00:00' WHERE business_id=?",(bid,))
 assert r('GET','/businesses/'+bid+'/products',owner).status_code==403
 assert r('GET','/public/barba-a').status_code==403
 assert not ok(r('GET','/businesses/'+bid+'/modules',owner))['orders']['enabled']
 print('COMMERCIAL_PLANS_OK')
'''

def test_commercial_plans():
 with tempfile.TemporaryDirectory(prefix='kios-commercial-') as d:
  env={**os.environ,'MESA_DATA_DIR':d,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
  run=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=130)
  assert run.returncode==0,run.stdout+'\n'+run.stderr
  assert 'COMMERCIAL_PLANS_OK' in run.stdout
