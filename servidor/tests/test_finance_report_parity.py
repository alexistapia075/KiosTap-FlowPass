"""Cross-check real application reports, till and Finance API in isolated SQLite."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
from datetime import datetime
from zoneinfo import ZoneInfo
import server

with TestClient(server.app) as c:
 def ok(response,code=200):
  assert response.status_code==code,(response.status_code,response.text)
  return response.json()
 account=ok(c.post('/api/register',headers={'X-KiosTap-Cookie-Auth':'1'},json={
   'business_name':'Integridad financiera','slug':'financial-parity-test',
   'name':'Dueño','email':'finance-parity@sample.invalid',
   'password':'SafePassword!2026','template':'blank',
   'accept_terms':True,'acknowledge_privacy':True}),201)
 bid=account['business_id']
 base='/api/businesses/'+bid
 headers={'X-CSRF-Token':c.cookies['kt_csrf']}
 def post(path,data):return c.post(base+path,headers=headers,json=data)
 def get(path):return ok(c.get(base+path))
 product=ok(post('/products',{'name':'Café','category':'Bebidas','price_cents':6000}),201)['id']
 ok(post('/shift/open',{'opening_cents':10000}))
 shift=get('/shift')['shift']['id']
 def check_parity():
  report=get('/reports')
  finance=get('/finance/summary')
  drawer=get('/shift')['shift']
  assert report['gross_cents']==finance['gross_cents'],(report,finance)
  assert report['refunded_cents']==finance['refunded_cents'],(report,finance)
  assert report['net_cents']==finance['net_sales_cents'],(report,finance)
  matching=next(sh for sh in finance['cash_reconciliations'] if sh['shift_id']==shift)
  assert matching['expected_cents']==drawer['expected_cents'],(matching,drawer)
  return report,finance
 order=ok(post('/orders',{'client_key':'finance-parity-order-001',
   'lines':[{'product_id':product,'quantity':1}]}))['order']
 ok(post('/orders/'+order['id']+'/status',{
  'status':'paid','received_cents':6000,'expected_revision':0}))
 ok(post('/finance/sale',{'amount_cents':1500,'concept':'Venta general',
  'method':'cash','shift_id':shift,'client_key':'quick-finance-parity-001'}),201)
 report,finance=check_parity()
 assert report['net_cents']==7500
 assert finance['cash_reconciliation']['expected_cents']==17500
 ok(post('/orders/'+order['id']+'/refund',{'reason':'Devolución íntegra de prueba'}))
 report,finance=check_parity()
 assert report['gross_cents']==7500 and report['refunded_cents']==6000
 assert finance['net_sales_cents']==1500
 assert finance['cash_reconciliation']['expected_cents']==11500
 # Partial card payment exists before full settlement; it must be counted
 # exactly once by either report without changing physical cash.
 pending=ok(post('/orders',{'client_key':'finance-parity-order-002',
   'lines':[{'product_id':product,'quantity':1}]}))['order']
 partial=ok(post('/orders/'+pending['id']+'/payments',{
  'client_key':'finance-partial-card-001','expected_revision':0,
  'shift_id':shift,'tenders':[{'method':'card','amount_cents':2000}]}))
 report,finance=check_parity()
 assert report['gross_cents']==9500 and finance['net_sales_cents']==3500
 assert finance['cash_reconciliation']['expected_cents']==11500
 payment_id=partial['payment_ids'][0]
 ok(post('/orders/'+pending['id']+'/payment-refunds',{
  'client_key':'finance-partial-refund-01','expected_revision':1,
  'shift_id':shift,'payment_id':payment_id,'amount_cents':500,
  'tip_cents':0,'reason':'Devolución parcial controlada'}))
 report,finance=check_parity()
 assert report['refunded_cents']==6500
 assert finance['net_sales_cents']==3000
 print('FINANCE_REPORT_CASH_PARITY_OK')
'''

def test_report_cash_finance_consistency():
 with tempfile.TemporaryDirectory(prefix='kt-finance-parity-') as data:
  env={**os.environ,'MESA_DATA_DIR':data,'MESA_PRODUCTION':'0',
       'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_LEGACY_BEARER_AUTH':'1'}
  run=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                     capture_output=True,text=True,timeout=120)
  assert run.returncode==0,run.stdout+'\n'+run.stderr

def test_existing_service_cash_and_backup_regressions():
    """Finances must not break preexisting cashier, refunds, rights or backups."""
    modules=[
        'tests/test_service_workflow.py',
        'tests/test_v010_refunds.py',
        'tests/test_v010_cash_integrity.py',
        'tests/test_cash_movements_and_active_orders.py',
        'tests/test_employee_permissions.py',
        'tests/test_backup_restore_drill_v54.py',
    ]
    env={**os.environ,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
    env.pop('RENDER_SERVICE_ID',None)
    with tempfile.TemporaryDirectory(prefix='kt-release-compat-') as directory:
        env['MESA_DATA_DIR']=directory
        run=subprocess.run([sys.executable,'-m','pytest','-q',*modules],
                           cwd=ROOT,env=env,capture_output=True,text=True,
                           timeout=240)
    assert run.returncode==0,'Existing regression suite failed:\n'+run.stdout+'\n'+run.stderr
